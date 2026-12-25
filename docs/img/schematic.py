"""Draws docs/img/schematic.svg. Requires: pip install schemdraw matplotlib"""
import sys
import schemdraw
import schemdraw.elements as e

out = sys.argv[1] if len(sys.argv) > 1 else "docs/img/schematic.svg"
d = schemdraw.Drawing(show=False)
d.config(fontsize=12, lw=1.5, bgcolor="white")


def wire(*pts):
    for a, b in zip(pts, pts[1:]):
        d.add(e.Line().at(a).to(b))


def dot(*pts):
    for p in pts:
        d.add(e.Dot().at(p))


def text(p, s, size=11, color="black", ha="left"):
    d.add(e.Label().at(p).label(s, fontsize=size, color=color, halign=ha))


def res(a, b, s, loc="bottom"):
    d.add(e.Resistor().at(a).to(b).label(s, loc=loc))


def gnd(p):
    d.add(e.Ground().right().at(p))


def v33(p):
    d.add(e.Vdd().right().at(p).label("+3V3", fontsize=10))


def tag(p, s):
    d.add(e.Tag().right().at(p).label(s, fontsize=10))


def box(x, y, w, h, title, sub=""):
    d.add(e.Rect(corner1=(0, 0), corner2=(w, h)).right().at((x, y)))
    text((x + w / 2, y + h - .6), title, 12, ha="center")
    if sub:
        text((x + w / 2, y + h - 1.2), sub, 10, ha="center")


def fet(x1, x2, y, name, gate):
    q = d.add(e.NFet(bulk=False).at(((x1 + x2) / 2, y)).anchor("center").theta(90))
    l, r = sorted((q.absanchors["drain"], q.absanchors["source"]), key=lambda p: p[0])
    wire((x1, l[1]), l)
    wire(r, (x2, r[1]))
    text((l[0] - .7, l[1] + .2), "D", 10)
    text((r[0] + .45, r[1] + .2), "S", 10)
    text(((x1 + x2) / 2, l[1] - .55), name, 11, ha="center")
    g = q.absanchors["gate"]
    wire(g, (g[0] + 1.2, g[1]))
    dot((g[0] + 1.2, g[1]))
    d.add(e.Resistor().at((g[0] + 1.2, g[1])).to((g[0] + 1.2, g[1] + 1.7)).label(gate[1], loc="bottom", fontsize=10))
    v33((g[0] + 1.2, g[1] + 1.7))
    wire((g[0] + 1.2, g[1]), (g[0] + 2.8, g[1]))
    tag((g[0] + 2.8, g[1]), gate[0])
    return l[1]


IN, M1, M2, G = 7, 13, 19, 25

# Target and its supply
box(0, 6.6, 3.2, 3, "Target supply", "battery or PSU")
box(0, 1.5, 3.2, 3, "Target", "device under test")
text((1.75, 6.1), "+", 13)
wire((1.6, 6.6), (1.6, 4.5))
text((1.75, 4.95), "+", 13)
text((1.75, 1), "−", 14)
wire((1.6, 1.5), (1.6, 0), (IN, 0))
text((4.6, .3), "TARGET −", 11, "firebrick")
wire((0, 8), (-1, 8), (-1, -11.6), (G, -11.6), (G, 0))
text((-.75, 8.2), "−", 14)
text((8, -11.3), "SUPPLY −  (meter ground)", 11, "firebrick")

# Shunt ladder
res((IN, 0), (M1, 0), "R1  1kΩ")
res((M1, 0), (M2, 0), "R2  10Ω")
res((M2, 0), (G, 0), "R3  0.1Ω 3W")
dot((IN, 0), (M1, 0), (M2, 0), (G, 0))
wire((G, 0), (G + 1, 0), (G + 1, -.5))
gnd((G + 1, -.5))

y1 = fet(IN, M1, 2.6, "Q1 IRLZ44N", ("GATE1", "R7 100k"))
y2 = fet(IN, M2, 6.9, "Q2 IRLZ44N", ("GATE2", "R8 100k"))
wire((IN, 0), (IN, 11.8))
wire((M1, 0), (M1, y1))
wire((M2, 0), (M2, 11.8))
d.add(e.Diode().at((IN, 11.8)).to((M2, 11.8)).label("D1  1N4007"))
dot((IN, y1), (IN, y2), (M2, y2))

# Sense network
for x, pin, r, rb in ((IN, "PA1", "R4 10k", "R9 1M"), (M1, "PA7", "R5 10k", "R10 1M"), (M2, "PB0", "R6 10k", "R11 1M")):
    res((x, 0), (x, -3), r, "top")
    dot((x, -3))
    d.add(e.Resistor().at((x, -3)).to((x + 2.6, -3)).label(rb, loc="bottom"))
    v33((x + 2.6, -3))
    wire((x, -3), (x, -5))
    text((x + .2, -5.7), pin, 11)

# Controller
box(5.5, -10.6, 15, 5.6, "", "")
text((13, -7.4), "NUCLEO-G431KB", 14, ha="center")
text((13, -8.1), "amplifiers, comparators, ADC and USB on one board", 10.5, ha="center")
wire((13, -10.6), (13, -11.6))
dot((13, -11.6))
text((13, -10.2), "GND", 10, ha="center")
for y, pin, n in ((-6.6, "PA8", "GATE1"), (-8, "PA9", "GATE2")):
    text((20.3, y - .1), pin, 11, ha="right")
    wire((20.5, y), (21, y))
    tag((21, y), n)
text((20.3, -9.7), "USB", 11, ha="right")
wire((20.5, -9.6), (26.5, -9.6))
box(26.5, -10.8, 2.6, 2.4, "PC")

# Target voltage
wire((1.6, 5.5), (4.4, 5.5), (4.4, -2.4))
dot((1.6, 5.5))
d.add(e.Line().at((4.4, -2.4)).to((4.4, -3.2)))
res((4.4, -3.2), (4.4, -6), "R12 100k", "top")
dot((4.4, -6.4))
wire((4.4, -6), (4.4, -6.8))
wire((4.4, -6.4), (5.5, -6.4))
text((5.7, -6.5), "PA0", 11)
res((4.4, -6.8), (4.4, -9.6), "R13 100k", "top")
wire((4.4, -9.6), (4.4, -11.6))
dot((4.4, -11.6))
d.save(out, dpi=100)
