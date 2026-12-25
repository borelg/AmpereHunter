# Ampere Hunter v2: project plan

**Status:** proposal. No v2 hardware has been built. Performance figures are design targets or simulation results until a milestone below confirms them.

## Goal

An open-source current profiler that approaches the Nordic Power Profiler Kit II (PPK2) and that anyone can build from ready-made modules, a few common components and hand-soldered wires. **No custom PCB.**

| | PPK2 ([Nordic](https://www.nordicsemi.com/Products/Development-hardware/Power-Profiler-Kit-2)) | v1 (today) | v2 target |
|---|---|---|---|
| Range | 200 nA to 1 A | up to ±80 mA | 200 nA to 1 A |
| Sample rate | 100 kSPS | about 10 SPS | 30 kSPS |
| Ranging | automatic | single range | automatic, 2 ranges |
| Ampere meter mode | yes | yes | yes |
| Source mode | 0.8 to 5 V | no | later milestone |
| Automation | desktop app | raw text stream | documented protocol, Python library and CLI |

The sample rate is the main gap. At 30 kSPS the device resolves events of roughly 100 µs and longer. It will not show the shape of shorter pulses.

**Not goals:** a custom PCB, calibrated-lab accuracy, mains or high-voltage measurement, reverse (charging) current.

## Why not extend the HX711?

The HX711 has excellent resolution but samples at 10 or 80 SPS, so it misses the short radio and wake-up bursts that dominate many IoT energy budgets. It remains a good choice for slow averages, and v1 stays in the repository.

| Option | Strength | Limitation | Decision |
|---|---|---|---|
| HX711 | cheapest, low noise | 80 SPS maximum | keep as v1 |
| INA228 | simple, high-side capable | I²C limits throughput; 10.4 noise-free bits at its fastest setting | fallback |
| **ADS1256** | 24-bit, 30 kSPS, built-in gain up to 64, SPI | needs careful grounding | **selected** |
| AD7606 | 200 kSPS | 16-bit at ±5 V, so it needs a precision amplifier | possible fast version |

## Architecture

![Schematic](img/schematic.svg)

The schematic is a proposal and has not been built. Net labels with the same name are connected.

- **Low range (MOSFET off):** measured across both shunts, up to about 1.2 mA.
- **High range (MOSFET on):** measured across the 0.05 Ω shunt only, up to 1 A. MOSFET resistance therefore does not affect the reading.
- **Wake-up protection:** the diode carries a sudden load immediately, comparator U1A turns the MOSFET on within microseconds, and firmware then keeps it on through U1B (HOLD). WAKE tells the firmware that a switch has happened. Releasing HOLD returns to the low range.
- **Fail-safe:** at power-up the default is the high range, so the target is always powered. If the firmware stops, U1A still protects the target.
- **Floating meter:** the meter ground is the OUT node, so the ADC inputs stay near its ground at any target voltage. The meter must therefore be isolated from the PC, through a USB isolator or by using a battery and Wi-Fi. **A direct USB connection can short the shunt or the target supply.** Because of this ground choice, the meter cannot read the target voltage; the user enters it for energy calculations.

### Power

The meter is powered from the PC through the USB isolator module, which provides an isolated 5 V supply. The target keeps its own supply, so its current is never drawn through the meter's USB port.

USB power adds noise. Each path has a specific countermeasure:

| Noise path | Countermeasure |
|---|---|
| Ground loop through the PC | removed by the isolator |
| Ripple from the isolated converter (tens of kHz and above) | L1/C3 filter (about 1.6 kHz corner), ADC digital filter |
| Current coupled through the converter's isolation capacitance | input filter, decoupling on the target, averaging over whole mains cycles |
| Radio bursts from the ESP32 | radio off in USB mode |

The third path matters most in the low range. With an assumed 60 pF of isolation capacitance and an ungrounded laptop charger floating at 115 V AC, about 2 µA RMS of 50 Hz current can flow through the shunt. It averages to zero over 20 ms but is visible in raw samples. Grounding the target supply's negative terminal to the PC's earth reduces it.

A power bank with Wi-Fi is the low-noise alternative and the reference for judging USB noise. Milestone 1 compares both.

Take the 5 V for the ADC from the isolator, not from the ESP32 board's 5V pin: many boards have a series diode that lowers it below the 4.75 V the ADS1256 needs.

### Expected performance

Using about 1.74 µV RMS ADC noise at 30 kSPS and gain 64 (ADS1256 datasheet; to be confirmed on real modules):

| | Low range | High range |
|---|---|---|
| Shunt | 50 Ω | 0.05 Ω |
| Noise at 30 kSPS | about 35 nA RMS | about 35 µA RMS |
| Noise averaged to 1 kSPS (white noise) | about 6 nA RMS | about 6 µA RMS |
| Error per 1 µV of residual offset | 20 nA | 20 µA |
| Shunt voltage at top of range | 60 mV | 50 mV, plus MOSFET and wiring |

The weakest region is just above the switch point: at 1.2 mA, single-sample noise is about 3 % RMS. If averaging is not enough there, we add a middle shunt.

### Range-switch simulation

A 3.3 V target steps from 1 µA to 500 mA with 1 µF of local decoupling:

| Circuit | Lowest target voltage | Result |
|---|---|---|
| 50 Ω shunt only | collapses | unusable |
| Shunt + diode | 2.42 V, sustained | target likely resets |
| **Shunt + diode + comparator + MOSFET** | **2.50 V for about 3 µs**, then 3.25 V | viable |

With 10 µF of decoupling, the lowest voltage in the selected circuit rises to 3.11 V. The clamp must be a silicon diode: in simulation, a Schottky diode added 0.5 to 2.7 % error in the low range, against less than 0.01 % for the 1N4007 model.

The simulation also covers the return to the low range, where 1 µA reads correctly again. Reproduce the selected case with `ngspice -b sim/range_switch.cir`. Models are generic and exclude wiring inductance.

## Bill of materials (draft)

| Part | Purpose |
|---|---|
| ESP32-S3 development board with native USB | control and streaming |
| ADS1256 module (5 V supply, 2.5 V reference) | measurement |
| LM393 dual comparator, DIP-8 | fast range switching |
| Logic-level N-MOSFET, TO-220 (e.g. IRLZ44N) | low-range bypass |
| ADuM3160 USB isolator module with isolated 5 V output | isolation and power from the PC |
| 100 µH inductor (≥ 200 mA), 100 µF and 100 nF capacitors | ADC supply filter |
| 50 Ω 0.1 % resistor (or 2 × 100 Ω in parallel) | low-range shunt |
| 0.05 Ω 1 % resistor, 1 W or more | high-range shunt |
| 1N4007, 2 × 1N4148, assorted resistors and capacitors | clamp, gate hold, filtering |

Avoid MOSFET modules with an optocoupler: they switch too slowly. Parts are final only after Milestone 1.

## Software

- **Firmware:** interrupt-driven ADC reads, buffered streaming, and a range flag on every sample. Samples taken while the range changes are marked, never hidden.
- **Transport:** USB is primary. Wi-Fi is the cable-free option. Bluetooth LE is limited to decimated data and is not planned for the first release.
- **Automation:** a versioned, documented protocol from day one, with a Python library and CLI for start, stop, trigger, markers, statistics and CSV export. This makes the device usable in CI.
- **Calibration:** zero offset plus one known current per range, stored on the device.

## Milestones

Each milestone is one or more pull requests. Work stops for review if an exit criterion fails.

| # | Deliverable | Exit criterion |
|---|---|---|
| 1 | ADC bring-up: ESP32-S3 + ADS1256, inputs shorted | 30 kSPS for 10 min with no lost samples; noise ≤ 3 µV RMS on USB power, compared with a power bank |
| 2 | Analog front end on perfboard, wiring guide | 1 µA to 500 mA step without resetting an ESP32 target; time above 100 mV drop ≤ 10 µs |
| 3 | Auto-ranging firmware and calibration | ≤ 2 % error from 10 µA to 1 A and ≤ 200 nA below 10 µA, averaged over 100 ms, against a reference meter |
| 4 | Protocol, Python library, CLI, live plot | scripted capture and charge report in a CI job |
| 5 | Build guide, enclosure, comparison with a PPK2 | an independent builder reproduces the device from the guide |
| 6 | Source mode using a programmable supply module | 0.8 to 5 V set from the PC |

## Main risks

| Risk | Response |
|---|---|
| Module quality varies, including cloned ADCs | Milestone 1 doubles as an acceptance test for buyers |
| The ADC changes input on a range switch and loses some samples | flag the gap and measure it; if significant, add a second ADS1256 so both ranges are sampled continuously |
| Hand wiring adds noise and resistance | four-wire shunt connections, short twisted leads, documented layout |
| The isolator module cannot power the ESP32-S3 with Wi-Fi on | disable Wi-Fi in USB mode; use a battery in Wi-Fi mode |
| Offset drift dominates at nanoamp level | zero calibration before a run, thermal shielding of the shunts |

## Related work

[open-power-profiler](https://github.com/Guiimartinho/open-power-profiler) describes a PPK2-class design at 100 kSPS on a Raspberry Pi Pico 2, and [CurrentRanger](https://lowpowerlab.com/currentranger) is an established auto-ranging meter. Ampere Hunter focuses on a build that needs only modules and hand wiring.

## License

Code is released under [MIT](../LICENSE). Hardware design files and documentation (`docs/`, `sim/`) are released under [CERN-OHL-P-2.0](../LICENSE-HARDWARE).

## Open decision

First release scope. Proposal: ampere meter mode only, with source mode in Milestone 6.
