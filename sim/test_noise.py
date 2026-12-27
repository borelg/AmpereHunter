"""Noise, supply ripple and accuracy of the simulated circuit (N1 to N4, A1, A2).

Run: python3 sim/test_noise.py      Before that: python3 sim/downloads.py      Requires: ngspice, KiCad
Limits come from docs/simulation-plan.md. RUNS=200 in the environment tests more random devices.
"""
import math
import os
import random
import unittest
from concurrent.futures import ProcessPoolExecutor

import circuit
import device
import spice
from autorange_error import NOISE, SAMPLE
from report import Table

RUNS = int(os.environ.get("RUNS", 24))
VOLTS = (1.8, 3.3, 5)
MEASURED_SUPPLY = 1.13e-3      # V peak: 2.25 mV peak to peak, DPS-150 at 5 V and 2.5 A, measured by Elektor
FREQUENCIES = (10, 50, 100, 300, 1e3, 3e3, 1e4, 3e4, 1e5, 3e5, 1e6)
TABLE = Table("Noise and accuracy", f"{RUNS} random devices at 1.8, 3.3 and 5 V and 0, 25 and 50 °C. "
              "INA228 noise and drift come from its datasheet. Calibrated means: at 25 °C and at the voltage in use.")


def noise(seed, name):
    """Return the noise of one sample, in A."""
    parts = circuit.Parts(seed, supply=VOLTS[seed % 3], perfboard=bool(seed % 2))
    return math.hypot(circuit.noise(parts, name), NOISE) / circuit.ohms(parts, name)


def share_left(hertz, seconds):
    """Return how much of a ripple is left in an average, at the worst moment."""
    x = math.pi * hertz * seconds
    return 1 / x if x > math.pi / 2 else math.sin(x) / x


def allowed(volts, hertz, target, inductor=0.0):
    """Return the ripple in V peak that range M accepts: (1 s sleep average, 1 ms phase of 1 mA, no false wake-up)."""
    parts = circuit.Parts(supply=volts)
    sensor, comparator = circuit.ripple(parts, "M", hertz, target, inductor)
    amps = sensor / circuit.ohms(parts, "M")
    return (1.5e-6 / (amps * share_left(hertz, 1)), 150e-6 / (amps * share_left(hertz, 1e-3)),
            (volts / 101 - 8e-3) / comparator)


def average_error(seed, amps, calibrated, lowest, ripple=None, target=0.0, seconds=1):
    """Return the error as a share of the limit in requirement M1."""
    limit = (.10 if amps <= .05 else .15) * amps + 1.5e-6
    return device.steady(amps, seconds=seconds, seed=seed, calibrated=calibrated, lowest=lowest,
                         ripple=ripple, target=target)[0] / limit


def phase_errors(seed, amps, lowest, target):
    return [e / amps for e in device.phases(amps, count=3, seed=seed, calibrated=True, lowest=lowest, target=target)]


class Noise(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pool = ProcessPoolExecutor()

    @classmethod
    def tearDownClass(cls):
        cls.pool.shutdown()

    def all(self, function, *arguments, runs=RUNS):
        return list(self.pool.map(function, range(runs), *([a] * runs for a in arguments)))

    def test_n1_n2_n3_noise_per_sample(self):
        good = [TABLE.add(f"N{i}: noise per sample, range {name}, clean supply", self.all(noise, name), limit, "µA", 1e6)
                for i, (name, limit) in enumerate({"L": .10, "M": 9, "H": 160}.items(), 1)]
        self.assertTrue(all(good), TABLE.rows)

    def test_n4_supply_ripple(self):
        rows = ["", "**N4: supply ripple allowed in range M, in mV peak**, with 100 µF in the target:", "",
                "| Frequency | Sleep average over 1 s | 1 ms phase of 1 mA | No false wake-up at 1.8 V | Sleep average with a 10 µH filter |",
                "|---|---|---|---|---|"]
        normal = list(self.pool.map(allowed, [3.3] * 11, FREQUENCIES, [1e-4] * 11))
        low = list(self.pool.map(allowed, [1.8] * 11, FREQUENCIES, [1e-4] * 11))
        filtered = list(self.pool.map(allowed, [3.3] * 11, FREQUENCIES, [1e-4] * 11, [1e-5] * 11))
        for f, a, b, c in zip(FREQUENCIES, normal, low, filtered):
            cells = [f"{v * 1e3:.2g}" if v < .1 else "over 100" for v in (a[0], a[1], b[2], c[0])]
            rows.append(f"| {f:,.0f} Hz | {' | '.join(cells)} |")
        self.ripple_rows.extend(rows + [""])
        # A battery and the measured small supply must be good enough at every frequency
        self.assertGreater(min(min(a[0], a[2], b[0], b[2]) for a, b in zip(normal, low)), 2 * MEASURED_SUPPLY)

    ripple_rows = []

    def test_a1_average_current(self):
        good = True
        for calibrated in (False, True):
            jobs = [self.pool.submit(average_error, seed, amps, calibrated, lowest, seconds=.2)
                    for seed in range(RUNS) for lowest in "LM" for amps in (1e-6, 1e-4, 2e-3, 2.5e-2, .05, .3, 2)]
            good &= TABLE.add(f"A1: error of averages, 1 µA to 2 A, share of the allowed error, "
                              f"{'calibrated' if calibrated else 'not calibrated'}", [j.result() for j in jobs], 100, "%", 100)
        self.assertTrue(good, TABLE.rows)

    def test_a1_with_the_measured_supply(self):
        errors = self.all(average_error, 8e-6, True, "M", (MEASURED_SUPPLY, 100.5), 1e-4, runs=12)
        self.assertTrue(TABLE.add("A1: same, 8 µA, with ripple of a small supply and 100 µF in the target",
                                  errors, 100, "%", 100), TABLE.rows)

    def test_a2_short_phases(self):
        good = True
        for lowest in "ML":
            for target in (0, 2e-5, 1e-4):
                errors = [e for amps in (1e-3, 3e-3, 2e-2, .3) for r in self.all(phase_errors, amps, lowest, target, runs=12)
                          for e in r]
                limit = 15 if lowest == "M" and target < 1e-4 else None
                good &= TABLE.add(f"A2: phases of 1 ms from 1 mA, lowest range {lowest}, {target * 1e6:.0f} µF in the target",
                                  errors, limit, "%", 100)
        self.assertTrue(good, TABLE.rows)


class TheSimulatorItself(unittest.TestCase):
    def test_noise_of_a_resistor_and_a_capacitor(self):
        # By hand: sqrt(kT/C), whatever the resistance
        out = spice.run("V1 in 0 0 AC 1\nR1 in out 100\nC1 out 0 10u\n.temp 27",
                        "noise v(out) V1 dec 50 1 1meg\nsetplot noise1\nlet i=integ(onoise_spectrum^2)\n"
                        "let n=sqrt(i[length(i)-1])\nprint n")
        self.assertAlmostEqual(out["n"], math.sqrt(1.38e-23 * 300 / 10e-6), delta=.03 * out["n"])

    def test_sensor_noise_follows_the_datasheet(self):
        # INA228 table 8-2: 17.7 noise-free bits for 1024 averages of 84 us
        rng = random.Random(1)
        means = [sum(rng.gauss(0, NOISE) for _ in range(1024)) / 1024 for _ in range(200)]
        self.assertAlmostEqual(math.log2(327.68e-3 / 6.6 / (sum(m * m for m in means) / 200) ** .5), 17.7, delta=.2)

    def test_faults_are_caught(self):
        # Half a period is left over after 1 s, so the ripple cannot average out
        noisy = [average_error(seed, 8e-6, True, "M", ripple=(.1, 300.5), target=1e-4) for seed in range(6)]
        self.assertGreater(max(map(abs, noisy)), 1)
        parts = circuit.Parts()
        parts.resistor["R3"] = 10                       # 1 kohm instead of 100 ohm
        self.assertGreater(circuit.ohms(parts, "L") / 101.08 - 1, .1)
        self.assertGreater(2 * NOISE / circuit.ohms(circuit.Parts(), "L"), .10e-6)


def tearDownModule():
    TABLE.rows.sort()
    TABLE.rows.extend(Noise.ripple_rows)
    TABLE.show()


if __name__ == "__main__":
    unittest.main()
