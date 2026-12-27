"""Draws docs/img/autorange-schematic.svg. Requires: pip install schemdraw matplotlib"""
import sys
import schemdraw
import schemdraw.elements as e

out = sys.argv[1] if len(sys.argv) > 1 else "docs/img/autorange-schematic.svg"
d = schemdraw.Drawing(show=False)
d.config(fontsize=12, lw=1.5, bgcolor="white")


def wire(*pts):
    for a, b in zip(pts, pts[1:]):
        d.add(e.Line().at(a).to(b))


def dot(*pts):
    for p in pts:
        d.add(e.Dot().at(p))


def terminal(p):
    d.add(e.Dot(open=True).at(p))


def text(p, s, size=10, color="black", ha="left"):
    d.add(e.Label().at(p).label(s, fontsize=size, color=color, halign=ha))


def part(cls, a, b, s, loc="top"):
    d.add(cls().at(a).to(b).label(s, loc=loc, fontsize=11))


def gnd(p):
    d.add(e.Ground().right().at(p))


def tag(p, s, left=False):
    t = e.Tag(width=1.7)
    d.add((t.left() if left else t.right()).at(p).label(s, fontsize=10))


def box(x, y, w, h):
    d.add(e.Rect(corner1=(0, 0), corner2=(w, h)).right().at((x, y)))


# Current path
terminal((-7.6, 0))
text((-7.9, -.1), "J1 VIN", 11, "firebrick", "right")
part(e.Fuse, (-7.5, 0), (-4.5, 0), "F1 2.5A PTC")
wire((-4.5, 0), (2, 0))
part(e.Zener, (-3.6, -2.6), (-3.6, 0), "D1 P6KE6.8A", "top")
gnd((-3.6, -2.6))
dot((-3.6, 0))
part(e.Resistor, (2, 0), (6, 0), "R1 0.05Ω")
part(e.Resistor, (6, 0), (10, 0), "R2 1Ω")
part(e.Resistor, (10, 0), (14, 0), "R3 100Ω")
wire((14, 0), (20, 0))
terminal((20.1, 0))
text((20.4, -.1), "J1 VOUT", 11, "firebrick")
dot((-1, 0), (2, 0), (6, 0), (10, 0), (14, 0), (18, 0))
text((-.2, .3), "VIN", 11, "navy")
text((5.7, .4), "A", 11, "navy", "right")
text((9.7, .4), "B", 11, "navy", "right")
text((15.6, .3), "OUT", 11, "navy")
part(e.Capacitor, (-1, 0), (-1, -2.6), "C3 10µF", "bottom")
gnd((-1, -2.6))
part(e.Capacitor, (18, 0), (18, -2.6), "C1 10µF", "bottom")
gnd((18, -2.6))

# Bypass MOSFETs
for name, x, y, gate in (("Q2 DMP2035U", 10, 2, "G2"), ("Q1 FDS4465", 6, 5, "G1")):
    wire((x, 0), (x, y + .6), (10.9, y + .6))
    box(10.9, y, 2.6, 1.2)
    wire((13.5, y + .6), (14.4 if y == 2 else 15.2, y + .6))
    text((11, y + .45), "D", 10)
    text((13.2, y + .45), "S", 10)
    text((12.2, y + .6), name[:2], 12, ha="center")
    text((12.2, y + .15), name[3:], 9, "dimgray", "center")
    wire((12.2, y + 1.2), (12.2, y + 1.7), (12.8, y + 1.7))
    tag((12.8, y + 1.7), gate)
wire((14.4, 2.6), (14.4, 0))
wire((15.2, 5.6), (15.2, 0))
dot((14.4, 0), (15.2, 0))
text((16.6, 5.5), "Source on the target side: the body", 9, "dimgray")
text((16.6, 5.0), "diode then limits the wake-up dip", 9, "dimgray")

# Sensor
wire((2, 0), (2, -4))
wire((14, 0), (14, -4))
box(1, -7, 14, 3)
text((8, -5.2), "U1 INA228 module, its own shunt disconnected", 12, ha="center")
text((1.6, -4.6), "IN+ and VBUS")
text((14.4, -4.6), "IN−", ha="right")
text((8, -6.6), "SDA → GP26     SCL → GP27     ALERT → GP28     3V3     GND", ha="center")

# Wake-up detector
text((-3, -9), "Wake-up detector", 12, "navy")
tag((-1.6, -10), "VIN", True)
wire((-1.6, -10), (-1, -10))
part(e.Resistor, (-1, -10), (-1, -12.5), "R6 1k", "bottom")
part(e.Resistor, (-1, -12.5), (-1, -15), "R7 100k", "bottom")
gnd((-1, -15))
dot((-1, -12.5))
wire((-1, -12.5), (3, -12.5))
tag((2.4, -11.3), "OUT", True)
wire((2.4, -11.3), (3, -11.3))
box(3, -13.4, 2.4, 3)
text((4.2, -11), "U2", 12, ha="center")
text((4.2, -13.2), "TLV7021", 10, ha="center")
text((3.2, -11.45), "+", 13)
text((3.2, -12.65), "−", 13)
wire((5.4, -11.9), (5.8, -11.9))
tag((5.8, -11.9), "GP29")
text((2.6, -14.1), "supply: VIN, with C2 100nF", 9, "dimgray")

# Gate drivers
text((9, -9), "Gate drivers (2N7002; on perfboard 2N7000)", 12, "navy")
for x, gate, up, fet, pin in ((11, "G1", "R4 10k", "Q3", "GP15"), (18, "G2", "R5 10k", "Q4", "GP14")):
    tag((x - .6, -10), "VIN", True)
    wire((x - .6, -10), (x, -10))
    part(e.Resistor, (x, -10), (x, -12.3), up, "bottom")
    dot((x, -12.3))
    wire((x, -12.3), (x + .8, -12.3))
    tag((x + .8, -12.3), gate)
    fetel = e.NFet().right().reverse().anchor("drain").at((x, -12.7))
    wire((x, -12.3), (x, -12.7))
    d.add(fetel)
    gnd(fetel.source)
    g = fetel.gate
    wire(g, (x - 1.6, g[1]))
    tag((x - 1.6, g[1]), pin, True)
    text((x + .4, -13.5), fet, 11)
    if gate == "G1":
        dot((x - 1.3, g[1]))
        part(e.Resistor, (x - 1.3, g[1]), (x - 1.3, g[1] - 2.3), "R8 10k", "top")
        wire((x - 1.3, g[1] - 2.3), (x - .4, g[1] - 2.3))
        tag((x - .4, g[1] - 2.3), "3V3")
text((-3, -17.8), "A1 RP2040-Zero: USB-C to the PC. J2 logic inputs 0 to 7 → 1k each (R15 to R22) → GP0 to GP7 (3.3 V only)."
     "\nJ3 digital outputs 0 to 3 ← 1k each (R23 to R26) ← GP8 to GP11: low, 3.3 V or off."
     "  J1 has a GND pin for the supply and one for the target; all grounds are common.", 11)
d.save(out)
