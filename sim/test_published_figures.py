"""Compares the simulations with the figures published in docs/autorange-design.md.

Run: python3 sim/test_published_figures.py      (about 5 s, standard library only)
Limits come from docs/simulation-plan.md. If a test fails, correct the circuit or the
published figure, not the limit.
"""
import os
import re
import sys
import unittest
from concurrent.futures import ProcessPoolExecutor
from statistics import median

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import autorange_error  # noqa: E402

# range: (test current, noise limit, published 95 % error over 10 ms and 100 ms), in uA
RANGES = {"L": (8, .10, .02, .004), "M": (5e3, 9, 1.5, .4), "H": (1e6, 160, 28, 7)}
README = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "README.md")
RUNS = 60
ROWS = []


def row(name, value, limit, unit):
    ROWS.append(f"| {name} | {value:.3g} {unit} | {limit:.3g} {unit} | {'pass' if value <= limit else '**FAIL**'} |")
    return value <= limit


def steady(job):
    return autorange_error.steady(*job)


class Published(unittest.TestCase):
    def test_noise_and_error(self):
        good = True
        with ProcessPoolExecutor() as pool:
            for name, (amps, noise, short, long) in RANGES.items():
                for seconds, published in ((.01, short), (.1, long)):
                    runs = list(pool.map(steady, [(amps * 1e-6, seconds, seed) for seed in range(RUNS)]))
                    self.assertEqual({r[0] for r in runs}, {name})
                    if seconds == .1:
                        good &= row(f"Noise per sample, range {name}", median(r[1] for r in runs) * 1e6, noise, "µA")
                    error = sorted(r[2] for r in runs)[int(.95 * RUNS)] * 1e6
                    good &= row(f"Error over {seconds * 1e3:.0f} ms, range {name}", error, 1.2 * published, "µA")
        self.assertTrue(good, ROWS)

    def test_device_cycle(self):
        with ProcessPoolExecutor() as pool:
            runs = list(pool.map(autorange_error.one_run, range(RUNS)))
        sleep = sorted(abs(r[0]) for r in runs)[int(.95 * RUNS)] * 1e6
        total = sorted(abs(r[1]) for r in runs)[int(.95 * RUNS)] * 100
        good = row("Device cycle, sleep error", sleep, 1.2 * .05, "µA")
        good &= row("Device cycle, charge error", total, 1.2 * .014, "%")
        self.assertTrue(good, ROWS)


class Readme(unittest.TestCase):
    def test_table_agrees_with_the_calculation(self):
        with open(README, encoding="utf-8") as file:
            rows = re.findall(r"^\| (Fine|Medium|High), .*?\| ([\d.]+) µA \| ([\d.]+) µA \| ([\d.]+) µA", file.read(), re.M)
        self.assertEqual([r[0] for r in rows], ["Fine", "Medium", "High"])
        for (_, *shown), name in zip(rows, "LMH"):
            step, noise, error = map(float, shown)
            ohms = autorange_error.NOMINAL[name]
            self.assertAlmostEqual(step / (autorange_error.LSB / ohms * 1e6), 1, delta=.1)
            self.assertAlmostEqual(noise / (autorange_error.NOISE / ohms * 1e6), 1, delta=.1)
            self.assertEqual(error, RANGES[name][3])


class FaultsAreCaught(unittest.TestCase):
    def test_a_noisier_sensor_exceeds_the_limit(self):
        board = autorange_error.SimulatedBoard(lambda t: 8e-6, noise=2 * autorange_error.NOISE)
        meter, totals = autorange_error.Meter(board), autorange_error.Totals()
        meter.lock("L")
        for _ in range(2000):
            totals.add(0, *meter.sample())
        self.assertGreater(totals.spread(meter, "L") * 1e6, RANGES["L"][1])


def tearDownModule():
    table = "\n".join(["| Simulated figure | Result | Limit | |", "|---|---|---|---|"] + ROWS) + "\n"
    print(table)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
            out.write("## Simulated figures\n\nClean supply, parts as in their datasheets, simplified models.\n\n" + table)


if __name__ == "__main__":
    unittest.main()
