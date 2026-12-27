"""Compares the simulations with the figures published in docs/autorange-design.md.

Run: python3 sim/test_published_figures.py      Requires: ngspice (about 20 s)
Limits come from docs/simulation-plan.md. If a test fails, correct the circuit or the
published figure, not the limit.
"""
import os
import sys
import unittest
from concurrent.futures import ProcessPoolExecutor
from statistics import median

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import autorange_error  # noqa: E402
from autorange_wakeup import lowest  # noqa: E402

# range: (test current, noise limit, published 95 % error over 10 ms and 100 ms), in uA
RANGES = {"L": (8, .10, .02, .004), "M": (5e3, 9, 1.5, .4), "H": (1e6, 160, 28, 7)}
# supply (V), step (A): published dip in mV, with U2 and 10 uF
DIPS = {(3.3, .05): 38, (3.3, .3): 65, (3.3, 1): 136, (3.3, 2): 232}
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

    def test_wake_up_dip(self):
        good = True
        for (volts, amps), published in DIPS.items():
            low, _ = lowest(volts, amps, 10e-6, 1e-6)
            dip = (volts - low) * 1e3
            self.assertAlmostEqual(dip, published, delta=.05 * published)
            if amps <= 1:
                good &= row(f"Dip at wake-up, {amps:g} A at {volts} V", dip, 200, "mV")
        low, _ = lowest(1.8, 1, 10e-6, 1e-6)
        good &= row("Dip at wake-up, 1 A at 1.8 V", (1.8 - low) * 1e3, 200, "mV")
        self.assertTrue(good, ROWS)


class FaultsAreCaught(unittest.TestCase):
    def test_without_the_comparator_the_dip_is_too_large(self):
        low, _ = lowest(3.3, .05, 10e-6, 150e-6)
        self.assertGreater(3.3 - low, .2)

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
