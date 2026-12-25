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

```
 supply + ── IN ──┬──[ 50 Ω ]──┬── MID ──[ 0.05 Ω ]── OUT ── target +
                  ├──►|────────┤                       │
                  │  1N4007    │                       └── meter ground
                  └─ MOSFET ───┘
                      ▲ gate
        LM393 comparator (fast on) + ESP32-S3 (hold / off)

 IN, MID, OUT ──► ADS1256 ──SPI──► ESP32-S3 ──► isolated USB or Wi-Fi ──► PC
```

- **Low range (MOSFET off):** measured across both shunts, up to about 1.2 mA.
- **High range (MOSFET on):** measured across the 0.05 Ω shunt only, up to 1 A. MOSFET resistance therefore does not affect the reading.
- **Wake-up protection:** the diode carries a sudden load immediately, the comparator turns the MOSFET on within microseconds, and firmware then holds it on. Firmware alone decides when to return to the low range.
- **Floating meter:** the meter ground is the OUT node, so the ADC inputs stay near its ground at any target voltage. The meter must therefore be isolated from the PC, through a USB isolator or by using a battery and Wi-Fi. **A direct USB connection can short the shunt or the target supply.**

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

Reproduce the selected case with `ngspice -b sim/range_switch.cir`. Models are generic and exclude wiring inductance.

## Bill of materials (draft)

| Part | Purpose |
|---|---|
| ESP32-S3 development board with native USB | control and streaming |
| ADS1256 module (5 V supply, 2.5 V reference) | measurement |
| LM393 comparator, module or DIP | fast range switching |
| Logic-level N-MOSFET, TO-220 (e.g. IRLZ44N) | low-range bypass |
| ADuM3160 USB isolator module | isolation from the PC |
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
| 1 | ADC bring-up: ESP32-S3 + ADS1256, inputs shorted | 30 kSPS for 10 min with no lost samples; noise ≤ 3 µV RMS |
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

## Open decisions

1. **License.** The repository has none, so others cannot legally reuse the design. Proposal: MIT for code, CERN-OHL-P-2.0 for hardware.
2. **First release scope.** Proposal: ampere meter mode only, with source mode in Milestone 6.
