"""One random device: resistances and threshold from the circuit simulation, driven by the real range logic.

Much faster than ngspice, so it can run whole measurements. circuit.py supplies the resistances.
"""
import math
import random

import circuit
from autorange_error import FULL_SCALE, LSB, NOISE, SAMPLE, STEPS, THRESHOLD, Meter, SimulatedBoard, Totals


class Device(SimulatedBoard):
    def __init__(self, load, seed=None, ripple=None, target=0.0, **override):
        """`ripple`: (V peak, Hz) on the supply. `target`: extra capacitance of the target, F."""
        supply = override.pop("supply", None) or (3.3 if seed is None else (1.8, 3.3, 5)[seed % 3])
        self.parts = circuit.Parts(seed, supply=supply, **override)
        rng = random.Random(seed)
        drift = 0 if seed is None else rng.uniform(-1, 1) * 10e-9 * 10          # V, 10 C since zeroing
        super().__init__(load, supply, 10e-6 * self.parts.c1 + target, drift=drift, seed=seed or 0,
                         threshold_error=self.parts.offset + self.parts.hysteresis / 2)
        self.ohms = {name: circuit.ohms(self.parts, name) for name in "LMH"}
        self.ripple, self.phase = ripple, rng.uniform(0, 2 * math.pi)
        self.time = rng.uniform(0, SAMPLE)              # phases do not start in step with the samples

    def conversion(self):
        dt, seen = SAMPLE / STEPS, 0.0
        volts, omega = (self.ripple[0], 2 * math.pi * self.ripple[1]) if self.ripple else (0, 0)
        for _ in range(STEPS):
            amps, ohms = self.load(self.time), self.ohms[self.range]
            if volts:                                   # supply movement appears across the resistors
                self.drop += volts * (math.sin(omega * (self.time + dt) + self.phase)
                                      - math.sin(omega * self.time + self.phase))
            final, tau = amps * ohms, ohms * self.cap
            decay = math.exp(-dt / tau)
            before, self.drop = self.drop, final + (self.drop - final) * decay
            mean = final + (before - final) * (1 - decay) * tau / dt
            if self.drop > .7 + .05 * amps:             # Q1's body diode
                self.drop = mean = .7 + .05 * amps
            if self.range != "H" and self.drop > self.trip_at:
                self.range, self.tripped = "H", True
                self.switches += 1
            seen += mean / STEPS
            self.true_charge += amps * dt
            self.time += dt
        value = seen + self.drift + self.rng.gauss(0, self.noise)
        return round(max(-FULL_SCALE, min(FULL_SCALE, value)) / LSB), round(SAMPLE * 1e6)


def meter_for(device, calibrated, lowest="L"):
    meter = Meter(device)
    meter.lowest = lowest
    if calibrated:                  # at 25 C and at the voltage in use
        parts = circuit.Parts(supply=device.parts.supply)
        parts.resistor, parts.q1_threshold = device.parts.resistor, device.parts.q1_threshold
        meter.ohms = {name: circuit.ohms(parts, name) for name in "LMH"}
    meter.lock(None)
    return meter


def steady(amps, seconds=.05, settle=.05, calibrated=False, lowest="L", **options):
    """Return (error in A, range changes after settling, range)."""
    device = Device(lambda t: amps, **options)
    meter, totals = meter_for(device, calibrated, lowest), Totals()
    while device.time < settle:
        meter.sample()
    before = device.switches
    while device.time < settle + seconds:
        totals.add(0, *meter.sample())
    return totals.average(meter) - amps, device.switches - before, device.range


def phases(amps, seconds=1e-3, count=5, calibrated=False, sleep=8e-6, lowest="L", **options):
    """Phases of `amps` between sleep of 20 ms. Return the error of each phase's average, in A."""
    period, start = .02 + seconds, .05
    inside = lambda t: t > start and (t - start) % period < seconds              # noqa: E731
    device = Device(lambda t: amps if inside(t) else sleep, **options)
    meter, totals = meter_for(device, calibrated, lowest), Totals()
    while device.time < start + count * period:
        middle = device.time + SAMPLE / 2
        mark = int((middle - start) // period) if inside(middle) else None
        totals.add(-1 if mark is None else mark, *meter.sample())
    return [totals.average(meter, k) - amps for k in range(count) if totals.average(meter, k) is not None]
