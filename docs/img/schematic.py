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

# Target
text((-1, 13.4), "1  MEASUREMENT", 13, "navy")
box(0, 1.5, 3.2, 3, "Target", "device under test")
text((1.75, 4.95), "+", 13)
text((1.75, 1), "−", 14)
wire((1.6, 4.5), (1.6, 7.5))
d.add(e.Dot(open=True).at((1.6, 7.5)))
text((1.85, 7.4), "V+ terminal", 11, "firebrick")
wire((1.6, 1.5), (1.6, 0), (IN, 0))
text((4.6, .3), "TARGET −", 11, "firebrick")
wire((-1, -11.6), (G, -11.6), (G, 0))
d.add(e.Dot(open=True).at((-1, -11.6)))
text((-1.2, -12.3), "GND terminal", 11, "firebrick")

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
text((12.5, -7.2), "NUCLEO-G474RE", 14, ha="center")
text((12.5, -7.9), "amplifiers, comparators, ADC, DAC and USB", 10.5, ha="center")
wire((13, -10.6), (13, -11.6))
dot((13, -11.6))
text((13, -10.2), "GND", 10, ha="center")
for y, pin, n in ((-6.4, "PA8", "GATE1"), (-7.2, "PA9", "GATE2"), (-8, "PA4", "VSET"), (-8.8, "PA10", "OFF")):
    text((20.3, y - .1), pin, 11, ha="right")
    wire((20.5, y), (21, y))
    tag((21, y), n)
text((20.3, -9.7), "USB", 11, ha="right")
wire((20.5, -9.6), (26.5, -9.6))
box(26.5, -10.8, 2.6, 2.4, "PC")

# Target voltage
wire((1.6, 5.5), (4.4, 5.5), (4.4, -2.4))
dot((1.6, 5.5))
wire((4.4, -2.4), (2.2, -2.4), (2.2, -3.2))
res((2.2, -3.2), (2.2, -6), "R12 100k", "top")
wire((2.2, -6), (2.2, -6.8))
dot((2.2, -6.4), (2.2, -11.6))
wire((2.2, -6.4), (5.5, -6.4))
text((5.7, -6.5), "PA0", 11)
res((2.2, -6.8), (2.2, -9.6), "R13 100k", "top")
wire((2.2, -9.6), (2.2, -11.6))
text((5.7, -9.7), "PC0–PC5, PB2, PB11", 11)
wire((5.5, -9.6), (5, -9.6))
d.add(e.Tag().left().at((5, -9.6)).label("LOGIC", fontsize=10))

# Source
Y = -17
text((-1, -14), "2  SOURCE", 13, "navy")
for y, s_ in ((Y + 1, "Board 5V pin (USB)"), (Y - 1, "External 7.5V DC")):
    d.add(e.Dot(open=True).at((3.4, y)))
    text((3.1, y - .1), s_, 11, ha="right")
d.add(e.Dot(open=True).at((4.8, Y)))
wire((3.5, Y + .95), (4.7, Y + .05))
text((3.7, Y + 1.1), "J1", 11)
wire((4.9, Y), (8.5, Y))
dot((6.6, Y))
d.add(e.Capacitor(polar=True).at((6.6, Y)).to((6.6, Y - 2.4)).label("C1 470µF", loc="top"))
gnd((6.6, Y - 2.4))
box(8.5, Y - 1.2, 4, 2.6, "LT3080", "")
text((8.7, Y - .1), "IN, VCTRL", 9.5)
text((12.3, Y - .1), "OUT", 9.5, ha="right")
text((10.5, Y - .85), "SET", 9.5, ha="center")
wire((10.5, Y - 1.2), (10.5, Y - 3))
dot((10.5, Y - 3))
wire((10.5, Y - 3), (9.4, Y - 3))
dot((9.4, Y - 3))
d.add(e.Capacitor().at((9.4, Y - 3)).to((9.4, Y - 5.4)).label("C2 100nF", loc="top"))
gnd((9.4, Y - 5.4))
res((10.5, Y - 3), (14, Y - 3), "R14 180k", "top")
tag((14, Y - 3), "VSET")
q = d.add(e.NFet(bulk=False).theta(0).at((10.5, Y - 3.4)).anchor("drain"))
dr, sr, g3 = (q.absanchors[k] for k in ("drain", "source", "gate"))
wire((10.5, Y - 3), dr)
gnd(sr)
wire(g3, (12.4, g3[1]))
dot((12.4, g3[1]))
wire((12.4, g3[1]), (14, g3[1]))
tag((14, g3[1]), "OFF")
d.add(e.Resistor().at((12.4, g3[1])).to((12.4, g3[1] - 2)).label("R15 100k", loc="bottom", fontsize=10))
wire((12.4, g3[1] - 2), (13.6, g3[1] - 2))
v33((13.6, g3[1] - 2))
text((10.5, Y - 6.6), "Q3 IRLZ44N", 11, ha="center")
wire((12.5, Y), (17.6, Y))
dot((14.4, Y), (16.4, Y))
d.add(e.Capacitor(polar=True).at((16.4, Y)).to((16.4, Y - 2)).label("C3 10µF", loc="bottom"))
gnd((16.4, Y - 2))
d.add(e.Resistor().at((14.4, Y)).to((14.4, Y + 2.2)).label("R16 1k", loc="bottom"))
wire((14.4, Y + 2.2), (15.9, Y + 2.2))
gnd((15.9, Y + 2.2))
d.add(e.Dot(open=True).at((17.7, Y)))
d.add(e.Dot(open=True).at((18.9, Y)))
wire((17.8, Y), (18.8, Y))
text((18.1, Y + .3), "J2", 11)
wire((19, Y), (19.6, Y))
text((19.8, Y - .1), "V+ terminal", 11, "firebrick")
text((17, Y - 3.6), "Source mode: J2 closed.", 10.5)
text((17, Y - 4.3), "Ampere meter mode: J2 open, external", 10.5)
text((17, Y - 5), "supply between V+ and GND terminals.", 10.5)

# Logic inputs
text((-1, -25.4), "3  LOGIC ANALYZER  (8 identical channels)", 13, "navy")
d.add(e.Dot(open=True).at((3.4, -27)))
text((3.1, -27.1), "D0 to D7 terminals", 11, ha="right")
wire((3.5, -27), (4.5, -27))
res((4.5, -27), (8.5, -27), "R17 to R24  10k each")
tag((8.5, -27), "LOGIC")
d.save(out, dpi=100)
