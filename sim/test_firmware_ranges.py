"""The firmware's own range logic, compiled for the PC, against random devices from the simulated circuit.

Run: python3 sim/test_firmware_ranges.py    Before that: python3 sim/downloads.py    Requires: gcc, ngspice, KiCad
Same figures and limits as T3, A1 and A2 in docs/simulation-plan.md. RUNS=200 tests more random devices.
"""
import ctypes
import os
import subprocess
import tempfile
import unittest
from concurrent.futures import ProcessPoolExecutor

import device
from autorange_error import FULL_SCALE, LSB, Meter, SimulatedBoard, Totals
from report import Table

RUNS = int(os.environ.get("RUNS", 24))
NAMES = "HML"
VALID, SETTLING, WAKE_UP, UNUSABLE = range(4)
SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "firmware", "src", "ranges.c")
TABLE = Table("Range logic of the firmware", f"The firmware's C code with {RUNS} random devices at 1.8, 3.3 and 5 V.")


class Calibration(ctypes.Structure):
    _fields_ = [("ohms", ctypes.c_int32 * 3), ("offset", ctypes.c_int32), ("leak", ctypes.c_int32)]


class Ranges(ctypes.Structure):
    _fields_ = [("now", ctypes.c_int), ("lowest", ctypes.c_int), ("locked", ctypes.c_bool),
                ("down", ctypes.c_int32 * 3), ("skip", ctypes.c_uint8), ("quiet", ctypes.c_uint8)]


class Conversion(ctypes.Structure):
    _fields_ = [("range", ctypes.c_uint8), ("status", ctypes.c_uint8)]


def compile_firmware():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "ranges.so")
        subprocess.run(["gcc", "-shared", "-fPIC", "-O1", "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined",
                        "-fsanitize-undefined-trap-on-error", "-o", path, SOURCE], check=True)
        library = ctypes.CDLL(path)
    library.ranges_conversion.restype = Conversion
    return library


FIRMWARE = compile_firmware()


class FirmwareMeter(Meter):
    """Looks like the bench program's Meter, but the firmware's code decides. As there, results arrive one
    conversion late."""

    def lock(self, name):
        cal = Calibration((ctypes.c_int32 * 3)(*(round(self.ohms[n] * 1e6) for n in NAMES)),
                          round(self.offset * 1e12), round(self.leak * 1e12))
        self.state, self.late = Ranges(), None
        FIRMWARE.ranges_start(ctypes.byref(self.state), ctypes.byref(cal), round(self.supply * 1e6),
                              NAMES.index(name or self.lowest), ctypes.c_bool(bool(name)))
        self.board.set_range("H")

    def sample(self):
        raw, micros = self.board.conversion()
        now = FIRMWARE.ranges_conversion(ctypes.byref(self.state), ctypes.c_bool(self.board.take_trip()))
        if self.late:
            FIRMWARE.ranges_result(ctypes.byref(self.state), ctypes.byref(self.late[0]), self.late[1])
        if NAMES[self.state.now] != self.board.range:
            self.board.set_range(NAMES[self.state.now])
        self.late = now, raw
        status = UNUSABLE if now.status == VALID and abs(raw * LSB) > .99 * FULL_SCALE else now.status
        return NAMES[now.range], raw, micros, {VALID: True, WAKE_UP: None}.get(status, False)


device.Meter = FirmwareMeter


def steady(seed, amps, calibrated, lowest):
    limit = (.10 if amps <= .05 else .15) * amps + 1.5e-6
    error, changes, _ = device.steady(amps, seconds=.2, seed=seed, calibrated=calibrated, lowest=lowest)
    return error / limit, changes


def phases(seed, amps, lowest, target):
    return [e / amps for e in device.phases(amps, count=3, seed=seed, calibrated=True, lowest=lowest, target=target)]


class RandomDevices(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pool = ProcessPoolExecutor()

    @classmethod
    def tearDownClass(cls):
        cls.pool.shutdown()

    def test_averages_and_steady_ranges(self):
        good = True
        for calibrated in (False, True):
            jobs = [self.pool.submit(steady, seed, amps, calibrated, lowest) for seed in range(RUNS)
                    for lowest in "LM" for amps in (1e-6, 1e-4, 2e-3, 2.5e-2, .05, .3, 2)]
            results = [job.result() for job in jobs]
            good &= TABLE.add(f"A1: error of averages, 1 µA to 2 A, share of the allowed error, "
                              f"{'calibrated' if calibrated else 'not calibrated'}", [r[0] for r in results], 100, "%", 100)
            good &= TABLE.add("T3: range changes at a steady current", [r[1] for r in results], 0, "")
        self.assertTrue(good, TABLE.rows)

    def test_short_phases(self):
        good = True
        for lowest in "ML":
            for target in (0, 2e-5, 1e-4):
                jobs = [self.pool.submit(phases, seed, amps, lowest, target)
                        for amps in (1e-3, 3e-3, 2e-2, .3) for seed in range(12)]
                limit = 15 if lowest == "M" and target < 1e-4 else None
                good &= TABLE.add(f"A2: phases of 1 ms from 1 mA, lowest range {lowest}, {target * 1e6:.0f} µF in the "
                                  "target", [e for job in jobs for e in job.result()], limit, "%", 100)
        self.assertTrue(good, TABLE.rows)


class Rules(unittest.TestCase):
    def meter(self, load, lock=None, lowest="M", **options):
        board = SimulatedBoard(load, **options)
        meter = FirmwareMeter(board)
        meter.lowest = lowest
        meter.lock(lock)
        return board, meter

    def run_until(self, board, meter, end):
        samples = []
        while board.time < end:
            samples.append(meter.sample())
        return samples

    def test_stops_at_medium_unless_fine_is_allowed(self):
        for lowest in "ML":
            board, meter = self.meter(lambda t: 8e-6, lowest=lowest)
            self.run_until(board, meter, .05)
            self.assertEqual(board.range, lowest)

    def test_a_locked_range_stays(self):
        for name, amps in ("H", 1e-6), ("M", 1e-6), ("M", .01), ("L", 1e-6):
            board, meter = self.meter(lambda t: amps, lock=name)
            self.run_until(board, meter, .05)
            self.assertEqual(board.range, name)

    def test_a_locked_range_gives_way_to_protect_the_target(self):
        board, meter = self.meter(lambda t: .3 if .05 < t < .06 else 1e-6, lock="L")
        samples = self.run_until(board, meter, .2)
        self.assertEqual(board.range, "H")
        self.assertEqual(sum(s[3] is None for s in samples), 1)

    def test_without_the_comparator_it_still_goes_up(self):
        board, meter = self.meter(lambda t: .2 if t > .05 else 1e-6, comparator=False)
        self.run_until(board, meter, .06)
        self.assertEqual(board.range, "H")

    def test_an_overload_is_marked(self):
        board, meter = self.meter(lambda t: 3.5)
        self.assertFalse(any(s[3] for s in self.run_until(board, meter, .05)[2:]))

    def test_no_supply_stays_in_the_high_range(self):
        board, meter = self.meter(lambda t: 0, supply=1e-6, comparator=False)
        self.run_until(board, meter, .05)
        self.assertIn(board.range, "HM")


def tearDownModule():
    TABLE.rows.sort()
    TABLE.show()


if __name__ == "__main__":
    unittest.main()
