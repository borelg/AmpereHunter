# Ampere Hunter for Python

Record and analyse the current of an embedded device with the [Ampere Hunter](https://github.com/borelg/AmpereHunter) power profiler, from a terminal interface, the command line, a script or a test.

**Status:** tested with the real firmware on an emulated RP2040, and through the USB driver of Linux with a virtual device. **Not tested on real hardware, and not on PyPI yet.**
## Install

Python 3.11 or later, on Linux, macOS or Windows:

```
pip install "amperehunter[tui] @ git+https://github.com/borelg/AmpereHunter#subdirectory=python"
```

Leave out `[tui]` if you do not need the terminal interface.

**Snap for Linux:** not in the store yet. Build it with `snapcraft` in the main folder, then:

```
sudo snap install --dangerous ./amperehunter_*.snap
sudo snap connect amperehunter:raw-usb   # allow access to USB, once
```

The snap contains the command line and the terminal interface, not the library for scripts. It reads and writes files in your home folder only.

On Linux, your user needs access to serial ports: `sudo usermod -aG dialout $USER`, then log in again.

## Terminal interface

`amperehunter tui` shows the current and the digital signals live, on one time axis. Try it without a device: `amperehunter tui --demo`.

![Terminal interface with a simulated device](https://raw.githubusercontent.com/borelg/AmpereHunter/master/docs/img/tui.png)

| Keys | Purpose |
|---|---|
| `r` | start or stop recording |
| `space` | stand still, or follow the recording again. Recording continues either way |
| `+` `-` or mouse wheel, `←` `→`, `home` `end` | zoom and move |
| `↑` `↓`, `n` `p` | choose a channel, and jump to its next or previous edge |
| mouse pointer | show width, period, frequency, duty cycle, average current and charge of a pulse |
| `m`, or drag with the mouse | set markers A1 and A2, and measure everything between them |
| `0` to `3` | send a pulse, or set an output to low, high or off |
| `e` | name the connected inputs |
| `c` | calibrate, step by step |
| `f` | switch the fine range on or off |
| `w`, `o` | save, also as CSV, or open |
| `i` | show or hide the figures on the right |

- **Every action shows the command that does the same,** next to "Same as". Holding an output has no command, so it shows the Python call.
- **`amperehunter tui FILE`** opens a recording.
- **Names** come from `ampere.toml`, if it exists. Names typed with `e` are stored in the recording, not in that file.
- **The window** should have at least 100 × 30 characters. Below 120 × 38, `i` opens the figures.

## Command line

Try it without a device:

```
amperehunter record 5s --demo
```

| Command | Purpose |
|---|---|
| `info` | show the device, supply voltage, calibration and outputs |
| `record 60s` | record, then report each phase. Without a time, record until Ctrl-C |
| `report FILE` | report each phase of a recording, or of a part: `--from 2s --to 3.5s` |
| `tui` | open the [terminal interface](#terminal-interface) |
| `export FILE` | write CSV: every sample, or averages with `--every 1ms` |
| `output 0 low 50ms` | pulse an output, then disconnect it |
| `zero` | store offset and leakage |
| `calibrate` | calibrate the ranges, step by step, with resistors and a multimeter |

- **`record`** also takes `-o FILE` to keep the recording, `--press 0` to hold output 0 low for 50 ms at the start, and `--check` to apply [limits](#limits).
- **Results go to standard output,** messages to standard error. `--json` prints results for other programs.
- **Exit codes:** 0 success, 1 limit exceeded, 2 wrong command or file, 3 device problem or lost data, 130 stopped with Ctrl-C.

In an automated test, this presses the button and fails if a phase exceeds its limit in `ampere.toml`:

```
amperehunter record 10s --press 0 --check
```

`--check` passes only if the result is reliable. If data is missing, or a current was too high to measure, the exit code is 3.

## Library

Press the target's button, record what happens, and fail if a transmission uses more than 4 mC:

```python
from amperehunter import AmpereHunter

with AmpereHunter() as meter:  # finds the device; outputs go off at the end
    with meter.recording("button.ampere") as recording:
        meter.sleep(2)
        meter.output(0, "low", ms=50)  # press the button
        meter.sleep(5)

report = recording.phases(radio=0, sensor=1)  # phase name = logic input
print(report)
assert report["radio"].charge < 4e-3  # always A, C, V, J and s
```

`AmpereHunter(demo=True)` simulates a device, so this also runs without hardware. For the demo, `print(report)` shows:

```
Phase   Count  Avg time  Average     Peak   Charge    Share
radio       4   5.00 ms   160 mA   280 mA  3.20 mC   49.6 %
sensor      4    100 ms  5.00 mA  5.03 mA  2.00 mC   31.0 %
other       5    1.32 s   191 µA  40.5 mA  1.26 mC   19.5 %
total       1    7.01 s   921 µA   280 mA  6.46 mC  100.0 %
```

## Record

| Call | Purpose |
|---|---|
| `meter.record("10 min", "a.ampere")` | record for a fixed time |
| `with meter.recording("a.ampere") as recording:` | record while the block runs |
| `meter.output(0, "low", ms=50)` | set an output to `"low"`, `"high"` or `"off"`, here for 50 ms. Also works while recording |
| `meter.sleep(5)` | wait. Unlike `time.sleep()`, it raises an error at once if the recording fails |
| `meter.set_range("auto fine")` | choose the [range](https://github.com/borelg/AmpereHunter/blob/master/firmware/README.md): `"auto"`, `"auto fine"`, `"high"`, `"medium"` or `"fine"` |
| `meter.use_inputs([0, 1])` | name the connected inputs. The others then read low instead of picking up noise |
| `meter.info()` | supply voltage, range, calibration and outputs |
| `meter.zero()`, `meter.calibrate("fine", "10.02 uA")` | calibrate; unplug the target before `zero()` |

- **Files grow by about 550 MB per hour.** They contain the data exactly as the device sent it, and are written while recording: after a crash or a pulled cable, everything received until then can still be opened.
- **Without a file name,** the recording is temporary and is deleted with the object.
- **An existing file is not replaced,** unless you add `overwrite=True`.

## Analyse

`Recording("a.ampere")` opens a file. Its methods read it in small pieces, so an hour needs about 250 MB of memory.

| Call | Result |
|---|---|
| `recording.phases(radio=0, active={"above": "5 mA"})` | time, average, peak, charge and energy of each phase. The first one that fits wins; everything else is `other` |
| `recording.phases(radio=0, between=(2, "3.5 s"))` | the same for a part of the recording |
| `recording.trace("1 ms")` | average, lowest and highest current in equal steps, and the inputs |
| `recording.samples()` | every valid sample, as NumPy arrays |
| `recording.to_csv("a.csv", every="1 ms")` | the same as a table; without `every`, all samples |
| `recording.output_changes` | when the outputs changed |

- **Lost data raises an error,** because a sum with a gap is wrong. `phases(..., accept_lost_data=True)` reports it anyway, with a warning.
- **A current that is too high to measure** gives a warning: the true charge may be higher.
- **Energy** uses the supply voltage measured at the start.

## Limits

Keep the phases and limits of a target in a file, `ampere.toml`. The command line finds it in the current folder:

```toml
[phases]
radio = { input = 0 }
active = { above = "5 mA" }

[limits]
radio = { charge = "4 mC" }
other = { average = "10 uA" }
```

From a script:

```python
project = Project.load("ampere.toml")
problems = recording.phases(project.phases).check(project.limits)
```

`problems` is empty if all limits are met. A phase that did not occur counts as a problem: a loose wire must not pass a test.

## Develop

```
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run ty check src
```

With `FIRMWARE=/path/to/zephyr.uf2`, the tests also run the firmware on an emulated RP2040. This needs Node.js 24 and `npm ci` in `sim/emulator`.
