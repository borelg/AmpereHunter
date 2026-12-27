# Ampere Hunter v2: product requirements

**Status:** version 1.7, 27 December 2026. New: the terminal interface shows the inputs and outputs [like a logic analyzer](#terminal-interface) (T3, T7). Since version 1.6, the [PC software](#pc-software) is defined, including a terminal interface with a live graph (T1 to T6). Since version 1.5, four digital outputs operate the target from a script (L3 to L5). Ordinary resistors no longer count towards the component limit (B4). Since version 1.4, the maximum current is 2 A instead of 1 A. Since version 1.3, the target is always powered from an external source, and the built-in 3.3 V supply (S2) moved to a later release. Since version 1.2, logic inputs accept 3.3 V signals only. As in version 1.1, simplicity comes before matching the PPK2: at most 20 components, about 1 µA sleep accuracy and 10 kSPS for current. Changes go through a pull request.

## Summary

Ampere Hunter is an open-source power profiler that makers can build at home. It shows how much current an embedded device uses, and **what the device was doing at that moment**. It can also press the device's buttons and select its modes, so that a whole test runs from one script. It is one off-the-shelf development board plus a shield, controlled from a PC over USB.

## Problem

Battery-powered devices sleep at a few microamperes, then draw hundreds of milliamperes for a few milliseconds to transmit. Multimeters cannot follow these changes. Estimating battery life requires knowing how much charge each phase uses.

The Nordic Power Profiler Kit II (PPK2) measures this well, but makers cannot freely change or extend it:

- **It is closed where it matters.** The firmware source is not published, according to [community reports](https://www.eevblog.com/forum/testgear/nordic-ppk2-updated-power-profiler/). The desktop app's source is public, but its [license](https://raw.githubusercontent.com/NordicSemiconductor/pc-nrfconnect-ppk/main/LICENSE) permits use only with Nordic chips.
- **Scripting is unofficial.** Automation relies on community libraries such as [ppk2-api-python](https://github.com/IRNAS/ppk2-api-python).
- **It comes from one manufacturer.** It is not designed to be built or repaired at home.

## Users

| User | Need |
|---|---|
| **Maker (primary)** | Find out why the battery drains, using a tool they can build and understand. Can solder through-hole parts and owns a basic multimeter, but no oscilloscope. |
| **Firmware developer** | Measure every firmware version with a script and catch power regressions. |
| **Contributor** | Change the hardware, firmware or PC software without permission or paid tools. |

## Core use case: current per phase

A sensor sleeps, wakes, reads, transmits over Bluetooth or Wi-Fi, then sleeps again. The maker wants the cost of each phase.

1. The target's firmware sets one GPIO high while transmitting and another while reading the sensor.
2. Those pins connect to the profiler's logic inputs.
3. A script powers the target, records for one minute, and splits the current by pin state.

```text
Phase       Count   Avg time   Avg current   Charge     Share
sleep          6     9.6 s         8 µA        461 µC     0.4 %
sensor         6      40 ms       25 mA      6 000 µC     5.6 %
transmit       6     140 ms      120 mA    100 800 µC    94.0 %
```

*Illustrative numbers.* The result is immediate: here, optimizing sleep further would be pointless.

When firmware cannot be changed, phases can be separated by current level instead.

**The script can also cause the phases.** Digital outputs connect to the target's inputs. The script presses a button, wakes the target or selects a test mode, and the capture shows what that cost:

```text
output 0 low 50      press the button on output 0 for 50 ms
```

## Goals

1. **Explain consumption by phase**, not only plot it.
2. **Measure well enough to make decisions:** which phase drains the battery, and roughly how long it will last.
3. **Be buildable at home** on perfboard, with no custom PCB required.
4. **Be scriptable by design:** everything the device can do is available from a script.
5. **Be open from end to end:** hardware, firmware, protocol and PC software.

## Non-goals

- **Matching every PPK2 figure.** A simple build matters more than the last microampere.
- **Wi-Fi or Bluetooth in the profiler.** A cable is simpler, and adds no radio noise.
- **Mains, high voltage or charging current.** Outside the use case and unsafe for this design.
- **A general-purpose logic analyzer or signal generator.** The interface borrows the look of one, but the inputs mark phases and the outputs switch slowly. Protocols and PWM are not planned.
- **A graphical desktop application.** Scripts and a terminal interface cover the use cases.
- **An adjustable supply inside the profiler.** External sources do this well and keep the shield simple.
- **Requiring a bench power supply.** Not every maker has one, and it is not portable.
- **Selling kits or assembled units.** Files only at first.

## Requirements

### P0: first release

| ID | Requirement | Accepted when |
|---|---|---|
| M1 | Measure average current per phase, up to 2 A | for phases of 1 s or more: error ≤ 10 % up to 50 mA and ≤ 15 % up to 2 A, plus at most 1.5 µA |
| M2 | Measure short phases | for phases of 1 ms or more, at 1 mA or more: average error ≤ 15 % |
| M3 | Follow fast changes | 10 kSPS of current for 10 minutes with no undetected sample loss |
| M4 | Do not disturb the target | an ESP32 at 3.3 V goes from deep sleep to Wi-Fi transmission 1,000 times without a reset |
| L1 | Read 8 logic inputs at 100 kSPS | 8 channels verified with 3.3 V signals |
| L2 | Align logic and current | events match within 0.1 ms (one current sample) |
| L3 | Drive 4 digital outputs from a script, also during a capture | each output can be low, high (3.3 V) or off (disconnected), and can return to its previous state after 1 ms to 60 s |
| L4 | Record every output change with the data | the recorded time matches the pin within 0.1 ms, with no current sample lost |
| L5 | Never disturb or supply the target through an output by accident | outputs are off after start-up and when the script ends; high is refused if the target supply is below 3 V |
| S1 | Accept any clean DC source for the target, with no specific model required | 1.8 to 5 V, up to 2 A for 1 minute; M1 to M4 hold with every recommended source |
| S3 | Recommend sources that are cheap and easy to find | at least two tested options sold by RS Italia or Amazon Italia: a battery, and a phone-sized adjustable supply that runs from a USB-C charger |
| S4 | Switch target power from a script | power is fully cut even when the target and its supply are both connected to the PC |
| S5 | Start and fail safely | target power is off at start-up, turns off on a short circuit, and survives a reversed supply |
| U1 | Keep the target connected to the PC by USB while measuring | flashing and serial logging work during a capture, and M1 and M2 still hold |
| P1 | Provide a Python library and command-line tool for Windows, macOS and Linux | every device function works from both, on all three systems |
| P2 | Report current by phase | splits by logic state or current threshold; reports count, duration, average, peak, charge and energy |
| P3 | Support automated tests | `record --check` ends with exit code 1 when a phase exceeds a limit in the project file |
| P4 | Export open formats | CSV, plus a documented compact format |
| P6 | Record for 1 hour in full detail | 1 hour is recorded and reported with 0 samples lost, using less than 500 MB of memory |
| P7 | Never turn lost data into a wrong result | with bytes removed from the stream at random, every gap is reported, and no wrong sample is used |
| P8 | Keep recordings safe | after the cable is pulled or the program is killed, everything up to the last 2 seconds can be opened |
| P9 | Leave the target in a known state | outputs are off after an error, Ctrl-C or a crash of the script |
| T1 | Show a live graph in a terminal | current on a logarithmic scale and the logic inputs, updated at least 5 times per second while recording; no sample lost |
| T2 | Never hide a short pulse | a pulse of 1 ms is visible at every zoom level |
| T3 | Examine a recording | pause, zoom, move and set two markers; show average, peak, time and charge for the window and between the markers, and the phases between the markers |
| T4 | Operate the target | set each output, and send timed pulses |
| T5 | Guide the setup | a first-time user zeroes and calibrates with a multimeter, following only the screen |
| T6 | Teach scripting | every action shows the command line that does the same |
| T7 | Show digital signals like a logic analyzer | each connected input is a named, colored waveform on the time axis of the current. Pointing at a pulse shows its width, period, frequency, duty cycle, average current and charge. Keys jump to the next and previous edge |
| B1 | One base board and one perfboard shield; through-hole parts and ready-made modules only | built from the guide with no custom PCB |
| B4 | Few parts | at most 20 components on the shield, not counting connectors and ordinary resistors. No resistor networks; on a PCB, ordinary resistors and ceramic capacitors are size 0805 |
| B2 | Cost and effort | ≤ €80 including the base board and VAT, without the external supply; built in one weekend |
| B3 | Self-check and calibration without an oscilloscope | a guided script using a basic multimeter |
| O1 | Everything open | code under MIT, hardware under CERN-OHL-P-2.0, documented USB protocol, free build tools, editable schematic |

### P1: second release

- **Custom PCB option:** the same circuit, firmware and guide as the perfboard shield, with files ready to order. It follows once the perfboard version is proven, so that mistakes are not copied into a PCB.
- **Built-in supply** for the target from the PC's USB port (formerly S2), so that small targets need no external source.
- **Battery-life estimate** from a recorded cycle and a battery capacity.
- **Comparison of two captures**, phase by phase.
- **Ready-made example** for continuous integration.

### P2: later

- Other base boards. The firmware must keep board-specific code separate from the start.
- Logic signals of 1.8 V, which need a level converter.
- Finer sleep accuracy, using switched ranges.
- Triggers that start a capture on a logic or current event.

## PC software

One Python package, **`amperehunter`**, with three ways to use it. The command line and the terminal interface only call the library, so all three give the same results.

| | For | Example |
|---|---|---|
| **Library** | test scripts and own tools | `meter.record(60)` |
| **Command line** | quick measurements and automated tests | `amperehunter record 60s --check` |
| **Terminal interface** | first steps, setup and looking at recordings | `amperehunter tui` |

### Why Python

- **It is fast enough.** The profiler sends 151 kB/s. Reading and decoding it took less than 1 % of one processor core in a test over a simulated port. A real USB port has not been tested yet.
- **It suits the users.** Test scripts for embedded devices are often written in Python, and it needs no compiler.
- **The delicate timing is not on the PC.** The firmware timestamps everything, and has survived a PC pause of 0.5 s without loss in emulation.

**USB is the risk, not Python.** [SEGGER](https://kb.segger.com/CDC) reported in 2019 that Windows 10 can lose data on this type of USB connection. That is why P7 requires the library to detect any gap.

### Library

```python
from amperehunter import AmpereHunter

with AmpereHunter() as meter:                 # finds the device; outputs go off at the end
    with meter.recording("button.ampere") as recording:
        meter.sleep(2)
        meter.output(0, "low", ms=50)         # press the button
        meter.sleep(5)

report = recording.phases(radio=0, sensor=1)  # phase name = logic input
assert report["radio"].charge < 4e-3          # always A, C, V, J and s
```

- **All values are in basic SI units**, without prefixes. Text output adds them.
- **The averaging rules** in the [firmware description](../firmware/README.md#data-format) are applied by the library. Nobody has to know them.
- **Lost data raises an error** when a report covers a gap, unless the script explicitly accepts it.
- **Dependencies:** pyserial and NumPy only. Python 3.11 or later.

### Command line

| Command | Does |
|---|---|
| `info` | show the device, supply voltage, calibration and outputs |
| `record 60s` | record, then print the phase report. Without a time, record until Ctrl-C. `--check` applies the limits, `-o` names the file, `--press 0` holds output 0 low for 50 ms at the start |
| `report FILE` | print the phase report of a recording |
| `export FILE` | write CSV: every sample, or averages with `--every 1ms` |
| `output 0 low 50ms` | send a timed pulse to an output |
| `zero`, `calibrate` | guided setup with a multimeter |
| `tui` | open the terminal interface, with or without a recording |

- **Results go to standard output,** messages and progress to standard error. `--json` gives results for other programs.
- **Exit codes:** 0 success, 1 limit exceeded, 2 wrong command or file, 3 device problem or lost data, 130 stopped with Ctrl-C.
- **An output lasts only while the program runs.** The command line therefore offers pulses only. To hold an output, use the library or the terminal interface.
- **`--demo` replaces the device with a simulated one,** in all three. Anyone can try the software before building the hardware.

### Project file

`ampere.toml` sits next to the target's firmware, is optional, and serves all three:

```toml
[phases]                       # the first phase that matches wins
radio  = { input = 0 }         # input 0 is high
sensor = { input = 1 }
active = { above = "5 mA" }    # by current, when no pin is available
                               # everything else is "other"
[limits]
radio = { charge = "4 mC" }
other = { average = "10 uA" }
```

### Recordings

A `.ampere` file holds one line of JSON with the settings and phase names, then the data [exactly as the device sent it](../firmware/README.md#data-format). It is written while recording. One hour takes about 550 MB.

### Terminal interface

It combines the data logger of the PPK2 with the look of a logic analyzer such as [Saleae Logic](https://support.saleae.com/user-guide/using-logic/measurements-timing-markers), within the limits of a terminal.

![Mock-up of the terminal interface](img/tui-mockup.png)

*Mock-up with invented data.*

- **One time axis** for everything: digital signals at the top, the current below. A change on an input can be followed straight down to its effect on the current.
- **Channels have a name and a color,** which also mark their phases. Inputs that are not in use are hidden.
- **Outputs are channels too.** A dashed line means off (disconnected), a solid line low or high.
- **Point at a pulse** with the mouse, or jump to it with the keys, to see its timing and **the charge used during it**.
- **Two markers,** A1 and A2, measure everything between them.
- **Screens:** capture and examination, guided setup, open and save.
- **Keyboard and mouse** both work. The minimum size is 100 × 30 characters; below 120 × 38, the figures on the right open with a key.
- **Not included:** triggers (planned as P2), protocol decoding, and image export. The inputs are read 100,000 times per second, which is too slow for most protocols.

### Installation

| System | Command | Contains |
|---|---|---|
| All | `pip install amperehunter` | library and command line |
| All | `uv tool install "amperehunter[tui]"` | the same, plus the terminal interface |
| Linux | `sudo snap install amperehunter` | command line and terminal interface |

**The snap is for Linux only.** Snaps run in a sandbox, and access to the USB port must be [allowed by hand](https://snapcraft.io/docs/serial-port-interface) once after installation. Whether a sandboxed snap can reach the port on common Linux systems is not confirmed. If not, the snap is dropped and the package remains. It is published after the Python package.

## What success means

The central test is: **a maker the authors have never met builds the profiler from the guide and finds out how much charge each phase of their own device uses.**

| Question | Target | When |
|---|---|---|
| Does it measure correctly? | meets M1 to M4, checked against a multimeter and compared with a PPK2; results published | before release |
| Can others build it? | 3 people outside the project succeed using only the guide | before release |
| Is it quick to use? | first phase report within 15 minutes of connecting a finished unit | before release |
| Is it adopted? | 10 independent builds reported publicly | 12 months after release |
| Is it a real community project? | 3 outside contributors with merged changes | 12 months after release |

**It has failed if** it matches the PPK2 on paper, but only its authors can build it.

## Alternatives

| | Open hardware and firmware | Official scripting | No custom PCB |
|---|---|---|---|
| PPK2 | no | no | ready-made product |
| [MetaShunt V2](https://www.tindie.com/products/energylabs/metashunt-v2-hdr-current-measurement-tool/) | not confirmed | Python scripts | ready-made product |
| [open-power-profiler](https://github.com/Guiimartinho/open-power-profiler) | yes; not built yet | Python package | no, custom board needed |
| **Ampere Hunter v2** | **yes** | **yes** | **yes** |

## Candidate power sources

Seen through a web search in December 2026. None has been tested yet; prices include VAT and change often.

| Source | Shop | Price | Use |
|---|---|---|---|
| [Holder for 2 AA cells](https://it.rs-online.com/web/p/portabatterie/1854641) | RS Italia 185-4641 | €1.27 | about 3 V, very low noise; too low for ESP32 as the cells discharge |
| [Holder for 3 AA cells](https://it.rs-online.com/web/p/portabatterie/1854749) | RS Italia 185-4749 | €3.53 | about 4.5 V, only for boards with their own regulator |
| [DollaTek 60 W converter board](https://www.amazon.it/DollaTek-Convertitore-alimentazione-Alimentatore-amperometro/dp/B09CGT94VH) | Amazon Italia | about €22 | adjustable from 0.5 V; bare board, noise unknown |
| [FNIRSI DPS-150](https://www.amazon.it/-/en/FNIRSI-Variable-Adjustable-Programmable-Switching/dp/B0DFPNLG76) | Amazon Italia | about €66 to €73 | adjustable, enclosed, can be scripted through community libraries |

The adjustable options also need a USB-C charger.

## Constraints and risks

- **U1 decides the circuit.** A USB cable gives the target and the PC a shared ground, so the profiler must measure in the positive wire. See the [technical plan](plan.md).
- **A normal USB cable also powers the target.** Current arriving that way is invisible to the profiler. The guide must provide a tested way to keep the data connection without USB power, and the software should warn when the target appears to be powered from elsewhere.
- **Cost:** the current circuit is estimated at €54 before delivery. An Italian seller for some parts is not confirmed.
- **Small adjustable supplies are electrically noisy.** They use switching converters, and [published ripple figures](https://www.elektormagazine.com/review/fnirsi-dps-150-portable-power-supply) depend on the charger. [Simulations](simulation-plan.md) show that a practical input filter would not help. Each recommended model must be tested.
- **A supply's own "off" may not be enough.** Some models, such as the [DPS-150](https://github.com/nerdmaennchen/opendps150), only disconnect the negative wire, which a USB connection can bypass. This is why S4 requires a switch on the shield.
- **Development boards can hide sleep current.** Espressif [warns](https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/api-guides/current-consumption-measurement-modules.html) that board circuits keep drawing power when the chip sleeps. The guide must explain this.
- **Logic wires can carry current** into or out of the target. Their effect must be measured and documented. An output that is high can even supply a target that is switched off, and the profiler would not see that current. This is why L5 exists.

The 1.5 µA limit in M1 suits the main use case. An ESP32 chip draws about 5 to 10 µA in deep sleep, so the result shows whether sleep is healthy and how much it matters. It does not resolve sub-microampere improvements.

## Phases

1. **Design the circuit** to match this document ([technical plan](plan.md)).
2. **Prove the measurement** on the base board and a first perfboard shield (M1 to M4).
3. **Add** target power control, logic inputs, digital outputs and the PC software, in this order: library, command line, terminal interface, snap.
4. **Outside build test** with 3 makers, then the first release.
5. **Custom PCB option.**

## Open question

Weekly time available is not set, so this document gives no schedule. It does not block the work.
