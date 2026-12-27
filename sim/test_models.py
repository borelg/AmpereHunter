"""Compares the manufacturers' models with their datasheets.

Run: python3 sim/test_models.py      Before that: python3 sim/downloads.py      Requires: ngspice
"""
import os
import unittest

from spice import run

ROWS = []


def resistance(name, amps, temperature=25):
    """On-resistance in milliohm at gate voltages of 4.5, 2.5 and 1.8 V."""
    pins = "d g 0 t" if name == "FDS4465" else "d g 0"
    values = run(f"Vg g 0 -4.5\nVt t 0 {temperature}\nId d 0 {amps}\nX1 {pins} {name}",
                 "\n".join(f"alter Vg {-v}\nop\nlet r{int(v * 10)} = -v(d)/{amps}*1000\nprint r{int(v * 10)}"
                           for v in (4.5, 2.5, 1.8)), [name])
    return values["r45"], values["r25"], values["r18"]


class Mosfets(unittest.TestCase):
    def test_q1_between_typical_and_maximum(self):
        # onsemi FDS4465, Rev. 4: typical and maximum resistance at 25 degrees C
        for volts, value, typical, maximum in zip((4.5, 2.5, 1.8), resistance("FDS4465", 13.5),
                                                  (6.7, 8.0, 9.8), (8.5, 10.5, 14)):
            ROWS.append(f"| Q1 FDS4465, resistance at {volts} V | {value:.1f} mΩ | {typical} typical, {maximum} maximum |")
            self.assertGreater(value, .85 * typical)
            self.assertLess(value, maximum)

    def test_q1_body_diode(self):
        volts = run("Vt t 0 25\nI1 0 d 2.1\nX1 d 0 0 t FDS4465", "op\nlet vf = v(d)\nprint vf", ["FDS4465"])["vf"]
        ROWS.append(f"| Q1 body diode at 2.1 A | {volts:.2f} V | 0.6 typical, 1.2 maximum |")
        self.assertAlmostEqual(volts, .6, delta=.12)

    def test_q2_near_typical(self):
        values = resistance("DMP2035U", 4)
        for volts, value, typical in ((4.5, values[0], 23), (1.8, values[2], 41)):
            ROWS.append(f"| Q2 DMP2035U, resistance at {volts} V | {value:.1f} mΩ | {typical} typical |")
            self.assertAlmostEqual(value, typical, delta=.2 * typical)


class Comparator(unittest.TestCase):
    CIRCUIT = "Vcc vin 0 3.3\nR6 vin ref 1k\nR7 ref 0 100k\nX1 out ref vin 0 cmp TLV7021\nRp cmp p 50k\nVp p 0 3.3\nCp cmp 0 10p\n"

    def test_u2_threshold_and_hysteresis(self):
        v = run(self.CIRCUIT + "Vo out 0 PWL(0 3.3 1m 3.2 2m 3.3)",
                "tran 500n 2m\nmeas tran trip FIND v(out) WHEN v(cmp)=1.65 FALL=1\n"
                "meas tran release FIND v(out) WHEN v(cmp)=1.65 RISE=1", ["TLV7021"])
        drop, hysteresis = (3.3 - v["trip"]) * 1e3, (v["release"] - v["trip"]) * 1e3
        ROWS.append(f"| U2 trips at a voltage drop of | {drop:.1f} mV | 32.7 nominal, ±8 offset, up to 7 of hysteresis |")
        ROWS.append(f"| U2 TLV7021, hysteresis | {hysteresis:.1f} mV | 1.2 to 14 |")
        self.assertAlmostEqual(drop, 32.7, delta=15)
        self.assertTrue(1.2 < hysteresis < 14)

    def test_u2_delay(self):
        v = run(self.CIRCUIT + "Vo out 0 PWL(0 3.3 5u 3.3 5.001u 3.17)",
                "tran 1n 8u\nmeas tran low WHEN v(cmp)=1.65 FALL=1", ["TLV7021"])
        delay = (v["low"] - 5e-6) * 1e9
        ROWS.append(f"| U2 TLV7021, delay with 100 mV of overdrive | {delay:.0f} ns | 260 typical |")
        self.assertAlmostEqual(delay, 260, delta=80)


def tearDownModule():
    table = "\n".join(["| Manufacturers' models | Simulated | Datasheet |", "|---|---|---|"] + ROWS) + "\n"
    print(table)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
            out.write(table + "\n")


if __name__ == "__main__":
    unittest.main()
