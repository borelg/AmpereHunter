# Ampere Hunter v2: technical plan

**Status:** first draft of the simple circuit. It implements the [product requirements](prd.md); codes such as M1 refer to that document. No v2 hardware has been built. Figures are calculated from datasheet values until a milestone confirms them.

## Design in brief

**One sensor chip replaces the whole analog circuit.** The INA228 combines a precision amplifier and a 20-bit converter, and measures in the target's positive wire. One range covers everything from sleep to 1 A.

The shield has **11 components** plus connectors, soldered on perfboard. The base board is an [Arduino Nano ESP32](https://store.arduino.cc/products/nano-esp32-with-headers).

![Rendering of the assembled device](img/render-overview.jpg)

*Rendering, not a photo. No v2 hardware has been built.*

## Circuit

![Schematic](img/schematic.svg)

| Part | Job |
|---|---|
| JP1 | selects the external source or the built-in 3.3 V |
| F1, D1 | protect against short circuits, reversed wires and excess voltage |
| C1 | supplies short current peaks and filters noise |
| R1 | converts current to voltage: 1 A gives 0.15 V |
| U1 | measures that voltage and the supply voltage |
| K1 | connects or fully disconnects the target |
| U3, C3 | accept eight logic signals of 3.3 or 5 V and pass them to the board at 3.3 V |
| RN1 | keeps unconnected logic inputs at zero |
| U2, C2 | provide 3.3 V from USB |

- **Shared ground:** supply, target, profiler and PC share one ground, so the target can stay connected to the PC (U1).
- **Zeroing:** with the relay open, no current flows. Firmware measures the sensor's offset in this state before each run.
- **Supply voltage** is measured before R1, so it does not add to the target's current.
- **No range switching:** nothing in the current path changes when the target wakes up.

## Perfboard layout

All parts fit on a 100 × 80 mm board. The supply enters on the right; the target and the logic inputs are on the left.

![Hole-by-hole layout, top and underside](../hardware/layout.svg)

`python3 hardware/layout.py` checks that every connection in the circuit is wired and that nothing is shorted, then redraws the layout.

- **Current path:** the target's current stays on thick wires on the shield. Two separate thin wires carry only the voltage across R1 to the sensor module.
- **On the SparkFun module:** open the SHUNT jumper and close the VBUS jumper.
- **Relay module:** powered from the Arduino's 3.3 V output.

| Top | Underside |
|---|---|
| ![Top view](img/render-top.jpg) | ![Underside](img/render-underside.jpg) |

## Expected performance

| | v2 target | PPK2 |
|---|---|---|
| Maximum current | 1 A | 1 A |
| Current samples | 10 kSPS | 100 kSPS |
| Logic samples | 100 kSPS, 8 inputs | 100 kSPS, 8 inputs |
| Noise of one sample | about 53 µA RMS | not specified |
| Voltage drop at 1 A | 0.15 V, plus fuse, relay and wiring | not compared |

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
| **INA228, one range** | **11** | about 1 µA | 10 kSPS | **selected** |
| Four ranges with separate amplifier and drivers | 45 | about 0.2 µA | 100 kSPS | rejected: too complex |
| STM32 internal amplifiers and a USB isolator | about 20 | not calculated | 100 kSPS | rejected: charger leakage would disturb low readings |

[ina228-current-profiler](https://github.com/KooroshTorabi/ina228-current-profiler) adds three switched shunts to the same chip. That is a possible later upgrade if 1 µA is not enough.

## Base board

| Board | Fit | Decision |
|---|---|---|
| **Arduino Nano ESP32** | in production; 5 V output pin; 8 logic pins side by side; plugs into perfboard | **selected** |
| Arduino Nano RP2040 Connect | very good timing for logic inputs | rejected: [discontinued](https://docs.arduino.cc/tutorials/nano-rp2040-connect/rp2040-01-technical-reference/) |
| Raspberry Pi Pico 2 | very good timing for logic inputs, about €13 cheaper | possible alternative, needs its own firmware and layout |
| Arduino UNO R4 and Nano R4 | 5 V logic needs about 4 V for a reliable high level, so 3.3 V targets are not read safely | rejected |

The Nano's Wi-Fi and Bluetooth stay unused. Pin assignments in the schematic are checked in Milestone 1.

## Bill of materials (draft)

Prices include VAT and come from a web search in December 2026. **Order only the Milestone 1 parts for now.**

| Part | Price | Milestone 1 |
|---|---|---|
| [Arduino Nano ESP32 with headers](https://store.arduino.cc/products/nano-esp32-with-headers) (ABX00083) | about €22 | yes |
| INA228 module without an active on-board shunt (see below) | about €22 | yes |
| 0.15 Ω 3 W 1 % resistor | about €3 (estimate) | yes |
| [Relay module, high-level trigger](https://www.amazon.it/iHaospace-Channel-Optocoupler-Trigger-Development/dp/B07PLQNSW2) | €15 for five | |
| 74LVC245 buffer, DIP-20 | about €3 (estimate) | |
| 8 × 100 kΩ resistor network, SIP-9, and 100 nF capacitor | about €1 (estimate) | |
| 1.1 A PTC, P6KE6.8A, 470 µF, 10 µF, LF33CV | about €6 (estimate) | |
| Perfboard, 100 × 100 mm | about €5 | |
| Headers, sockets, terminals, jumper, wire | about €8 (estimate) | |
| **Total** | **about €85**, or €73 counting one relay | |

The €80 limit (B2) is met only if the relay is bought singly or in a smaller pack. A single relay module still has to be sourced.

### Choosing the INA228 module

Most modules carry a 0.015 Ω shunt, which is ten times too small for this use.

- **[SparkFun SEN-31438](https://docs.sparkfun.com/SparkFun_Qwiic_Current_Sensor_INA2XX/hardware/hardware%20overview): best fit.** Its shunt is disconnected by opening a solder jumper, and it has holes for a through-hole resistor. An Italian seller is not confirmed.
- **[Adafruit 5832](https://robot-italy.com/en/products/5832-adafruit-ina228-i2c-85v-20-bit-high-or-low-side-power-monitor): easiest to find in Italy**, about €22. Its small shunt must be removed with a soldering iron, and the jumper joining VBUS to VIN+ closed.
- **Modules marked R100** (0.1 Ω) need no change, but give about 50 % more error in sleep.

## Software

- **Firmware:** reads the sensor continuously over I2C and samples the logic inputs with the ESP32-S3's parallel capture hardware. One clock timestamps both. Wi-Fi and Bluetooth stay off.
- **Transport:** the board's own USB port. Current and logic data together need about 1.5 Mbit/s, below the 12 Mbit/s bus speed.
- **PC software:** documented protocol, Python library, command-line tool, phase reports and a simple live plot.
- **Calibration:** zero offset plus one known current, checked with a basic multimeter (B3).

## Milestones

| # | Work | Done when |
|---|---|---|
| 1 | **Sensor test:** Arduino board, INA228 module and R1 | 10 kSPS for 10 minutes with no undetected loss (M3); measured noise and drift support M1 and M2 |
| 2 | **Complete shield:** protection, relay, built-in supply, logic inputs | M4, S1 to S5, U1, L1 and L2 pass; recommended sources tested |
| 3 | **PC software:** library, phase reports, export, plot | P1 to P5 pass |
| 4 | **Build guide and outside test** | three outside people build it; first release |
| 5 | **Custom PCB option** | same circuit and firmware, files ready to order |

## Main risks

| Risk | Response |
|---|---|
| Real noise or drift is worse than calculated | tested first, with three parts, before anything else is bought |
| I2C cannot sustain 10 kSPS. The chip is rated for [up to 800 kHz](https://www.espressif.com/sites/default/files/documentation/esp32-s3_datasheet_en.pdf), but its standard driver only for 400 kHz, which leaves almost no margin | tested in Milestone 1; stronger pull-up resistors or a lower sampling rate if needed |
| Relay contacts behave poorly at microampere currents | tested in Milestone 2; they sit after R1, so they cannot change the reading's scale |
| The relay module does not trigger reliably at 3.3 V, or draws too much from USB | tested in Milestone 2 |
| USB power is too low for Wi-Fi peaks (S2) | C1 covers short peaks; otherwise use an external source |
| U3 is hard to find in a through-hole package | use a small adapter board, or a ready-made level-converter module |

## License

Code is released under [MIT](../LICENSE). Hardware design files and documentation (`docs/`, `hardware/`, `sim/`) are released under [CERN-OHL-P-2.0](../LICENSE-HARDWARE).

The renderings use component models from Arduino, SparkFun (board artwork) and the [KiCad library](https://gitlab.com/kicad/libraries/kicad-packages3D) (CC-BY-SA 4.0).
