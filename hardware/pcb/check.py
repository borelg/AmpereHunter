"""Run KiCad's design-rule check on the PCB: python3 check.py [report.txt]"""
import os
import re
import sys
import tempfile

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
report = sys.argv[1] if len(sys.argv) > 1 else os.path.join(tempfile.gettempdir(), "drc.txt")
board = pcbnew.LoadBoard(os.environ.get("BOARD", os.path.join(HERE, "ampere_hunter.kicad_pcb")))
ds = board.GetDesignSettings()
ds.m_MinClearance = ds.m_TrackMinWidth = pcbnew.FromMM(.15)
ds.m_CopperEdgeClearance = pcbnew.FromMM(.3)
ds.m_HoleClearance = pcbnew.FromMM(.19)  # the USB-C maker's own footprint has 0.194 mm
pcbnew.WriteDRCReport(board, report, pcbnew.EDA_UNITS_MILLIMETRES, True)
text = open(report).read()
kinds = {}
for kind, severity in re.findall(r"^\[(\w+)\].*?Severity: (\w+)", text, re.S | re.M):
    kinds[(severity, kind)] = kinds.get((severity, kind), 0) + 1
for (severity, kind), n in sorted(kinds.items()):
    print(f"{severity:8} {kind:28} {n}")
missing = int(re.search(r"Found (\d+) unconnected", text).group(1))
errors = sum(n for (severity, _), n in kinds.items() if severity == "error")
print(f"{errors} errors, {missing} unconnected")


# The 1 A path must be connected through tracks of at least 0.7 mm. The rule check cannot see this.
WIDE = [("J1.1", "F1.1"), ("F1.2", "D1.1"), ("D1.1", "C1.1"), ("C1.1", "R1.1"), ("R1.2", "K1.6"),
        ("K1.4", "J2.1")]


def pad(name):
    ref, number = name.split(".")
    return next(p for p in board.FindFootprintByReference(ref).Pads() if p.GetNumber() == number)


def wide_links(net):
    """Groups of pads and track ends of one net joined by wide tracks (plus vias)."""
    items = [t for t in board.GetTracks() if t.GetNetname() == net
             and (t.GetClass() == "PCB_VIA" or t.GetWidth() >= pcbnew.FromMM(.7))]
    items += [p for p in board.GetPads() if p.GetNetname() == net]
    group = list(range(len(items)))

    def root(i):
        while group[i] != i:
            i = group[i]
        return i

    def layers(x):
        return {n for n in (pcbnew.F_Cu, pcbnew.B_Cu) if x.IsOnLayer(n)}
    for i, x in enumerate(items):
        if x.GetClass() != "PCB_TRACK":
            continue
        for j, y in enumerate(items):
            ends = (y.GetStart(), y.GetEnd()) if y.GetClass() == "PCB_TRACK" else ()
            if i != j and layers(x) & layers(y) and (
                    y.HitTest(x.GetStart()) or y.HitTest(x.GetEnd()) or any(x.HitTest(e) for e in ends)):
                group[root(i)] = root(j)
    return {(q.GetParent().GetReference() + "." + q.GetNumber()): root(i)
            for i, q in enumerate(items) if q.GetClass() == "PAD"}


thin = 0
for a, b in WIDE:
    net = pad(a).GetNetname()
    assert net == pad(b).GetNetname(), (a, b)
    links = wide_links(net)
    if links[a] != links[b]:
        thin += 1
        print(f"thin or missing track between {a} and {b} ({net})")
print("1 A path:", "wide all the way" if not thin else "NOT wide")


# Low noise: the inner layers are solid ground, and no digital track enters the sensing area on any layer.
def mm(p):
    return pcbnew.ToMM(p.x) - 100, pcbnew.ToMM(p.y) - 60


AREA = (31.6, 9, 42.5, 27)  # R1, input filter, sensor inputs and K1 output: x1, y1, x2, y2
ANALOG = {"IN+", "IN-", "SNS+", "SNS-", "TARGET", "3V3A", "GND"}
noisy = set()
for t in board.GetTracks():
    if t.GetClass() == "PCB_TRACK" and t.GetLayer() in (pcbnew.In1_Cu, pcbnew.In2_Cu):
        noisy.add("track on an inner layer: " + t.GetNetname())
    (xa, ya), (xb, yb) = mm(t.GetStart()), mm(t.GetEnd())
    for i in range(21):
        x, y = xa + (xb - xa) * i / 20, ya + (yb - ya) * i / 20
        if AREA[0] < x < AREA[2] and AREA[1] < y < AREA[3] and t.GetNetname() not in ANALOG:
            noisy.add("digital track in the sensing area: " + t.GetNetname())
# Kelvin sensing: each filter resistor meets the 1 A path through one thin track only, inside R1.
for ref, r1 in (("R3.2", "R1.1"), ("R4.2", "R1.2")):
    p = pad(ref)
    ends = [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetNetname() == p.GetNetname()
            and (p.HitTest(t.GetStart()) or p.HitTest(t.GetEnd()))]
    if len(ends) != 1 or ends[0].GetWidth() > pcbnew.FromMM(.3):
        noisy.add(f"{ref} must have exactly one thin track to {r1}, found {len(ends)}")
for line in sorted(noisy):
    print(line)
for z in board.Zones():
    if z.GetLayer() in (pcbnew.In1_Cu, pcbnew.In2_Cu):
        fill = z.GetFilledPolysList(z.GetLayer())
        print(f"{board.GetLayerName(z.GetLayer())}: {fill.OutlineCount()} piece(s) of ground, "
              f"{100 * fill.Area() / z.Outline().Area():.0f} % copper")
        if fill.OutlineCount() != 1:
            noisy.add("split plane")
print("Low-noise layout:", "OK" if not noisy else "NOT OK")
sys.exit(bool(errors or missing or thin or noisy))
