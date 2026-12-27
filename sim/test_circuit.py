"""Simulates the circuit in the KiCad schematic: wake-up, stability and power (T1 to T4).

Run: python3 sim/test_circuit.py      Before that: python3 sim/downloads.py      Requires: ngspice, KiCad
Limits come from docs/simulation-plan.md. RUNS=200 in the environment tests more random devices.
"""
import os
import unittest
from concurrent.futures import ProcessPoolExecutor

import circuit
import device
from report import Table

RUNS = int(os.environ.get("RUNS", 36))
VOLTS = (1.8, 3.3, 5)
PUBLISHED = {.05: 38, .3: 47, 1: 139, 2: 278}          # mV at 3.3 V, docs/autorange-design.md
TABLE = Table("Circuit from the KiCad schematic",
              f"{RUNS} random devices at 1.8, 3.3 and 5 V and 0, 25 and 50 °C; every second one is the perfboard version. "
              "Dips include 0.05 Ω for the supply and 0.015 to 0.047 Ω for the fuse.")


def parts(seed, **override):
    if seed is None:
        return circuit.Parts(**override)
    return circuit.Parts(seed, supply=VOLTS[seed % 3], perfboard=bool(seed % 2), **override)


def dip(seed, amps, **override):
    """Return the lowest target voltage after a wake-up from 8 uA, in V below the supply."""
    device_parts = parts(seed, **override)
    low = circuit.simulate(device_parts, "tran 50n 400u 0 50n\nmeas tran low MIN v(out) from=20u to=399u",
                           load=f"Iload out 0 PWL(0 8u 20u 8u 21u {amps} 1 {amps})", qh="trip")["low"]
    return device_parts.supply - low


def off_drop(**override):
    """Return the drop at 1 A if nothing switches Q1 on: its body diode must carry the current."""
    out = circuit.simulate(circuit.Parts(missing=("U2",), **override), "op\nlet low=v(out)\nprint low", load="Iload out 0 1")
    return 3.3 - out["low"]


def power(seed):
    """Return the power of R1 and Q1 at 2 A, in W."""
    out = circuit.simulate(parts(seed), "op\nlet r=2*(v(vin)-v(a))\nlet q=2*(v(a)-v(out))\nprint r q",
                           load="Iload out 0 2", **circuit.GATES["H"])
    return out["r"], out["q"]


def changes(seed, amps):
    return device.steady(amps, seconds=.1, seed=seed)[1]


class Circuit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pool = ProcessPoolExecutor()

    @classmethod
    def tearDownClass(cls):
        cls.pool.shutdown()

    def all(self, function, *arguments):
        return list(self.pool.map(function, range(RUNS), *([a] * RUNS for a in arguments)))

    def test_t1_t2_dip_at_wake_up(self):
        good = [TABLE.add(f"T{2 if amps > 1 else 1}: dip at wake-up, {amps:g} A", self.all(dip, amps), limit, "mV", 1e3)
                for amps, limit in ((.05, 200), (.3, 200), (1, 200), (2, None))]
        self.assertTrue(all(good), TABLE.rows)

    def test_published_dips(self):
        for (amps, published), value in zip(PUBLISHED.items(), self.pool.map(dip, [None] * 4, PUBLISHED)):
            self.assertAlmostEqual(value * 1e3, published, delta=2 + .02 * published)

    def test_t3_no_range_changes_under_steady_load(self):
        # Close to every limit between ranges
        loads = (1e-4, 1.5e-4, 2.3e-4, 3.3e-4, 5e-4, 8e-3, 1.4e-2, 2.3e-2, 3e-2, 4.5e-2, .5)
        jobs = [self.pool.submit(changes, seed, amps) for seed in range(min(RUNS, 36)) for amps in loads]
        self.assertTrue(TABLE.add("T3: range changes under steady load", [j.result() for j in jobs], 0, ""), TABLE.rows)

    def test_t4_power_at_2_amps(self):
        r1, q1 = zip(*self.all(power))
        good = TABLE.add("T4: power in R1 at 2 A, rated 1 W", r1, .5, "W")
        # onsemi: 125 degrees C per watt on a minimum pad
        good &= TABLE.add("T4: Q1 warmer than its surroundings at 2 A", q1, 25, "°C", 125)
        self.assertTrue(good, TABLE.rows)

    def test_u2_failing_leaves_the_diode(self):
        self.assertLess(off_drop(), .8)

    def test_faults_are_caught(self):
        self.assertGreater(dip(None, .05, missing=("U2",)), .2)
        self.assertGreater(off_drop(reversed=True), 1)


def tearDownModule():
    TABLE.show()


if __name__ == "__main__":
    unittest.main()
