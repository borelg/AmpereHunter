"""Check the board: python3 check.py [report.txt]

1. KiCad's design-rule check
2. every pin of the schematic is on the same net of the board
3. the target current runs through wide copper only
4. the low-noise layout rules
"""
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ElementTree

import pcbnew
from pcbnew import FromMM, VECTOR2I

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp()
report = sys.argv[1] if len(sys.argv) > 1 else os.path.join(TMP, "drc.txt")
path = os.environ.get("BOARD", os.path.join(HERE, "ampere_hunter.kicad_pcb"))        # BOARD: check another file
board = pcbnew.LoadBoard(path)
problems = 0


def result(name, faults):
    global problems
    problems += len(faults)
    print(f"{name}: {'OK' if not faults else 'NOT OK'}")
    for f in sorted(faults):
        print("   ", f)


# 1. Design rules
ds = board.GetDesignSettings()
ds.m_MinClearance = ds.m_TrackMinWidth = FromMM(.15)
ds.m_CopperEdgeClearance = FromMM(.3)
pcbnew.WriteDRCReport(board, report, pcbnew.EDA_UNITS_MILLIMETRES, True)
text = open(report).read()
kinds = {}
for kind, severity in re.findall(r"^\[(\w+)\].*?Severity: (\w+)", text, re.S | re.M):
    kinds[(severity, kind)] = kinds.get((severity, kind), 0) + 1
for (severity, kind), n in sorted(kinds.items()):
    print(f"{severity:8} {kind:28} {n}")
missing = int(re.search(r"Found (\d+) unconnected", text).group(1))
errors = sum(n for (severity, _), n in kinds.items() if severity == "error")
result("Design rules", ([f"{errors} errors"] if errors else []) + ([f"{missing} unconnected"] if missing else []))

# KiCad silently moves a stray track to the net of the copper it touches when it loads a board.
# Compare with the net written in the file, so that a wrong track cannot hide.
source = open(path).read()
names = dict(re.findall(r'^  \(net (\d+) "([^"]*)"\)', source, re.M))
written = {i: names[n] for n, i in re.findall(r"^  \((?:segment|via) .*\(net (\d+)\) \(tstamp ([0-9a-f-]+)\)", source, re.M)}
tracks = {t.m_Uuid.AsString(): t.GetNetname() for t in board.GetTracks()}
if written.keys() != tracks.keys():
    sys.exit("cannot match the tracks with the file")
result(f"All {len(tracks)} tracks and vias keep their net",
       [f"{written[i]} track touches {net}" for i, net in tracks.items() if written[i] != net])

# 2. Schematic against board
netlist = os.path.join(TMP, "netlist.xml")
subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml", "-o", netlist,
                os.path.join(HERE, "ampere_hunter.kicad_sch")], check=True, capture_output=True)
root = ElementTree.parse(netlist).getroot()
drawn = {(n.get("ref"), n.get("pin")): net.get("name") for net in root.iter("net") for n in net}
drawn = {k: "" if v.startswith("unconnected-") else v for k, v in drawn.items()}
placed = {(p.GetParent().GetReference(), p.GetNumber()): p.GetNetname() for p in board.GetPads()
          if not p.GetParent().GetReference().startswith("H")}
faults = [f"{k[0]}.{k[1]}: schematic {drawn.get(k)!r}, board {placed.get(k)!r}"
          for k in drawn.keys() | placed.keys() if drawn.get(k) != placed.get(k)]
values = {c.get("ref"): (c.findtext("value"), c.findtext("footprint")) for c in root.iter("comp")}
for f in board.GetFootprints():
    ref = f.GetReference()
    if not ref.startswith("H") and values.get(ref) != (f.GetValue(), f.GetFPIDAsString()):
        faults.append(f"{ref}: schematic {values.get(ref)}, board {(f.GetValue(), f.GetFPIDAsString())}")
result(f"Schematic and board agree on {len(drawn)} pins", faults)


# 3. Target current: consecutive pads must stay joined after 1 mm is trimmed from every copper edge,
# so the copper between them is at least 2 mm wide everywhere.
def pad(name):
    ref, number = name.split(".")
    return next(p for p in board.FindFootprintByReference(ref).Pads() if p.GetNumber() == number)


CURRENT = [("J1.2", "F1.1"), ("F1.2", "D1.1"), ("F1.2", "C3.1"), ("F1.2", "R1.1"), ("R1.2", "Q1.5"), ("R1.2", "Q1.6"),
           ("R1.2", "Q1.7"), ("R1.2", "Q1.8"), ("Q1.1", "J1.3"), ("Q1.2", "J1.3"), ("Q1.3", "J1.3"), ("C1.1", "J1.3")]
faults = []
for a, b in CURRENT:
    net = pad(a).GetNetname()
    if net != pad(b).GetNetname():
        faults.append(f"{a} and {b} are on different nets")
        continue
    core = pcbnew.SHAPE_POLY_SET()
    for z in board.Zones():
        if z.GetNetname() == net and z.GetLayer() == pcbnew.F_Cu:
            core.Append(z.GetFilledPolysList(pcbnew.F_Cu))
    core.Inflate(-FromMM(1), 16)
    touching = []
    for name in (a, b):
        c = pad(name).GetPosition()
        touching.append({i for i in range(core.OutlineCount())
                         if pcbnew.SHAPE_POLY_SET(core.Outline(i)).Collide(c, FromMM(2))})
    if not touching[0] & touching[1]:
        faults.append(f"narrow or missing copper between {a} and {b}")
result("Target current path at least 2 mm wide", faults)


# 4. Low noise
def mm(p):
    return pcbnew.ToMM(p.x) - 100, pcbnew.ToMM(p.y) - 60


AREA = (42.3, 7, 65, 28.5)       # resistors, range switches, sensor inputs: x1, y1, x2, y2
QUIET = {"/SUPPLY", "VIN", "/A", "/B", "OUT", "/SNS+", "/SNS-", "/3V3A", "/G1", "/G2", "/REF", "GND"}
faults = set()
for t in board.GetTracks():
    if t.GetClass() == "PCB_TRACK" and t.GetLayer() in (pcbnew.In1_Cu, pcbnew.In2_Cu):
        faults.add("track on an inner layer: " + t.GetNetname())
    (xa, ya), (xb, yb) = mm(t.GetStart()), mm(t.GetEnd())
    for i in range(21):
        x, y = xa + (xb - xa) * i / 20, ya + (yb - ya) * i / 20
        if AREA[0] < x < AREA[2] and AREA[1] < y < AREA[3] and t.GetNetname() not in QUIET:
            if not (t.GetNetname() == "CMP" and y > 28):       # comparator output leaves at the lower edge
                faults.add("digital track in the sensing area: " + t.GetNetname())
# Kelvin sensing: each filter resistor meets the current path through one thin track, which ends on R1 or Q1
for ref, target in (("R11.2", "R1.1"), ("R12.2", "Q1.1")):
    p, net = pad(ref), pad(ref).GetNetname()
    if net != pad(target).GetNetname():
        faults.add(f"{ref} is not on the net of {target}")
    tracks = [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetNetname() == net]
    here, seen, at = p, set(), p.GetPosition()
    while True:
        step = [t for t in tracks if t.m_Uuid.AsString() not in seen and at in (t.GetStart(), t.GetEnd())]
        if len(step) != 1 or step[0].GetWidth() > FromMM(.3):
            break
        seen.add(step[0].m_Uuid.AsString())
        at = step[0].GetEnd() if step[0].GetStart() == at else step[0].GetStart()
    if not seen or not pad(target).HitTest(at):
        faults.add(f"the sense track of {ref} does not run alone to {target}")
    for z in board.Zones():
        if z.GetNetname() == net and z.GetFilledPolysList(z.GetLayer()).Collide(p.GetPosition(), FromMM(.6)):
            faults.add(f"{ref} touches the current path directly")
for z in board.Zones():
    if z.GetLayer() in (pcbnew.In1_Cu, pcbnew.In2_Cu):
        fill = z.GetFilledPolysList(z.GetLayer())
        print(f"{board.GetLayerName(z.GetLayer())}: {fill.OutlineCount()} piece(s) of ground, "
              f"{100 * fill.Area() / z.Outline().Area():.0f} % copper")
        if fill.OutlineCount() != 1:
            faults.add("split ground plane")
result("Low-noise layout", faults)
sys.exit(bool(problems))
