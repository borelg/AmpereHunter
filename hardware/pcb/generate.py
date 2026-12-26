"""Place the parts and connections of the Ampere Hunter v2 PCB (KiCad 7).

    python3 generate.py            writes the unrouted board and a .dsn file
    python3 generate.py --finish   imports the routed .ses file and fills the ground planes

Route the .dsn file with freerouting between the two steps. This overwrites
ampere_hunter.kicad_pcb, so do not run it after editing the board by hand.
"""
import json
import os
import re
import sys

import pcbnew
from pcbnew import FromMM, VECTOR2I

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = "/usr/share/kicad/footprints/"
OUT = os.path.join(HERE, "ampere_hunter.kicad_pcb")
TMP = os.environ.get("ROUTE_DIR", HERE)
X0, Y0 = 100, 60                # board corner on the KiCad sheet, mm
W, H = 46, 36                   # board size, mm
XL, XR, YB = 10.2, 25.44, 33.2  # RP2040-Zero pin columns and first row; its pins are soldered in

L = [f"L{i}" for i in range(8)]
G = [f"GP{i}" for i in range(8)]
zero_left = {str(1 + i): (G + [None])[i] for i in range(9)}            # GP0 to GP8
zero_right = dict(zip("123456789", ["VUSB", "GND", "3V3", None, None, "SCL", "SDA", "SWITCH", None]))

# ref: (library, footprint, value, x, y, rotation, {pad: net})
PARTS = {
    "A1A": ("Connector_PinHeader_2.54mm", "PinHeader_1x09_P2.54mm_Vertical", "RP2040-Zero GP0-8", XL, YB, 180, zero_left),
    "A1B": ("Connector_PinHeader_2.54mm", "PinHeader_1x09_P2.54mm_Vertical", "RP2040-Zero 5V-GP14", XR, YB, 180, zero_right),
    "A1C": ("Connector_PinHeader_2.54mm", "PinHeader_1x05_P2.54mm_Vertical", "RP2040-Zero GP9-13", XL + 2.54, YB - 20.32, 90, {}),
    "J3": ("Connector_PinHeader_2.54mm", "PinHeader_1x09_P2.54mm_Horizontal", "LOGIC", 4.2, 28.4, 180,
           {**{str(1 + i): L[i] for i in range(8)}, "9": "GND"}),
    "RN1": ("Resistor_SMD", "R_Array_Convex_4x0603", "4x1k", 14.5, 28, 0,
            {"4": L[0], "3": L[1], "2": L[2], "1": L[3], "5": G[0], "6": G[1], "7": G[2], "8": G[3]}),
    "RN2": ("Resistor_SMD", "R_Array_Convex_4x0603", "4x1k", 14.5, 19, 0,
            {"4": L[4], "3": L[5], "2": L[6], "1": L[7], "5": G[4], "6": G[5], "7": G[6], "8": G[7]}),
    "J1": ("Connector_JST", "JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical", "SUPPLY IN", 9, 3.7, 0, {"1": "EXT", "2": "GND"}),
    "J2": ("Connector_JST", "JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical", "TARGET OUT", 17.5, 3.7, 0, {"1": "TARGET", "2": "GND"}),
    "JP1": ("Connector_PinHeader_2.54mm", "PinHeader_2x03_P2.54mm_Vertical", "SOURCE", 24.8, 6, 90,
            {"1": "VUSB", "3": "EXT", "5": "3V3", "2": "SEL", "4": "SEL", "6": "SEL"}),
    "F1": ("Fuse", "Fuse_1812_4532Metric_Pad1.30x3.40mm_HandSolder", "1.1A PTC", 36, 3.2, 0, {"1": "SEL", "2": "IN+"}),
    "D1": ("Diode_SMD", "D_SMB", "SMBJ5.0A", 36, 8.3, 180, {"1": "IN+", "2": "GND"}),
    "C1": ("Capacitor_THT", "CP_Radial_D10.0mm_P5.00mm", "470uF", 42.8, 16.6, 180, {"1": "IN+", "2": "GND"}),
    "U1": ("Package_SO", "VSSOP-10_3x3mm_P0.5mm", "INA228", 31.5, 15.6, 270,
           {"1": "GND", "2": "GND", "4": "SDA", "5": "SCL", "6": "3V3", "7": "GND", "8": "IN+", "9": "IN-", "10": "IN+"}),
    "C2": ("Capacitor_SMD", "C_0805_2012Metric_Pad1.18x1.45mm_HandSolder", "100nF", 28.3, 17.2, 90, {"1": "3V3", "2": "GND"}),
    "R1": ("Resistor_SMD", "R_2512_6332Metric_Pad1.40x3.35mm_HandSolder", "0.15R", 31.5, 22.1, 180, {"1": "IN+", "2": "IN-"}),
    "K1": ("Package_DIP", "DIP-6_W7.62mm", "TLP3543A", 36, 31.1, 180, {"1": "LED", "2": "GND", "4": "IN-", "6": "TARGET"}),
    "R2": ("Resistor_SMD", "R_0805_2012Metric_Pad1.20x1.40mm_HandSolder", "220", 21, 28, 0, {"1": "SWITCH", "2": "LED"}),
    "R5": ("Resistor_SMD", "R_0805_2012Metric_Pad1.20x1.40mm_HandSolder", "2.2k", 21, 19, 0, {"1": "SCL", "2": "3V3"}),
    "R6": ("Resistor_SMD", "R_0805_2012Metric_Pad1.20x1.40mm_HandSolder", "2.2k", 21, 23, 0, {"1": "SDA", "2": "3V3"}),
}
HOLES = [(3, 3), (43, 3), (3, 33), (43, 33)]
POWER = ["VUSB", "EXT", "SEL", "IN+", "IN-", "TARGET"]
LABELS = [  # text, x, y, size
    ("+SUPPLY-", 11.2, 8.4, .8), ("+TARGET-", 19, 8.4, .8),
    ("5V", 24.6, 8.6, .8), ("EXT", 27.2, 8.6, .8), ("3V3", 30, 8.6, .8), ("AH v2", 42, 24.3, 1),
] + [(str(i), 6.9, 28.4 - 2.54 * i, .9) for i in range(8)] + [("G", 6.9, 8.08, .9)]
BACK_LABELS = [
    ("AMPERE", 39, 6.4, 1.3), ("HUNTER v2", 39, 8.6, 1.3), ("borelg/AmpereHunter", 38.7, 10.8, .8),
    ("CERN-OHL-P-2.0", 39.5, 20.4, .8), ("UNTESTED", 39.5, 22.2, .9), ("PROTOTYPE", 39.5, 24, .9),
    ("LOGIC: 3.3 V MAX", 12.4, 8.5, .8)]
REFS = {"C2": (28.3, 14.7), "F1": (36, 3.2), "D1": (36, 8.3), "C1": (44, 22.6), "K1": (32.2, 28.5), "R1": (31.5, 22.1),
        "U1": (34.4, 12.6)}


def set_widths(path):
    """KiCad 7 scripts export every net in one class: give the router wider classes too."""
    s = open(path).read()
    a = s.index("(class kicad_default")
    b = s.index("(circuit", a)
    wide = [f'"{n}"' if "-" in n else n for n in POWER]
    words = [w for w in s[a:b].split() if w not in wide + ["3V3"]]
    end = s.index("(wiring", b)
    rest = s[b:end]
    rest = rest[:rest.rindex(")")]          # keep the parenthesis that closes "network"
    out = " ".join(words) + "\n" + rest.replace("(width 200)", "(width 250)")
    for name, group, width in (("Power", wide, 800), ("Supply", ["3V3"], 400)):
        out += f"    (class {name} {' '.join(group)}\n" + rest.replace("(width 200)", f"(width {width})")
    open(path, "w").write(s[:a] + out + "  )\n  " + s[end:])


def pt(x, y):
    return VECTOR2I(FromMM(X0 + x), FromMM(Y0 + y))


def write_project():
    """Track widths and design rules live in the KiCad project file."""
    def cls(name, track, via, drill):
        return {"name": name, "clearance": .15, "track_width": track, "via_diameter": via, "via_drill": drill,
                "microvia_diameter": .3, "microvia_drill": .1, "diff_pair_gap": .25, "diff_pair_width": .2,
                "diff_pair_via_gap": .25, "bus_width": 12, "wire_width": 6, "line_style": 0,
                "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)"}
    with open(OUT.replace("_pcb", "_pro"), "w") as f:
        json.dump({"meta": {"filename": "ampere_hunter.kicad_pro", "version": 1},
                   "board": {"design_settings": {"rules": {
                       "min_clearance": .15, "min_track_width": .15, "min_copper_edge_clearance": .3,
                       "min_through_hole_diameter": .3, "min_hole_to_hole": .25, "min_hole_clearance": .19, "min_via_diameter": .5}}},
                   "net_settings": {"meta": {"version": 3},
                                    "classes": [cls("Default", .25, .6, .3), cls("Power", .8, .9, .45)],
                                    "netclass_patterns": [{"netclass": "Power", "pattern": n} for n in POWER]}},
                  f, indent=2)
        f.write("\n")


def build():
    b = pcbnew.BOARD()
    ds = b.GetDesignSettings()
    ds.m_TrackMinWidth = FromMM(.15)
    ds.m_CopperEdgeClearance = FromMM(.3)
    names = {n for p in PARTS.values() for n in p[6].values() if n}
    nets = {}
    for n in sorted(names):
        nets[n] = pcbnew.NETINFO_ITEM(b, n)
        b.Add(nets[n])
    for ref, (lib, fp, val, x, y, rot, pads) in PARTS.items():
        f = pcbnew.FootprintLoad(LIB + lib + ".pretty", fp)
        f.SetReference(ref); f.SetValue(val); f.SetPosition(pt(x, y)); f.SetOrientationDegrees(rot)
        f.SetFPID(pcbnew.LIB_ID(lib, fp))
        b.Add(f)
        if ref == "A1C":  # the three pin rows form one ring, so their outlines touch on purpose
            for g in [g for g in f.GraphicalItems() if g.GetLayer() == pcbnew.F_CrtYd]:
                f.Delete(g)
        for p in f.Pads():
            n = pads.get(p.GetNumber())
            if n:
                p.SetNet(nets[n])
        r = f.Reference()
        r.SetTextSize(VECTOR2I(FromMM(.8), FromMM(.8))); r.SetTextThickness(FromMM(.12))
        if ref in REFS:
            r.SetPosition(pt(*REFS[ref])); r.SetTextAngleDegrees(0)
        if ref.startswith(("A1", "J")):
            r.SetVisible(False)
    for i, (x, y) in enumerate(HOLES):
        f = pcbnew.FootprintLoad(LIB + "MountingHole.pretty", "MountingHole_2.2mm_M2")
        f.SetReference(f"H{i + 1}"); f.SetPosition(pt(x, y)); f.Reference().SetVisible(False)
        b.Add(f)
    s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_RECT)
    s.SetStart(pt(0, 0)); s.SetEnd(pt(W, H)); s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(FromMM(.1))
    b.Add(s)
    for layer, labels in ((pcbnew.F_SilkS, LABELS), (pcbnew.B_SilkS, BACK_LABELS)):
        for t, x, y, size in labels:
            o = pcbnew.PCB_TEXT(b)
            o.SetText(t); o.SetPosition(pt(x, y)); o.SetLayer(layer); o.SetMirrored(layer == pcbnew.B_SilkS)
            o.SetTextSize(VECTOR2I(FromMM(size), FromMM(size))); o.SetTextThickness(FromMM(max(.12, size * .15)))
            b.Add(o)
    # Tracks that matter for accuracy or that the router cannot place, drawn by hand.
    def pad(r, n):
        q = next(p for p in b.FindFootprintByReference(r).Pads() if p.GetNumber() == n).GetPosition()
        return pcbnew.ToMM(q.x) - X0, pcbnew.ToMM(q.y) - Y0

    def track(net, width, *path, layer=pcbnew.F_Cu):
        for p, q in zip(path, path[1:]):
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pt(*p)); t.SetEnd(pt(*q)); t.SetWidth(FromMM(width)); t.SetLayer(layer)
            t.SetNet(nets[net]); t.SetLocked(True); b.Add(t)

    def via(net, p, size=.6, drill=.3):
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pt(*p)); v.SetWidth(FromMM(size)); v.SetDrill(FromMM(drill))
        v.SetNet(nets[net]); v.SetLocked(True); b.Add(v)

    # Kelvin sensing: from the sensor to the inner edges of R1
    for net, pin, rp, dx in (("IN+", "10", "1", -.45), ("IN-", "9", "2", .45)):
        (ax, ay), (cx, cy) = pad("U1", pin), pad("R1", rp)
        ex = cx + dx
        track(net, .2, (ax, ay), (ax, ay + 1.4), (ex, ay + 1.4 + abs(ex - ax)), (ex, cy))
    # Target current: F1, D1, C1, R1, K1 in one wide path, separate from the sense tracks
    cx, cy = pad("C1", "1")
    dx, dy = pad("D1", "1")
    track("IN+", 1, pad("F1", "2"), (dx, dy))
    track("IN+", 1.2, (dx, dy), (cx, dy + abs(cx - dx)), (cx, cy))
    track("IN-", 1, pad("R1", "2"), pad("K1", "4"))
    rx, ry = pad("R1", "1")
    track("IN+", 1.5, (cx, cy), (cx, ry - 1.5), (cx - 1.5, ry), (rx, ry))
    ux, uy = pad("U1", "8")
    track("IN+", .25, (ux, uy), (ux, uy - 1.5), (rx + .5, uy - 1.5), (rx + .5, ry))
    # Ground of the sensor
    gx, gy = pad("U1", "7")
    track("GND", .25, (gx, gy), (gx, gy - 2.2), (gx - .2, gy - 2.4)); via("GND", (gx - .2, gy - 2.4))
    track("3V3", .3, pad("U1", "6"), (28.9, pad("U1", "6")[1]), pad("C2", "1"))
    b.BuildConnectivity()
    return b


def import_routes(b, path):
    """Add the router's tracks and vias (KiCad 7 can only import them from its GUI)."""
    s = open(path).read()
    unit = int(re.search(r"\(resolution um (\d+)\)", s[s.index("(routes"):]).group(1))
    nm = lambda v: round(float(v) * 1000 / unit)
    layers = {"F.Cu": pcbnew.F_Cu, "B.Cu": pcbnew.B_Cu}
    for chunk in s[s.index("(network_out"):].split("(net ")[1:]:
        net = b.FindNet(re.match(r'"?([^"\s]+)"?', chunk).group(1))
        assert net
        for layer, width, coords in re.findall(r"\(path (\S+) (\S+)([^)]*)\)", chunk):
            c = [nm(v) for v in coords.split()]
            pts = [VECTOR2I(x, -y) for x, y in zip(c[::2], c[1::2])]
            for p, q in zip(pts, pts[1:]):
                t = pcbnew.PCB_TRACK(b)
                t.SetStart(p); t.SetEnd(q); t.SetWidth(nm(width)); t.SetLayer(layers[layer]); t.SetNet(net)
                b.Add(t)
        for size, drill, x, y in re.findall(r'\(via "?Via\[0-1\]_(\d+):(\d+)_um"? (\S+) (\S+)', chunk):
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(VECTOR2I(nm(x), -nm(y))); v.SetWidth(FromMM(int(size) / 1000))
            v.SetDrill(FromMM(int(drill) / 1000)); v.SetNet(net); b.Add(v)


def finish(b):
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        z = pcbnew.ZONE(b)
        z.SetLayer(layer); z.SetNet(b.FindNet("GND")); z.SetLocalClearance(FromMM(.2)); z.SetMinThickness(FromMM(.2))
        z.SetThermalReliefGap(FromMM(.25)); z.SetThermalReliefSpokeWidth(FromMM(.4))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        o = z.Outline(); o.NewOutline()
        for x, y in ((.4, .4), (W - .4, .4), (W - .4, H - .4), (.4, H - .4)):
            o.Append(pt(x, y))
        b.Add(z)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())


if __name__ == "__main__":
    dsn, ses = (os.path.join(TMP, "ampere_hunter" + e) for e in (".dsn", ".ses"))
    board = build()
    if "--finish" in sys.argv:
        pcbnew.SaveBoard(OUT, board)
        write_project()
        board = pcbnew.LoadBoard(OUT)
        import_routes(board, ses)
        finish(board)
        pcbnew.SaveBoard(OUT, board)
        write_project()
    else:
        pcbnew.SaveBoard(OUT, board)
        write_project()
        assert pcbnew.ExportSpecctraDSN(pcbnew.LoadBoard(OUT), dsn)
        set_widths(dsn)
    print("nets", board.GetNetCount() - 1, "tracks", len(board.GetTracks()))
