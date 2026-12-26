# Ampere Hunter v2: technical plan

**Status:** first draft of the simple circuit. It implements the [product requirements](prd.md); codes such as M1 refer to that document. No v2 hardware has been built. Figures are calculated from datasheet values until a milestone confirms them.

> **Do not order the PCB yet.** An [auto-ranging version](autorange-design.md) with much lower noise in sleep is under review. It uses the same sensor chip, but a different board.

## Design in brief

**One sensor chip replaces the whole analog circuit.** The INA228 combines a precision amplifier and a 20-bit converter, and measures in the target's positive wire. One range covers everything from sleep to 1 A.

**Three connections.** The RP2040-Zero's own USB-C port goes to the PC, for data and to power the profiler. An external source connects to J1, and the target to J2. The target is never powered from the PC, so its current is not limited by a USB port or by the RP2040-Zero's small regulator.

There are two versions of the same circuit, and they run the same firmware:

| | Perfboard | Custom PCB |
|---|---|---|
| Size | 70 × 50 mm | 43 × 36 mm, 4 layers |
| Components on the shield, without connectors | 8 | 16 |
| RP2040-Zero | plugged into sockets | soldered in |
| Sensor | ready-made module | bare chip |
| Soldering | through-hole, by hand | surface-mount, with 0.5 mm pin spacing on U1 |
| Best for | building at home | a small finished device; ordering it assembled is easier |

![Renderings of both versions](img/render-both.jpg)

*Renderings, not photos. No v2 hardware has been built.*

## Circuit

![Schematic](img/schematic.svg)

| Part | Job |
|---|---|
| F1, D1 | protect against short circuits, reversed wires and excess voltage |
| C1 | supplies short current peaks and filters noise |
| R1 | converts current to voltage: 1 A gives 0.15 V |
| U1 | measures that voltage and the supply voltage |
| K1, R2 | connect the target or cut it off, with a solid-state switch |
| RN1 | protects the logic inputs if a wire is connected wrongly |

The PCB splits RN1 into two parts and adds the parts around the sensor chip: C2, C3 and R3 to R7. See [low-noise layout](#low-noise-layout).

- **Logic inputs accept 3.3 V only.** A 5 V target needs a level converter.
- **Zeroing:** with K1 off, only its leakage can flow (listed as 1 µA at most, typically far less). Firmware measures the sensor's offset in this state before each run.
- **Supply voltage** is measured before R1, so it does not add to the target's current.
- **No range switching:** nothing in the current path changes when the target wakes up.

### Connecting the target

1. Connect a clean source to J1: a battery, or an adjustable supply set to the target's voltage. **Check the voltage first: 5 V on a 3.3 V pin can destroy the target.**
2. Connect J2 to the target. For low sleep readings, use its 3.3 V pin with a source of about 3.3 V. The 5 V pin also measures the target board's own regulator.
3. **If the target is also connected to the PC by USB, that cable must not supply 5 V.** Use a data-only adapter that blocks power. Otherwise the target takes its current from the cable and the reading is wrong. Some boards may need 5 V present for their USB to work; this is tested in Milestone 2.

## Perfboard version

All parts fit on a common 5 × 7 cm perfboard.

![Hole-by-hole layout, top and underside](../hardware/layout.svg)

`python3 hardware/layout.py` checks that every connection in the circuit is wired and that nothing is shorted, then redraws the layout.

- **Current path:** the target's current stays on thick wires on the shield. Two separate thin wires carry only the voltage across R1 to the sensor module.
- **On the SparkFun module:** open the SHUNT jumper and close the VBUS jumper.

| Assembled | Underside |
|---|---|
| ![Perfboard version](img/render-perfboard.jpg) | ![Underside of the perfboard](img/render-perfboard-underside.jpg) |

## PCB version

**Untested prototype.** The files are ready for JLCPCB, but nothing has been built yet. Testing the sensor first (Milestone 1) is cheaper than correcting a PCB. If you order now, order the minimum quantity.

The RP2040-Zero is soldered directly to the PCB through its pins, without sockets. It cannot lie flat, because its main chip is on the underside. The plastic strip of the pins keeps it about 2.5 mm above the board, which leaves room for the small resistors.

**Assembly order:** solder and check everything else first, then the RP2040-Zero. The parts underneath cannot be reached afterwards.

| Front | Back |
|---|---|
| ![PCB version, front](img/render-pcb.jpg) | ![PCB version, connector side](img/render-pcb-back.jpg) |

Files in [`hardware/pcb`](../hardware/pcb):

- `ampere_hunter.kicad_pcb`: the board, for KiCad 7 or later
- `ampere_hunter_gerbers.zip`: manufacturing files
- `bom.csv`: parts list, written by `bom.py`
- `check.py`: runs KiCad's design-rule check and confirms that the 1 A path uses wide tracks throughout
- `generate.py`: placed the parts and drew the measurement and logic tracks; [freerouting](https://github.com/freerouting/freerouting) routed the rest

The check reports no errors and no missing connections. It also confirms the low-noise rules below. It does not prove that the circuit works. There is no KiCad schematic yet, so the board's connections come from `generate.py`.

### Low-noise layout

| Measure | Purpose |
|---|---|
| Four layers; both inner layers are solid ground with no tracks | shields the sensor from the digital signals and gives every signal a short return path |
| Target current flows one way: J1, F1, D1, C1, R1, K1, J2, on the top layer | keeps the 1 A path short and away from the RP2040-Zero's signals |
| Separate sense tracks from the inner edges of R1 (Kelvin connection) | the voltage drop in the 1 A tracks is not measured |
| R3, R4 (10 Ω) and C3 (1 µF) at the sensor inputs, placed symmetrically | low-pass filter at about 8 kHz against fast interference |
| R7 (10 Ω) and C2 (1 µF) at the sensor supply | low-pass filter at about 16 kHz against noise on the 3.3 V supply |
| Ground vias about every 2 mm | join the four ground layers |
| No digital tracks between the sensor inputs, R1 and K1 | checked by `check.py` on every layer |

**This removes interference from outside the sensor, not the sensor's own noise.** The INA228's noise of about 53 µA RMS per sample stays and sets the limit. Averaging reduces it.

The filter adds at most 0.17 µA of offset, calculated from the sensor's 2.5 nA maximum input current. Zeroing removes most of it. The filter also smooths current steps with a time constant of 20 µs, which is short compared with the 100 µs between samples.

The sensor's data-ready output (ALERT) goes to GP28. It is optional: the firmware can use it to read each sample exactly once.

### Ordering at JLCPCB

Upload `ampere_hunter_gerbers.zip` and set:

| Option | Value |
|---|---|
| Layers | 4 |
| Size | 43 × 36 mm |
| Thickness | 1.6 mm |
| Copper | 1 oz outer, 0.5 oz inner |
| Surface finish | ENIG: flatter than HASL, which helps with U1's 0.5 mm pins |
| Impedance control | no |

Check in the preview that the layers appear in the order F_Cu, In1_Cu, In2_Cu, B_Cu. The smallest track is 0.2 mm and the smallest via has a 0.3 mm hole in a 0.6 mm pad.

These files are for the bare board. Assembly by JLCPCB also needs a placement file and JLCPCB part numbers, which are not included yet.

**Before ordering,** print the board at 1:1 and place the RP2040-Zero on it. Its pin spacing (15.24 mm between rows) was derived from a product photo, not from an official drawing.

## Expected performance

| | v2 target | PPK2 |
|---|---|---|
| Maximum current | 1 A | 1 A |
| Current samples | 10 kSPS | 100 kSPS |
| Logic samples | 100 kSPS, 8 inputs at 3.3 V | 100 kSPS, 8 inputs |
| Noise of one sample | about 53 µA RMS | not specified |
| Voltage drop at 1 A | 0.15 V, plus fuse, switch and wiring | not compared |

Averaging a phase reduces the noise. Simulated error, not exceeded in 95 % of runs:

| Phase | True current | Error |
|---|---|---|
| Sleep, 0.1 s | 8 µA | 3.2 µA |
| Sleep, 1 s | 8 µA | 1.3 µA |
| Sleep, 10 s | 8 µA | 0.9 µA |
| 10 ms at low current | 20 µA | 10 µA |
| Sensor, 40 ms | 25 mA | 6 µA |
| Radio, 140 ms | 120 mA | 3 µA |

The model assumes the temperature has changed by up to 10 °C since zeroing. It excludes calibration error, low-frequency noise and supply ripple. Reproduce with `python3 sim/ina228_error.py`.

**Consequence for the software:** a raw plot shows sleep as a noisy band around zero. The live plot must average low currents, and reports must show the uncertainty of short phases.

Noise and offset figures come from the [INA228 datasheet](https://www.ti.com/lit/ds/symlink/ina228.pdf).

## Options considered

| Option | Shield parts | Sleep error | Current samples | Decision |
|---|---|---|---|---|
| **INA228, one range** | **8** | about 1 µA | 10 kSPS | **selected** |
| Four ranges with separate amplifier and drivers | 45 | about 0.2 µA | 100 kSPS | rejected: too complex |
| STM32 internal amplifiers and a USB isolator | about 20 | not calculated | 100 kSPS | rejected: charger leakage would disturb low readings |

[ina228-current-profiler](https://github.com/KooroshTorabi/ina228-current-profiler) adds three switched shunts to the same chip. A version for this project is [designed and ready for a bench test](autorange-design.md). If the test passes, it replaces the single range.

## Base board

| Board | Fit | Decision |
|---|---|---|
| **RP2040-Zero** | USB-C, 18 × 23.5 mm, two for €9 on Amazon Italia; exact timing for logic inputs | **selected** |
| Arduino Nano ESP32 | about €22; larger; less suited to exact logic timing | rejected |
| Arduino Nano RP2040 Connect | very good timing for logic inputs | rejected: [discontinued](https://docs.arduino.cc/tutorials/nano-rp2040-connect/rp2040-01-technical-reference/) |
| Raspberry Pi Pico 2 | very good timing for logic inputs | rejected: no USB-C |

Many boards sold as RP2040-Zero are copies of the Waveshare original. Compare the pin labels before soldering.

## Bill of materials (draft, perfboard version)

Prices come from web searches in December 2026. **Order only the Milestone 1 parts for now.**

| Part | Price | Milestone 1 |
|---|---|---|
| RP2040-Zero with soldered headers | €9 for two | yes |
| INA228 module without an active on-board shunt (see below) | about €22 | yes |
| 0.15 Ω 3 W 1 % resistor | about €3 (estimate) | yes |
| [TLP3543A](https://www.digikey.com/en/products/detail/toshiba-semiconductor-and-storage/TLP3543A-F/8539917) solid-state switch, DIP-6 | about €5 (estimate) | |
| 8 × 1 kΩ isolated resistor network, DIP-16, and 220 Ω resistor | about €2 (estimate) | |
| 1.1 A PTC, P6KE6.8A, 470 µF | about €3 (estimate) | |
| Perfboard, 5 × 7 cm | about €2 (estimate) | |
| Headers, sockets, terminals, wire | about €8 (estimate) | |
| **Total** | **about €54**, without shipping and the target's power source | |

This is within the €80 limit (B2). An Italian seller for the switch and the 0.15 Ω resistor is not confirmed. Two 0.3 Ω resistors in parallel also give 0.15 Ω. The PCB version has not been priced.

### Choosing the INA228 module

Most modules carry a 0.015 Ω shunt, which is ten times too small for this use.

- **[SparkFun SEN-31438](https://docs.sparkfun.com/SparkFun_Qwiic_Current_Sensor_INA2XX/hardware/hardware%20overview): best fit.** Its shunt is disconnected by opening a solder jumper, and it has holes for a through-hole resistor. [Opencircuit](https://opencircuit.shop/product/sparkfun-current-sensor-ina228-qwiic) in the Netherlands lists it at about €24.
- **[Adafruit 5832](https://robot-italy.com/en/products/5832-adafruit-ina228-i2c-85v-20-bit-high-or-low-side-power-monitor): easiest to find in Italy**, about €22. Its small shunt must be removed with a soldering iron, and the jumper joining VBUS to VIN+ closed.
- **Modules marked R100** (0.1 Ω) need no change, but give about 50 % more error in sleep.

## Software

- **Firmware:** reads the sensor continuously over I2C and samples the logic inputs with the RP2040's programmable I/O. One clock timestamps both. Pull-down resistors are enabled only on unused inputs, because on a used input they would draw current from the target.
- **Transport:** the board's own USB port. Current and logic data together need about 1.5 Mbit/s, below the 12 Mbit/s bus speed.
- **PC software:** documented protocol, Python library, command-line tool, phase reports and a simple live plot.
- **Calibration:** zero offset plus one known current, checked with a basic multimeter (B3).

## Milestones

| # | Work | Done when |
|---|---|---|
| 1 | **Sensor test:** RP2040-Zero, INA228 module and R1 | 10 kSPS for 10 minutes with no undetected loss (M3); measured noise and drift support M1 and M2 |
| 2 | **Complete shield:** protection, switch, logic inputs | M4, S1 to S5, U1, L1 and L2 pass; recommended sources tested |
| 3 | **PC software:** library, phase reports, export, plot | P1 to P5 pass |
| 4 | **Build guide and outside test** | three outside people build it; first release |
| 5 | **Custom PCB** | prototype built and tested, corrected with the results of Milestones 1 and 2 |

## Main risks

| Risk | Response |
|---|---|
| Real noise or drift is worse than calculated | tested first, with three parts, before anything else is bought |
| I2C cannot sustain 10 kSPS. The RP2040 supports up to 1 MHz, but wiring may limit it | tested in Milestone 1; stronger pull-up resistors or a lower sampling rate if needed |
| K1 leaks or conducts imperfectly at microampere currents | tested in Milestone 2; it sits after R1, so it cannot change the reading's scale |
| The target draws current through its own USB cable | power-blocking adapter; the software warns when readings look implausible |

## License

Code is released under [MIT](../LICENSE). Hardware design files and documentation (`docs/`, `hardware/`, `sim/`) are released under [CERN-OHL-P-2.0](../LICENSE-HARDWARE).

The renderings use component models from SparkFun (board artwork) and the [KiCad library](https://gitlab.com/kicad/libraries/kicad-packages3D) (CC-BY-SA 4.0).
