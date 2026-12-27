# Ampere Hunter PCB

**Untested prototype.** This board uses the [auto-ranging circuit](../../docs/autorange-design.md). Nothing has been built yet. Run the [bench test](../../docs/autorange-design.md#bench-test) on the [perfboard version](../../docs/plan.md#perfboard-version) before ordering: a fault in the circuit is cheaper to find there than on a PCB.

**[Download the Gerber files](https://github.com/borelg/AmpereHunter/raw/master/hardware/pcb/ampere_hunter_gerbers.zip).** You build and use this board at your own risk: read the [disclaimer](https://borelg.github.io/AmpereHunter/#disclaimer) first.

![Rendering of the board](../../docs/img/render-pcb.jpg)

*Rendering, not a photo. See also the [top view](../../docs/img/render-pcb-top.jpg).*

| | |
|---|---|
| Size | 70 × 44 mm, 4 layers, four holes for M2.5 screws |
| Components | 12, plus 26 resistors, the RP2040-Zero and three pin headers |
| Part sizes | ordinary resistors and ceramic capacitors are 0805; no resistor networks |
| Assembly | all small parts on the top side; the RP2040-Zero and headers by hand |
| Range | three ranges, up to 2 A continuous; peaks readable to about 2.5 A (2.3 A at 1.8 V) |
| Target supply | 1.8 to 5 V |

## Connections

Both connectors are 2.54 mm pin headers, like those of the Nordic PPK2. Jumper wires fit directly. **The pin order is not the same as on the PPK2: follow the labels on the board.**

| Header | Pins | Connect to |
|---|---|---|
| J1, right edge | GND, VIN | the target's power source: a battery or adjustable supply |
| | VOUT, GND | the target |
| J2 INPUTS, top edge | 0 to 7, G | signals from the target, **3.3 V only** |
| J3 OUTPUTS, top edge | 0 to 3, G | buttons and mode pins of the target, **3.3 V only**: [how to use them](../../docs/plan.md#digital-outputs) |
| USB-C | | the PC |

**Connect USB before the supply.** Without USB the range switches are off, and the target is fed through about 101 Ω.

**Above 1 A,** use short, thick wires on J1. Thin jumper wires get warm and lose voltage. Pin headers are commonly rated at 3 A per pin; check yours.

**Protection has limits.** F1 is a slow resettable fuse: it holds 2.6 A and trips at 5 A at room temperature. A supply limited to less than 5 A may never trip it. D1 protects against a reversed supply only briefly if that supply can deliver more than about 2 A, so check the polarity first. A supply with an adjustable current limit is the safest choice.

## Circuit

![Schematic](../../docs/img/pcb-schematic.png)

The PCB differs from the perfboard version as follows:

| Difference from the perfboard | Components |
|---|---|
| R11, R12, C5 and R13, C4: noise filters at the sensor's inputs and supply | +5 |
| R9, R10: I2C pull-ups, which the sensor module contains | +2 |
| R14: comparator pull-up, instead of the one inside the RP2040 | +1 |
| Q3 contains both gate drivers | −1 |

C3 is 220 µF instead of 10 µF, to smooth the supply before the measurement. It is a tantalum capacitor.

**R1 is the only resistor that is not 0805.** It carries the target's full current and needs size 2512.

## Low-noise layout

| Measure | Purpose |
|---|---|
| Two inner layers of solid ground with no tracks | shield the sensor and give every signal a short return path |
| Digital parts on the left, measurement on the right | the RP2040-Zero's signals stay away from the sensor. The tracks to J3 pass above the measuring area |
| Target current on wide copper areas, only at the right edge | ground current of the target does not flow under the sensor |
| Separate sense tracks from R1 and Q1 (Kelvin connection) | the voltage drop in the copper of the current path is not measured |
| R11, R12 (10 Ω) and C5 (1 µF) at the sensor inputs | low-pass filter at about 8 kHz against fast interference |
| R13 (10 Ω) and C4 (1 µF) at the sensor supply | low-pass filter at about 16 kHz against noise on the 3.3 V supply |
| Ground vias every 2 mm | join the four ground layers |

The layout keeps outside interference away. It does not reduce the noise of the INA228 itself, which sets the [calculated limits](../../docs/autorange-design.md#goal).

### Parts that set the maximum current

| Part | Value |
|---|---|
| R1 | 0.05 Ω 1 %, 2512, at least 1 W |
| F1 | 1812 size, 2.6 A hold, 5 A trip, for example [Littelfuse 1812L260/12](https://www.littelfuse.com/products/fuses-overcurrent-protection/polyswitch-resettable-pptc-devices/surface-mount-polyswitch-resettable-pptc-devices/1812l/1812l260-12). It holds less when warm |

## Files

| File | Content |
|---|---|
| `ampere_hunter.kicad_pro`, `.kicad_sch`, `.kicad_pcb` | KiCad 7 project, schematic and board |
| `ampere_hunter.kicad_sym`, `ampere_hunter.pretty` | symbols and footprint made for this project |
| `ampere_hunter_gerbers.zip` | manufacturing files |
| `bom.csv` | parts list, written by `bom.py` |
| `schematic.py`, `generate.py` | write the schematic and the board |
| `check.py` | checks the board |

**The scripts overwrite the KiCad files.** After editing in KiCad, do not run `schematic.py` or `generate.py` again.

`python3 check.py` reports no errors. It confirms:

- KiCad's design rules, with no missing connections
- the same nets in the schematic and on the board, for all 140 pins
- copper at least 2 mm wide along the whole current path
- the low-noise rules: solid inner ground, no digital tracks in the sensing area, separate sense tracks

It does not prove that the circuit works.

## Ordering at JLCPCB

**Before ordering:**

1. Pass the bench test.
2. Print the board at 1:1 and place the RP2040-Zero on it. The row spacing of 15.24 mm agrees with two public KiCad footprints, but was not checked against an official drawing. Some boards are copies with small differences.

Upload `ampere_hunter_gerbers.zip` and set:

| Option | Value |
|---|---|
| Layers | 4 |
| Size | 70 × 44 mm |
| Thickness | 1.6 mm |
| Copper | 1 oz outer, 0.5 oz inner |
| Solder mask | black, as in the rendering; the colour does not change the function |
| Surface finish | ENIG: flatter than HASL, which helps with U1's 0.5 mm pins |
| Impedance control | no |

Check in the preview that the layers appear in the order F_Cu, In1_Cu, In2_Cu, B_Cu. The smallest track is 0.2 mm.

These files are for the bare board. Assembly by JLCPCB also needs a placement file and JLCPCB part numbers, which are not included yet.

**Assembly order:** solder and check all small parts first, then the headers, then the RP2040-Zero. It sits on the plastic strips of its pins, because its main chip is on the underside.
