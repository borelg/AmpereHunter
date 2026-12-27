"""Build the Ampere Hunter v2 PCB (KiCad 7): placement, tracks, power areas and ground planes.

    python3 generate.py      writes ampere_hunter.kicad_pcb and .kicad_pro

No autorouter is involved: every track is placed here on purpose. Running this
overwrites the board, so do not run it after editing the board by hand.
The connections must match the schematic; check.py compares the two.
"""
import json
import math
import os

import pcbnew
from pcbnew import FromMM, VECTOR2I

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = "/usr/share/kicad/footprints/"
OUT = os.path.join(HERE, "ampere_hunter.kicad_pcb")
X0, Y0 = 100, 60            # board corner on the KiCad sheet, mm
W, H, CORNER = 70, 44, 4    # board size and corner radius, mm
ZX, ZB = 1.89, 29.62        # RP2040-Zero: its 5V pin; the row with GP0 to GP8 is 15.24 mm above
P = 2.54

L = [f"D{i}" for i in range(8)]
G = [f"GP{i}" for i in range(8)]
O = [f"DO{i}" for i in range(4)]         # digital outputs, on GP8 to GP11
HDR, RES, CAP = "Connector_PinHeader_2.54mm", "Resistor_SMD", "Capacitor_SMD"

# ref: (library, footprint, value, x, y, rotation, {pad: net})
PARTS = {
    # RP2040-Zero, soldered in through pin strips. Position: centre of its 5V pin. USB-C faces the left edge.
    "A1": ("ampere_hunter", "RP2040-Zero", "RP2040-Zero", ZX, ZB, 0,
           {**dict(zip("23456789", ["GND", "3V3", "CMP", "ALERT", "SCL", "SDA", "QH", "QM"])),
            **{str(23 - i): G[i] for i in range(8)}, **{str(15 - i): f"GP{8 + i}" for i in range(4)}}),
    # Logic port along the top edge, with its series resistors
    "J2": (HDR, "PinHeader_1x10_P2.54mm_Horizontal", "LOGIC", 8.9, 4.2, 90,
           {**{str(i + 1): L[i] for i in range(8)}, "9": "GND"}),
    **{f"R{15 + i}": (RES, "R_0805_2012Metric", "1k", 8.9 + P * i, 8.75, 90, {"1": G[i], "2": L[i]}) for i in range(8)},
    # Digital outputs, also on the top edge
    "J3": (HDR, "PinHeader_1x05_P2.54mm_Horizontal", "OUTPUTS", 35.5, 4.2, 90,
           {**{str(i + 1): O[i] for i in range(4)}, "5": "GND"}),
    **{f"R{23 + i}": (RES, "R_0805_2012Metric", "1k", 26.3, ZB - 6 * P + P * i, 0, {"1": f"GP{8 + i}", "2": O[i]}) for i in range(4)},
    # Measurement port on the right edge
    "J1": (HDR, "PinHeader_1x04_P2.54mm_Horizontal", "MEASURE", W - 4.2, 18.19, 0,
           {"1": "GND", "2": "SUPPLY", "3": "OUT", "4": "GND"}),
    # Target current: J1, F1, D1, C3, R1, Q1 and back to J1
    "F1": ("Fuse", "Fuse_1812_4532Metric", "2.6A PTC", 60.5, 9.3, 180, {"1": "SUPPLY", "2": "VIN"}),
    "D1": ("Diode_SMD", "D_SMB", "SMBJ5.0A", 57.4, 13.6, 0, {"1": "VIN", "2": "GND"}),
    "C3": ("Capacitor_Tantalum_SMD", "CP_EIA-7343-31_Kemet-D", "220uF 10V", 53.5, 5.2, 90, {"1": "VIN", "2": "GND"}),
    "R1": (RES, "R_2512_6332Metric", "0.05R 1%", 49, 12.5, 270, {"1": "VIN", "2": "A"}),
    "Q1": ("Package_SO", "SOIC-8_3.9x4.9mm_P1.27mm", "FDS4465", 49, 20.5, 90,
           {**{p: "OUT" for p in "123"}, "4": "G1", **{p: "A" for p in "5678"}}),
    "R2": (RES, "R_0805_2012Metric", "1R 1%", 55, 18.3, 270, {"1": "A", "2": "B"}),
    "Q2": ("Package_TO_SOT_SMD", "SOT-23", "DMP2035U", 55, 23.2, 90, {"1": "G2", "2": "OUT", "3": "B"}),
    "R3": (RES, "R_0805_2012Metric", "100R 1%", 58.5, 22.7, 270, {"1": "B", "2": "OUT"}),
    "C1": (CAP, "C_0805_2012Metric", "10uF 16V", 62.3, 27.9, 270, {"1": "OUT", "2": "GND"}),
    # Sensor, its input filter (R11, R12, C5) and supply filter (R13, C4)
    "U1": ("Package_SO", "VSSOP-10_3x3mm_P0.5mm", "INA228", 39.5, 14.5, 0,
           {"1": "GND", "2": "GND", "3": "ALERT", "4": "SDA", "5": "SCL", "6": "3V3A", "7": "GND", "8": "VIN",
            "9": "SNS-", "10": "SNS+"}),
    "R11": (RES, "R_0805_2012Metric", "10R", 44.4, 11.1, 0, {"1": "SNS+", "2": "VIN"}),
    "R12": (RES, "R_0805_2012Metric", "10R", 44.4, 16.4, 0, {"1": "SNS-", "2": "OUT"}),
    "C5": (CAP, "C_0805_2012Metric", "1uF", 44.4, 13.75, 90, {"1": "SNS-", "2": "SNS+"}),
    "C4": (CAP, "C_0805_2012Metric", "1uF", 40.5, 17.3, 0, {"1": "GND", "2": "3V3A"}),
    "R13": (RES, "R_0805_2012Metric", "10R", 40.5, 19.25, 0, {"1": "3V3", "2": "3V3A"}),
    "R9": (RES, "R_0805_2012Metric", "2.2k", 31.8, 15.3, 0, {"1": "3V3", "2": "SDA"}),
    "R10": (RES, "R_0805_2012Metric", "2.2k", 31.8, 17.3, 0, {"1": "3V3", "2": "SCL"}),
    # Wake-up detector
    "U2": ("Package_TO_SOT_SMD", "SOT-23-5", "TLV7021", 44, 27.5, 180,
           {"1": "CMP", "2": "GND", "3": "OUT", "4": "REF", "5": "VIN"}),
    "R6": (RES, "R_0805_2012Metric", "1k 1%", 39.6, 26.55, 0, {"1": "VIN", "2": "REF"}),
    "R7": (RES, "R_0805_2012Metric", "100k 1%", 39.6, 24.65, 0, {"1": "GND", "2": "REF"}),
    "C2": (CAP, "C_0805_2012Metric", "100nF", 39.6, 28.5, 0, {"1": "GND", "2": "VIN"}),
    # Gate drivers. R8 keeps Q1 on by default, R14 is the comparator's pull-up
    "Q3": ("Package_TO_SOT_SMD", "SOT-363_SC-70-6", "2N7002DW", 50.5, 32.5, 0,
           {"1": "GND", "2": "QM", "3": "G1", "4": "GND", "5": "QH", "6": "G2"}),
    "R5": (RES, "R_0805_2012Metric", "10k", 55.2, 30.3, 180, {"1": "VIN", "2": "G2"}),
    "R8": (RES, "R_0805_2012Metric", "10k", 55.2, 32.2, 180, {"1": "3V3", "2": "QH"}),
    "R14": (RES, "R_0805_2012Metric", "10k", 55.2, 34.1, 180, {"1": "3V3", "2": "CMP"}),
    "R4": (RES, "R_0805_2012Metric", "10k", 55.2, 36.0, 180, {"1": "VIN", "2": "G1"}),
}
HOLES = [(4, 4), (W - 4, 4), (4, H - 4), (W - 4, H - 4)]

# Solid copper for the target current on the top layer: net, outline. Everything else on this layer is ground.
AREAS = [
    ("SUPPLY", [(61.9, 7.6), (64.4, 7.6), (64.4, 19.8), (66.8, 19.8), (66.8, 21.7), (61.9, 21.7)]),
    ("VIN", [(47.2, 7.4), (59.1, 7.4), (59.1, 11.4), (56.7, 11.4), (56.7, 14.9), (53.8, 14.9), (53.8, 11.4),
             (52, 11.4), (51, 10.0), (47.2, 10.0)]),
    ("A", [(47.2, 15.1), (51, 15.1), (51.4, 15.4), (56.1, 15.4), (56.1, 17.6), (51.4, 17.6), (51.4, 19.1), (46.8, 19.1), (46.8, 15.5)]),
    ("B", [(53.9, 19), (59.5, 19), (59.5, 22.5), (56.1, 22.5), (55.6, 22.8), (54.4, 22.8), (53.9, 22.3)]),
    ("OUT", [(46.7, 23), (52.6, 23), (52.6, 25.2), (55.3, 25.2), (55.3, 23.2), (60.3, 23.2), (60.3, 22.4),
             (66.8, 22.4), (66.8, 24.3), (64.4, 24.3), (64.4, 27.1), (52, 28.4), (46.7, 28.4)]),
]

FRONT = [  # text, x, y, size, justify (l, c, r)
    ("AMPERE HUNTER", 8.5, 36.6, 2.0, "l"), ("open-source power profiler", 8.5, 39.2, 1.0, "l"),
    ("v2 prototype  CERN-OHL-P-2.0", 8.5, 41.2, .8, "l"),
    ("GND", 64.3, 18.19, 1.0, "r"), ("VIN", 64.3, 20.73, 1.0, "r"), ("VOUT", 64.3, 23.27, 1.0, "r"),
    ("GND", 66.8, 28.6, 1.0, "c"),
    ("SENSOR", 38.6, 10.1, .9, "c"), ("WAKE-UP", 40.8, 22.7, .9, "c"), ("RANGE SWITCH", 45.6, 35.2, .9, "c"),
    ("1.8 - 5 V   2 A MAX", 53, 40.2, 1.1, "c"),
    ("INPUTS", 4.3, 8.4, .8, "c"), ("3.3 V", 4.3, 9.7, .8, "c"), ("OUTPUTS 3.3 V", 40.6, 8.2, .8, "c"),
] + [(str(i), 8.9 + P * i, 6.35, .9, "c") for i in range(8)] + [("G", 8.9 + P * 8, 6.35, .9, "c"), ("nc", 8.9 + P * 9, 6.35, .8, "c")] \
  + [(t, 35.5 + P * i, 6.35, .9, "c") for i, t in enumerate("0123G")]
BACK = [
    ("AMPERE HUNTER v2", 35, 8, 2.0, "c"), ("github.com/borelg/AmpereHunter", 35, 11, 1.0, "c"),
    ("VIN: clean supply, 1.8 to 5 V, 2 A max", 40, 16, 1.0, "c"),
    ("VOUT: to the target", 40, 18.2, 1.0, "c"),
    ("INPUTS and OUTPUTS: 3.3 V only", 40, 20.4, 1.0, "c"),
    ("Connect USB before the supply", 40, 24, 1.0, "c"),
    ("UNTESTED PROTOTYPE", 35, 38, 1.2, "c")]
# Reference texts that need a position of their own
REFS = {**{f"R{23 + i}": (26.3, ZB - 6.5 * P + P * i) for i in range(4)}, "F1": (60.5, 6.6), "D1": (57.4, 13.6), "C3": (49.3, 3.6), "R1": (49, 12.5),
        "Q1": (49, 20.5), "R2": (57.4, 17.6), "Q2": (52.2, 21.6), "R3": (58.5, 20.4), "C1": (64.5, 29.4), "U1": (39.5, 14.5),
        "R11": (44.9, 9.7), "R12": (44.4, 17.9), "C5": (46.4, 13.7), "C4": (37.7, 17.3), "R13": (43.4, 19.25),
        "R9": (31.8, 13.9), "R10": (31.8, 18.75), "U2": (44, 25.1), "R6": (36.1, 26.55), "R7": (36.8, 24.2),
        "C2": (36.8, 28.45), "Q3": (47.9, 30.6), "R5": (59.6, 30.3), "R8": (59.6, 32.2),
        "R14": (60, 34.1), "R4": (59.6, 36.0)}
UPRIGHT = {f"R{15 + i}": (10.17 + P * i, 8.75) for i in range(8)}        # between the input resistors
INNER = (pcbnew.In1_Cu, pcbnew.In2_Cu)
F, B = pcbnew.F_Cu, pcbnew.B_Cu


GLOBAL = {"GND", "VIN", "OUT", "3V3", "SDA", "SCL", "ALERT", "CMP", "QH", "QM"}


def name_of(net):
    """KiCad writes a slash before the nets that the schematic names with plain labels."""
    return net if net in GLOBAL else "/" + net


def pt(x, y):
    return VECTOR2I(FromMM(X0 + x), FromMM(Y0 + y))


def write_project():
    """Track widths and design rules live in the KiCad project file."""
    def cls(name, track, via, drill):
        return {"name": name, "clearance": .15, "track_width": track, "via_diameter": via, "via_drill": drill,
                "microvia_diameter": .3, "microvia_drill": .1, "diff_pair_gap": .25, "diff_pair_width": .2,
                "diff_pair_via_gap": .25, "bus_width": 12, "wire_width": 6, "line_style": 0,
                "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)"}
    power = [name_of(a[0]) for a in AREAS]
    with open(OUT.replace("_pcb", "_pro"), "w") as f:
        json.dump({"meta": {"filename": "ampere_hunter.kicad_pro", "version": 1},
                   "board": {"design_settings": {"rules": {
                       "min_clearance": .15, "min_track_width": .15, "min_copper_edge_clearance": .3,
                       "min_through_hole_diameter": .3, "min_hole_to_hole": .25, "min_hole_clearance": .2,
                       "min_via_diameter": .5}}},
                   "net_settings": {"meta": {"version": 3},
                                    "classes": [cls("Default", .25, .6, .3), cls("Power", 1.2, .9, .45)],
                                    "netclass_patterns": [{"netclass": "Power", "pattern": n} for n in power]}},
                  f, indent=2)
        f.write("\n")


class Board:
    def __init__(self):
        b = self.b = pcbnew.BOARD()
        b.SetCopperLayerCount(4)
        for layer in INNER:                     # ground only: no tracks
            b.SetLayerType(layer, pcbnew.LT_POWER)
        ds = b.GetDesignSettings()
        ds.m_TrackMinWidth = FromMM(.15)
        ds.m_CopperEdgeClearance = FromMM(.3)
        self.nets = {}
        for n in sorted({name_of(n) for p in PARTS.values() for n in p[6].values()}):
            self.nets[n] = pcbnew.NETINFO_ITEM(b, n)
            b.Add(self.nets[n])

    def footprint(self, ref, lib, name, value, x, y, rot, pads):
        f = pcbnew.FootprintLoad((HERE + "/" if lib == "ampere_hunter" else LIB) + lib + ".pretty", name)
        f.SetReference(ref); f.SetValue(value); f.SetPosition(pt(x, y)); f.SetOrientationDegrees(rot)
        f.SetFPID(pcbnew.LIB_ID(lib, name))
        self.b.Add(f)
        for p in f.Pads():
            if p.GetNumber() in pads:
                p.SetNet(self.nets[name_of(pads[p.GetNumber()])])
        r = f.Reference()
        r.SetTextSize(VECTOR2I(FromMM(.8), FromMM(.8))); r.SetTextThickness(FromMM(.12))
        if ref in REFS:
            r.SetPosition(pt(*REFS[ref])); r.SetTextAngleDegrees(0)
        elif ref in UPRIGHT:
            r.SetPosition(pt(*UPRIGHT[ref])); r.SetTextAngleDegrees(0)     # turns with the part
        else:
            r.SetVisible(False)
        return f

    def pad(self, ref, number):
        q = next(p for p in self.b.FindFootprintByReference(ref).Pads() if p.GetNumber() == number).GetPosition()
        return round(pcbnew.ToMM(q.x) - X0, 4), round(pcbnew.ToMM(q.y) - Y0, 4)

    def track(self, net, width, *path, layer=F):
        for p, q in zip(path, path[1:]):
            if math.dist(p, q) < 1e-6:
                continue
            t = pcbnew.PCB_TRACK(self.b)
            t.SetStart(pt(*p)); t.SetEnd(pt(*q)); t.SetWidth(FromMM(width)); t.SetLayer(layer)
            t.SetNet(self.nets[name_of(net)]); self.b.Add(t)

    def via(self, net, *points, size=.6, drill=.3):
        for p in points:
            v = pcbnew.PCB_VIA(self.b)
            v.SetPosition(pt(*p)); v.SetWidth(FromMM(size)); v.SetDrill(FromMM(drill))
            v.SetNet(self.nets[name_of(net)]); self.b.Add(v)

    def zone(self, net, layer, outline, priority=0, solid=False):
        z = pcbnew.ZONE(self.b)
        z.SetLayer(layer); z.SetNet(self.nets[name_of(net)]); z.SetLocalClearance(FromMM(.25)); z.SetMinThickness(FromMM(.25))
        z.SetThermalReliefGap(FromMM(.25)); z.SetThermalReliefSpokeWidth(FromMM(.5))
        z.SetAssignedPriority(priority); z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        if solid:
            z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        o = z.Outline(); o.NewOutline()
        for p in outline:
            o.Append(pt(*p))
        self.b.Add(z)

    def text(self, layer, items):
        just = {"l": pcbnew.GR_TEXT_H_ALIGN_LEFT, "c": pcbnew.GR_TEXT_H_ALIGN_CENTER, "r": pcbnew.GR_TEXT_H_ALIGN_RIGHT}
        for t, x, y, size, align in items:
            o = pcbnew.PCB_TEXT(self.b)
            o.SetText(t); o.SetPosition(pt(x, y)); o.SetLayer(layer); o.SetMirrored(layer == pcbnew.B_SilkS)
            o.SetHorizJustify(just[align])
            o.SetTextSize(VECTOR2I(FromMM(size), FromMM(size))); o.SetTextThickness(FromMM(max(.12, size * .15)))
            self.b.Add(o)

    def outline(self):
        def add(shape):
            shape.SetLayer(pcbnew.Edge_Cuts); shape.SetWidth(FromMM(.1)); self.b.Add(shape)
        r, k = CORNER, CORNER * (1 - math.sqrt(.5))
        for p, q in (((r, 0), (W - r, 0)), ((W, r), (W, H - r)), ((W - r, H), (r, H)), ((0, H - r), (0, r))):
            s = pcbnew.PCB_SHAPE(self.b, pcbnew.SHAPE_T_SEGMENT); s.SetStart(pt(*p)); s.SetEnd(pt(*q)); add(s)
        for a, m, c in (((0, r), (k, k), (r, 0)), ((W - r, 0), (W - k, k), (W, r)),
                        ((W, H - r), (W - k, H - k), (W - r, H)), ((r, H), (k, H - k), (0, H - r))):
            s = pcbnew.PCB_SHAPE(self.b, pcbnew.SHAPE_T_ARC); s.SetArcGeometry(pt(*a), pt(*m), pt(*c)); add(s)


def lane(start, y, end, c=.5):
    """Vertical, horizontal, vertical, with 45 degree corners."""
    (x1, y1), (x2, y2) = start, end
    d = 1 if x2 > x1 else -1
    a, b = (1 if y > y1 else -1), (1 if y2 > y else -1)
    return [start, (x1, y - a * c), (x1 + d * c, y), (x2 - d * c, y), (x2, y + b * c), end]


def route(k):
    pad, track, via = k.pad, k.track, k.via
    # --- Logic inputs: header, resistor, RP2040-Zero, all on the top layer
    for i in range(8):
        track(L[i], .25, pad("J2", str(i + 1)), pad(f"R{15 + i}", "2"))
        (rx, ry), (ax, ay) = pad(f"R{15 + i}", "1"), pad("A1", str(23 - i))
        track(G[i], .25, (rx, ry), (rx, 10.6), (ax, 13.1), (ax, ay))          # parallel, 0.9 mm apart

    # --- Digital outputs: RP2040-Zero, resistor, header. They stay above the sensing area
    for i in range(4):
        track(f"GP{8 + i}", .25, pad("A1", str(15 - i)), pad(f"R{23 + i}", "1"))
        (rx, ry), (hx, hy) = pad(f"R{23 + i}", "2"), pad("J3", str(i + 1))
        x, y = 28.25 + .4 * i, 5.55 + .45 * i
        track(O[i], .2, (rx, ry), (x - .3, ry), (x, ry - .3), (x, y + .4), (x + .4, y), (hx - .3, y), (hx, y - .3), (hx, hy))

    # --- Kelvin sensing: one thin track from the inner edge of each current pad, through the filter
    r1x, r1y = pad("R1", "1")
    fx, fy = pad("R11", "2")
    track("VIN", .25, (r1x, r1y + .5), (r1x, fy - .5), (r1x - .5, fy), (fx, fy))
    q1x, q1y = pad("Q1", "1")
    fx, fy = pad("R12", "2")
    track("OUT", .25, (q1x, q1y - .6), (q1x, 21.6), (46.2, 21.6 - (q1x - 46.2)), (46.2, fy + 1.13), (fx, fy))
    for net, res, cap, pin, m in (("SNS+", "R11", "2", "10", -1), ("SNS-", "R12", "1", "9", 1)):
        gx, gy = pad(res, "1")
        cx, cy = pad("C5", cap)
        px, py = pad("U1", pin)
        track(net, .25, (gx, gy), (gx, cy + m * (cx - gx)), (cx, cy))
        track(net, .2, (px, py), (42.8, py), (42.8 + abs(cy - py), cy), (cx, cy))

    # --- Sensor: supply filter, ground, supply voltage input
    vx, vy = pad("U1", "6")
    cx, cy = pad("C4", "2")
    track("3V3A", .3, (vx, vy), (vx, cy - abs(vx - cx)), (cx, cy), pad("R13", "2"))
    gx, gy = pad("C4", "1")
    track("GND", .4, (gx, gy), (gx - 1, gy)); via("GND", (gx - 1, gy))
    px, py = pad("U1", "7")
    track("GND", .25, (px, py), (39.4, py)); via("GND", (39.4, py + .05))
    for n in "12":
        px, py = pad("U1", n)
        track("GND", .25, (px, py), (38.6, py))
    track("GND", .25, (38.6, 13.5), (38.6, 14.0)); via("GND", (38.6, 13.65))
    px, py = pad("U1", "8")
    track("VIN", .2, (px, py), (40.4, py), (40.15, py - .25), (40.15, 13.65)); via("VIN", (40.15, 13.65))
    # Unmeasured supply for the sensor's voltage input and the wake-up detector, on the bottom layer
    via("VIN", (47.8, 8.2), (37.9, 26.55), (41.55, 27.5))
    track("VIN", .3, (47.8, 8.2), (41.15, 8.2), (40.15, 9.2), (40.15, 13.65), (40.15, 27.2), (40.45, 27.5), (41.55, 27.5), layer=B)
    track("VIN", .3, (40.15, 26.55), (37.9, 26.55), layer=B)

    # --- Wake-up detector
    track("VIN", .25, (37.9, 26.55), pad("R6", "1"))
    track("VIN", .25, (41.55, 27.5), (41.55, 28.5))
    track("VIN", .3, pad("C2", "2"), pad("U2", "5"))
    track("REF", .25, pad("U2", "4"), pad("R6", "2"))
    track("REF", .25, pad("R6", "2"), pad("R7", "2"))
    track("OUT", .25, pad("U2", "3"), (47.2, 26.55))
    track("GND", .25, pad("U2", "2"), (43.95, 27.5)); via("GND", (43.95, 27.5))
    for ref in ("R7", "C2"):
        gx, gy = pad(ref, "1")
        d = -1 if ref == "R7" else 1
        track("GND", .3, (gx, gy), (gx, gy + d * 1.05)); via("GND", (gx, gy + d * 1.05))

    # --- Digital lines leaving the RP2040-Zero: I2C, ALERT and CMP below, range control and 3.3 V above
    ends = {"SDA": (34.3, 15.3), "SCL": (34.9, 15.9), "ALERT": (35.5, 14.5)}
    for n, (net, pin) in enumerate((("SDA", "7"), ("SCL", "6"), ("ALERT", "5"))):
        track(net, .2, *lane(pad("A1", pin), 31.4 + .5 * n, ends[net], .4), layer=B)
        via(net, ends[net])
    px, py = pad("U1", "3"); track("ALERT", .2, (px, py), ends["ALERT"])
    px, py = pad("U1", "4"); track("SDA", .2, (px, py), (36.4, py), (36.1, 15.3), ends["SDA"], pad("R9", "2"))
    px, py = pad("U1", "5"); track("SCL", .2, (px, py), (36.4, py), (36.0, 15.9), ends["SCL"], (33.5, 17.3),
                                   pad("R10", "2"))
    cx, cy = pad("U2", "1")
    track("CMP", .2, *lane(pad("A1", "4"), 33.7, (44.7, 30), .4), layer=B); via("CMP", (44.7, 30))
    track("CMP", .2, (44.7, 30), (cx, 29.56), (cx, cy))
    track("CMP", .2, (44.3, 33.7), (45, 33), (52.6, 33), layer=B); via("CMP", (52.6, 33))
    rx, ry = pad("R14", "2"); track("CMP", .2, (52.6, 33), (52.6, 33.4), (53.3, ry), (rx, ry))
    # Range control
    x, y = pad("Q3", "2")
    track("QM", .2, *lane(pad("A1", "9"), 31.6, (47.2, 31.6), .4)[:3], (47.2, 31.6), (48.1, y), (x, y))
    track("QH", .2, *lane(pad("A1", "8"), 32.1, (45.6, 32.1), .4)[:3], (45.45, 32.1), (45.6, 32.25)); via("QH", (45.6, 32.25), (52.6, 32.1))
    track("QH", .2, (45.6, 32.25), (45.75, 32.1), (52.6, 32.1), layer=B)
    x, y = pad("Q3", "5")
    track("QH", .2, (x, y), (52.2, y), (52.6, 32.1), (52.7, 32.2), pad("R8", "2"))
    # 3.3 V
    zx, zy = pad("A1", "3")
    track("3V3", .4, *lane((zx, zy), 32.85, (36.4, 32.85), .6)[:3], (36.4, 32.85), (41.15, 37.6), (57.5, 37.6), (58.1, 37),
          (58.1, 34.7), (57.5, 34.1), pad("R14", "1"), pad("R8", "1"))
    via("3V3", (36.4, 32.85), (36.4, 19.25))
    track("3V3", .4, (36.4, 32.85), (36.4, 19.25), layer=B)
    track("3V3", .3, (36.4, 19.25), pad("R13", "1"))
    r9, r10 = pad("R9", "1"), pad("R10", "1")
    track("3V3", .3, (36.4, 19.25), (r10[0] + .8, 19.25), (r10[0], 18.35), r10, r9)

    # --- Gate drivers: G1 (Q1) and G2 (Q2) cross under the current path on the bottom layer
    gx, gy = pad("Q1", "4")
    track("G1", .25, (gx, gy), (gx, 21.2)); via("G1", (gx, 21.2), (50.5, 30))
    track("G1", .25, (gx, 21.2), (gx, 29.59), (50.5, 30), layer=B)
    x, y = pad("Q3", "3")
    track("G1", .2, (50.5, 30), (50.5, y - .4), (50.1, y), (x, y))
    rx, ry = pad("R4", "2")
    track("G1", .2, (x, y), (x, ry - .4), (x + .4, ry), (rx, ry))
    gx, gy = pad("Q2", "1")
    track("G2", .25, (gx, gy), (gx, 25.6)); via("G2", (gx, 25.6), (gx, 29.6))
    track("G2", .25, (gx, 25.6), (gx, 29.6), layer=B)
    rx, ry = pad("R5", "2")
    x, y = pad("Q3", "6")
    track("G2", .25, (gx, 29.6), (rx, ry)); track("G2", .2, (x, y), (52, y), (52 + y - ry, ry), (rx, ry))
    # Pull-up supply for both gates
    ends = [(57.2, pad(r, "1")[1]) for r in ("R5", "R4")]
    via("VIN", (57.2, 10.7), *ends)
    track("VIN", .3, (57.2, 10.7), ends[1], layer=B)
    track("VIN", .25, ends[0], pad("R5", "1")); track("VIN", .25, ends[1], pad("R4", "1"))
    x, y = pad("Q3", "1"); track("GND", .25, (x, y), (x, 31)); via("GND", (x, 31))
    x, y = pad("Q3", "4"); track("GND", .25, (x, y), (x, 33.9)); via("GND", (x, 33.9), size=.5)

    # --- Solid ground connections where large currents can flow
    x, y = pad("D1", "2"); track("GND", 1.2, (x, y), (x, y + 2)); via("GND", (x - .8, y + 2), (x, y + 2), (x + .8, y + 2))
    x, y = pad("C3", "2"); track("GND", 1.0, (x, y), (x + 2.6, y)); via("GND", (x + 1.8, y - .4), (x + 1.8, y + .5), (x + 2.6, y))
    x, y = pad("C1", "2"); track("GND", 1.0, (x, y), (x, y + 1.6)); via("GND", (x - .7, y + 1.5), (x, y + 1.6), (x + .7, y + 1.5))


def inside(x, y, poly):
    hit = False
    for (xa, ya), (xb, yb) in zip(poly, poly[1:] + poly[:1]):
        if (ya > y) != (yb > y) and x < (xb - xa) * (y - ya) / (yb - ya) + xa:
            hit = not hit
    return hit


def stitch(k, step=2.0):
    """Join the four ground layers with vias wherever there is room."""
    r, gap = .3, .25
    items = list(k.b.GetPads()) + list(k.b.GetTracks())
    texts = [d.GetBoundingBox() for d in k.b.GetDrawings() if d.GetClass() == "PTEXT"]
    texts += [f.Reference().GetBoundingBox() for f in k.b.GetFootprints() if f.Reference().IsVisible()]
    ring = [(math.cos(a * math.pi / 4) * (r + gap), math.sin(a * math.pi / 4) * (r + gap)) for a in range(8)] + [(0, 0)]
    nx, ny, n = int((W - 1.8) / step), int((H - 1.8) / step), 0
    for i in range(nx + 1):
        for j in range(ny + 1):
            x, y = .9 + i * (W - 1.8) / nx, .9 + j * (H - 1.8) / ny
            corner = [(cx, cy) for cx in (CORNER, W - CORNER) for cy in (CORNER, H - CORNER)
                      if (x < CORNER or x > W - CORNER) and (y < CORNER or y > H - CORNER)
                      and abs(cx - x) <= CORNER and abs(cy - y) <= CORNER]
            if corner and math.dist(corner[0], (x, y)) > CORNER - .8:
                continue
            if any(math.dist((x, y), h) < 3 for h in HOLES):
                continue
            if any(inside(x + dx, y + dy, a[1]) for a in AREAS for dx, dy in ring):
                continue
            if any(t.HitTest(pt(x, y), FromMM(r + gap)) for t in items) or any(t.Contains(pt(x, y)) for t in texts):
                continue
            k.via("GND", (round(x, 3), round(y, 3)))
            n += 1
    print("ground stitching vias", n)


def main():
    k = Board()
    for ref, p in PARTS.items():
        k.footprint(ref, *p)
    for i, (x, y) in enumerate(HOLES):
        k.footprint(f"H{i + 1}", "MountingHole", "MountingHole_2.7mm_M2.5", "M2.5", x, y, 0, {}).SetAttributes(pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_BOARD_ONLY)
    k.outline()
    k.text(pcbnew.F_SilkS, FRONT)
    k.text(pcbnew.B_SilkS, BACK)
    route(k)
    stitch(k)
    for i, (net, outline) in enumerate(AREAS):
        k.zone(net, F, outline, priority=i + 1, solid=True)
    edge = [(.4, .4), (W - .4, .4), (W - .4, H - .4), (.4, H - .4)]
    for layer in (F, *INNER, B):
        k.zone("GND", layer, edge)
    k.b.BuildConnectivity()
    pcbnew.SaveBoard(OUT, k.b)
    write_project()
    board = pcbnew.LoadBoard(OUT)               # reload so that the design rules apply to the fill
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(OUT, board)
    write_project()
    print("nets", board.GetNetCount() - 1, "tracks and vias", len(board.GetTracks()))


if __name__ == "__main__":
    main()
