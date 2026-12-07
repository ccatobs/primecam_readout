# Command validation test plan

Status: **design for a future test suite**, not an operational procedure or a
claim that the proposed tests already exist. The existing command descriptions
and operating instructions are in the [README](../README.md). This plan is
intended to be refined with the instrument operators before hardware tests are
implemented or run.

## 1. Goals and scope

Verify that each registered Queen and board command:

1. reaches the intended target with the intended arguments;
2. reports errors and produces the expected return or output artifacts;
3. has the intended observable effect, not merely an acknowledgement; and
4. leaves the system in a documented, known state, including on failure.

The inventory is the live registry in [queen.py](../src/queen.py) and
[alcove.py](../src/alcove.py), not just the README. Check the registry and
`python3 src/queen_cli.py --help` on the deployed version. Tests must account for
the installed gateware and RF hardware: the tone, sweep and base modules select
generation-specific implementations.

Coverage should include the CLI, Queen-to-drone Redis protocol, board command
behavior, and where exposed, the PCS interface and UDP data. An offline test
does not prove a hardware effect, and a working electronics loopback does not
prove that a detector is working. Record those kinds of coverage separately.

### Existing starting point

The repository already has Python `unittest` cases in
[tests/](../tests/). In particular,
[test_attenuation_survey.py](../tests/test_attenuation_survey.py) exercises a
simulated drone, survey failures, run IDs and restoration, and
[test_tls_array.py](../tests/test_tls_array.py) mocks drone commands and
timestreams. These are useful patterns, not evidence that the hardware passes.
Run the existing suite from the repository root in an environment with the
project's Python dependencies:

```sh
python3 -m unittest discover -s tests
```

The CLI can target a single drone as `bid.drid`, an entire board as `bid`, or
all drones if the ID is omitted. **Never omit the target in a hardware test.**
The CLI prints a receipt/response count, but its `Done` message does not prove
the command succeeded; board exceptions can be returned as strings. Tests must
inspect responses and verify effects independently.

## 2. Test environments and profiles

Temperature is one dimension of the setup, not a sufficient safety
classification. An RF chain may be connected to a detector while its cryostat
is warm, and changing a comb or attenuation can still be disruptive.

| Profile | Setup | What it can establish | Execution |
| --- | --- | --- | --- |
| Offline | Fakes, temporary files, synthetic or saved sanitized data; no deployed services | Parsing, dispatch, analysis, failure handling and output contracts | Every change/CI |
| Protocol integration | Isolated Redis and simulated drones, temporary namespaces; no RF hardware | Real pub/sub routing, response collection, timeouts and serialization | CI or a dedicated host |
| Warm electronics | Board and approved RF load/loopback or other explicitly documented chain; detectors may be warm or disconnected | Real command dispatch, snapshots, attenuators, tone generation and UDP behavior | Operator-controlled bench |
| Cold detectors | Approved, stable cryogenic and optical state; selected detector/readout chain | Detector tuning, resonance behavior, data quality and end-to-end operation | Scheduled, operator-controlled |
| Fault/recovery | Offline fakes first; controlled, explicitly approved hardware faults only | Fail-closed behavior, diagnostic reporting and restoration | CI for simulated cases; separate bench window for hardware |

A run configuration should declare the actual temperature and stability, optical
loading, RF connections and load, board/drone, gateware, attenuator interface,
and active capabilities. Do not infer safety from a profile name. An unsupported
capability is **not applicable** with a reason; missing prerequisites or approval
are **blocked**, not a pass.

## 3. Safety requirements for hardware tests

The future runner must default to offline operation and require explicit
hardware opt-in, one explicit board and drone, and an operator-approved test
plan. Multi-target and broadcast behavior belongs in isolated protocol tests
first; live multi-target testing requires a separate approved plan. The runner
must not use a production target or claim ownership solely from a command-line
flag.

Before any hardware mutation:

- Confirm the target identity, software revision on Queen and board, gateware
  version, applicable hardware interface, RF wiring, detector/cryostat state,
  permissions and communication. Reserve the drone and relevant RF chain
  through the lab's agreed exclusive-use procedure; do not rely on an
  unenforced software lock. Avoid concurrent commands and receivers.
- Have the instrument owner approve allowable tone frequencies, total and
  per-tone power, attenuations, temperature/heater settings, acquisition time,
  and abort conditions for the actual configuration. Specify both digital comb
  scaling and analog attenuation; neither alone specifies detector power.
- Record initial attenuation readbacks, LO/fine LO, comb identity and
  amplitudes, scale factors, stream state and any other affected state **where
  these can be read reliably**. If required state cannot be captured or restored,
  stop unless the operator has explicitly approved a recovery procedure.
- Verify sufficient disk, network and Redis capacity and command timeouts.
  Full Gen2 VNA responses can be large; see the Redis notes in the
  [README](../README.md#redis-channels).
- Begin from an approved safe configuration and progress only through approved
  values. A timeout does not prove a command did not execute: stop subsequent
  mutations, treat state as unknown and reconcile with the operator.

Group tests as read-only, state-changing/reversible, or destructive/long-running.
Use temporary test-owned files and an isolated environment for deletion tests.
In particular, board command 65 can delete `.npy` files in drone directories;
it must not run against production data. Queen drone-control actions can
restart services, and TLS testing changes heater, tone and streaming state.
Do not include these in an ordinary smoke test.

Use bounded timeouts and cleanup in `finally`-style logic. Restore only states
whose restoration is supported and verifiable; explicitly report a failed or
unverifiable restore. A disconnected board, killed process, failed write or
sweep can leave hardware changed, including a fine LO, waveform or comb. Do
not automatically retry a potentially state-changing command after an
ambiguous timeout. A run is complete only after final readbacks and an operator
handoff; if restoration cannot be verified, mark the state unknown and stop.

## 4. Runner and result contract

The following are **requirements for an implementation**, not existing runner
flags:

1. Select profile, individual test IDs or an approved suite, and an explicit
   target. Show a preflight plan with prerequisites, mutations, expected
   duration, limits and cleanup; require approval before mutation.
2. Validate configuration and prerequisites *before* issuing commands. Never
   substitute placeholder limits with a guessed value.
3. Execute prerequisites in order. A dependent test is blocked if its
   prerequisite fails; unrelated safe tests may continue only if the approved
   plan permits it. Do not silently use older artifacts.
4. For each command, check receiver count, expected source identity, response
   count, result structure and error payloads, then check the corresponding
   physical or file effect. Avoid treating `None`, a receipt, or an exception
   string as proof of success.
5. Capture both raw evidence and summarized checks, including commands sent,
   timings, limits and observed values. Do not put credentials in results.
6. Emit per-test **pass**, **fail**, **blocked**, **not applicable** or **error**
   with reasons; a failure in setup or cleanup must affect the overall result.
   Missing measurements, unknown state and skipped tests must not be reported
   as passing. Distinguish an observed command defect from an unavailable
   instrument or test infrastructure.

Use a unique run ID and test-owned artifact directory. Record UTC time and
clock source, software revisions on both hosts, gateware, configuration
identifiers, board/drone, profile and actual conditions, approved limits,
attenuator readbacks, LO, scale factors and comb frequencies/amplitudes/phases
or a persistent artifact identifier. Store raw snapshots, sweeps and packet
samples as applicable, along with analysis version and cleanup/readback results.
Record enough information to reproduce comparisons and preserve partial
results after a failure. Configure retention and storage access with the lab;
do not commit large or sensitive datasets to the repository.

### Acceptance criteria

Exact dimensions, ranges, tolerances, duration and minimum sample counts must
come from the deployed command contracts and an approved configuration-specific
baseline. Capture expected **and measured** values and units. Initial
engineering observations can inform thresholds but are not specifications.
If a numerical threshold is not approved, report the measurement as
informational or block the acceptance test; do not call it a pass.

Separate functional checks (for example, a valid, correctly routed response)
from quality checks (for example, allowed packet loss or detector noise).
Check malformed inputs, boundaries and failure paths offline before trying
valid changes on hardware. Tolerances for RF amplitude, frequency, ADC
headroom, resonance count, temperature stability, packet loss and timestamps
remain to be established for each setup.

## 5. Proposed test catalog

The IDs below are design labels. Suites can combine shared setup and evidence,
but each registry entry must have a traceable contract and outcome. Test
generation and attenuator compatibility explicitly rather than assuming every
listed command is supported everywhere.

### Common command path

| ID | Proposed checks |
| --- | --- |
| C1: registry and arguments | Enumerate Queen and board registries; maintain an explicit test mapping so newly added or removed commands are flagged for review. Test name/number lookup, positional and keyword argument parsing, invalid IDs and malformed values. Exercise CLI and PCS exposure separately where applicable. |
| C2: routing and returns | With isolated Redis and fake drones, verify one drone, one board, list and broadcast addressing; correlation IDs; expected recipients and no unintended recipient; silent and data-return modes; large payloads; zero/multiple/late/missing replies, duplicates, timeout and disconnected Redis. Validate wrong-drone responses and exception strings are failures. |
| C3: state and isolation | Verify artifacts belong to the requested run, target and inputs. Exercise stale timestamps, same-second writes, missing/wrong run IDs, concurrent-command exclusion, interruption and cleanup failure. Test existing timestamp-based workflows separately from the survey's explicit IDs. |

For live tests, use a single explicit target and independently confirm identity.
Protocol tests must use an isolated Redis instance; do not inject faults or
write test keys into a live deployment.

### Board command inventory

`O`, `W`, and `C` below mean proposed offline, warm-electronics, and cold
coverage. Warm hardware checks require approved wiring/load and safe limits;
cold checks require the additional cold-detector preconditions. An `O` check
usually exercises fakes or recorded inputs, not the physical board.

| Commands | Proposed tests and evidence | Profiles |
| --- | --- | --- |
| 20 `setNCLO`, 21 `setFineNCLO` | Validate units and boundaries offline. Under an approved plan set a safe frequency/offset, verify actual output or reliable readback with stated tolerance, then restore and verify. Check interrupted sweep/unknown fine LO. | O, W; C only if approved |
| 25 `getSnapData`, 26 `getADCrms` | Validate mux selection, return shape, signed samples and finite values against controlled inputs. Compare complex RMS computed from snapshot data with expected input; `getADCrms` prints rather than returning a numeric value in the Gen2 implementation, so define how to verify it. Use repeated snapshots for headroom, not a single RMS. | O, W, C |
| 27 `findScaleFactors`, 29 `checkWaveformOverflow` | Validate tone-count inputs and returned scale-factor structure where supported; compare with approved cases. Exercise under/overflow and ensure an overflow is surfaced as failure. Establish what the installed gateware's overflow indicator actually measures. | O, W; C only if approved |
| 30 `writeTestTone`, 38 `writeTestTones` | On a safe load/loopback, verify requested tone count and frequency, observable output and no overflow; test invalid/boundary counts offline. Check output power against approved limits, not just a successful return. | O, W; C only if approved |
| 32 `writeTargCombFromVnaSweep`, 33 `writeTargCombFromTargSweep` | With known inputs, verify selected frequencies, amplitude/phase array alignment, output provenance and overflow handling. Cold: verify the correct fresh sweep produced the comb. | O, W with fixtures, C |
| 34 `writeCombFromCustomList`, 35 `createCustomCombFilesFromCurrentComb`, 36 `modifyCustomCombAmps`, 37 `writeTargCombFromCustomList` | Use test-owned files: verify frequencies/amplitudes/phases, scaling, reload and target prerequisites; invalid/missing/misaligned data must be visible. Check collision handling and that successive combs do not inherit an altered default mapping. Hardware writes require approved RF state. | O, W; C only if approved |
| 41 `performFullVnaSweep` | Verify correct center, 1024-tone/sweep inputs for the applicable Gen2 path, returned sweep and resonance/comb shapes, finite values and output provenance. Cold: assess resonance candidates against an approved baseline and verify the resulting comb. Missing resonances and overflow must be explicit, not disguised as a successful tuning. This operation changes LO, comb, scale factors and files. | O, W with appropriate reference, C |
| 42 `targetSweep`, 44 `customSweep` | With a known active comb, check frequency axis, complex data, length, finite values, correct input provenance and approved repeatability. Inject interrupted/failed sweep offline; verify fine LO recovery or report it unknown. Cold: test the target sweep after tuning. | O, W with fixture, C |
| 51 `findTargResonators`, 55 `findCalTones` | Use synthetic and selected recorded sweeps with known features, including empty/noisy and boundary cases; check frequency units, selection, spacing and repeatability. Cold: compare candidates and accepted fractions with an approved array-specific baseline. | O, C |
| 60 `sys_info`, 61 `sys_info_v`, 62 `board_temps`, 63 `timestreamConfig` | Check required fields, target identity, valid units/ranges and consistency with configuration or an independent reference. `63` includes network configuration and Gen2 sample rate where supported. Avoid exposing credentials in stored output. | O, W, C |
| 65 `cleanBoardDroneDirs` | Verify selection and `leave_latest` behavior, including failure, using isolated test-owned directories and files. Never test deletion against operational data. | O, isolated bench only |
| 70 `timestreamOn`, 71 `userPacketInfo` | Enable/disable only with approved receiver and known initial state; check packets start/stop and metadata reflects the requested value, then restore and verify. Offline test encoding, bounds and errors. | O, W, C |
| 80 `setAtten2024`, 81 `setAtten2025`, 82 `getAtten` | Select only the installed interface. Test direction, invalid values and boundaries offline; on approved hardware set safe values, verify readback and independent RF response, then restore and verify. Confirm the installed interface's supported range and resolution. A readback is not proof of calibrated RF gain or linearity. | O, W; C only if approved |
| 83-87 survey primitives | Exercise prepare, identified VNA sweep, target build, target sweep and reactivation with exact run/sweep identities. Check missing/wrong IDs, overflow, changed scale factors and interruption; confirm artifacts and hardware effects on an approved setup. | O, W with suitable fixture, C |

For snapshot and sweep checks, specify the mux, array shape, units and frequency
convention for the particular gateware. Some Gen1/Gen2 behavior differs; a
passing Gen2 case cannot establish Gen1 support.

### Queen command inventory

| Commands | Proposed tests and precautions |
| --- | --- |
| 1 `alcoveCommand` | C2 plus valid/invalid target and argument handling; distinguish publish count from replies and replies from successful effects. |
| 3 `getKeyValue`, 4 `setKeyValue` | Round-trip, missing keys and errors on isolated Redis with test-owned keys; do not touch production keys. |
| 5 `getClientList`, 6 `getClientListLight` | Check expected client identities and returned fields on isolated Redis and, read-only, on an approved live system; account for other clients. |
| 7 `action` | Mock or use disposable services to test action dispatch and failures. Live start/stop/restart requires a separate service-control window and restoration plan. |
| 8 `monitorMode`, 9 `pollFeeds` | Bounded simulated monitoring/feed tests: connect, update, disconnect, errors and cancellation. `monitorMode` can restart drones; never start it as a harmless read-only probe. |
| 14 `loopbackCapture`, 15 `loopbackCaptureLong` | Verify capture, saved outputs, source filtering and timeout on synthetic packets first. Existing routines have hard-coded capture assumptions; inspect compatibility, duration, storage and all side effects before any live run. |
| 16 `timestreamMonitorTest`, 17 `timestreamMonitorTest_monitorOnly` | Test bounded cancellation, receiver behavior and cleanup with fakes. Existing routines are long-running; command 16 issues commands to all drones. Do not use as an automated live smoke test without redesign and approval. |
| 18 `tls_array_test` | Mock sequence, invalid targets, failure cleanup and output. A real run controls the cryostat heater and varies comb power and temperature; require a dedicated approved experiment, not a generic cold smoke test. |
| 19 `attenuationSurvey` | Exercise both modes, required parameters, readback, headroom filtering, run identity, partial reports and failed restoration offline. Live use requires Gen2/2025 compatibility and approved limits. Verify restoration of both attenuators; LO, comb, scale factors and files are **not** generally restored. |

Some older test functions may refer to commands no longer in the live registry.
Treat this as a compatibility check to investigate, not as permission to run
them against all drones.

### End-to-end scenarios

1. **Read-only smoke:** verify the selected drone is reachable, identify
   software/gateware and check system information, temperatures, stream
   configuration and, where supported, attenuator readback. Confirm no mutation.
2. **Warm bench:** with an approved load and safe settings, write a known test
   tone, capture a snapshot and bounded timestream, verify frequency/amplitude
   and packet structure, then restore and verify affected state.
3. **Cold tuning:** after stable conditions and approved power checks, run the
   applicable VNA -> target sweep -> target resonance analysis -> target comb
   -> timestream sequence (currently board commands 41, 42, 51, 33, 70 for
   the documented Gen2 workflow). Validate every intermediate artifact and
   compare against configuration-specific baselines. Do not proceed to the next
   stage if provenance or headroom is uncertain.
4. **Controlled faults:** offline, inject no reply, wrong target, malformed
   payload, stale data, overflow, interrupted sweep and failed restoration.
   Test live failures only when an operator has separately approved the fault
   and recovery plan.

### Timestream checks

For a selected source, test UDP payload length and layout against
[rfsoc_datagram.csv](rfsoc_datagram.csv), accounting for its network headers:
the Python receiver sees the UDP payload, not the Ethernet/IP/UDP headers.
Check I/Q decoding and channel count, expected source and destination, sample
rate, packet counter continuity including wraparound, missing/duplicate/out-of-
order packets, and bounded timeouts. Test malformed and wrong-source packets
offline. Check timestamps for validity, advancement, monotonicity and expected
cadence against an independent synchronized clock; do not infer valid PTP
from packet counters. Specify allowed loss and timing tolerances per deployment.
Measure throughput and reserve storage before longer captures.

### Cold detector quality

For approved acquisition conditions, retain resonance frequencies, depths,
widths and fit quality; counts alone do not establish detector health. Compare
repeat sweeps and distributions across the array to a reference taken under
matching conditions. After retuning, acquire I/Q timestreams and assess noise
in the agreed band, packet loss and calibration/response where available.
Frequency-noise or responsivity claims require a valid local I/Q-to-frequency
calibration and documented uncertainty. Record excluded tones and reasons.
Changes in temperature, optical loading, comb amplitudes or analog gain can
invalidate comparisons.

## 6. Lessons from the earlier cold-lab investigation

The following are historical observations from a previous session on one lab
board/drone, not acceptance thresholds or instructions to change hardware.
The operator described a nominal 500-detector array on drone 4. Data and reports
were kept outside this repository; retain their provenance if they are used as
offline fixtures.

- A first bootstrap produced 49 candidate tones whose frequencies did not
  match the saved broadband sweep. Stale timestamp-selected files or a
  deployed-version mismatch were plausible, not proven causes. The survey was
  changed to use explicit run/sweep IDs; a later run's candidate frequencies
  matched its selected sweep. Other workflows still use timestamp-based
  selection. Add provenance and stale-file regression tests.
- Later same-comb surveys reported deeper median candidate dips as drive
  attenuation increased, flattening at higher attenuation. Those were
  candidate-level measurements, not a detector-yield or sensitivity
  specification. An exploratory comparison favored drive 18/sense 20
  provisionally, but individual tones were not retuned and responsivity was
  not measured. **Do not use these numbers as defaults or safe limits.**
- One sense-gain comparison was smaller than the nominal attenuation change,
  motivating an independent gain/linearity check; the cause was not established.
  Some captured packet counters advanced while PTP timestamp bytes remained
  constant. Investigate timestamp generation and decoding before declaring
  synchronized data valid.
- The survey uses an assumed ADC full-scale sample code of 32767 and a
  default peak fraction of 0.8. Neither establishes the actual analog clipping
  point or ensures safety for all combs. Recheck headroom after comb changes;
  short snapshots can miss peaks. The survey's sense recommendation is an ADC
  headroom candidate, not an optimized detector drive or proof of linearity.
- A failed target-comb build encountered internal overflow. The survey now
  retries reduced digital amplitudes and reports the chosen reduction, but a
  failed comb can remain active. Test overflow, failed cleanup and recovery
  explicitly; do not assume all other comb-writing paths enforce the same
  checks.

## 7. Implementation order and open decisions

1. Agree on command contracts, responsible owners, supported generations and
   interface variants; build the registry-to-test mapping.
2. Expand offline tests using fakes and deterministic data; add isolated Redis
   integration and failure/cleanup cases. Address gaps in error signaling,
   provenance and state verification as needed rather than hiding them in tests.
3. Define an approved warm bench configuration and establish measured
   reference limits; implement single-drone read-only smoke tests, followed by
   explicitly approved state-changing tests.
4. Define cold prerequisites, per-array baselines and an operator-controlled
   tuning/streaming test. Add longer noise, responsivity and recovery tests
   only after the basic checks and timing validation work.
5. Review the results with operators, version the limits with their
   configuration, and decide which suites are appropriate for CI, bench
   maintenance and scheduled detector runs.

Decisions needed before hardware automation: who grants approval and reserves
the hardware; exact safe RF/cryogenic limits and stop criteria; how to verify
and restore LO/comb/stream state; test data storage and retention; expected
gateware-specific response shapes and rates; independent references and
calibration methods; and acceptance thresholds for each physical setup.
