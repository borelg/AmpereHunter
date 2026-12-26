"""Estimates per-phase current error for one INA228 and a 0.15 ohm shunt.

Run: python3 sim/ina228_error.py      Requires: numpy
Not modelled: 1/f noise, wiring, supply ripple and calibration error.
"""
import numpy as np

SHUNT = 0.15                # ohm
RATE = 10_000               # samples per second
STEP = 312.5e-9             # V, ADC step on the +/-163.84 mV range
# Datasheet: 12.6 noise-free bits at 84 us, one sample. Peak to peak = 6.6 sigma.
NOISE = 327.68e-3 / 2**12.6 / 6.6
DRIFT = 10e-9               # V per degree C, datasheet maximum
WARMUP = 10                 # degrees C of change since the last zeroing
ZERO_TIME = 10              # s of zeroing with the target off
RUNS = 400

PHASES = [                  # name, duration (s), true current (A)
    ("sleep, one 0.1 s phase", 0.1, 8e-6),
    ("sleep, one 1 s phase", 1.0, 8e-6),
    ("sleep, one 10 s phase", 10.0, 8e-6),
    ("sleep, 6 phases of 10 s", 60.0, 8e-6),
    ("20 uA for 10 ms", 0.01, 20e-6),
    ("sensor, 25 mA for 40 ms", 0.04, 25e-3),
    ("radio, 120 mA for 140 ms", 0.14, 120e-3),
]

rng = np.random.default_rng(1)


def mean_reading(volts, seconds):
    n = int(RATE * seconds)
    return np.mean(np.round(rng.normal(volts, NOISE, n) / STEP) * STEP)


print(f"Noise of a single sample: {NOISE / SHUNT * 1e6:.0f} uA RMS")
print(f"{'Phase':28}{'true':>12}{'95 % error':>14}")
for name, seconds, amps in PHASES:
    errors = []
    for _ in range(RUNS):
        offset = rng.uniform(-1e-6, 1e-6)
        zero = mean_reading(offset, ZERO_TIME)
        drift = rng.uniform(-1, 1) * DRIFT * WARMUP
        value = (mean_reading(amps * SHUNT + offset + drift, seconds) - zero) / SHUNT
        errors.append(abs(value - amps))
    print(f"{name:28}{amps * 1e6:9.0f} uA{np.percentile(errors, 95) * 1e6:11.2f} uA")
