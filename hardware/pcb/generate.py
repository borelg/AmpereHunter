"""Place the parts and connections of the Ampere Hunter v2 PCB (KiCad 7).

    python3 generate.py            writes the unrouted board and a .dsn file
    python3 generate.py --finish   imports the routed .ses file, adds ground vias and fills the planes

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
W, H = 43, 36                   # board size, mm
XL, XR, YB = 10.2, 25.44, 33.2  # RP2040-Zero pin columns and first row; its pins are soldered in

L = [f"L{i}" for i in range(8)]
G = [f"GP{i}" for i in range(8)]
zero_left = {str(1 + i): (G + [None])[i] for i in range(9)}            # GP0 to GP8
zero_right = dict(zip("123456789", [None, "GND", "3V3", None, None, "SCL", "SDA", "SWITCH", None]))
zero_right["5"] = "ALERT"

# ref: (library, footprint, value, x, y, rotation, {pad: net})
PARTS = {
    "A1A": ("Connector_PinHeader_2.54mm", "PinHeader_1x09_P2.54mm_Vertical", "RP2040-Zero GP0-8", XL, YB, 180, zero_left),
    "A1B": ("Connector_PinHeader_2.54mm", "PinHeader_1x09_P2.54mm_Vertical", "RP2040-Zero 5V-GP14", XR, YB, 180, zero_right),
    "A1C": ("Connector_PinHeader_2.54mm", "PinHeader_1x05_P2.54mm_Vertical", "RP2040-Zero GP9-13", XL + 2.54, YB - 20.32, 90, {}),
    "J3": ("Connector_PinHeader_2.54mm", "PinHeader_1x09_P2.54mm_Horizontal", "LOGIC", 4.2, 28.4, 180,
           {**{str(1 + i): L[i] for i in range(8)}, "9": "GND"}),
    "RN1": ("Resistor_SMD", "R_Array_Convex_4x0603", "4x1k", 14.5, 28, 0,
            {"4": L[0], "3": L[1], "2": L[2], "1": L[3], "5": G[0], "6": G[1], "7": G[2], "8": G[3]}),
    "RN2": ("Resistor_SMD", "R_Array_Convex_4x0603", "4x1k", 14.5, 18, 0,
            {"4": L[4], "3": L[5], "2": L[6], "1": L[7], "5": G[4], "6": G[5], "7": G[6], "8": G[7]}),
    # Target current runs in one direction: J1, F1, D1, C1 along the top, then R1, K1, J2 down the right side
    "J1": ("Connector_JST", "JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical", "SUPPLY IN", 9.3, 3.7, 0, {"1": "SUPPLY", "2": "GND"}),
    "F1": ("Fuse", "Fuse_1812_4532Metric_Pad1.30x3.40mm_HandSolder", "1.1A PTC", 18.6, 3.2, 0, {"1": "SUPPLY", "2": "IN+"}),
    "D1": ("Diode_SMD", "D_SMB", "SMBJ5.0A", 18.6, 8, 180, {"1": "IN+", "2": "GND"}),
    "C1": ("Capacitor_THT", "CP_Radial_D10.0mm_P5.00mm", "470uF", 28.5, 8.2, 90, {"1": "IN+", "2": "GND"}),
    "R1": ("Resistor_SMD", "R_2512_6332Metric_Pad1.40x3.35mm_HandSolder", "0.15R", 38.65, 12.5, 270, {"1": "IN+", "2": "IN-"}),
    "K1": ("Package_DIP", "DIP-6_W7.62mm", "TLP3543A", 30, 20.9, 0, {"1": "LED", "2": "GND", "4": "TARGET", "6": "IN-"}),
    "J2": ("Connector_JST", "JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical", "TARGET OUT", 30.5, 32, 0, {"1": "TARGET", "2": "GND"}),
    # Sensor with its input filter (R3, R4, C3) and supply filter (R7, C2)
    "U1": ("Package_SO", "VSSOP-10_3x3mm_P0.5mm", "INA228", 30.5, 13.25, 0,
           {"1": "GND", "2": "GND", "3": "ALERT", "4": "SDA", "5": "SCL", "6": "3V3A", "7": "GND", "8": "IN+",
            "9": "SNS-", "10": "SNS+"}),
    "R3": ("Resistor_SMD", "R_0603_1608Metric", "10", 35.25, 10.2, 0, {"1": "SNS+", "2": "IN+"}),
    "R4": ("Resistor_SMD", "R_0603_1608Metric", "10", 35.25, 14.8, 0, {"1": "SNS-", "2": "IN-"}),
    "C3": ("Capacitor_SMD", "C_0603_1608Metric", "1uF", 35.35, 12.5, 90, {"1": "SNS-", "2": "SNS+"}),
    "C2": ("Capacitor_SMD", "C_0603_1608Metric", "1uF", 31.5, 16.2, 0, {"1": "GND", "2": "3V3A"}),
    "R7": ("Resistor_SMD", "R_0603_1608Metric", "10", 31.5, 17.9, 0, {"1": "3V3", "2": "3V3A"}),
    "R2": ("Resistor_SMD", "R_0805_2012Metric_Pad1.20x1.40mm_HandSolder", "220", 21, 16, 0, {"1": "LED", "2": "SWITCH"}),
    "R6": ("Resistor_SMD", "R_0805_2012Metric_Pad1.20x1.40mm_HandSolder", "2.2k", 21, 18.4, 0, {"1": "3V3", "2": "SDA"}),
    "R5": ("Resistor_SMD", "R_0805_2012Metric_Pad1.20x1.40mm_HandSolder", "2.2k", 21, 20.8, 0, {"1": "3V3", "2": "SCL"}),
}
HOLES = [(3, 3), (40, 3), (3, 33), (40, 33)]
BY_HAND = ["SUPPLY", "IN+", "IN-", "TARGET", "SNS+", "SNS-", "ALERT"]
POWER = ["SUPPLY", "IN+", "IN-", "TARGET"]
LABELS = [  # text, x, y, size
    ("+SUPPLY-", 11, 8.7, .9), ("+TARGET-", 31.75, 28.6, .9),
] + [(str(i), 6.9, 28.4 - 2.54 * i, .9) for i in range(8)] + [("G", 6.9, 8.08, .9)]
BACK_LABELS = [
    ("AMPERE", 17.8, 15.4, 1.5), ("HUNTER v2", 17.8, 17.8, 1.5), ("borelg/AmpereHunter", 17.8, 20.2, .8),
    ("CERN-OHL-P-2.0", 17.8, 21.8, .8), ("UNTESTED PROTOTYPE", 17.8, 23.8, .8),
    ("LOGIC: 3.3 V MAX", 17.8, 26.4, .9), ("SUPPLY: 5 V MAX", 17.8, 28.2, .9)]
REFS = {"F1": (18.6, 3.2), "D1": (18.6, 8), "C1": (34.8, 2.2), "K1": (33.8, 23.4), "R1": (38.65, 12.5), "U1": (30.5, 13.25),
        "R3": (35, 8.95), "R4": (35, 16.1), "C3": (32.8, 10.2), "C2": (28.6, 16.2), "R7": (28.6, 17.9),
        "R2": (18.3, 16), "R6": (18.3, 18.4), "R5": (18.3, 20.8)}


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


INNER = (pcbnew.In1_Cu, pcbnew.In2_Cu)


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
    b.SetCopperLayerCount(4)
    for layer in INNER:  # ground only: no tracks
        b.SetLayerType(layer, pcbnew.LT_POWER)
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
            r.SetPosition(pt(*REFS[ref])); r.SetTextAngleDegrees(rot if ref in ("C1", "C3") else 0)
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

    # Target current, on the top layer only
    x1, y1 = pad("J1", "1")
    x2, y2 = pad("F1", "1")
    track("SUPPLY", 1.2, (x1, y1), (x1 + 2.2, y1 - 2.2), (x2 - .3, y1 - 2.2), (x2, y1 - 1.9), (x2, y2))
    dx, dy = pad("D1", "1")
    cx, cy = pad("C1", "1")
    rx, ry = pad("R1", "1")
    track("IN+", 1.5, pad("F1", "2"), (pad("F1", "2")[0], dy))
    track("IN+", 1.5, (dx, dy), (cx - .2, dy), (cx, cy))
    track("IN+", 1.5, (cx, cy), (rx - 1.25, cy), (rx, ry))
    sx, sy = pad("R1", "2")
    kx, ky = pad("K1", "6")
    track("IN-", 1.5, (sx, sy), (sx, ky - .8), (kx, ky))
    tx, ty = pad("K1", "4")
    jx, jy = pad("J2", "1")
    track("TARGET", 1.2, (tx, ty), (tx, 28), (tx - .9, 28.9), (jx + .9, 28.9), (jx, 29.8), (jx, jy))
    # Kelvin sensing: from the inner edges of R1 through the filter, mirrored about the middle of R1
    mid = (ry + sy) / 2
    for net, sns, res, cap, pin, m in (("IN+", "SNS+", "R3", "2", "10", -1), ("IN-", "SNS-", "R4", "1", "9", 1)):
        fx, fy = pad(res, "2")
        gx, gy = pad(res, "1")
        qx, qy = pad("C3", cap)
        px, py = pad("U1", pin)
        track(net, .25, (rx, mid + m * 2.7), (rx, mid + m * 1.9), (fx + .4, mid + m * 1.9), (fx, fy))
        track(sns, .25, (gx, gy), (gx, qy + m * (qx - gx)), (qx, qy))
        track(sns, .2, (px, py), (33.8, py), (33.8 + abs(qy - py), qy), (qx, qy))
    # Sensor supply, ground pins and voltage reading
    vx, vy = pad("U1", "6")
    c2x, c2y = pad("C2", "2")
    track("3V3A", .3, (vx, vy), (vx, c2y - abs(vx - c2x)), (c2x, c2y), pad("R7", "2"))
    gx, gy = pad("C2", "1")
    track("GND", .4, (gx, gy), (gx - 1, gy)); via("GND", (gx - 1, gy))
    px, py = pad("U1", "7")
    track("GND", .25, (px, py), (30.4, py)); via("GND", (30.4, py))
    for n in "12":
        px, py = pad("U1", n)
        track("GND", .25, (px, py), (29.6, py))
    track("GND", .25, (29.6, 12.25), (29.6, 12.75)); via("GND", (29.6, 12.4))
    px, py = pad("U1", "8")
    track("IN+", .25, (px, py), (31.3, py), (31.15, py - .15), (31.15, 12.5)); via("IN+", (31.15, 12.4))
    track("IN+", .25, (31.15, 12.4), (31.15, cy + 2.65), (cx, cy), layer=pcbnew.B_Cu)
    # Data-ready line, on the bottom layer to stay clear of the supply filter
    px, py = pad("U1", "3")
    ax, ay = pad("A1B", "5")
    track("ALERT", .2, (px, py), (29.3, py), (29.55, py + .25)); via("ALERT", (29.55, py + .3))
    track("ALERT", .25, (29.55, py + .3), (29.55, 14.6), (28.95, 15.2), (28.95, ay - (28.95 - ax)), (ax, ay),
          layer=pcbnew.B_Cu)
    # Sensor clock, also below the filter
    px, py = pad("U1", "5")
    ax, ay = pad("A1B", "6")
    track("SCL", .2, (px, py), (px, py + .8)); via("SCL", (px, py + .8))
    track("SCL", .25, (px, py + .8), (px, ay - (px - ax)), (ax, ay), layer=pcbnew.B_Cu)
    # Logic inputs: eight parallel lanes, one between each pair of RP2040-Zero pins
    for i, net in enumerate(L):
        lx, ly = pad("J3", str(i + 1))
        lane = YB - 2.54 * i - 1.27
        qx, qy = pad("RN1" if i < 4 else "RN2", str(4 - i % 4))
        track(net, .25, (lx, ly), (5.3, ly), (5.3 + lane - ly, lane), (10.7, lane), (10.7 + abs(lane - qy), qy), (qx, qy))
        # and back to the RP2040-Zero on the bottom layer
        qx, qy = pad("RN1" if i < 4 else "RN2", str(5 + i % 4))
        gx, gy = pad("A1A", str(i + 1))
        track(G[i], .25, (qx, qy), (16.7, qy)); via(G[i], (16.7, qy))
        track(G[i], .25, (16.7, qy), (16.2, qy), (16.2 - abs(gy - qy), gy), (gx, gy), layer=pcbnew.B_Cu)
    # Several ground vias beside the protection diode, outside its pad
    gx, gy = pad("D1", "2")
    track("GND", 1.2, (gx, gy), (gx, gy + 1.95))
    for x in (gx - .8, gx, gx + .8):
        via("GND", (x, gy + 1.95))
    track("GND", .6, (gx - .8, gy + 1.95), (gx + .8, gy + 1.95))
    for layer in INNER:
        plane(b, layer)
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
        if net.GetNetname() in BY_HAND:  # a second track here would spoil the sensing at R1
            continue
        for layer, width, coords in re.findall(r"\(path (\S+) (\S+)([^)]*)\)", chunk):
            c = [nm(v) for v in coords.split()]
            pts = [VECTOR2I(x, -y) for x, y in zip(c[::2], c[1::2])]
            for p, q in zip(pts, pts[1:]):
                t = pcbnew.PCB_TRACK(b)
                t.SetStart(p); t.SetEnd(q); t.SetWidth(nm(width)); t.SetLayer(layers[layer]); t.SetNet(net)
                b.Add(t)
        for size, drill, x, y in re.findall(r'\(via "?Via\[0-3\]_(\d+):(\d+)_um"? (\S+) (\S+)', chunk):
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(VECTOR2I(nm(x), -nm(y))); v.SetWidth(FromMM(int(size) / 1000))
            v.SetDrill(FromMM(int(drill) / 1000)); v.SetNet(net); b.Add(v)


def plane(b, layer):
    z = pcbnew.ZONE(b)
    z.SetLayer(layer); z.SetNet(b.FindNet("GND")); z.SetLocalClearance(FromMM(.25)); z.SetMinThickness(FromMM(.2))
    z.SetThermalReliefGap(FromMM(.25)); z.SetThermalReliefSpokeWidth(FromMM(.5))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    o = z.Outline(); o.NewOutline()
    for x, y in ((.4, .4), (W - .4, .4), (W - .4, H - .4), (.4, H - .4)):
        o.Append(pt(x, y))
    b.Add(z)


def stitch(b, step=2.0):
    """Join the four ground layers with vias wherever there is room."""
    gnd = b.FindNet("GND")
    size, drill, gap = FromMM(.6), FromMM(.3), FromMM(.25)
    items = [(p, p.GetNetname() != "GND" or True) for p in b.GetPads()]
    items += [(t, t.GetNetname() != "GND" or t.GetClass() == "PCB_VIA") for t in b.GetTracks()]
    items = [i for i, keep in items if keep]
    texts = [d.GetBoundingBox() for d in b.GetDrawings() if d.GetClass() == "PTEXT"]
    n = 0
    nx, ny = int((W - 1.6) / step), int((H - 1.6) / step)
    for i in range(nx + 1):
        for j in range(ny + 1):
            p = pt(.8 + i * (W - 1.6) / nx, .8 + j * (H - 1.6) / ny)
            if any(it.HitTest(p, size // 2 + gap) for it in items) or any(t.Contains(p) for t in texts):
                continue
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(p); v.SetWidth(size); v.SetDrill(drill); v.SetNet(gnd); b.Add(v)
            n += 1
    print("ground stitching vias", n)


def finish(b):
    stitch(b)
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        plane(b, layer)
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
