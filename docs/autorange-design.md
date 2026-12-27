# Auto-ranging front end: design and bench test

**Status:** design selected; bench test pending. Nothing has been built. Figures come from datasheets and simulation until the [bench test](#bench-test) confirms them. The [perfboard version](plan.md#perfboard-version) and the [PCB](../hardware/pcb/README.md) both use this circuit.

## Goal

Bring sleep-current detail close to the Nordic PPK2, while keeping one sensor chip and a circuit that can be soldered on perfboard.

| | Single range | **Auto-ranging** | PPK2 |
|---|---|---|---|
| Noise of one sample, sleep | 53 µA | **0.08 µA** | resolution 0.2 µA |
| Noise of one sample, up to about 30 mA | 53 µA | **7 µA** | resolution 0.5 to 50 µA |
| Noise of one sample, up to the maximum | 53 µA | **140 µA** | resolution 1 mA |
| Maximum current | 1 A | **2 A, peaks to about 2.5 A** | 1 A |
| Current samples | 10 kSPS | 10 kSPS | 100 kSPS |
| Voltage drop at 1 A | 0.15 V | 0.06 V | not compared |
| Parts on the shield, perfboard | 8 | 20 | ready-made |

PPK2 figures come from its [user guide](https://www.mouser.com/pdfDocs/Nordic_PPK2_UG.pdf). Noise and resolution are not the same measure, so the comparison is approximate.

**Not a goal:** the PPK2's 100 kSPS for current. It needs a different converter.

## Approach

| Option | Parts | Decision |
|---|---|---|
| **One INA228 across three resistors, two bypassed by MOSFETs** | 18 | **selected**: one sensor for all ranges |
| Supply disconnected in sleep, charge measured afterwards | about 11 | rejected: only averages in sleep; ripple and wake-up dip |
| Ideal-diode chip around a sleep resistor, two sensors | about 14 | rejected: needs 2.6 V, chip speed unknown |
| Three amplifiers into the RP2040's converter | about 14 | rejected: 100 kSPS, but hard to calibrate and PCB only |

The principle is that of [ina228-current-profiler](https://github.com/KooroshTorabi/ina228-current-profiler) (MIT), which has not been built yet either. This design differs in four ways:

- **RP2040** instead of a separate controller. Its programmable I/O reacts to a wake-up without waiting for software.
- **100 Ω instead of 1 kΩ** for sleep: ten times less voltage drop and faster settling. The noise is still well below 0.2 µA.
- **Q1 and Q2 are turned around**, so Q1's own body diode limits the wake-up dip. No separate diodes are needed.
- **The sensor's VBUS pin connects to the supply side.** On the target side, its input current would be counted as target current: about 3 µA at 3.3 V.

## Circuit

![Schematic](img/autorange-schematic.svg)

| Range | Q1 | Q2 | Resistance measured | Used for |
|---|---|---|---|---|
| L, sleep | off | off | R1 + R2 + R3 = 101.05 Ω | up to about 0.3 mA |
| M, medium | off | on | R1 + R2 + Q2 ≈ 1.08 Ω | about 0.2 to 30 mA |
| H, high | on | on | R1 + Q1 ≈ 0.06 Ω | up to 2 A, peaks to about 2.5 A |

The limits of L and M are for a 3.3 V supply. They scale with the supply voltage: about 0.18 mA and 16 mA at 1.8 V.

**Why 2 A:** R1 sets the maximum. The sensor reads up to 164 mV, which is about 1.5 A with R1 = 0.1 Ω and about 2.5 A with 0.05 Ω. The lower value also halves the voltage drop. It roughly doubles the noise of the high range; the other two ranges do not change. At 1.8 V, Q1 has more resistance, so readings end at about 2.3 A.

| Part | Value | Notes |
|---|---|---|
| A1 | RP2040-Zero | |
| U1 | INA228 module | its own shunt disconnected; VBUS joined to IN+ |
| U2 | TLV7021 comparator | SOT-23-5; open-drain output, about 0.3 µs |
| Q1 | FDS4465 P-MOSFET | SO-8; 8.5 mΩ at 4.5 V, 14 mΩ at 1.8 V |
| Q2 | DMP2035U P-MOSFET | SOT-23; about 23 to 41 mΩ |
| Q3, Q4 | 2N7000 (2N7002 on a PCB) | gate drivers |
| R1 | 0.05 Ω 1 %, 1 W or more | or two 0.1 Ω in parallel |
| R2 | 1 Ω 1 %, 0.5 W | |
| R3 | 100 Ω 1 %, low temperature coefficient | sets sleep accuracy |
| R4, R5, R8 | 10 kΩ | |
| R6, R7 | 1 kΩ, 100 kΩ, 1 % | wake-up threshold: 1 % of the supply |
| C1, C3 | 10 µF ceramic, 16 V or more | C1 on the target side, C3 on the supply side |
| C2 | 100 nF | next to U2 |
| F1 | 2.5 A resettable fuse | see [limits of the protection](plan.md#connecting-the-target) |
| D1 | P6KE6.8A | against reversed wires and excess voltage |
| R15 to R22 | 1 kΩ | in series with the logic inputs |
| R23 to R26 | 1 kΩ | in series with the digital outputs |

That is 12 parts beside the RP2040-Zero, connectors and 19 ordinary resistors. The PCB [differs slightly](../hardware/pcb/README.md#circuit), because it uses the bare sensor chip and adds noise filters. R9 to R14 exist only there.

**Pins:** GP26 SDA, GP27 SCL, GP28 ALERT, GP29 comparator, GP15 Q1, GP14 Q2, GP0 to GP7 logic inputs, GP8 to GP11 digital outputs. The rest are free. GP28 is for the [final firmware](../firmware/README.md); the bench program does not use it.

### Rules for wiring

1. **Q1 and Q2: drain to the supply side (A or B), source to OUT.** This is the reverse of a normal high-side switch. The other way round works in a static test, but leaves the target without protection when it wakes up.
2. **R4 to R7 and U2's supply connect to VIN, before R1.** Anything supplied from OUT is measured as target current.
3. **IN+ and IN− are separate thin wires**, from R1's supply-side leg and from the point where R3, Q1 and Q2 meet.
4. **Keep R1, Q1 and the wires between them short and thick.** Their resistance is part of the high range.
5. **Clean off flux** around R3 and OUT. Residue leaks at sleep currents.

## How ranges change

**Up, in hardware.** When the voltage across the resistors exceeds 1 % of the supply (33 mV at 3.3 V), U2 pulls GP29 low. The RP2040's programmable I/O turns on Q1 directly, going straight to the high range. Reaction time is about 1 µs.

**Down, in software.** The program steps down one range after 8 consecutive samples below half of the wake-up threshold in the lower range. This gap prevents oscillation, even with the comparator's worst-case 8 mV offset.

**Around a change,** the sample in progress and the next one are dropped. Their time is filled with the first valid reading that follows, so averages and charge have no gap.

**Safe defaults:** R8 holds the high range while the RP2040 starts. If U2 fails, the sensor still moves the circuit to the high range, later and with a larger dip.

## Simulated behaviour

**Target voltage at wake-up** from 8 µA at 3.3 V, with 10 µF on the target side (`python3 sim/test_circuit.py`, from the KiCad schematic with the manufacturers' models):

| Step to | Dip with U2 | Dip without U2 | Steady drop afterwards |
|---|---|---|---|
| 50 mA | 38 mV | 453 mV | 7 mV |
| 300 mA | 47 mV | 537 mV | 42 mV |
| 1 A | 139 mV | 662 mV | 139 mV |
| 2 A | 278 mV | 813 mV | 277 mV |

The figures include 0.05 Ω for the supply and 0.03 Ω for the fuse. With random parts, at 0 to 50 °C and 1.8 to 5 V, 95 % of simulated devices stay below 155 mV at 1 A and 313 mV at 2 A. A weak battery adds its own drop.

**Error**, not exceeded in 95 % of runs, with up to 10 °C of drift (`python3 sim/autorange_error.py`):

| Current | Range | Average over 10 ms | Average over 100 ms |
|---|---|---|---|
| 1 µA and 8 µA | L | 0.02 µA | 0.004 µA |
| 1 mA and 5 mA | M | 1.5 µA | 0.4 µA |
| 120 mA to 2 A | H | 28 µA | 7 µA |

In a 2 s cycle of sleep, sensor and radio bursts, sleep error was 0.05 µA and total charge error 0.01 %. **Calibration error comes on top and will dominate.** Leakage is not modelled. [Supply ripple](simulation-plan.md#results-of-stages-3-and-4) is simulated separately.

The error simulation runs the same range logic as the bench program.

## Known limits

- **MOSFET resistance is part of the measurement:** about 17 % of the high range and 3 % of the medium one. A 10 °C change shifts the high range by roughly 0.7 %. Q1 also changes with the supply voltage, so **calibrate at the voltage you will use**; between 4.5 and 1.8 V the high range could shift by about 9 %.
- **Short phases need the sleep range switched off.** In range L, the capacitors feed the target until the wake-up is noticed, so a 1 ms phase of 1 mA can read up to 85 % low with 20 µF in the target. With `auto('M')` the error stays below 8 %, and sleep averages are still accurate to about 0.12 µA with a clean supply. Use range L to see fine detail in sleep.
- **Sleep detail is smoothed.** R3 with C1 and the target's own capacitors gives a time constant of 1 ms for every 10 µF. No charge is lost.
- **About 0.2 ms around each range change is estimated,** not measured. Targets that jump between ranges thousands of times per second will show larger errors.
- **After a wake-up, currents of about 15 to 30 mA stay in the high range,** with 140 µA of noise instead of 7 µA.
- **No software power switch** for the target. Zeroing needs the target unplugged.

## Bench test

The bench test answers three questions before a PCB is ordered: is the noise as low as calculated, does the target survive waking up, and do the readings agree with a PPK2?

### Parts

**Build the [perfboard version](plan.md#perfboard-version).** R15 to R26 can wait. You also need:

- Load resistors: 330 kΩ, 22 kΩ, 15 kΩ, 6.8 kΩ, 3.3 kΩ, 330 Ω, 180 Ω, 100 Ω 0.5 W, 82 Ω 0.5 W, 10 Ω 5 W
- A second 3.3 V source for steps 10 to 12, when the PPK2 is used as a meter: a battery or a supply with a current limit
- A multimeter, a PPK2, and a target board that switches between sleep and radio. An oscilloscope is helpful but optional.

**Do not use a breadboard for the current path.** Its contacts can add tens of milliohms.

### Program

1. Install [MicroPython](https://micropython.org/download/RPI_PICO/) on the RP2040-Zero.
2. Copy [`bench/autorange_bench.py`](../bench/autorange_bench.py) to it, for example with Thonny.
3. In the REPL, type `from autorange_bench import *`.

It reads about 1,600 samples per second and skips up to one conversion in six, because MicroPython is slow (measured on an emulated RP2040). Averages stay correct, because the program measures the elapsed time. The [final firmware](../firmware/README.md) reads all of about 11,900 per second. The slower setting averages longer, so expect less than half the noise listed under [Goal](#goal). The gap around a range change is also longer, about 1 to 2 ms.

The range logic is tested on a PC, and the whole program on an emulated RP2040 (see the [simulation pipeline](simulation-plan.md)). **It has not run on real hardware yet.**

### Steps

Stop at the first step that fails. **Always connect the USB cable before the supply.**

| # | Do this | Expected | If not |
|---|---|---|---|
| 1 | Before wiring: measure the module between IN+ and IN− | above 10 kΩ | its own shunt is still connected |
| 2 | Before soldering Q1: multimeter in diode mode, red probe on drain, black on source | 0.4 to 0.7 V; open with the probes swapped | drain and source are confused: check the pinout |
| 3 | Everything wired, USB and supply disconnected: measure VIN to OUT | about 101 Ω | below 5 Ω: short, or a damaged MOSFET |
| 4 | USB on, then 3.3 V from the PPK2 in source mode on J1, no target. Run `check()` | INA228 found, 3.3 V, comparator idle, range H | wiring of U1 or U2 |
| 5 | `zero()` | offset within ±1 µV, plus noise; leakage below 100 nA | flux, C1, or VBUS on the target side |
| 6 | `lock('L')`, `noise()` with 330 kΩ as load | noise about 0.03 µA; pass below 0.1 µA | long IN+ and IN− wires, noisy supply |
| 7 | Calibrate: `cal('L', I)` with 22 kΩ, `cal('M', I)` with 330 Ω, `cal('H', I)` with 10 Ω | L within 2 % of 101.05 Ω, M within 5 % of 1.08 Ω, H within 25 % of 0.06 Ω | wrong resistor, or wiring in the current path |
| 8 | `auto()`, then `measure(5)` with 330 kΩ, 3.3 kΩ and 100 Ω, not used for calibration | within 2 % of the true current | repeat step 7 |
| 9 | Wake-up detector: with no load, `lock('L')`, connect the resistor, `check()`. Do this with 15 kΩ, then 6.8 kΩ. Repeat with `lock('M')` and 180 Ω, then 82 Ω | 15 kΩ and 180 Ω leave the range unchanged; 6.8 kΩ and 82 Ω move it to H | R6, R7, or U2's inputs swapped |
| 10 | Real target, `auto()`: sleep and radio for 10 minutes | no resets | see [Decision](#decision) |
| 11 | With an oscilloscope on OUT, same target | dip below 0.2 V | slow Q3, long wires, Q1's direction |
| 12 | Compare with the PPK2, see below | sleep within 5 % or 0.2 µA; radio within the PPK2's own tolerance | |

For steps 7 and 8, `I` is the true current in ampere: the voltage across the load resistor divided by its resistance, both measured with the multimeter. Example: 3.28 V across 22.05 kΩ gives `cal('L', 148.8e-6)`. **Remove the multimeter before running the command:** its own 10 MΩ draws 0.3 µA. The 10 Ω resistor gets hot, so keep that test short.

### Comparing with the PPK2

Put both instruments in series, so that they measure the same current at the same time:

```
supply → J1 VIN, this circuit, J1 VOUT → PPK2 VIN (ampere meter mode) → PPK2 VOUT → target
```

1. Join all grounds.
2. Let the target set a pin high while it is awake. Connect it to GP0 through 1 kΩ and to a PPK2 logic input.
3. Run `measure(60)`. It prints separate averages for GP0 low and high. **The sleep average reads too high if the target wakes up often:** the program assigns a sample of about 0.6 ms as a whole, so up to 0.6 ms of radio current can count as sleep. Compare the overall average instead, or use the final firmware.
4. Compare them with the PPK2's averages over the same phases.

If the two disagree by more than the PPK2's stated tolerance, trust neither until a resistor load shows which one is wrong.

### Decision

| Result | Next step |
|---|---|
| All steps pass | order the PCB |
| Noise or accuracy fails, ranges work | fix wiring or layout and repeat |
| The target resets when waking up | increase C1; if that fails, reconsider the design |
| Comparator or Q1 unusable at the target's voltage | raise the minimum supply voltage |

## To confirm during the bench test

- The FDS4465 and the DMP2035U at 1.8 V. The DMP2035U figures come from a distributor's page, not from the manufacturer's table.
- The TLV7021's maximum supply: 5.5 V or 6.5 V, depending on the source. Stay at 5 V or below.
- Availability in Italy of Q1, Q2 and U2. Not checked.
- The final firmware on real hardware, above all the sensor's ready signal (GP28).
