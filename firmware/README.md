# Firmware (Zephyr)

Reads every INA228 conversion, about 11,900 per second, chooses the range, reads eight logic inputs 100,000 times per second, controls four digital outputs and sends everything over USB.

**Status:** complete for the current circuit and tested on an emulated RP2040. **Not tested on real hardware.** Use it from a script with the [Python library](../python/README.md), or type the commands below in a serial terminal.

## Install

Hold BOOT while connecting the RP2040-Zero, then copy `zephyr.uf2` to the drive that appears. The calibration is kept. GitHub builds this file on every change to a pull request: open the run and download **firmware**.

## Commands

Send one line of text, up to 63 characters. The answer is one line of JSON, with `"ok":false` and an `error` if something is wrong.

| Command | Effect |
|---|---|
| `info` | firmware version, supply voltage, range and calibration |
| `start` | same answer as `info`, then the data |
| `stop` | end the data. Any other command except `output` also ends it |
| `output 0 low` | set output 0 to 3 (GP8 to GP11) to `low`, `high` or `off` (disconnected) |
| `output 0 low 50` | the same for 50 ms (1 to 60,000), then back to the previous state |
| `output off` | all outputs off |
| `range auto` | automatic ranges, down to medium. Default |
| `range auto fine` | automatic ranges, down to fine |
| `range high`, `medium`, `fine` | one fixed range |
| `inputs 0x03` | logic inputs in use, here GP0 and GP1. The others get a pull-down resistor. Default: all in use |
| `zero` | store offset and leakage. Unplug the target, but keep the supply connected |
| `cal fine 10020` | store the resistance of a range from a known current in nA, here 10.02 µA |
| `cal reset` | forget the calibration |

`zero` and `cal` measure for 10 s; add another number of seconds at the end if needed. Range and inputs return to their defaults after a restart.

**Outputs:**

- They work during a capture too. Then there is no answer: the data contains the change instead. A wrong `output` command ends the capture with an error.
- They are off after start-up, and go off when the program on the PC closes the port. Keep the port open for as long as an output is needed.
- `high` is refused if the target's supply is below 3 V, because the output would then feed the target. During a capture, the supply measured at its start counts.

**When to use the fine range:** to see detail during sleep, with 0.08 µA of noise per sample instead of 7 µA. **It hides short pulses:** with 20 µF in the target, a pulse of 1 ms can read up to 84 % low ([simulated](../docs/simulation-plan.md)). Averages of long sleep phases are good in both modes.

**If the comparator trips in a fixed range,** the high range takes over to protect the target, and stays until the next `start`.

## Data format

After the line of JSON come frames of 2.56 ms. All numbers are little-endian.

| Bytes | Content |
|---|---|
| 2 | `AH` |
| 1 | type: 0 data, 1 end, 2 output change. After an end frame comes the answer to the command that ended the data |
| 1 | number of current samples, n |
| 4 | frame number, from 0. A gap means lost frames: the PC was too slow |
| 256 | logic inputs, one byte every 10 µs, GP0 in bit 0. Only in a data frame |
| 4 × n | current samples |

**An output change** has only the first 8 bytes. Instead of n, it holds the new state of all outputs, two bits each, output 0 in bits 0 and 1: 0 off, 1 low, 2 high. Instead of the frame number, it holds the logic reading at which the change happened, counted from the start: reading 256 is the first one of frame 1. It can arrive before or after the frame it belongs to. The states at the start are in the answer to `start`, as `outputs`.

A current sample is a 32-bit word:

| Bits | Content |
|---|---|
| 0 to 19 | shunt reading, signed, in steps of `lsb_pv` |
| 20 to 21 | range: 0 high, 1 medium, 2 fine |
| 22 to 23 | 0 valid, 1 settling after a range change, 2 wake-up, 3 unusable (overload or bus error) |
| 24 to 31 | when the sample ended, in logic readings since the start of the frame |

**Current in µA** = (reading × `lsb_pv` − `offset_pv`) / `uohm[range]` − `leak_pa` / 1,000,000

**Averages need three rules,** as in [`firmware.mjs`](../sim/emulator/firmware.mjs):

1. Weight each sample by its duration, which is the time since the previous one ended.
2. Fill in samples that are not valid with the next valid one. For each wake-up, add `wake_charge_pc`: the charge that C1 supplied until the comparator tripped.
3. Split the sample in which a phase begins or ends. The phase with the lower current gets the value of its neighbouring sample, the other phase the rest. Otherwise, one sample at the end of a 300 mA burst can hold more charge than a second of sleep.

A capture ends with a whole frame, so up to 2.56 ms before `stop` are missing.

## Test results

Emulated RP2040 with the simulated circuit around it:

| Figure | Result | Limit |
|---|---|---|
| Samples lost, repeated or wrong in 10 s | 0 of 119,043 | 0 |
| Same with a processor three times slower, for 1 s | 0 | 0 |
| Processor in use | 31 % | 50 % |
| Longest tested pause of the PC without loss | 0.5 s | – |
| Logic changes seen on 8 inputs | all of 12,986 | all |
| Logic against current, largest shift | 0.04 ms | 0.1 ms |
| Comparator to Q1 gate signal | 0.02 µs | 2 µs |
| Phases of 1 ms, 1 to 300 mA, up to 20 µF in the target, error | 3 % | 15 % |
| Sleep of 8 µA between bursts of 300 mA, error | 0.2 µA | 2.3 µA |
| Output changes recorded during a capture | all of 32 | all |
| Recorded time of an output change, error | 0.01 ms | 0.1 ms |
| Samples lost while outputs change | 0 | 0 |
| Output pulse of 1 to 50 ms, error | 0.09 ms | 1 ms |

These use one typical device, except the 1 ms phases, which use C1 from 5 to 10 µF. The range logic also passes with [random devices](../docs/simulation-plan.md#results-of-stage-5).

## Proofs

A test tries examples. A proof covers **every possible input**. The parts of the firmware without hardware access are proved with [CBMC](https://www.cprover.org/cbmc/), from the same C code that runs on the device. GitHub repeats the proofs on every change.

| Part | Proved, among other claims |
|---|---|
| Range switching | When the comparator trips, the high range follows and the sample is marked. An overload is never reported as valid. The range goes down one step at a time, only after eight low readings in a row. |
| Calibration | Only plausible values are accepted: within 25 % of the expected resistances, 20 µV and 2 µA. |
| Commands | Any text gives a valid command or an error. A command that is too long is refused, not cut. |
| Data format | The PC recovers reading, range, status and time of every sample. |
| All of them | No overflow, division by zero, access outside a buffer or endless loop. |

[`proofs/`](proofs) contains all claims. The test also makes 14 deliberate mistakes in the code and checks that the proofs notice each one.

**Not proved:** `capture.c`, `main.c`, Zephyr, timing, interrupts, the RP2040 and the circuit. The emulator tests cover them with examples. Sensor readings are assumed to be 20-bit numbers. Command words are proved up to 19 characters, and numbers digit by digit for any length.

## Design

- **`ranges.c`** decides about ranges, **`calibration.c`** calculates, **`commands.c`** understands commands, and **`frames.h`** packs the data. They have no hardware access, so they can be proved and also run on a PC.
- **`capture.c`** reads the sensor and drives the MOSFETs and outputs. Programmable I/O turns on Q1 when the comparator trips, without the processor. Logic inputs are stored by programmable I/O and DMA.
- **`main.c`** carries out commands and handles USB and the stored calibration.
- **The sensor is read by our own interrupt routine.** Zephyr's I2C driver would use 100 % of the processor.
- **The bus speed is corrected in the board overlay.** Zephyr 4.4 would run it at 1.8 MHz instead of 1 MHz.

**To confirm on hardware:** the INA228's ready signal (ALERT) must release by itself after each conversion. The datasheet suggests this in Figure 7-6 but does not specify it. If it does not, the firmware reports that the sensor stopped.

**Before a release:** the USB identification is Zephyr's test number and must be replaced by one of our own.

## Build

Install [Zephyr's requirements](https://docs.zephyrproject.org/latest/develop/getting_started/index.html) and SDK 1.0.1. Then, in an empty folder outside this repository:

```
mkdir manifest && sed 's/path: firmware/path: manifest/' <repository>/firmware/west.yml > manifest/west.yml
west init -l manifest && west update --narrow -o=--depth=1
pip install -r zephyr/scripts/requirements-base.txt
ZEPHYR_BASE=$PWD/zephyr west build -b rp2040_zero -d <repository>/firmware/build <repository>/firmware
```

Test with `npm run firmware` in [`sim/emulator`](../sim/emulator), `python3 sim/test_firmware_ranges.py`, and `python3 firmware/proofs/test_proofs.py`.
