"""Checks the perfboard layout and compares it with the KiCad schematic of the PCB.

Run: python3 hardware/test_perfboard.py      Requires: kicad-cli
"""
import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ElementTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_steps  # noqa: E402
import layout  # noqa: E402

# The PCB has filters that the perfboard does not. Their two sides count as one net.
FILTERED = {"SNS+": "VIN", "SNS-": "OUT", "3V3A": "3V3"}

# Perfboard pin: (part, pin) in the schematic. Q3 holds both gate drivers on the PCB.
PINS = {
    "Q1.S1": ("Q1", 1), "Q1.S2": ("Q1", 2), "Q1.S3": ("Q1", 3), "Q1.G": ("Q1", 4),
    "Q1.D5": ("Q1", 5), "Q1.D6": ("Q1", 6), "Q1.D7": ("Q1", 7), "Q1.D8": ("Q1", 8),
    "Q2.G": ("Q2", 1), "Q2.S": ("Q2", 2), "Q2.D": ("Q2", 3),
    "Q3.S": ("Q3", 4), "Q3.G": ("Q3", 5), "Q3.D": ("Q3", 3),
    "Q4.S": ("Q3", 1), "Q4.G": ("Q3", 2), "Q4.D": ("Q3", 6),
    "U1.IN+": ("U1", 10), "U1.IN-": ("U1", 9), "U1.3V3": ("U1", 6), "U1.GND": ("U1", 7),
    "U1.SDA": ("U1", 4), "U1.SCL": ("U1", 5), "U1.ALERT": ("U1", 3),
    "U2.OUT": ("U2", 1), "U2.GND": ("U2", 2), "U2.IN+": ("U2", 3), "U2.IN-": ("U2", 4), "U2.V+": ("U2", 5),
    "D1.K": ("D1", 1), "D1.A": ("D1", 2),
    "J1.GND1": ("J1", 1), "J1.VIN": ("J1", 2), "J1.VOUT": ("J1", 3), "J1.GND2": ("J1", 4),
    "A1.GND": ("A1", 2), "A1.3V3": ("A1", 3), "A1.GP29": ("A1", 4), "A1.GP28": ("A1", 5), "A1.GP27": ("A1", 6),
    "A1.GP26": ("A1", 7), "A1.GP15": ("A1", 8), "A1.GP14": ("A1", 9), "J2.GND": ("J2", 9),
    "J3.GND": ("J3", 5),
}
# Parts without polarity: both pins must match, in either order
TWO_PINS = {**{r: ((r, 1), (r, 2)) for r in "R1 R2 R3 R4 R5 R6 R7 R8 C1 C2 C3 F1".split()}}
# Parts that are different on purpose: F1, D1 and C3 (see hardware/pcb/README.md)
VALUES = {"R1": "0.05R 1%", "R2": "1R 1%", "R3": "100R 1%", "R6": "1k 1%", "R7": "100k 1%", "R4": "10k", "R5": "10k", "R8": "10k",
          **{f"R{i}": "1k" for i in range(15, 27)},
          "C1": "10uF 16V", "C2": "100nF", "Q1": "FDS4465", "Q2": "DMP2035U", "U2": "TLV7021", "U1": "INA228"}
SAME = {"R1": "0.05 ohm", "R2": "1 ohm", "R3": "100 ohm", "R6": "1k", "R7": "100k", "R4": "10k", "R5": "10k",
        "R8": "10k", "C1": "10 uF", "C2": "100 nF", "Q1": "FDS4465", "Q2": "DMP2035U", "U2": "TLV7021",
        **{f"R{i}": "1k" for i in range(15, 27)}}


def schematic():
    """Return the net of every pin and the value of every part in the schematic."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "netlist.xml")
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml", "-o", path,
                        os.path.join(HERE, "pcb", "ampere_hunter.kicad_sch")], check=True, capture_output=True)
        root = ElementTree.parse(path).getroot()
    nets = {(n.get("ref"), n.get("pin")): net.get("name").strip("/") for net in root.iter("net") for n in net}
    return nets, {c.get("ref"): c.findtext("value") for c in root.iter("comp")}


def differences(nets, drawn):
    """Compare the perfboard's nets with the schematic's."""
    of = {pin: net for net, pins in nets.items() for pin in pins}

    def there(part, pin):
        name = drawn[part, str(pin)]
        return FILTERED.get(name, name)

    out = [f"{pin}: perfboard {of.get(pin)}, schematic {there(*other)}"
           for pin, other in PINS.items() if of.get(pin) != there(*other)]
    out += [f"{ref}: perfboard and schematic join different nets" for ref, pins in TWO_PINS.items()
            if {of.get(f"{ref}.1"), of.get(f"{ref}.2")} != {there(*p) for p in pins}]
    for i in range(8):               # J2 - 1k - GPi in both
        r = f"R{15 + i}"
        if not (drawn["J2", str(i + 1)] == drawn[r, "2"] == f"D{i}" and drawn["A1", str(23 - i)] == drawn[r, "1"] == f"GP{i}"
                and of[f"J2.L{i}"] == of[f"{r}.2"] and of[f"{r}.1"] == of[f"A1.GP{i}"]):
            out.append(f"logic input {i} is different")
    for i in range(4):               # J3 - 1k - GP8 to GP11 in both
        r = f"R{23 + i}"
        if not (drawn["J3", str(i + 1)] == drawn[r, "2"] == f"DO{i}" and drawn["A1", str(15 - i)] == drawn[r, "1"] == f"GP{8 + i}"
                and of[f"J3.O{i}"] == of[f"{r}.2"] and of[f"{r}.1"] == of[f"A1.GP{8 + i}"]):
            out.append(f"output {i} is different")
    checked = set(PINS) | {f"{r}.{p}" for r in (*TWO_PINS, *(f"R{i}" for i in range(15, 27))) for p in (1, 2)}
    out += [f"{pin} is not compared" for pin in of
            if pin not in checked and not pin.startswith(("J2.L", "J3.O", "A1.GP"))]
    return out


class Perfboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.drawn, cls.values = schematic()

    def test_layout_has_no_errors(self):
        self.assertEqual(layout.check(), [])

    def test_same_circuit_as_the_pcb(self):
        self.assertEqual(differences(layout.NETS, self.drawn), [])

    def test_same_values_as_the_pcb(self):
        self.assertEqual({r: self.values[r] for r in VALUES}, VALUES)
        self.assertEqual({r: layout.PARTS[r][0] for r in SAME}, SAME)


class FaultsAreCaught(unittest.TestCase):
    """The checks are only worth something if they fail on a faulty board."""

    def setUp(self):
        self.saved = {n: copy.deepcopy(getattr(layout, n)) for n in ("UNDER", "PARTS", "BODY", "NETS")}

    def tearDown(self):
        for name, value in self.saved.items():
            setattr(layout, name, value)

    def wire(self, net):
        return next(i for i, w in enumerate(layout.UNDER) if w[0] == net)

    def found(self, words):
        self.assertTrue(any(words in e for e in layout.check()), layout.check())

    def test_missing_wire(self):
        layout.UNDER.pop(self.wire("REF"))
        self.found("not connected")

    def test_short(self):
        layout.UNDER.append(("CMP", .6, [(16, 11), (17, 11)]))
        self.found("short at")

    def test_wire_across_a_joint(self):
        layout.UNDER[self.wire("CMP")] = ("CMP", .6, [(13, 4), (13, 11), (16, 11)])
        self.found("crosses the joint")

    def test_thin_wire_for_the_target_current(self):
        i = self.wire("SUPPLY")
        layout.UNDER[i] = ("SUPPLY", .6, layout.UNDER[i][2])
        self.found("no thick wire")

    def test_sense_wire_joined_on_the_way(self):
        layout.UNDER.append(("OUT", .6, [(6, 13), (7, 15)]))
        self.found("sense wire is joined")

    def test_overlapping_parts(self):
        x, y, w, h = layout.BODY["C1"]
        layout.BODY["C1"] = (x - 6, y, w, h)
        self.found("overlap")

    def test_reversed_q1(self):
        nets = layout.NETS
        nets["A"], nets["OUT"] = ([p for p in nets["A"] if "Q1" not in p] + ["Q1.S1", "Q1.S2", "Q1.S3"],
                                  [p for p in nets["OUT"] if "Q1" not in p] + ["Q1.D5", "Q1.D6", "Q1.D7", "Q1.D8"])
        self.assertEqual(len(differences(nets, schematic()[0])), 7)

    def test_swapped_outputs(self):
        nets = layout.NETS
        nets["O0"], nets["O1"] = ["J3.O1", "R23.2"], ["J3.O0", "R24.2"]
        self.assertEqual(len(differences(nets, schematic()[0])), 2)


class BuildGuide(unittest.TestCase):
    def test_each_part_is_placed_once(self):
        self.assertEqual(sorted(sum(build_steps.PARTS, [])), sorted(layout.PARTS))

    def test_each_wire_is_listed_once(self):
        paths = sorted(wire["path"] for step in build_steps.data()["wires"] for wire in step)
        self.assertEqual(paths, sorted([list(hole) for hole in path] for _, _, path in layout.UNDER))

    def test_each_pin_with_a_wire_is_a_solder_point(self):
        pins = build_steps.pin_at()
        listed = {hole for wire in layout.UNDER for hole in build_steps.solder_points(wire)}
        self.assertEqual({h for wire in layout.UNDER for h in wire[2] if h in pins}, listed & set(pins))

    def test_the_data_of_the_guide_is_current(self):
        with open(build_steps.DATA, encoding="utf-8") as file:
            self.assertEqual(json.load(file), build_steps.data(), "run python3 hardware/build_steps.py")


if __name__ == "__main__":
    unittest.main()
