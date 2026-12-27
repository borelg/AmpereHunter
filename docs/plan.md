# Ampere Hunter v2: technical plan

**Status:** design complete, nothing built. It implements the [product requirements](prd.md); codes such as M1 refer to that document. Figures come from datasheets and simulation until a milestone confirms them.

> **Build the perfboard first, and do not order the PCB yet.** Both use the same circuit, which must pass its [bench test](autorange-design.md#bench-test).

## Design in brief

**One sensor chip and three ranges.** The INA228 combines a precision amplifier and a 20-bit converter, and measures in the target's positive wire. Two MOSFETs select the range automatically, from sleep currents up to 2 A.

**Two connections.** The RP2040-Zero's own USB-C port goes to the PC, for data and to power the profiler. A four-pin header connects the power source and the target. The target is never powered from the PC, so its current is not limited by a USB port or by the RP2040-Zero's small regulator.

There are two versions of the same circuit:

| | Perfboard | Custom PCB |
|---|---|---|
| Maximum current | 2 A, peaks to about 2.5 A | 2 A, peaks to about 2.5 A |
| Size | 80 × 60 mm | 70 × 44 mm, 4 layers |
| Components, without connectors | 11, plus 20 resistors | 12, plus 26 resistors |
| Small resistors and ceramic capacitors | ordinary through-hole | 0805 |
| RP2040-Zero | plugged into sockets | soldered in |
| Sensor | ready-made module | bare chip, with extra noise filters |
| Connectors | pin headers, as on the PPK2 | pin headers, as on the PPK2 |
| Soldering | by hand; three small chips sit on adapter boards | surface-mount, with 0.5 mm pin spacing on U1 |

| Perfboard | Custom PCB |
|---|---|
| ![Perfboard version](img/render-perfboard.jpg) | ![PCB version](img/render-pcb.jpg) |

*Renderings, not photos. No v2 hardware has been built.*

## Circuit

![Schematic](img/autorange-schematic.svg)

| Part | Job |
|---|---|
| F1, D1 | protect against short circuits, reversed wires and excess voltage |
| R1, R2, R3 | convert current to voltage; together they set the three ranges |
| Q1, Q2 | bypass the larger resistors at higher currents |
| U1 | measures the voltage across the resistors in use, and the supply voltage |
| U2, R6, R7 | detect a wake-up, so that the range changes in about 1 µs |
| Q3, Q4, R4, R5, R8 | let the RP2040-Zero control Q1 and Q2; keep Q1 on while it starts |
| C1, C2, C3 | supply short current peaks and filter noise |
| R15 to R22 | protect the logic inputs if a wire is connected wrongly |
| R23 to R26 | limit the current of the digital outputs |

The [design document](autorange-design.md) explains the values, the range changes and the simulations.

- **Logic inputs and digital outputs work at 3.3 V only.** A 5 V target needs a level converter.
- **Digital outputs** operate the target's buttons and mode pins from a script: [how to connect them](#digital-outputs).
- **Supply voltage** is measured before R1, so it does not add to the target's current.
- **Zeroing** needs the target unplugged, because the circuit cannot switch it off.

### Open points against the requirements

| Requirement | Status |
|---|---|
| S4: switch target power from a script | **not met.** The circuit has no power switch, and adding one needs more parts in the target's current path |
| S5: target power off at start-up, off on a short circuit | **not met.** The target is powered as soon as the supply is connected; F1 limits a short circuit only if the supply can deliver enough current to trip it |
| B1: through-hole parts and ready-made modules only | **partly met.** Q1, Q2 and U2 exist only as surface-mount chips and must be soldered onto adapter boards |

### Connecting the target

1. **Connect USB first.** Without it the range switches are off, and the target is fed through about 101 Ω.
2. Connect a clean source to GND and VIN on J1: a battery, or an adjustable supply set to the target's voltage. **Check polarity and voltage first: 5 V on a 3.3 V pin can destroy the target.**
3. Connect VOUT and the other GND to the target. For low sleep readings, use its 3.3 V pin with a source of about 3.3 V. The 5 V pin also measures the target board's own regulator.
4. **If the target is also connected to the PC by USB, that cable must not supply 5 V.** Use a data-only adapter that blocks power. Otherwise the target takes its current from the cable and the reading is wrong. Some boards may need 5 V present for their USB to work; this is tested in Milestone 2.

**Above 1 A,** use short, thick wires on J1. Thin jumper wires get warm and lose voltage. Pin headers are commonly rated at 3 A per pin; check yours.

**Protection has limits.** F1 is a slow resettable fuse: it holds 2.5 A and trips at 5 A at room temperature. A supply limited to less than 5 A may never trip it. D1 protects against a reversed supply only briefly if that supply can deliver more than about 2 A. A supply with an adjustable current limit is the safest choice.

### Digital outputs

J3 has four outputs. Each can be **low**, **high** (3.3 V) or **off**, which means disconnected. All start off, and go off again when the script ends or closes the port.

| To do this | Use |
|---|---|
| press a button that connects to GND | `low` to press, `off` to release |
| drive an input that has a pull-up resistor | `low` and `off`; also works for targets of 1.8 V |
| drive any other input of a 3.3 V target | `low` and `high` |

- **An output changes the reading slightly.** While it holds a pin low, current flows through the target's pull-up resistor and is measured: about 70 µA with 47 kΩ at 3.3 V. A real button does the same.
- **High can feed the target past the meter.** If the target is off or below 3 V, current enters through its input pin, and the reading is too low. The firmware refuses `high` when the supply is below 3 V, but checks this only when the command arrives, or during a capture when the capture started. **Set outputs to `off` before removing the target's supply.**
- **1 kΩ in series** limits a wrong connection to 3.3 mA on a 3.3 V target. It is not made to drive LEDs, relays or motors.

## Perfboard version

**Follow the [build guide](https://borelg.github.io/AmpereHunter/).** This section explains the layout.

All parts fit on a common 6 × 8 cm perfboard with 27 × 22 holes.

![Hole-by-hole layout, top and underside](../hardware/layout.svg)

`python3 hardware/layout.py` redraws the layout and checks that:

- every connection in the circuit is wired and nothing is shorted;
- no wire runs across a solder joint of another net;
- the target's current stays on thick wire (0.5 mm² or more);
- the two sense wires join nothing on the way from R1 and Q1 to the sensor;
- all parts have room.

**When building:**

- **Use insulated wire on the underside.** Wires cross each other there.
- **Adapter boards:** SO-8 for Q1, SOT-23-5 or SOT-23-6 for Q2 and U2. The two pin rows must be 7.62 mm apart. Solder the chips to the adapters first.
- **Q2 has only three pins.** On a six-pin adapter they land on 1, 3 and 5, which is what the layout expects.
- **On the SparkFun module:** open the SHUNT jumper and close the VBUS jumper.
- **Clean off flux** around R3 and VOUT. Residue leaks at sleep currents.
- **R8 lies under the RP2040-Zero.** Solder it before the sockets.

| Assembled | Underside |
|---|---|
| ![Perfboard version](img/render-perfboard.jpg) | ![Underside of the perfboard](img/render-perfboard-underside.jpg) |

## PCB version

**Untested prototype with the same circuit as the perfboard.** Size, connections, layout and ordering are described in [`hardware/pcb`](../hardware/pcb/README.md).

## Expected performance

| | v2 target | PPK2 |
|---|---|---|
| Maximum current | 2 A, peaks to about 2.5 A | 1 A |
| Current samples | 10 kSPS | 100 kSPS |
| Logic samples | 100 kSPS, 8 inputs at 3.3 V | 100 kSPS, 8 inputs |
| Sleep, up to about 0.3 mA | noise 0.08 µA per sample | resolution 0.2 µA |
| Medium, up to about 30 mA | noise 7 µA per sample | resolution 0.5 to 50 µA |
| High, up to the maximum | noise 140 µA per sample | resolution 1 mA |
| Voltage drop at 1 A | 0.06 V, plus fuse and wiring | not compared |

Noise and resolution are not the same measure, so the comparison is approximate. Averaging a phase reduces the noise. Simulated error, not exceeded in 95 % of runs:

| Phase at | Error over 10 ms | Error over 100 ms |
|---|---|---|
| up to 0.3 mA | 0.02 µA | 0.004 µA |
| 1 mA and 5 mA | 1.5 µA | 0.4 µA |
| 120 mA to 2 A | 28 µA | 7 µA |

**Calibration error comes on top and will dominate.** Leakage, low-frequency noise and supply ripple are not modelled. Reproduce with `python3 sim/autorange_error.py`.

Noise and offset figures come from the [INA228 datasheet](https://www.ti.com/lit/ds/symlink/ina228.pdf).

## Options considered

| Option | Shield parts | Noise in sleep | Current samples | Decision |
|---|---|---|---|---|
| **INA228, three ranges** | **12** | 0.08 µA | 10 kSPS | **selected** |
| INA228, one range | 8, with resistors | 53 µA | 10 kSPS | rejected: sleep detail lost in noise; 1 A maximum |
| Four ranges with separate amplifier and drivers | 45, with resistors | not calculated | 100 kSPS | rejected: too complex |
| STM32 internal amplifiers and a USB isolator | about 20 | not calculated | 100 kSPS | rejected: charger leakage would disturb low readings |

The [design document](autorange-design.md#approach) compares other ways to switch ranges.

## Base board

| Board | Fit | Decision |
|---|---|---|
| **RP2040-Zero** | USB-C, 18 × 23.5 mm, two for €9 on Amazon Italia; exact timing for logic inputs | **selected** |
| Arduino Nano ESP32 | about €22; larger; less suited to exact logic timing | rejected |
| Arduino Nano RP2040 Connect | very good timing for logic inputs | rejected: [discontinued](https://docs.arduino.cc/tutorials/nano-rp2040-connect/rp2040-01-technical-reference/) |
| Raspberry Pi Pico 2 | very good timing for logic inputs | rejected: no USB-C |

Many boards sold as RP2040-Zero are copies of the Waveshare original. Compare the pin labels before soldering.

## Bill of materials (draft, perfboard version)

Prices come from web searches in December 2026, and include VAT where the shop states it. The bench test needs everything except R15 to R26.

| Part | Price |
|---|---|
| RP2040-Zero with soldered headers | €9 for two |
| INA228 module without an active on-board shunt (see below) | about €22 |
| R1: 0.05 Ω 3 W 1 %, such as [Ohmite 13FR050E](https://www.digikey.de/en/products/detail/ohmite/13FR050E/822904) | about €5 |
| Q1: [FDS4465](https://www.digikey.it/en/products/detail/onsemi/FDS4465/965320) | about €2 |
| U2: [TLV7021DBVR](https://www.digikey.de/en/products/detail/texas-instruments/TLV7021DBVR/10434670) | about €0.50 |
| Q2: DMP2035U | about €1 (estimate) |
| Adapter boards: one SO-8, two SOT-23-5/6 | about €5 (estimate) |
| Q3, Q4: 2N7000 | about €1 (estimate) |
| R2 to R8, and R15 to R26: 12 × 1 kΩ; ordinary resistors of 0.25 W, R2 of 0.5 W | about €3 (estimate) |
| F1 (such as MF-R250), D1 P6KE6.8A, C1 to C3 | about €3 (estimate) |
| Perfboard, 6 × 8 cm | about €2 (estimate) |
| Headers, sockets, wire | about €8 (estimate) |
| **Total** | **about €62**, without shipping and the target's power source |

This is within the €80 limit (B2), but shipping from more than one shop can exceed it. Two 0.1 Ω resistors in parallel can replace R1. An Italian seller for Q1, Q2, U2 and R1 is not confirmed. The PCB version has not been priced.

### Choosing the INA228 module

The module's own shunt must be disconnected, because this circuit uses its own resistors.

- **[SparkFun SEN-31438](https://docs.sparkfun.com/SparkFun_Qwiic_Current_Sensor_INA2XX/hardware/hardware%20overview): best fit.** Its shunt is disconnected by opening a solder jumper, and it has holes for a through-hole resistor. [Opencircuit](https://opencircuit.shop/product/sparkfun-current-sensor-ina228-qwiic) in the Netherlands lists it at about €24.
- **[Adafruit 5832](https://robot-italy.com/en/products/5832-adafruit-ina228-i2c-85v-20-bit-high-or-low-side-power-monitor): easiest to find in Italy**, about €22. Its small shunt must be removed with a soldering iron, and the jumper joining VBUS to VIN+ closed.
- **Other modules** need the shunt removed and VBUS joined to IN+. The layout matches the SparkFun module only: check pin order and size.

## Software

- **[Firmware](../firmware/README.md):** written with Zephyr, tested on an emulated RP2040, with [proofs](../firmware/README.md#proofs) for the parts that do not touch the hardware. It reads the sensor continuously over I2C and samples the logic inputs with the RP2040's programmable I/O. One clock timestamps both. Pull-down resistors can be enabled on unused inputs only, because on a used input they would draw current from the target.
- **Transport:** the board's own USB port. Current and logic data together need about 1.5 Mbit/s, below the 12 Mbit/s bus speed.
- **PC software:** [Python library, command line and terminal interface](../python/README.md), done and tested on the emulated device. The [snap](../snap/snapcraft.yaml) is tested in its sandbox, with a [virtual USB device](../sim/usb/virtual_device.py). Publishing on PyPI and in the Snap Store is open.
- **Calibration:** zero offset plus one known current per range, checked with a basic multimeter (B3).

## Milestones

| # | Work | Done when |
|---|---|---|
| 1 | **Bench test** of the perfboard with the [test program](autorange-design.md#bench-test) | all 12 steps pass; noise, wake-up dip and PPK2 comparison support M1, M2 and M4 |
| 2 | **Final firmware**, logic inputs and digital outputs | M3, M4, S1, U1 and L1 to L5 pass; recommended sources tested; decision on S4 and S5 |
| 3 | **PC software:** library, command line, terminal interface | P1 to P9 and T1 to T7 pass |
| 4 | **[Build guide](https://borelg.github.io/AmpereHunter/)** (written) **and outside test** | three outside people build it; first release |
| 5 | **Custom PCB** | prototype built and tested, corrected with the results of Milestone 1 |

## Main risks

| Risk | Response |
|---|---|
| Real noise or drift is worse than calculated | measured first, in the bench test |
| The target resets when it wakes up | U2 and Q1's body diode limit the dip; C1 can be increased |
| I2C cannot sustain 10 kSPS. The RP2040 supports up to 1 MHz, but wiring may limit it | tested in Milestone 2; stronger pull-up resistors or a lower sampling rate if needed |
| Q1, Q2 or U2 is hard to buy or solder | both chips and adapters are cheap: order spares; the PCB avoids adapters |
| The target draws current through its own USB cable | power-blocking adapter; the software warns when readings look implausible |

## License

Code is released under [MIT](../LICENSE). Hardware design files and documentation (`docs/`, `hardware/`, `sim/`) are released under [CERN-OHL-P-2.0](../LICENSE-HARDWARE).

The renderings use component models from SparkFun (board artwork) and the [KiCad library](https://gitlab.com/kicad/libraries/kicad-packages3D) (CC-BY-SA 4.0).
