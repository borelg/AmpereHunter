"""Builds streams in the device's format."""

import json

import numpy as np

from amperehunter.protocol import DATA, END, FRAME, HEADER, OUTPUTS

ANSWER = {
    "ok": True, "firmware": "test", "supply_uv": 3300000, "range": "auto", "lowest": "medium", "calibrated": True,
    "uohm": [60000, 1080000, 101080000], "offset_pv": 0, "leak_pa": 0, "wake_charge_pc": 250000,
    "lsb_pv": 312500, "logic_us": 10, "outputs": ["off"] * 4,
}  # fmt: skip


def words(ends, raw, ranges=0, status=0):
    ends, raw = np.asarray(ends), np.asarray(raw)
    return (ends % FRAME) << 24 | np.asarray(status) << 22 | np.asarray(ranges) << 20 | (raw & 0xFFFFF)


def data_frames(logic, ends, raw, ranges=0, status=0):
    """One frame of bytes for each 256 logic readings."""
    logic, ends = np.asarray(logic, np.uint8), np.asarray(ends)
    values = np.broadcast_to(words(ends, raw, ranges, status), ends.shape).astype("<u4")
    frames = []
    for number in range(len(logic) // FRAME):
        part = values[ends // FRAME == number]
        header = HEADER.pack(b"AH", DATA, len(part), number)
        frames.append(header + logic[number * FRAME : (number + 1) * FRAME].tobytes() + part.tobytes())
    return frames


def end_frame(number):
    return HEADER.pack(b"AH", END, 0, number) + b'{"ok":true,"lost_frames":0}\n'


def output_change(slot, states):
    return HEADER.pack(b"AH", OUTPUTS, states, slot)


def random_frames(count, seed=0):
    r = np.random.default_rng(seed)
    slots = count * FRAME
    ends = np.arange(8.4, slots, 8.4).astype(int)
    status = np.where(r.random(len(ends)) < 0.02, r.integers(1, 4, len(ends)), 0)
    raw = r.integers(0, 200_000, len(ends))
    logic = np.repeat(r.integers(0, 8, slots // 64 + 1), 64)[:slots]
    return data_frames(logic, ends, raw, r.integers(0, 2, len(ends)), status)


def write(path, frames, *, phases=None, answer=None, end=True):
    about = {"format": "amperehunter", "version": 1, "created": "2026-12-27T00:00:00+00:00", "phases": phases or {}}
    body = b"".join(frames) + (end_frame(len(frames)) if end else b"")
    path.write_bytes(json.dumps(about).encode() + b"\n" + json.dumps(ANSWER | (answer or {})).encode() + b"\n" + body)
    return path
