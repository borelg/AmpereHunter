"""PC tests for autorange_bench.py.  Run: python3 bench/test_autorange_bench.py"""
import contextlib
import importlib.util
import io
import os
import sys
import tempfile
import time
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "sim")]
from autorange_bench import LSB, NOMINAL, Meter, Totals  # noqa: E402
from autorange_error import SimulatedBoard  # noqa: E402


def settle(board, samples=400):
    meter = Meter(board)
    meter.lock(None)
    for _ in range(samples):
        meter.sample()
    return meter


class RangeLogic(unittest.TestCase):
    def test_no_oscillation_with_worst_comparator_offset(self):
        for supply in (1.8, 3.3, 5.0):
            for error in (-8e-3, 0, 8e-3):
                for amps in (8e-6, 40e-6, 80e-6, 90e-6, 160e-6, 240e-6, 500e-6, 5e-3, 7e-3,
                             8e-3, 14e-3, 20e-3, 40e-3, 0.3):
                    board = SimulatedBoard(lambda t: amps, supply=supply, threshold_error=error)
                    settle(board)
                    before = board.switches
                    settled = settle(board, 0)
                    settled.board.switches = before = board.switches
                    for _ in range(600):
                        settled.sample()
                    self.assertLessEqual(board.switches - before, 2, (supply, error, amps))

    def test_wake_up_is_caught_from_sleep(self):
        board = SimulatedBoard(lambda t: 0.3 if t > 0.05 else 8e-6)
        meter = settle(board, 1000)
        self.assertEqual((board.range, meter.trips), ("H", 1))
        # One 4.2 us step at 0.3 A is already 126 mV here; sim/autorange_wakeup.py is finer.
        self.assertLess(board.volts - board.lowest, 0.2)

    def test_missing_comparator_still_reaches_high_range(self):
        board = SimulatedBoard(lambda t: 0.3 if t > 0.05 else 8e-6, comparator=False)
        self.assertEqual((settle(board, 1000).trips, board.range), (0, "H"))

    def test_locked_range_yields_to_protection(self):
        board = SimulatedBoard(lambda t: 0.3 if t > 0.02 else 8e-6)
        meter = Meter(board)
        meter.lock("L")
        for _ in range(600):
            meter.sample()
        self.assertEqual((board.range, meter.locked), ("H", "H"))

    def test_gaps_keep_their_time(self):
        totals = Totals()
        totals.add(0, "H", 100, 84, False)
        totals.add(0, "H", 200, 84, True)
        self.assertEqual(totals.buckets[0, "H"][:2], [200 * 168, 168])


class Hardware(unittest.TestCase):
    """Runs the MicroPython part with stand-ins for the pins, the sensor and the PIO."""

    def setUp(self):
        self.amps, test = 10e-6, self
        self.offset = 0.6e-6
        self.clock, self.pins, self.registers, self.program = 0, {}, {}, []

        class Pin:
            IN = OUT = PULL_UP = PULL_DOWN = 0

            def __new__(cls, number, *args, value=None):
                pin = test.pins.setdefault(number, object.__new__(cls))
                pin.level = 1 if value is None and number == 29 else value or 0
                return pin

            def value(self, level=None):
                if level is None:
                    return self.level
                self.level = level

        class I2C:
            def __init__(self, *args, **kw):
                pass

            def writeto_mem(self, address, register, data):
                test.registers[register] = int.from_bytes(data, "big")

            def readfrom_mem(self, address, register, size):
                test.clock += 100
                ohms = NOMINAL["H" if test.pins[15].level else "M" if test.pins[14].level else "L"]
                raw = round((test.amps * ohms * 1.02 + test.offset) / LSB) & 0xFFFFF
                value = {0x0B: 2, 0x04: raw << 4, 0x05: round(3.3 / 195.3125e-6) << 4,
                         0x3E: 0x5449, 0x3F: 0x2281}[register]
                return value.to_bytes(size, "big")

        class StateMachine:
            def __init__(self, *args, in_base, set_base):
                self.pin, self.fifo = set_base, []
                self.pin.level = 1

            def active(self, on):
                pass

            def exec(self, text):
                self.pin.level = {"set(pins, 0)": 0, "set(pins, 1)": 1}[text]

            def put(self, value):
                pass

            def rx_fifo(self):
                return len(self.fifo)

            def get(self):
                return self.fifo.pop()

        def asm_pio(**kw):
            return lambda function: function

        rp2 = types.SimpleNamespace(PIO=types.SimpleNamespace(OUT_HIGH=1), asm_pio=asm_pio,
                                    StateMachine=StateMachine)
        self.saved = {k: getattr(time, k) for k in ("sleep",)}
        time.sleep = lambda s: None
        time.sleep_ms = time.sleep_us = lambda t: None
        time.ticks_us = lambda: self.clock
        time.ticks_ms = lambda: self.clock // 1000
        time.ticks_diff = lambda a, b: a - b
        time.ticks_add = lambda a, b: a + b
        sys.modules["rp2"] = rp2
        sys.modules["machine"] = types.SimpleNamespace(I2C=I2C, Pin=Pin)
        spec = importlib.util.spec_from_file_location("on_board", HERE + "/autorange_bench.py")
        self.bench = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.bench)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.bench.CAL_FILE = os.path.join(folder.name, "cal.json")

    def tearDown(self):
        time.sleep = self.saved["sleep"]
        del sys.modules["rp2"], sys.modules["machine"]

    def run_quietly(self, function, *args):
        with contextlib.redirect_stdout(io.StringIO()) as text:
            function(*args)
        return text.getvalue()

    def test_full_session(self):
        b = self.bench
        text = self.run_quietly(b.check)
        self.assertIn("INA228 found", text)
        self.assertIn("3.300 V", text)
        self.assertIn("idle", text)
        self.assertEqual(self.registers[0x01], 0xA000 | 4 << 6)

        self.amps = 0
        self.run_quietly(b.zero, 0.2)
        self.assertAlmostEqual(b.meter.offset, self.offset, delta=LSB)
        self.assertEqual(self.pins[15].level, 1)

        self.amps = 100e-6                      # the stand-in resistors are 2 % high
        self.run_quietly(b.cal, "L", 100e-6, 0.2)
        self.assertAlmostEqual(b.meter.ohms["L"], NOMINAL["L"] * 1.02, delta=0.01 * NOMINAL["L"])
        b.auto()
        self.assertIn("Average 100.", self.run_quietly(b.measure, 0.5))
        self.assertEqual(b.meter.board.range, "L")
        self.assertEqual((self.pins[15].level, self.pins[14].level), (0, 0))

        self.assertIn("noise", self.run_quietly(b.noise, 0.2))
        self.assertGreater(len(self.run_quietly(b.log, 0.01).splitlines()), 10)

        # The comparator trips: the hardware sets Q1, the program must follow.
        self.pins[15].level = 1
        b.meter.board.sm.fifo.append(0)
        self.assertFalse(b.meter.sample()[3])
        self.assertEqual((b.meter.board.range, self.pins[14].level), ("H", 1))


if __name__ == "__main__":
    unittest.main()
