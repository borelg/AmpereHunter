# Ampere Hunter v2: project plan

> **On hold:** this plan predates the [product requirements](prd.md) and will be revised to match them. Do not buy parts from it yet.

**Status:** proposal. No v2 hardware has been built. Performance figures are design targets or simulation results until a milestone below confirms them.

## Goal

An open-source current profiler that approaches the Nordic Power Profiler Kit II (PPK2) and that anyone can build on perfboard from one microcontroller board and a few through-hole components. **No custom PCB.**

| | PPK2 | v2 target |
|---|---|---|
| Range | 200 nA to 1 A | 200 nA to 1 A |
| Sample rate | 100 kSPS | 100 kSPS |
| Ranging | automatic, 5 ranges | automatic, 3 ranges |
| Low currents | 0.2 µA resolution up to 50 µA; 0.5 µA up to 500 µA | ≤ 0.07 µA RMS noise up to 75 µA |
| Medium currents | 5 µA resolution up to 5 mA; 50 µA up to 50 mA | ≤ 7 µA RMS noise from 75 µA to 7.4 mA |
| High currents | 1000 µA resolution up to 1 A | ≤ 700 µA RMS noise from 7.4 mA to 1 A |
| Accuracy, average current | ±10 % up to 50 mA, ±15 % above | ≤ 5 % from 5 µA, after calibration |
| Measurement side | positive wire | **negative wire** |
| Digital inputs | 8, at 100 kSPS | 8, at 100 kSPS, aligned with the current samples |
| Logic levels | 1.65 to 5.5 V | 1.8 to 5 V, threshold follows the target voltage |
| Source mode, USB only | 0.8 to 5 V, current limited by the USB source | 1.8 to about 3.3 V, up to about 250 mA |
| Source mode, external supply | second USB port, up to 1 A | 1.8 to 5 V, up to 1 A with a 7.5 V supply |
| Automation | desktop app | documented protocol, Python library and CLI |

PPK2 figures come from the [product page](https://www.nordicsemi.com/Products/Development-hardware/Power-Profiler-Kit-2) and [user guide v1.0.1](https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/7735/PPK2_User_Guide.pdf). PPK2 resolution and v2 noise are different measures, so compare them only as orders of magnitude. The PPK2 is finer from 75 to 500 µA and from 7.4 to 50 mA.

**Not goals:** a custom PCB, calibrated-lab accuracy, mains or high-voltage measurement, reverse (charging) current.

## Why this board?

The NUCLEO-G474RE contains the amplifiers, comparators, ADCs, DAC and USB link that would otherwise be separate modules. Only the shunts, the switches and a power regulator remain outside it.

| Option | Strength | Limitation | Decision |
|---|---|---|---|
| **NUCLEO-G474RE** | most analog functions included, enough pins for 8 logic inputs | amplifier offset up to 3 mV, removed by zeroing | **selected** |
| B-G474E-DPOW1 | same chip plus an on-board power converter | the converter is a switching type, which adds ripple to microampere readings; no restock date at RS | rejected |
| NUCLEO-G431KB | smaller and cheaper | too few pins for the logic inputs | rejected |
| ESP32-S3 + ADS1256 + comparator + USB isolator | lower noise, isolated | more modules, 30 kSPS | alternative if noise is too high |
| HX711 | cheapest, low noise | 80 SPS maximum | keep as v1 |

## Architecture

![Schematic](img/schematic.svg)

The schematic is a proposal and has not been built. Net labels with the same name are connected.

- **Low range (Q1 and Q2 off):** current flows through R1, R2 and R3, up to about 75 µA.
- **Medium range (Q1 on):** Q1 bypasses R1. The meter reads R2 + R3 at PA7, up to about 7.4 mA.
- **High range (Q2 on):** Q2 bypasses R1 and R2. The meter reads R3 at PB0, up to 1 A. MOSFET resistance never affects the reading.
- **Wake-up protection:** when a shunt voltage passes 75 mV, an internal comparator turns both MOSFETs on through the timer's break input, without waiting for software. Firmware then selects the best range.
- **Bias:** R4 to R6 and R9 to R11 lift each input by about 33 mV, because the internal amplifiers cannot output close to 0 V. Zero calibration removes this offset.
- **Target voltage:** R12 and R13 measure the target supply, up to 5 V, so the meter can report energy as well as charge.

### Source mode

An LT3080 linear regulator powers the target. Its output follows the SET pin, which the microcontroller's DAC drives directly. The regulator's own 10 µA reference current through R14 adds 1.8 V, so the DAC covers 1.8 to 5.1 V. Firmware corrects the output using the measured target voltage.

- **Safe start:** Q3 holds the output at 0 V until firmware releases it. The same switch lets a test script power-cycle the target.
- **USB power (J1 to 5V):** up to about 3.3 V, because the regulator needs headroom. The board manual requires external power above 300 mA in total, so the target can draw about 250 mA. C1 covers short peaks.
- **External power (J1 to 7.5 V DC):** the full voltage range, up to 1 A. The regulator needs a heatsink: it dissipates up to 5.7 W at 1.8 V and 1 A.
- **Noise:** the regulator's 40 µV RMS output noise adds at most about 40 nA RMS in the low range. This is why a linear regulator is used instead of a switching one.
- **Ampere meter mode:** open J2 and connect an external supply between V+ and GND.

### Logic analyzer

Eight inputs are sampled at 100 kSPS on the same clock as the current, so digital events and current peaks line up. Each needs only a 10 kΩ protection resistor.

- **Targets from 1.8 V to 3.3 V:** the ADCs read each input and compare it with half the target voltage. No level shifter is needed.
- **Targets above 3.3 V:** the pins are read as 5 V tolerant digital inputs.
- **Accuracy note:** any current into the logic inputs does not return through the shunts. Disconnect unused logic wires for sub-microampere measurements.

### Power and grounding

The meter is powered by the PC's USB port and needs no isolator. USB noise mainly enters through the supply, which the board's regulator and the ADC's averaging reduce. Milestone 1 measures what remains.

The meter sits in the target's **negative** wire, so its ground is the target supply's negative terminal. This sets one rule:

> **The target may connect to ground only through the meter.** A USB or serial cable from the target to the same PC bypasses the shunts and makes the reading wrong. To debug while measuring, put a USB isolator in one of the two cables.

An earthed bench supply connected to an earthed PC is acceptable, because the supply's negative terminal is already the meter ground. Supplies with an earthed positive terminal must not be used.

In ampere meter mode, if the meter loses power, the target still runs through D1 with about 0.9 V less.

### Expected performance

The noise limits above assume the amplifier's noise density at 1 kHz (250 nV/√Hz, [STM32G474 datasheet](https://www.st.com/resource/en/datasheet/stm32g474cb.pdf)) across a 50 kHz bandwidth: about 70 µV RMS at the input. Real noise should be lower, because density falls with frequency. Offset drift with temperature is not yet quantified and is a Milestone 1 measurement.

In the low range, a target's own decoupling capacitor smooths the current seen by the meter: 1 µF with 1 kΩ gives a 1 ms time constant. Total charge is still correct.

### Range-switch simulation

A 3.3 V target steps from 1 µA to the current shown, with 1 µF of local decoupling. The comparator and timer delay is assumed to be 0.2 µs.

| Load step | Largest voltage drop at the target | Time above 0.15 V |
|---|---|---|
| 1 mA | 0.08 V | none |
| 50 mA | 0.10 V | none |
| 500 mA | 0.24 V | 0.7 µs |
| 1 A | 0.36 V | not separable from the steady drop |

At a steady 1 A the drop is about 0.2 V, using a deliberately pessimistic MOSFET model at 3.3 V gate drive. With only 0.1 µF of decoupling, the 500 mA step causes a 0.66 V drop.

Reproduce with `ngspice -b sim/range_switch.cir`; change `istep` for other loads. Models are generic and exclude wiring inductance.

## Bill of materials (draft)

33 components, all through-hole except the ready-made board. Prices are from RS Italia pages seen through a web search in December 2026, converted to include 22 % VAT. Confirm price and stock before ordering.

| Part | Qty | Purpose | Price |
|---|---|---|---|
| [NUCLEO-G474RE](https://it.rs-online.com/web/p/strumenti-di-sviluppo-per-microcontrollori/1939786) (RS 193-9786) | 1 | control, amplifiers, comparators, ADC, DAC, USB | €18.98 |
| [LT3080ET, TO-220](https://it.rs-online.com/web/p/regolatori-di-tensione-low-dropout/1646060/) (RS 164-6060) | 1 | target supply | €3.71 (listed per tube of 50; confirm single-unit price) |
| [IRLZ44NPBF](https://it.rs-online.com/web/p/mosfet/5410086) (RS 541-0086) | 3 | range switches Q1 and Q2, output switch Q3 | €3.93 |
| [0.1 Ω 3 W 1 % resistor](https://it.rs-online.com/web/p/resistenze-a-foro-passante/1469511) (RS 146-9511) | 1 | high-range shunt R3 | €2.97 |
| [1N4007G diode](https://it.rs-online.com/web/p/diodi-schottky-e-rettificatori/7484975) (RS 748-4975) | 1 | clamp D1 | €8.10 (pack of 100) |
| [1 kΩ 0.6 W 1 % resistor](https://it.rs-online.com/web/p/resistenze-a-foro-passante/1251159) (RS 125-1159) | 2 | R1, R16 | €2.02 (bag of 20) |
| 0.6 W 1 % resistors: 10 Ω, 11 × 10 kΩ, 5 × 100 kΩ, 180 kΩ, 3 × 1 MΩ | 21 | R2, inputs, gates, divider, source | about €10 (estimate) |
| Capacitors: 470 µF, 10 µF, 100 nF | 3 | source | about €4 (estimate) |
| Perfboard, 160 × 100 mm | 1 | assembly | €15.36 |
| Heatsink, terminals, pin headers, jumpers, wire | | assembly | about €10 (estimate) |
| **Total, buying full packs** | | | **about €79** |

The parts actually used in one unit are worth about €58. A 7.5 V supply of at least 1.5 A is extra and only needed above 3.3 V or 250 mA. RS lists €12 delivery (plus VAT) below €60, although another RS page states a €100 threshold.

**Stock warning:** RS pages gave conflicting availability for the NUCLEO-G474RE.

The PPK2 was listed by European distributors from about €94 to €141 including VAT.

Shunt tolerance is corrected by calibration, so stability with temperature matters more than initial accuracy.

## Software

- **Firmware:** ADC and amplifiers run from hardware timers with DMA, and every sample carries a range flag. Samples taken while the range changes are marked, never hidden.
- **Transport:** USB only, through the board's built-in ST-LINK serial port. Current, range and logic data need about 4 Mbit/s; ST specifies up to 16 Mbit/s for this ST-LINK generation.
- **Automation:** a versioned, documented protocol from day one, with a Python library and CLI for start, stop, trigger, markers, statistics and CSV export. This makes the device usable in CI.
- **Calibration:** zero offset plus one known current per range, stored on the device. The reference is a multimeter, because the PPK2's ±10 to 15 % accuracy cannot verify a 5 % target. The PPK2 is the reference for waveforms and charge over time.

## Milestones

Each milestone is one or more pull requests. Work stops for review if an exit criterion fails.

| # | Deliverable | Exit criterion |
|---|---|---|
| 1 | Analog bring-up: bare board, then resistors R1 to R6 and R9 to R11 | all pin functions confirmed; 100 kSPS for 10 min with no lost samples; input noise ≤ 70 µV RMS; offset drift measured |
| 2 | Range switch and source on perfboard, wiring guide | 1 µA to 500 mA step without resetting an ESP32 target; drop above 0.3 V for ≤ 2 µs; output within 2 % of the set voltage |
| 3 | Auto-ranging firmware and calibration | ≤ 5 % error from 5 µA to 1 A and ≤ 200 nA below 5 µA, averaged over 100 ms, against a multimeter of 0.5 % accuracy or better |
| 4 | Logic analyzer, protocol, Python library, CLI, live plot | 8 channels at 100 kSPS, aligned with current within 10 µs, at 1.8, 3.3 and 5 V; scripted capture and charge report in a CI job |
| 5 | Build guide, enclosure, comparison with a PPK2 | an independent builder reproduces the device from the guide |

## Main risks

| Risk | Response |
|---|---|
| Amplifier noise or drift is too high | average and re-zero before a run; if still too high, use the ADS1256 alternative |
| The target is grounded through another cable | clear warning in the guide; firmware flags readings below zero |
| Pin functions are not all usable together | verified first in Milestone 1, before any soldering |
| Regulator overshoot or slow recovery on load steps | not simulated yet; tested in Milestone 2 with C3 adjusted if needed |
| Hand wiring adds noise and resistance | sense wires soldered directly at the resistor leads, single ground point at R3 |
| Board availability | the board is also sold by other distributors |

## Related work

[open-power-profiler](https://github.com/Guiimartinho/open-power-profiler) describes a PPK2-class design at 100 kSPS on a Raspberry Pi Pico 2, and [CurrentRanger](https://lowpowerlab.com/currentranger) is an established auto-ranging meter. ST's [STLINK-V3PWR](https://www.st.com/en/development-tools/stlink-v3pwr.html) is a finished commercial instrument (up to 500 mA, 1.6 to 3.6 V). Ampere Hunter focuses on a perfboard build with the fewest parts.

## License

Code is released under [MIT](../LICENSE). Hardware design files and documentation (`docs/`, `sim/`) are released under [CERN-OHL-P-2.0](../LICENSE-HARDWARE).
