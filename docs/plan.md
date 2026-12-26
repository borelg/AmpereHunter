# Ampere Hunter v2: technical plan

**Status:** first draft of the new circuit. It implements the [product requirements](prd.md); codes such as M1 refer to that document. No v2 hardware has been built. Figures are design values or simulation results until a milestone confirms them.

## Design in brief

- **Base board:** NUCLEO-G474RE, connected to the PC by USB.
- **Shield:** through-hole parts on perfboard, plugged onto the Nucleo's 2.54 mm Morpho headers.
- **Measurement in the positive wire.** Supply, target, meter and PC share one ground, so the target can stay connected to the PC (U1).
- **Four automatic ranges**, one amplifier, 100 kSPS.
- **Any clean 1.8 to 5 V source** for the target, or built-in 3.3 V from USB.

## How to measure

| Option | Strength | Limitation | Decision |
|---|---|---|---|
| **Positive wire, instrumentation amplifier** | works with a shared ground; leakage from chargers does not cross the shunt | needs a ±12 V converter and gate drivers | **selected** |
| Negative wire, meter behind a USB isolator | fewest parts | phone-charger leakage crosses the shunt; limited isolated power; a supply connected to the PC breaks the measurement | rejected |
| Current-sense amplifier chips | small, designed for this job | surface-mount only; many draw more input current than the target's sleep current | rejected |

## Circuit

![Schematic](img/schematic.svg)

Net labels with the same name are connected.

### Power path

1. **J1** selects the external supply or the built-in 3.3 V.
2. **F1 and D4** protect against short circuits, reversed wires and excess voltage.
3. **L1 and C1** filter noise from small adjustable supplies.
4. **The shunts** convert current to voltage. R1 is always connected; Q1 to Q3 add R2 to R4 in parallel.
5. **Q4 and Q5** switch the target. They face opposite ways, so current is blocked in both directions when off, even if the target is also powered from USB.

| Range | Active shunts | Up to | One PPK2 resolution step equals |
|---|---|---|---|
| 1 | 200 Ω | 500 µA | 40 µV (0.2 µA) |
| 2 | about 20 Ω | 5 mA | 99 µV (5 µA) |
| 3 | about 2 Ω | 50 mA | 99 µV (50 µA) |
| 4 | about 0.11 Ω | 1 A | 115 µV (1 mA) |

MOSFET resistance is part of the reading in ranges 2 to 4 and is removed by calibration. Its change with temperature affects range 4 most, by an estimated 2 % over 20 °C.

### Measurement

- **U1 (INA128PA)** amplifies the shunt voltage 23.7 times. Full scale is about 126 mV.
- **The Nucleo's DAC** sets the zero level at 0.15 V, so small negative currents are visible. A negative reading warns that something else is powering the target.
- **Zeroing:** with Q4 and Q5 off, no current flows but the amplifier still sees the supply voltage. Firmware measures the offset in this state before each run.
- **Supply voltage** is read before the shunts, so R11 and R12 do not add to the target's current.

The 12-bit ADC step equals 34 µV at the shunt, or 0.17 µA in range 1. Averaging several conversions per sample gives finer steps.

### Range changes

When the shunt voltage passes 100 mV, an internal comparator turns on Q1, Q2 and Q3 through the timer's break input, without waiting for software. Firmware then selects the best range. A second comparator turns the target off on a short circuit. D1 limits the voltage drop until the MOSFETs switch.

The gate drivers use 12 V, so the MOSFETs switch fully at any target voltage. If the meter loses power, the target is turned off.

### Logic inputs

- **Signals of 2.7 V and above:** read as digital inputs.
- **1.8 V signals:** read by the ADC and compared with half the supply voltage. Each conversion draws a small charge from the pin, up to about 1 µA per high channel at 100 kSPS. This must be measured and corrected, or sub-microampere readings taken with those wires disconnected.

## Simulation

A 3.3 V target steps from 5 µA to the current shown. Total comparator, timer and driver delay is assumed to be 0.2 µs.

| Load step | Target decoupling | Lowest supply dip | Steady drop afterwards |
|---|---|---|---|
| 5 mA | 10 µF | 0.10 V | 0.001 V |
| 50 mA | 10 µF | 0.10 V | 0.01 V |
| 500 mA | 10 µF | 0.18 V | 0.12 V |
| 500 mA | 1 µF | 0.49 V | 0.12 V |
| 1 A | 10 µF | 0.36 V | 0.24 V |

- Results at 1.8 V and 5 V are the same within 2 mV for the 500 mA step.
- **Supply noise:** 20 mV peak to peak at 300 kHz appears as about 70 µA of noise in range 1 without the filter, and 0.3 µA with it.
- At 1.8 V, the 0.24 V drop at 1 A is significant.

Reproduce with `ngspice -b sim/high_side.cir`; change the values on the `.param` line for other cases. Models are generic. Wiring inductance, amplifier offset, and noise from the ±12 V converter are not included.

## Bill of materials (draft)

Prices include 22 % VAT and come from a web search in December 2026. **Do not order yet**; part choices may change in Milestones 1 and 2.

| Part | Qty | Purpose | Price |
|---|---|---|---|
| [NUCLEO-G474RE](https://it.rs-online.com/web/p/strumenti-di-sviluppo-per-microcontrollori/1939786) | 1 | base board | €18.98 |
| INA128PA (RS 207-2388) | 1 | amplifier U1 | about €8.70 |
| [TC4427CPA](https://nl.rs-online.com/web/p/mosfet-drivers/8722449/) | 2 | gate drivers U2, U3 | about €2.40 (RS Netherlands) |
| [TMA 0512D](https://it.farnell.com/tracopower/tma-0512d/converter-dc-dc-12v-1w/dp/1007515) | 1 | ±12 V converter U4 | about €6 (old Farnell price) |
| LF33CV | 1 | 3.3 V regulator U5 | about €1 (RS UK) |
| [IRLZ44NPBF](https://it.rs-online.com/web/p/mosfet/5410086) | 5 | Q1 to Q5 | €6.55 |
| [0.1 Ω 3 W 1 %](https://it.rs-online.com/web/p/resistenze-a-foro-passante/1469511) | 1 | R4 | €2.97 |
| Resistors, 1 % metal film: 200 Ω, 22 Ω, 2.2 Ω, 1 kΩ, 2.2 kΩ, 6 × 100 kΩ, 8 × 10 kΩ | 19 | R1 to R3, R5 to R20 | about €8 (estimate) |
| Capacitors: 470 µF, 3 × 10 µF, 4 × 100 nF, 220 pF | 9 | filter and decoupling | about €4 (estimate) |
| 1N4007, 2 × BAT85, P6KE6.8A, 1.1 A PTC, 22 µH 2 A inductor | 6 | protection and filter | about €6 (estimate) |
| Perfboard, 100 × 100 mm | 1 | shield | about €5.40 |
| Header sockets, terminals, jumper, wire | | assembly | about €8 (estimate) |
| **Total** | | | **about €78** |

This is within the €80 limit (B2) with almost no margin. It excludes delivery, and full-pack purchases will raise it. Not every part has a confirmed RS Italia listing yet. Search results also disagree on the Nucleo's stock.

## Software

- **Firmware:** the ADC runs from hardware timers with DMA. Each sample carries its range, and samples taken during a range change are marked.
- **Transport:** the board's built-in ST-LINK serial port. Current, range and logic data need about 4 Mbit/s; ST specifies up to 16 Mbit/s for this ST-LINK generation.
- **PC software:** a documented protocol, Python library, command-line tool, phase reports and a simple live plot.
- **Calibration:** zero offset plus one known current per range. The reference is a basic multimeter and known resistors (B3).

## Milestones

| # | Work | Done when |
|---|---|---|
| 1 | **Nucleo only:** check pins, data rate and ADC noise | all pin functions work together; 100 kSPS for 10 minutes with no undetected loss (M3) |
| 2 | **Measurement on perfboard:** power path, amplifier, range switching | M1, M2 and M4 pass; noise from U4 and offset drift measured |
| 3 | **Complete shield:** target power, protection, USB-connected targets, logic inputs | S1 to S5, U1, L1 and L2 pass; recommended sources tested |
| 4 | **PC software:** library, phase reports, export, plot | P1 to P5 pass |
| 5 | **Build guide and outside test** | three outside people build it; first release |
| 6 | **Custom PCB option** | same circuit and firmware, files ready to order |

## Main risks

| Risk | Response |
|---|---|
| Offset drift: at up to about 2 µV/°C, a 20 °C change equals one 0.2 µA step | zero before each run and after warm-up; measure in Milestone 2 |
| The ±12 V converter adds noise | placed away from the shunts, with local capacitors; extra filtering if needed |
| Pin functions are not all usable together | checked first, before any soldering |
| USB power is too low for Wi-Fi peaks plus the meter (S2) | C1 covers short peaks; otherwise use an external source |
| Switching on a target with large capacitors looks like a short circuit | firmware starts in range 3 and ignores the first milliseconds |
| Leakage through MOSFETs, D1 or flux residue | estimated below 0.2 µA; board cleaning in the guide; measured in Milestone 2 |
| 45 shield components are too many for a weekend | tested in Milestone 5; simplify if builders struggle |

## Related work

[open-power-profiler](https://github.com/Guiimartinho/open-power-profiler) targets PPK2-class performance on a custom board, and [CurrentRanger](https://lowpowerlab.com/currentranger) is an established auto-ranging meter.

## License

Code is released under [MIT](../LICENSE). Hardware design files and documentation (`docs/`, `sim/`) are released under [CERN-OHL-P-2.0](../LICENSE-HARDWARE).
