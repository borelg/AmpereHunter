"""Checks the printed frame against the PCB: python3 hardware/test_enclosure.py (standard library only)"""
import os
import re
import struct
import unittest
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))


def triangles(name):
    with open(os.path.join(HERE, "enclosure", f"ampere_hunter_frame_{name}.stl"), "rb") as file:
        data = file.read()
    for i in range(struct.unpack_from("<I", data, 80)[0]):
        v = struct.unpack_from("<9f", data, 84 + 50 * i + 12)
        yield [tuple(round(c, 3) for c in v[k:k + 3]) for k in (0, 3, 6)]


class Frame(unittest.TestCase):
    def test_print_files_are_closed_and_have_the_published_size(self):
        for name, height in (("bottom", 7.9), ("top", 6.5)):
            edges, points = Counter(), set()
            for t in triangles(name):
                points.update(t)
                if len(set(t)) == 3:
                    edges.update((t[k], t[(k + 1) % 3]) for k in range(3))
            self.assertTrue(all(edges[b, a] == n for (a, b), n in edges.items()), name)
            size = [max(p[k] for p in points) - min(p[k] for p in points) for k in range(3)]
            for got, want in zip(size, (80.8, 54.8, height)):
                self.assertAlmostEqual(got, want, delta=.05)

    def test_pins_match_the_holes_of_the_board(self):
        with open(os.path.join(HERE, "pcb", "ampere_hunter.kicad_pcb"), encoding="utf-8") as file:
            board = file.read()
        holes = re.findall(r'\(footprint "MountingHole:[^"]*".*?\(at ([\d.]+) ([\d.]+)', board, re.S)
        holes = {(round(float(x) - 100, 2), round(float(y) - 60, 2)) for x, y in holes}
        # the pins are the highest points of the lower ring; the board starts 5.4 mm from its edge
        points = [p for t in triangles("bottom") for p in t]
        high = max(p[2] for p in points)
        pins = [(p[0] - 5.4, 44 + 5.4 - p[1]) for p in points if p[2] > high - .05]
        self.assertEqual(len(holes), 4)
        for x, y in holes:
            near = [(a, b) for a, b in pins if abs(a - x) < 3 and abs(b - y) < 3]
            self.assertTrue(near)
            for k, centre in ((0, x), (1, y)):
                values = [p[k] for p in near]
                self.assertAlmostEqual((min(values) + max(values)) / 2, centre, delta=.1)


if __name__ == "__main__":
    unittest.main()
