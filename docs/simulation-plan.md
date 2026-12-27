# Simulation pipeline: plan

**Status:** [stages 1 and 2](#stages) are done; stages 3 to 6 are not built yet. The pipeline checks the [auto-ranging circuit](autorange-design.md) without hardware. GitHub runs it on every change and shows the result in the pull request, readable on a phone.

## What it can and cannot prove

| Simulation can show | Only hardware can show |
|---|---|
| the circuit reaches its figures if the parts match their datasheets | the parts match their datasheets |
| how much each source of noise contributes | hum and interference picked up by real wires |
| worst cases of tolerance, temperature and supply voltage | solder faults, flux leakage, counterfeit parts |
| the program reacts correctly to the circuit | behaviour of the real USB port and PC |

**A pass means "worth building", not "guaranteed".** The [bench test](autorange-design.md#bench-test) stays mandatory before the PCB is ordered.

## First finding: supply ripple

The published noise figures assume a perfectly clean supply. A first calculation shows that this assumption matters more than anything in the circuit:

| Noise in the sleep range | Per sample |
|---|---|
| Resistors, thermal noise | 0.001 µA |
| INA228 sensor | 0.08 µA |
| **1 mV of supply ripple at 1 kHz** | **9.7 µA** |
| **1 mV of supply ripple at 50 Hz** | **3.0 µA** |

Ripple pushes current in and out of C1 through the sense resistors, and the sensor cannot tell it from target current. Averaging over whole ripple periods removes most of it, but single samples are affected. The larger C3 on the PCB does not help below about 1 kHz.

A battery should avoid most of this problem. A small switching supply may not. **The pipeline must answer how clean the supply has to be, and whether the circuit needs a filter.**

## Approach

| Option | Trade-off | Decision |
|---|---|---|
| **ngspice for the circuit, a sensor model in Python, an RP2040 emulator for the program** | free, runs on GitHub; needs work to connect the three | **proposed** |
| Extend the current Python scripts only | quick, but simulates our idea of the circuit, not the drawn one | rejected |
| LTspice or PSpice | good vendor models, but hard to automate or licensed | rejected |
| Wokwi | simulates the RP2040 well, but not analog noise | rejected |

```
KiCad schematic ──► ngspice ──► sensor model ──► range logic ──► report
 (same file as       voltages    INA228 noise,    the real         pass or fail
  the PCB)           and noise   84 µs samples    bench program    per figure
                        ▲                              │
                        └──────── range changes ───────┘
```

**The circuit comes from the KiCad schematic**, so an error in the drawing also appears in the simulation. The perfboard layout is compared with the same schematic.

## What is simulated

| Block | Model | Trust |
|---|---|---|
| Resistors, capacitors | value, tolerance, temperature, thermal noise, capacitor loss with voltage | high |
| Q1, Q2 | manufacturers' SPICE files, checked against datasheet values | good; Q1 at 1.8 V is near its maximum resistance, so pessimistic |
| U2 | TI's PSpice file, with typical values | good; offset and hysteresis limits must be added |
| INA228 | our own model; no SPICE file was found. Noise, offset, drift, averaging and step size from the datasheet | medium; the noise table covers averages up to 4 s |
| Supply | battery, laboratory supply, small switching supply | low: ripple values are assumptions, so a range is tested |
| Board | copper and wire resistance | medium; radio interference is not modelled |
| RP2040-Zero | [rp2040js](https://github.com/wokwi/rp2040js) emulator (MIT) running the real program | good for logic; program speed is optimistic, because delays of the flash memory are not modelled |

Manufacturers' files are downloaded during the run and not stored here, unless their license allows it.

## Pass or fail

Each figure is tested at 1.8, 3.3 and 5 V, at 0, 25 and 50 °C, and with random part tolerances. **The limit applies to 95 % of the runs, and the report also shows the worst one.**

| ID | Figure | Limit |
|---|---|---|
| N1 | Noise per sample, sleep range, clean supply | 0.10 µA (published: 0.08) |
| N2 | Same, medium range | 9 µA (published: 7) |
| N3 | Same, high range | 160 µA (published: 131) |
| N4 | Largest supply ripple that still meets requirement M1, from 10 Hz to 1 MHz | reported as a curve; must be met by at least two recommended sources |
| A1 | Average current of phases of 1 s or more (requirement M1) | 10 % up to 50 mA, 15 % up to 2 A, plus 1.5 µA |
| A2 | Average current of phases of 1 ms or more, from 1 mA (requirement M2) | 15 % |
| T1 | Voltage dip at wake-up, up to 1 A | 0.2 V |
| T2 | Voltage dip at wake-up, 2 A | reported; 0.23 V expected |
| T3 | Range changes under a steady load | none after settling |
| T4 | 2 A for 1 minute | every part within its rated power and temperature |
| F1 | Time from wake-up to Q1 being switched on | 2 µs plus the comparator's own delay |
| F2 | Samples lost or counted twice by the final firmware at 10 kSPS | none |

**The limits are fixed before the simulation runs.** If a figure fails, the circuit or the published figure changes, not the limit.

### Testing the simulator itself

A simulator that always passes is worthless, so each run also checks that:

- simple circuits match hand calculations, for example the thermal noise of one resistor;
- the sensor model reproduces the noise table in the datasheet;
- **deliberately broken circuits fail:** Q1 reversed, U2 missing, wrong R3, noisy supply.

## Stages

| # | Work | Done when |
|---|---|---|
| 1 | **Check the unknowns:** manufacturers' files in ngspice, the bench program in the emulator, a workflow running on GitHub | done, see below |
| 2 | **Automatic checks** of what exists: schematic, PCB, layout, range logic, current simulations | done |
| 3 | **Circuit:** simulation generated from the schematic; wake-up, stability, power, tolerances | T1 to T4 reported |
| 4 | **Noise and accuracy:** all sources together, supply ripple included | N1 to N4, A1 and A2 reported; **you decide whether to add a filter** |
| 5 | **Program in the loop:** the bench program controls the simulated circuit | F1 passes; the bench steps that need no PPK2 or oscilloscope are rehearsed |
| 6 | **Report** with one table and a few graphs in the pull request | readable on a phone |

Stage 4 comes before the program because its result can change the circuit.

**F2 needs the final firmware,** which does not exist yet. The same emulator then tests the final firmware as it is written.

### Results of stages 1 and 2

| Checked | Result |
|---|---|
| FDS4465, DMP2035U and TLV7021 models | run in ngspice and agree with the datasheets |
| Bench program on the emulated RP2040 | runs unchanged, in all three ranges |
| Comparator to Q1's gate signal | 0.02 µs; limit 2 µs |
| Schematic, PCB and perfboard | same circuit; 10 of 10 deliberate faults are caught |
| Published figures | reproduced, with a clean supply and simplified models |

The work also led to three corrections:

- **The emulator ran the programmable I/O on a separate clock.** Both now advance together. Without this, reaction times were meaningless.
- **The bench program skips about one conversion in ten,** because MicroPython is slow. Averages stay correct, because the program measures the elapsed time. The final firmware must not skip any.
- **The INA228 datasheet contradicts itself** on when the "conversion ready" flag clears. The bench program now sets the ALATCH bit, which works in both cases.

## Running it

```
python3 hardware/test_perfboard.py        # needs KiCad 7
python3 hardware/pcb/test_check.py        # needs KiCad 7
python3 bench/test_autorange_bench.py
python3 sim/test_published_figures.py     # needs ngspice
python3 sim/downloads.py                  # models and MicroPython, needed by the next two
python3 sim/test_models.py                # needs ngspice
cd sim/emulator && npm ci && npm test     # needs Node.js
```

- **On every push to a pull request:** a short version, aiming for less than 5 minutes.
- **Every night and on request:** the full set of tolerances. GitHub allows this only once the workflow is on the main branch, so after the pull request is merged.
- **Cost:** none. GitHub's standard machines are [free for public repositories](https://docs.github.com/en/billing/concepts/product-billing/github-actions).

## Main risks

| Risk | Response |
|---|---|
| A download disappears or changes | checksums stop the run; the last good copy is cached for a while |
| The emulator is inaccurate in another way | reaction times are checked against the RP2040 datasheet where they matter |
| The INA228 behaves worse than its datasheet | test several assumptions and publish how the result depends on them |
| Results look more certain than they are | every report names its assumptions; bench measurements later replace them |
