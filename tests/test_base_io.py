import importlib.util
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np


ROOT = Path(__file__).resolve().parents[1]


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class BaseIoVersioning(unittest.TestCase):
    def setUp(self):
        self.io = load_module('src/base_io.py', 'base_io_under_test')
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.file = {
            'fname': 'f_res_vna', 'file_type': 'npy',
            'dname': self.tmp.name, 'use_timestamp': True}

    def plant(self, name, value):
        np.save(os.path.join(self.tmp.name, name), np.array([value]))

    def test_future_dated_legacy_file_does_not_shadow_sane_legacy_file(self):
        self.plant('f_res_vna_20261204T181349Z', 1)
        self.plant('f_res_vna_21330905T105252Z', 99)
        self.assertEqual(self.io.load(self.file)[0], 1)

    def test_saved_version_beats_future_dated_legacy_file(self):
        self.plant('f_res_vna_21330905T105252Z', 99)
        self.io.save(self.file, np.array([2]))
        self.assertEqual(self.io.load(self.file)[0], 2)

    def test_only_future_legacy_files_still_load(self):
        self.plant('f_res_vna_21330905T105252Z', 99)
        self.assertEqual(self.io.load(self.file)[0], 99)

    def test_saves_in_same_second_do_not_overwrite(self):
        with mock.patch.object(self.io, '_timestamp', return_value='20261204T181349Z'):
            for v in (1, 2, 3):
                self.io.save(self.file, np.array([v]))
        self.assertEqual(len(self.io.listVersions(self.file)), 3)
        self.assertEqual(self.io.load(self.file)[0], 3)

    def test_clock_going_backwards_still_loads_latest_save(self):
        with mock.patch.object(self.io, '_timestamp', return_value='20261204T181349Z'):
            self.io.save(self.file, np.array([1]))
        with mock.patch.object(self.io, '_timestamp', return_value='20200101T000000Z'):
            self.io.save(self.file, np.array([2]))
        self.assertEqual(self.io.load(self.file)[0], 2)

    def test_load_version_with_token_and_most_recent_path(self):
        self.io.save(self.file, np.array([1]))
        self.io.save(self.file, np.array([2]))
        old, new = self.io.listVersions(self.file)
        self.assertEqual(self.io.loadVersion(self.file, old['token'])[0], 1)
        self.assertEqual(self.io.mostRecentTimestamp(self.file), new['token'])
        self.assertEqual(
            self.io.mostRecentPath(self.file).name, os.path.basename(new['path']))

    def test_similar_names_and_temp_files_are_ignored(self):
        self.io.save(self.file, np.array([1]))
        self.plant('f_res_vna_extra_20301231T000000Z_000009', 7)
        open(os.path.join(self.tmp.name, '.f_res_vna_20261204T181349Z.1.tmp'), 'w').close()
        self.assertEqual(len(self.io.listVersions(self.file)), 1)
        self.assertEqual(self.io.load(self.file)[0], 1)

    def test_unversioned_file_is_replaced(self):
        f = dict(self.file, fname='a_cust', use_timestamp=False)
        self.io.save(f, np.array([1]))
        self.io.save(f, np.array([2]))
        self.assertEqual(self.io.load(f)[0], 2)
        self.assertEqual(sorted(os.listdir(self.tmp.name)), ['a_cust.npy'])

    def test_quarantine_moves_only_future_files(self):
        self.plant('f_res_vna_20261204T181349Z', 1)
        self.plant('f_res_vna_21330905T105252Z', 99)
        self.assertEqual(len(self.io.quarantineFutureFiles(self.tmp.name)), 1)
        self.assertIn('f_res_vna_21330905T105252Z.npy', os.listdir(self.tmp.name))
        self.io.quarantineFutureFiles(self.tmp.name, testing=False)
        left = os.listdir(self.tmp.name)
        self.assertNotIn('f_res_vna_21330905T105252Z.npy', left)
        self.assertIn('f_res_vna_20261204T181349Z.npy', left)
        self.assertIn(
            'f_res_vna_21330905T105252Z.npy',
            os.listdir(os.path.join(self.tmp.name, '_quarantine')))


class LoadFCenter(unittest.TestCase):
    def load_gen2_base(self, f_center_hz, hw_lo_mhz):
        names = ('gateware', 'queen_commands', 'queen_commands.control_io',
                 'alcove_commands', 'alcove_commands.board_io')
        modules = {n: types.ModuleType(n) for n in names}
        modules['alcove_commands'].__path__ = []
        modules['queen_commands'].__path__ = []
        io = modules['alcove_commands.board_io']
        io.file = types.SimpleNamespace(f_center_vna={})
        io.load = lambda f: f_center_hz
        with mock.patch.dict(sys.modules, modules):
            mod = load_module('src/alcove_commands/alcove_base_gen2.py', 'gen2_under_test')
        mod.getNCLO = lambda chan=None: hw_lo_mhz
        return mod

    def test_matching_lo_returns_saved_value(self):
        mod = self.load_gen2_base(700e6, -700.0)
        self.assertEqual(mod.loadFCenter(), 700e6)

    def test_mismatched_lo_raises(self):
        mod = self.load_gen2_base(600e6, -700.0)
        with self.assertRaises(RuntimeError):
            mod.loadFCenter()

    def test_unreadable_hardware_skips_check(self):
        mod = self.load_gen2_base(600e6, 0)
        mod.getNCLO = mock.Mock(side_effect=AttributeError('no hardware'))
        self.assertEqual(mod.loadFCenter(), 600e6)


if __name__ == '__main__':
    unittest.main()
