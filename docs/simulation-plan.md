# Simulation pipeline: plan

**Status:** [stages 1 to 5](#stages) are done; stage 6 is not built yet. The pipeline checks the [auto-ranging circuit](autorange-design.md) without hardware. GitHub runs it on every change and shows the result in the pull request, readable on a phone.

## What it can and cannot prove

| Simulation can show | Only hardware can show |
|---|---|
| the circuit reaches its figures if the parts match their datasheets | the parts match their datasheets |
| how much each source of noise contributes | hum and interference picked up by real wires |
| worst cases of tolerance, temperature and supply voltage | solder faults, flux leakage, counterfeit parts |
| the program reacts correctly to the circuit | behaviour of the real USB port and PC |

**A pass means "worth building", not "guaranteed".** The [bench test](autorange-design.md#bench-test) stays mandatory before the PCB is ordered.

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
| U2 | TI's PSpice file, with datasheet limits for offset and hysteresis | good; the longest delay is an assumption |
| INA228 | our own model; no SPICE file was found. Noise, offset, drift, averaging and step size from the datasheet | medium; the noise table covers averages up to 4 s |
| Supply | ripple from 10 Hz to 1 MHz; one small supply as measured by a magazine | low: other supplies must be measured |
| Board | copper and wire resistance | medium; radio interference is not modelled |
| RP2040-Zero | [rp2040js](https://github.com/wokwi/rp2040js) emulator (MIT) running the real program | good for logic; program speed is optimistic, because delays of the flash memory are not modelled |

Manufacturers' files are downloaded during the run and not stored here, unless their license allows it.

## Pass or fail

Each figure is tested at 1.8, 3.3 and 5 V, at 0, 25 and 50 °C, and with random part tolerances. **The limit applies to 95 % of the runs, and the report also shows the worst one.**

| ID | Figure | Limit |
|---|---|---|
| N1 | Noise per sample, sleep range, clean supply | 0.10 µA (published: 0.08) |
| N2 | Same, medium range | 9 µA (published: 7) |
| N3 | Same, high range | 160 µA (published: 140) |
| N4 | Largest supply ripple that still meets requirement M1, from 10 Hz to 1 MHz | reported as a curve; must be met by at least two recommended sources |
| A1 | Average current of phases of 1 s or more (requirement M1) | 10 % up to 50 mA, 15 % up to 2 A, plus 1.5 µA |
| A2 | Average current of phases of 1 ms or more, from 1 mA (requirement M2) | 15 % |
| T1 | Voltage dip at wake-up, up to 1 A | 0.2 V |
| T2 | Voltage dip at wake-up, 2 A | reported |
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
| 3 | **Circuit:** simulation generated from the schematic; wake-up, stability, power, tolerances | done |
| 4 | **Noise and accuracy:** all sources together, supply ripple included | done; decisions below |
| 5 | **Program in the loop:** the final firmware controls the simulated circuit | done, see [results](#results-of-stage-5) |
| 6 | **Report** with one table and a few graphs in the pull request | readable on a phone |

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
- **The bench program skips up to one conversion in six,** because MicroPython is slow. Averages stay correct, because the program measures the elapsed time. The final firmware skips none.
- **The INA228 datasheet contradicts itself** on when the "conversion ready" flag clears. The bench program now sets the ALATCH bit, which works in both cases.
- **The final firmware showed more differences between the emulator and a real RP2040,** in the system timer, USB, I2C, programmable I/O and flash memory. They are corrected in `sim/emulator/repl.mjs`.

### Results of stages 3 and 4

Every figure is the value that 95 % of the random devices stay within.

| ID | Result | Limit | |
|---|---|---|---|
| N1 to N3, noise per sample | 0.080, 7.5 and 147 µA | 0.10, 9 and 160 µA | pass |
| A1, averages, calibrated | 25 % of the allowed error | 100 % | pass |
| A1, averages, not calibrated | 65 %; worst device 94 % | 100 % | pass |
| A2, 1 ms phases, without range L | 5 %; 7 % with 20 µF in the target | 15 % | pass |
| A2, same, 100 µF in the target | 16 % | 15 % | **just misses** |
| A2, 1 ms phases, with range L | 12 %; 84 % with 20 µF in the target | 15 % | **fails with target capacitors** |
| T1, dip at 1 A | 155 mV | 200 mV | pass |
| T2, dip at 2 A | 313 mV | none | reported |
| T3, range changes under steady load | none | none | pass |
| T4, R1 and Q1 at 2 A | 0.2 W; 8 °C warmer | 0.5 W; 25 °C | pass |

**N4, supply ripple allowed,** in mV peak, with 100 µF in the target and without range L:

| Frequency | Sleep average over 1 s | 1 ms phase of 1 mA | No false wake-up at 1.8 V |
|---|---|---|---|
| 50 Hz | 7 | 4 | over 100 |
| 300 Hz | 7 | 0.9 | 46 |
| 1 kHz | 9 | 0.9 | 18 |
| 3 kHz | 22 | 2 | 14 |
| 10 kHz | over 100 | 14 | 17 |
| 100 kHz and above | over 100 | over 100 | 19 |

What follows from this:

- **An input filter is not worth adding.** Ripple hurts below 3 kHz, where even a 10 µH inductor changes nothing. Above 10 kHz, where switching supplies ripple most, the circuit already copes.
- **A battery is the cleanest source. The DPS-150 looks good enough for averages:** [Elektor measured](https://www.elektormagazine.com/review/fnirsi-dps-150-portable-power-supply) about 2.3 mV peak to peak at 5 V and 2.5 A. Its behaviour at sleep currents is not known and must be measured.
- **Single samples in sleep still show ripple:** about 8 µA for every millivolt at 1 kHz.

### Results of stage 5

The [final firmware](../firmware/README.md), written with Zephyr, controls the simulated circuit on an emulated RP2040. F1 and F2 pass: Q1 follows the comparator within 0.02 µs, and none of 119,043 samples is lost in 10 s. The digital outputs pass too: every change during a capture is recorded within 0.01 ms, with no sample lost. All figures are in its [test results](../firmware/README.md#test-results).

The range logic is also compiled for the PC and tested with the random devices of stage 4:

| ID | Result | Limit | |
|---|---|---|---|
| A1, averages, calibrated | 25 % of the allowed error | 100 % | pass |
| A1, averages, not calibrated | 65 %; worst device 94 % | 100 % | pass |
| A2, 1 ms phases, default mode | 5 %; 7 % with 20 µF in the target | 15 % | pass |
| A2, same, 100 µF in the target | 16 % | 15 % | **just misses** |
| T3, range changes under steady load | none | none | pass |

- **By default, automatic ranges now stop at medium,** because of the A2 results above. The fine range is an option.
- **Phases need exact boundaries.** At first, sleep between bursts of 280 mA read 24 µA instead of 8 µA: the sample at the end of each burst was counted as sleep. Splitting that sample at the moment the logic input changes gives 8.1 µA. PC software must do the same.
- **Zero, calibration, range limits and averages are rehearsed** with a deliberately inaccurate device: 4.5 % error before calibration, about 0.1 % after.
- **Range L should be an option, not the default.** It is needed only to see fine detail in sleep.
- **The fuse has little margin at 2 A when hot.** It appears to hold only about 2.1 A at 50 °C; the current datasheet must confirm this.

**Assumptions:** 0.05 Ω in the supply and its wires, C1 (size 0805) loses up to half of its capacitance at 5 V, U2 can be twice as slow as typical, and the fuse is between 15 and 47 mΩ. Not modelled: radio interference, leakage, and heating of the parts by each other.

## Running it

```
python3 hardware/test_perfboard.py        # needs KiCad 7
python3 hardware/pcb/test_check.py        # needs KiCad 7
python3 bench/test_autorange_bench.py
python3 sim/test_published_figures.py
python3 sim/downloads.py                  # models and MicroPython, needed by everything below
python3 sim/test_models.py                # needs ngspice
python3 sim/test_circuit.py               # needs ngspice and KiCad 7
python3 sim/test_noise.py                 # needs ngspice and KiCad 7
cd sim/emulator && npm ci && npm test     # needs Node.js
npm run firmware                          # same folder; build the firmware first
```

- **On every push to a pull request,** unless only documentation changed.
- **More random devices:** set `RUNS=200` before the last two commands.
- **Cost:** none. GitHub's standard machines are [free for public repositories](https://docs.github.com/en/billing/concepts/product-billing/github-actions).

## Main risks

| Risk | Response |
|---|---|
| A download disappears or changes | checksums stop the run; the last good copy is cached for a while |
| The emulator is inaccurate in another way | reaction times are checked against the RP2040 datasheet where they matter |
| The INA228 behaves worse than its datasheet | test several assumptions and publish how the result depends on them |
| Results look more certain than they are | every report names its assumptions; bench measurements later replace them |
