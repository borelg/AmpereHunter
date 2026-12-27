"""Runs the bench program's range logic against a simulated circuit.

Run: python3 sim/autorange_error.py       (about 30 s, standard library only)
Not modelled: 1/f noise, leakage, calibration error, supply ripple, gate-charge spikes.
"""
import math
import os
import random
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bench"))
from autorange_bench import FULL_SCALE, LSB, NOMINAL, THRESHOLD, Meter, Totals  # noqa: E402

NOISE = 327.68e-3 / 2**12.6 / 6.6     # V RMS at 84 us, from the datasheet's noise-free bits
SAMPLE = 84e-6                        # s
STEPS = 20                            # simulation steps per sample


class SimulatedBoard:
    """Resistors, target capacitor, clamp diode, comparator and sensor."""

    def __init__(self, load, supply=3.3, cap=10e-6, comparator=True, threshold_error=0.0,
                 noise=NOISE, drift=0.0, seed=1):
        self.load, self.volts, self.cap = load, supply, cap
        self.trip_at = supply * THRESHOLD + threshold_error if comparator else math.inf
        self.noise, self.drift = noise, drift
        self.rng = random.Random(seed)
        self.range, self.tripped, self.time = "H", False, 0.0
        self.drop, self.lowest, self.true_charge = 0.0, supply, 0.0
        self.switches = 0

    def supply(self):
        return self.volts

    def set_range(self, name):
        self.switches += name != self.range
        self.range = name

    def take_trip(self):
        was, self.tripped = self.tripped, False
        return was

    def conversion(self):
        dt, seen = SAMPLE / STEPS, 0.0
        for _ in range(STEPS):
            amps, ohms = self.load(self.time), NOMINAL[self.range]
            final = amps * ohms
            self.drop = final + (self.drop - final) * math.exp(-dt / (ohms * self.cap))
            self.drop = min(self.drop, 0.7 + 0.05 * amps)       # Q1's body diode
            self.lowest = min(self.lowest, self.volts - self.drop)
            if self.range != "H" and self.drop > self.trip_at:
                self.range, self.tripped = "H", True
                self.switches += 1
            seen += self.drop / STEPS
            self.true_charge += amps * dt
            self.time += dt
        value = seen + self.drift + self.rng.gauss(0, self.noise)
        value = max(-FULL_SCALE, min(FULL_SCALE, value))
        return round(value / LSB), round(SAMPLE * 1e6)


def device(period=2.0):
    """8 uA sleep; 25 mA for 40 ms; 60 mA with 120 mA bursts for 140 ms."""
    def load(t):
        t %= period
        if 0.5 <= t < 0.54:
            return 25e-3
        if 0.54 <= t < 0.68:
            return 120e-3 if (t * 1000) % 10 < 4 else 60e-3
        return 8e-6
    return load


def one_run(seed):
    drift = random.Random(seed).uniform(-1, 1) * 10e-9 * 10     # 10 C since zeroing
    board = SimulatedBoard(device(), drift=drift, seed=seed)
    meter, totals, sleep_true, sleep_time = Meter(board), Totals(), 8e-6, 0
    meter.lock(None)
    while board.time < 2.0:
        before = board.time
        name, raw, micros, valid = meter.sample()
        asleep = not 0.4999 < before < 0.70
        totals.add(int(not asleep), name, raw, micros, valid)
    return (totals.average(meter, 0) - sleep_true,
            totals.average(meter) / (board.true_charge / board.time) - 1,
            meter.trips, board.switches, board.volts - board.lowest)


def steady(amps, seconds, seed):
    drift = random.Random(seed).uniform(-1, 1) * 10e-9 * 10
    board = SimulatedBoard(lambda t: amps, drift=drift, seed=seed)
    meter, totals = Meter(board), Totals()
    meter.lock(None)
    for _ in range(300):                                      # reach the right range
        meter.sample()
    start = board.time
    while board.time - start < seconds:
        totals.add(0, *meter.sample())
    return board.range, totals.spread(meter, board.range), abs(totals.average(meter) - amps)


if __name__ == "__main__":
    points = [(amps, seconds) for amps in (1e-6, 8e-6, 100e-6, 1e-3, 5e-3, 25e-3, 120e-3, 1.0, 2.0)
              for seconds in (0.01, 0.1)]
    with ProcessPoolExecutor() as pool:
        print("Current      Range  Noise per sample   95 % error, 10 ms   95 % error, 100 ms")
        jobs = {p: [pool.submit(steady, *p, seed) for seed in range(60)] for p in points}
        for amps in sorted({p[0] for p in points}):
            row = []
            for seconds in (0.01, 0.1):
                done = [job.result() for job in jobs[amps, seconds]]
                errors = sorted(d[2] for d in done)
                row.append(errors[int(0.95 * len(errors))])
            print(f"{amps * 1e6:9.0f} uA   {done[0][0]}   {done[0][1] * 1e6:10.3f} uA"
                  f"   {row[0] * 1e6:12.3f} uA   {row[1] * 1e6:12.3f} uA")
        runs = list(pool.map(one_run, range(60)))
    sleep = sorted(abs(r[0]) for r in runs)[int(0.95 * len(runs))]
    total = sorted(abs(r[1]) for r in runs)[int(0.95 * len(runs))]
    print(f"\nDevice cycle of 2 s: sleep error {sleep * 1e6:.3f} uA, total charge error"
          f" {total * 100:.3f} % (95 % of runs)")
    print(f"Range changes per cycle: {runs[0][3]}, wake-ups caught: {runs[0][2]},"
          f" lowest voltage {max(r[4] for r in runs) * 1e3:.0f} mV below the supply")
