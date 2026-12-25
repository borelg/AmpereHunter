# Ampere Hunter v2: project plan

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
| Digital inputs | 8 | not planned for the first release |
| Source mode | 0.8 to 5 V, up to 1 A | later milestone |
| Automation | desktop app | documented protocol, Python library and CLI |

PPK2 figures come from the [product page](https://www.nordicsemi.com/Products/Development-hardware/Power-Profiler-Kit-2) and [user guide v1.0.1](https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/7735/PPK2_User_Guide.pdf). PPK2 resolution and v2 noise are different measures, so compare them only as orders of magnitude. The PPK2 is finer from 75 to 500 µA and from 7.4 to 50 mA.

**Not goals:** a custom PCB, calibrated-lab accuracy, mains or high-voltage measurement, reverse (charging) current.

## Why this microcontroller?

The STM32G431 contains the amplifiers, comparators and ADC that would otherwise be separate modules. This leaves 17 parts in total and keeps the full 100 kSPS.

| Option | Strength | Limitation | Decision |
|---|---|---|---|
| **STM32G431 board** | amplifiers, comparators and 4 MSPS ADC included | amplifier offset up to 3 mV, removed by zeroing | **selected** |
| ESP32-S3 + ADS1256 + comparator + USB isolator | lower noise, isolated | 29 parts, 30 kSPS | alternative if noise is too high |
| Raspberry Pi Pico | cheapest board | needs external amplifiers, comparators and a better ADC | rejected |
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

### Power and grounding

The board is powered by the PC's USB port and needs no isolator. USB noise mainly enters through the supply, which the board's regulator and the ADC's averaging reduce. Milestone 1 measures what remains.

The meter sits in the target's **negative** wire, so its ground is the target supply's negative terminal. This sets one rule:

> **The target may connect to ground only through the meter.** A USB or serial cable from the target to the same PC bypasses the shunts and makes the reading wrong. To debug while measuring, put a USB isolator in one of the two cables.

An earthed bench supply connected to an earthed PC is acceptable, because the supply's negative terminal is already the meter ground. Supplies with an earthed positive terminal must not be used.

If the meter is not powered, the target still runs through D1 with about 0.9 V less.

### Expected performance

The noise limits above assume the amplifier's noise density at 1 kHz (250 nV/√Hz, [STM32G431 datasheet](https://www.st.com/resource/en/datasheet/stm32g431c6.pdf)) across a 50 kHz bandwidth: about 70 µV RMS at the input. Real noise should be lower, because density falls with frequency. Offset drift with temperature is not yet quantified and is a Milestone 1 measurement.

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

All parts are through-hole. Prices are from RS Italia pages seen through a web search in December 2026, converted to include 22 % VAT. Confirm price and stock before ordering.

| Part | Qty | Purpose | Price |
|---|---|---|---|
| [NUCLEO-G431KB](https://it.rs-online.com/web/p/strumenti-di-sviluppo-per-microcontrollori/1962534) (RS 196-2534) | 1 | control, amplifiers, comparators, ADC, USB | €13.68 |
| [IRLZ44NPBF](https://it.rs-online.com/web/p/mosfet/5410086) (RS 541-0086) | 2 | range switches Q1, Q2 | €2.62 |
| [0.1 Ω 3 W 1 % resistor](https://it.rs-online.com/web/p/resistenze-a-foro-passante/1469511) (RS 146-9511) | 1 | high-range shunt R3 | €2.97 |
| [1N4007G diode](https://it.rs-online.com/web/p/diodi-schottky-e-rettificatori/7484975) (RS 748-4975) | 1 | clamp D1 | €8.10 (pack of 100) |
| [1 kΩ 0.6 W 1 % resistor](https://it.rs-online.com/web/p/resistenze-a-foro-passante/1251159) (RS 125-1159) | 1 | low-range shunt R1 | €2.02 (bag of 20) |
| 0.6 W 1 % resistors: 10 Ω, 3 × 10 kΩ, 4 × 100 kΩ, 3 × 1 MΩ | 11 | medium-range shunt R2, inputs, gates, divider | about €8 (estimate, 4 packs) |
| Perfboard, about 68 × 68 mm | 1 | assembly | €5.77 |
| Terminals and wire | | assembly | about €4 (estimate) |
| **Total, buying full packs** | | | **about €47** |

RS lists €12 delivery (plus VAT) on orders below €60, which brings a single order to about €62. The parts actually used in one unit are worth about €30.

**Stock warning:** the RS page reported no confirmed restock date for the NUCLEO-G431KB. The larger [NUCLEO-G474RE](https://it.rs-online.com/web/p/strumenti-di-sviluppo-per-microcontrollori/1939786) (€18.98) has the same analog features and is the fallback; its availability was also uncertain.

The PPK2 was listed by European distributors from about €94 to €141 including VAT.

Shunt tolerance is corrected by calibration, so stability with temperature matters more than initial accuracy.

## Software

- **Firmware:** ADC and amplifiers run from hardware timers with DMA, and every sample carries a range flag. Samples taken while the range changes are marked, never hidden.
- **Transport:** USB only, through the board's built-in ST-LINK serial port. The stream needs about 3 Mbit/s; ST specifies up to 16 Mbit/s for this ST-LINK generation.
- **Automation:** a versioned, documented protocol from day one, with a Python library and CLI for start, stop, trigger, markers, statistics and CSV export. This makes the device usable in CI.
- **Calibration:** zero offset plus one known current per range, stored on the device. The reference is a multimeter, because the PPK2's ±10 to 15 % accuracy cannot verify a 5 % target. The PPK2 is the reference for waveforms and charge over time.

## Milestones

Each milestone is one or more pull requests. Work stops for review if an exit criterion fails.

| # | Deliverable | Exit criterion |
|---|---|---|
| 1 | Analog bring-up: bare board, then resistors R1 to R6 and R9 to R11 | 100 kSPS for 10 min with no lost samples; input noise ≤ 70 µV RMS; offset drift measured |
| 2 | Range switch on perfboard, wiring guide | 1 µA to 500 mA step without resetting an ESP32 target; drop above 0.3 V for ≤ 2 µs |
| 3 | Auto-ranging firmware and calibration | ≤ 5 % error from 5 µA to 1 A and ≤ 200 nA below 5 µA, averaged over 100 ms, against a multimeter of 0.5 % accuracy or better |
| 4 | Protocol, Python library, CLI, live plot | scripted capture and charge report in a CI job |
| 5 | Build guide, enclosure, comparison with a PPK2 | an independent builder reproduces the device from the guide |
| 6 | Source mode using a programmable supply module | 0.8 to 5 V set from the PC |

## Main risks

| Risk | Response |
|---|---|
| Amplifier noise or drift is too high | average and re-zero before a run; if still too high, use the ADS1256 alternative |
| The target is grounded through another cable | clear warning in the guide; firmware flags readings below zero |
| Pin functions are not all usable together on the NUCLEO-32 board | verified first in Milestone 1, before any soldering |
| Hand wiring adds noise and resistance | sense wires soldered directly at the resistor leads, single ground point at R3 |
| Board availability | firmware kept portable to the NUCLEO-G474RE |

## Related work

[open-power-profiler](https://github.com/Guiimartinho/open-power-profiler) describes a PPK2-class design at 100 kSPS on a Raspberry Pi Pico 2, and [CurrentRanger](https://lowpowerlab.com/currentranger) is an established auto-ranging meter. Ampere Hunter focuses on a perfboard build with the fewest parts.

## License

Code is released under [MIT](../LICENSE). Hardware design files and documentation (`docs/`, `sim/`) are released under [CERN-OHL-P-2.0](../LICENSE-HARDWARE).

## Open decision

First release scope. Proposal: ampere meter mode only, with source mode in Milestone 6.
