"""The order in which the perfboard is built, and the data of the build guide, docs/index.html.

Run: python3 hardware/build_steps.py    Writes docs/build.json. test_perfboard.py checks that it is current.
"""
import csv
import json
import math
import os
import re

import layout

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "docs", "build.json")

# Low parts first, so that the board lies flat while soldering
PARTS = [
    [f"R{i}" for i in (*range(2, 9), *range(15, 27))],
    ["R1", "D1", "Q1", "Q2", "U2", "Q3", "Q4"],
    ["C1", "C2", "C3", "F1", "J1", "J2", "J3", "U1", "A1"],
]


def wire_step(wire):
    """0: target current, 1: ranges and wake-up, 2: sensor, ground and logic."""
    net, width, path = wire
    if width == layout.THICK or path[-1] == (26, 14):
        return 0
    return 2 if net in ("GND", "3V3", "SDA", "SCL", "ALERT") or re.fullmatch(r"[LO]\d|G\d+P", net) else 1


def pin_at():
    return {hole: ref for ref, (_, pins) in layout.PARTS.items() for hole in pins.values()}


def solder_points(wire):
    """The holes where a wire is soldered. At the others, it only bends."""
    pins, path = pin_at(), wire[2]
    others = {hole for other in layout.UNDER if other is not wire for hole in other[2]}
    return [h for i, h in enumerate(path) if i in (0, len(path) - 1) or h in pins or h in others]


def listed(wire):
    """A wire as the guide shows it."""
    net, width, path = wire
    length = 2.54 * sum(math.dist(a, b) for a, b in zip(path, path[1:])) + 6      # 3 mm at each end
    kind = {layout.THICK: "thick", layout.THIN: "thin"}.get(width, "sense")
    return {"net": net, "kind": kind, "mm": math.ceil(length / 5) * 5, "path": path, "solder": solder_points(wire)}


def data():
    with open(os.path.join(HERE, "pcb", "bom.csv"), encoding="utf-8") as file:
        pcb = [[row["Reference"], row["Quantity"], row["Value"], row["Footprint"]] for row in csv.DictReader(file)]
    wires = [[listed(wire) for wire in layout.UNDER if wire_step(wire) == step] for step in range(3)]
    return json.loads(json.dumps({"wires": wires, "pcb": pcb}))


if __name__ == "__main__":
    text = json.dumps(data(), separators=(",", ":")).replace('{"net"', '\n{"net"').replace('["', '\n["') + "\n"
    with open(DATA, "w", encoding="utf-8") as output:
        output.write(text)
