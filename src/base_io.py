# ============================================================================ #
# base_io.py
# Provides functionality to control and board io.
# James Burgoyne jburgoyne@phas.ubc.ca 
# CCAT Prime 2024
# ============================================================================ #


try: from config import board as cfg_b
except ImportError: cfg_b = None  

# how far ahead of the clock a file timestamp can be before it is distrusted
_FUTURE_TOL_S = 24*3600

import re as _re
_VERSION_RE = _re.compile(r'_(?P<ts>\d{8}T\d{6}Z)(?:_(?P<seq>\d+))?\.')




# ============================================================================ #
# EXTERNAL FUNCTIONS
# ============================================================================ #


# ============================================================================ #
# save
def save(file, data):
    """
    Save data to a file with given attributes.

    If the file uses timestamps, the new version is named
    <fname>_<timestamp>_<seq>.<ext>. The sequence number, not the (possibly
    wrong) clock, decides which version is the most recent. See _versions().
    The write is atomic: readers never see a partial file.

    file: (dict) File attributes. See file class.
    data: The data to save to file. Data type dictated by file_type.
    """

    import os
    import numpy as np
    from pathlib import Path

    # required file attributes
    fname          = file['fname']
    file_type      = file['file_type']
    dname          = file['dname']

    # this will make this path exist if possible
    Path(dname).mkdir(parents=True, exist_ok=True)

    # optional file attributes
    use_timestamp  = file.get('use_timestamp', False)

    if file_type != 'npy':
        return

    def _write(path):
        with open(path, 'wb') as f:
            np.save(f, data)
            f.flush()
            os.fsync(f.fileno())

    # unversioned files are simply replaced
    if not use_timestamp:
        tmp = f'{dname}/.{fname}.{os.getpid()}.tmp'
        _write(tmp)
        os.replace(tmp, f'{dname}/{fname}.npy')
        return

    timestamp = _timestamp()
    seq = _nextSeq(file)
    tmp = f'{dname}/.{fname}_{timestamp}.{os.getpid()}.tmp'
    _write(tmp)
    try:
        while True:
            final = f'{dname}/{fname}_{timestamp}_{seq:06d}.{file_type}'
            try:
                os.link(tmp, final)  # fails rather than overwrite
                break
            except FileExistsError:  # another writer took this seq
                seq += 1
            except OSError:          # no hard links on this filesystem
                os.replace(tmp, final)
                tmp = None
                break
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)


# ============================================================================ #
# load
def load(file):
    """
    Load file with given attributes.
    If file has a version history (timestamps), use most recent.
    Convenience wrapper for loadVersion().

    file: (dict) File attributes. See file class.
    """

    return loadVersion(file, mostRecentTimestamp(file))


# ============================================================================ #
# loadVersion
def loadVersion(file, timestamp):
    """
    Load file with given attributes and specific timestamp.

    file:      (dict) File attributes. See file class.
    timestamp: (str) Version timestamp.

    Return:    Data loaded from file. Data type dictated by file_type. 
    """

    import numpy as np

    # required file attributes
    fname          = file['fname']
    file_type      = file['file_type']
    dname          = file['dname']

    # timestamp modification
    if timestamp:
        fname += f'_{timestamp}'
    
    if file_type == 'npy':
        # print(f'{dname}/{fname}.npy')
        data = np.load(f'{dname}/{fname}.npy')

    else: # if not npy then try general load
        data = np.loadtxt(f'{dname}/{fname}')
    
    return data


# ============================================================================ #
# saveToTmp
def saveToTmp(data, filename=None, use_timestamp=True):
    """
    Save a new file to tmp directory.
    
    data: The data to save to file.
    filename: (str) The filename to use.
    use_timestamp: (bool) Append timestamp to filename if True.
    """

    # add functionality to clear out old tmp files?

    import numpy as np
    import tempfile
    import pickle
    from pathlib import Path

    dname = 'tmp'
    suffix = ''
    prefix = ''

    # this will make the tmp dir exist if possible
    Path(dname).mkdir(parents=True, exist_ok=True)

    # filename modifiction
    if filename is not None:
        prefix += filename

    # timestamp modification
    if use_timestamp:
        suffix += f'_{_timestamp()}'  

    if isinstance(data, np.ndarray):    # save arrays to tmp .npy file
        suffix += '.npy'
        with tempfile.NamedTemporaryFile(
            dir=dname, prefix=prefix, suffix=suffix, delete=False) as tf:
            np.save(tf, data)
            return tf.name

    else:                               # write other types to tmp file
        with tempfile.NamedTemporaryFile(
            dir=dname, prefix=prefix, suffix=suffix, delete=False) as tf:
            # tf.write(pickle.dumps(data))
            tf.write(data)
            return tf.name


# ============================================================================ #
# saveWrappedToTmp
def saveWrappedToTmp(wrappedData):
    """Save returnWrapper output to file in tmp.
    Assumes wrappedData is returnWrapper return or a list of them.
    """

    import numpy as np
    from pathlib import Path
    import pickle

    # d = wrappedData
    def processWrappedData(d):

        data = d['data']
        fname = f"{d['filename']}_{d['bid']}_{d['drid']}_{d['timestamp']}.{d['ext']}"
        dname = 'tmp'
        pathname = Path(dname, fname)

        # this will make the tmp dir exist if possible
        Path(dname).mkdir(parents=True, exist_ok=True)

        if isinstance(data, np.ndarray):
            np.save(pathname, data)  # save arrays w/ numpy

        else: # save everything else w/ pickle
            # should overwrite if file exists
            with open(pathname, 'wb') as handle:
                pickle.dump(data, handle, protocol=pickle.HIGHEST_PROTOCOL)

    # could be a list of wrapped returns
    if isinstance(wrappedData, list):
        for d in wrappedData:
            processWrappedData(d)

    else:
        processWrappedData(wrappedData)


# ============================================================================ #
# returnWrapper
def returnWrapper(file, data):
    """Create a dictionary wrapper for data to return to queen.

    file:     (dict) File attributes. See file class.
    data:     The data to be saved in the file.
    """

    # we require data instead of doing load(file)
    # because return may be a different version of file

    d = {
        "wrapped":  True,
        "bid":      cfg_b.bid,
        "drid":     cfg_b.drid,
        "filename": file['fname'],
        "ext":      file['file_type'],
        "timestamp":_timestamp(),
        "data":     data}

    return d


# ============================================================================ #
# returnWrapperMultiple
def returnWrapperMultiple(file_list, data_list):
    """Similar to returnWrapper but accepts lists of inputs.
    Returns a list of returnWrapper outputs.
    """

    return [
        returnWrapper(file, data)
        for file, data in zip(file_list, data_list)] # type: ignore


# ============================================================================ #
# unwrapData
def unwrapData(wrapped_data):
    """Return the original data input to the wrapping process.
    """

    # could be a list of wrapped data
    if isinstance(wrapped_data, list):
        return [d['data'] for d in wrapped_data]

    # or single wrapped data
    else:
        return wrapped_data['data']


# ============================================================================ #
# mostRecentTimestamp
def mostRecentTimestamp(file):
    """
    Version token of most recent of given file, or None if there is none.

    The token is what follows '<fname>_' in the filename (without extension),
    for example '20261204T181349Z_000012' or legacy '20221013T110535Z'.
    It can be passed to loadVersion().

    file:      (dict) File attributes. See file class.
    """

    if not file.get('use_timestamp', False):
        return None

    versions = _versions(file)
    if not versions:
        return None

    return _newest(versions)['token']


# ============================================================================ #
# listVersions
def listVersions(file):
    """
    All versions of given file, oldest to newest as ranked by load().
    Returns a list of dicts with keys: path, token, timestamp, seq, mtime.

    file:      (dict) File attributes. See file class.
    """

    versions = _versions(file)
    if not versions:
        return []

    newest = _newest(versions)
    versions.sort(key=_rankKey)
    # a stale future-dated legacy file is never newest
    if newest is not versions[-1]:
        versions.remove(newest)
        versions.append(newest)

    return versions


# ============================================================================ #
# quarantineFutureFiles
def quarantineFutureFiles(dname, tolerance_s=_FUTURE_TOL_S, testing=True):
    """
    Move timestamped files dated in the future (relative to this clock) into
    <dname>/_quarantine. Useful to remove stale files left by a bad clock.

    dname:       (str) Directory to search (recursively, skips quarantine).
    tolerance_s: (float) How far ahead of now is still considered valid.
    testing:     (bool) If True only report, do not move.

    Return: list of (source, destination) paths.
    """

    import os
    import shutil

    now = _utcNow()
    moved = []
    for root, dirs, files in os.walk(dname):
        dirs[:] = [d for d in dirs if d != '_quarantine']
        for name in files:
            m = _VERSION_RE.search(name)
            ts = _parseTimestamp(m.group('ts')) if m else None
            if ts is None or (ts - now).total_seconds() <= tolerance_s:
                continue
            src = os.path.join(root, name)
            qdir = os.path.join(root, '_quarantine')
            dst = os.path.join(qdir, name)
            moved.append((src, dst))
            if not testing:
                os.makedirs(qdir, exist_ok=True)
                shutil.move(src, dst)

    return moved


# ============================================================================ #
# mostRecentPath
def mostRecentPath(file):
    """
    Path of most recent version of given file.

    file:      (dict) File attributes. See file class.
    """

    from pathlib import Path

    # fname          = file['fname']
    # file_type      = file['file_type']
    # dname          = file['dname']
    
    fname = f"{file['dname']}/{file['fname']}"

    # timestamp modification
    if file.get('use_timestamp', False):
        fname += f'_{mostRecentTimestamp(file)}'
    
    # file extension modification
    if file['file_type']:
        fname += f".{file['file_type']}"

    return Path(fname)



# ============================================================================ #
# INTERNAL FUNCTIONS
# ============================================================================ #


# ============================================================================ #
# _utcNow
def _utcNow():
    """Naive UTC datetime of now, same convention as _parseTimestamp."""

    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(tzinfo=None)


# ============================================================================ #
# _parseTimestamp
def _parseTimestamp(ts):
    """Naive datetime from a filename timestamp string, or None."""

    from datetime import datetime

    try:
        return datetime.strptime(ts, "%Y%m%dT%H%M%SZ")
    except ValueError:
        return None


# ============================================================================ #
# _versions
def _versions(file):
    """
    All existing versions of a timestamped file, unordered.

    Matches <fname>_<timestamp>[_<seq>].<file_type> exactly, so similarly
    named files (and temporary files from save) are not picked up.
    """

    import os
    import re

    fname     = file['fname']
    file_type = file['file_type']
    dname     = file['dname']

    pattern = re.compile(
        rf'^{re.escape(fname)}_(?P<ts>\d{{8}}T\d{{6}}Z)(?:_(?P<seq>\d+))?'
        rf'\.{re.escape(file_type)}$')

    try:
        names = os.listdir(dname)
    except OSError:
        return []

    versions = []
    for name in names:
        m = pattern.match(name)
        if not m:
            continue
        path = os.path.join(dname, name)
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            continue # removed since listing
        token = m.group('ts') + (f"_{m.group('seq')}" if m.group('seq') else '')
        versions.append({
            'path':      path,
            'token':     token,
            'timestamp': _parseTimestamp(m.group('ts')),
            'seq':       int(m.group('seq')) if m.group('seq') else None,
            'mtime':     mtime})

    return versions


# ============================================================================ #
# _rankKey
def _rankKey(version):
    """Sort key: sequence number first (clock independent), then clock."""

    from datetime import datetime

    seq = version['seq']
    return (seq is not None,
            seq if seq is not None else -1,
            version['timestamp'] or datetime.min,
            version['mtime'])


# ============================================================================ #
# _newest
def _newest(versions):
    """
    Most recent version.

    Versions with a sequence number always beat legacy versions (no sequence).
    Among legacy versions the clock must be used, but versions dated in the
    future are ignored (unless all are), since a wrong clock once produced
    files that would otherwise shadow every later save.
    """

    import time

    seqd = [v for v in versions if v['seq'] is not None]
    if seqd:
        return max(seqd, key=_rankKey)

    now = _utcNow()
    now_s = time.time()
    plausible = [
        v for v in versions
        if v['timestamp'] is not None
        and (v['timestamp'] - now).total_seconds() <= _FUTURE_TOL_S
        and v['mtime'] - now_s <= _FUTURE_TOL_S]

    return max(plausible or versions, key=_rankKey)


# ============================================================================ #
# _nextSeq
def _nextSeq(file):
    """Next unused sequence number for given file (starts at 1)."""

    seqs = [v['seq'] for v in _versions(file) if v['seq'] is not None]

    return max(seqs) + 1 if seqs else 1


# ============================================================================ #
# _timestamp
def _timestamp():
    """
    String timestamp of current time (UTC) for use in filenames.
    ISO 8601 compatible format.
    """

    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


# ============================================================================ #
# _pathSplit
def _pathSplit(file, path):
    """
    Separate fname, timestamp, and ext from given path with file attributes.

    file:      (dict) File attributes. See file class.
    path:      (str) Absolute path to attempt separation.
    """

    # required file attributes
    fname          = file['fname']
    file_type      = file['file_type']
    
    rpath = path.split('/')[-1]  # get relative path

    # check path conforms to expectation from file
    if rpath[:len(fname)] != fname or rpath[-len(file_type):] != file_type:
        raise Exception("Path does not match that expected from file type.")

    end0 = rpath[len(fname)+1:]         # remove fname and underscore

    timestamp = None
    if len(end0) > len(file_type)+1:     # if not just ext left...
        timestamp = end0[:-(len(file_type)+1)] # remove extension

    return (fname, timestamp, file_type)