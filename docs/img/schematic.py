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


def terminal(p):
    d.add(e.Dot(open=True).at(p))


def text(p, s, size=11, color="black", ha="left"):
    d.add(e.Label().at(p).label(s, fontsize=size, color=color, halign=ha))


def part(cls, a, b, s, loc="bottom", **kw):
    d.add(cls(**kw).at(a).to(b).label(s, loc=loc, fontsize=11))


def res(a, b, s, loc="bottom"):
    part(e.Resistor, a, b, s, loc)


def gnd(p):
    d.add(e.Ground().right().at(p))


def tag(p, s, left=False):
    t = e.Tag()
    (t.left() if left else t.right()).at(p).label(s, fontsize=10)
    d.add(t)


def box(x, y, w, h, title, sub=""):
    d.add(e.Rect(corner1=(0, 0), corner2=(w, h)).right().at((x, y)))
    text((x + w / 2, y + h - .6), title, 12, ha="center")
    if sub:
        text((x + w / 2, y + h - 1.2), sub, 10, ha="center")


def fet(x1, x2, y, name, gate, drain_left=True):
    q = d.add(e.NFet(bulk=False).at(((x1 + x2) / 2, y)).anchor("center").theta(90))
    l, r = sorted((q.absanchors["drain"], q.absanchors["source"]), key=lambda p: p[0])
    wire((x1, y), (x1, l[1]), l)
    wire(r, (x2, r[1]), (x2, y))
    a, b = ("D", "S") if drain_left else ("S", "D")
    text((l[0] - .5, l[1] + .15), a, 10)
    text((r[0] + .3, r[1] + .15), b, 10)
    text(((x1 + x2) / 2, l[1] - .6), name, 10.5, ha="center")
    g = q.absanchors["gate"]
    wire(g, (g[0], g[1] + .25), (g[0] + .5, g[1] + .25))
    tag((g[0] + .5, g[1] + .25), gate)


# 1 Power path: supply, filter, shunts, output switch, target
text((-3.5, 5.4), "1  POWER PATH AND SHUNTS (positive wire)", 13, "navy")
terminal((-1, 1))
text((-1.3, .9), "SUPPLY +", 11, "firebrick", "right")
terminal((-1, -1))
wire((-1.1, -1), (-1.4, -1))
tag((-1.4, -1), "3V3 USB", left=True)
terminal((.4, 0))
wire((-.9, .95), (.3, .05))
text((-.4, 1.1), "J1", 11)
part(e.Fuse, (.5, 0), (3.2, 0), "F1 1.1A PTC", "top")
dot((3.5, 0))
wire((3.2, 0), (3.5, 0))
d.add(e.Zener().at((3.5, -2.6)).to((3.5, 0)).label("D4 P6KE6.8A", loc="top", fontsize=11))
gnd((3.5, -2.6))
part(e.Inductor2, (3.5, 0), (7, 0), "L1 22µH 2A", "top")
dot((7, 0))
part(e.Capacitor, (7, 0), (7, -2.6), "C1 470µF", "top", polar=True)
gnd((7, -2.6))
wire((7, 0), (12.5, 0))
dot((9.8, 0))
res((9.8, 0), (9.8, -2.6), "R11 100k", "top")
dot((9.8, -2.9))
wire((9.8, -2.6), (9.8, -3.2))
res((9.8, -3.2), (9.8, -5.8), "R12 100k", "top")
gnd((9.8, -5.8))
wire((9.8, -2.9), (10.3, -2.9))
tag((10.3, -2.9), "VSUP")

IN, OUT = 12.5, 22.5
for y in (0, -3.2, -6.4):
    dot((IN, y), (OUT, y))
dot((IN, 0), (OUT, 0))
wire((IN, 2.4), (IN, -9.6))
wire((OUT, 2.4), (OUT, -9.6))
wire((IN, 2.4), (15.5, 2.4))
d.add(e.Diode().at((15.5, 2.4)).to((19.5, 2.4)).label("D1 1N4007", loc="top", fontsize=11))
wire((19.5, 2.4), (OUT, 2.4))
wire((IN, 0), (15, 0))
res((15, 0), (20, 0), "R1  200Ω   up to 500 µA", "top")
wire((20, 0), (OUT, 0))
for y, r, q, g in ((-3.2, "R2  22Ω", "Q1 IRLZ44N  (to 5 mA)", "G1"),
                   (-6.4, "R3  2.2Ω", "Q2 IRLZ44N  (to 50 mA)", "G2"),
                   (-9.6, "R4  0.1Ω 3W", "Q3 IRLZ44N  (to 1 A)", "G3")):
    res((IN, y), (16.3, y), r, "top")
    fet(16.3, OUT, y, q, g)
wire((IN, 2.4), (IN, 3.4))
tag((IN, 3.4), "SENSE+")
wire((OUT, 2.4), (OUT, 3.4))
tag((OUT, 3.4), "SENSE−")

wire((OUT, 0), (23.2, 0))
fet(23.2, 27.2, 0, "Q4 IRLZ44N", "G4")
fet(27.2, 31.2, 0, "Q5 IRLZ44N", "G4", drain_left=False)
terminal((31.5, 0))
wire((31.2, 0), (31.4, 0))
text((31.8, -.1), "TARGET +", 11, "firebrick")
terminal((31.5, -5))
wire((31.4, -5), (29.5, -5))
gnd((29.5, -5))
text((31.8, -5.1), "TARGET − and SUPPLY −", 11, "firebrick")
text((24.2, -7.4), "Supply, target, PC and meter share one ground.", 10.5)
text((24.2, -8.1), "Q4 and Q5 block current both ways when off.", 10.5)

# 2 Amplifier
Y = -17
text((-3.5, Y + 4.6), "2  AMPLIFIER", 13, "navy")
box(1, Y - 1.8, 5, 3.6, "U1 INA128PA", "gain 23.7")
for y, s in ((Y + .9, "SENSE+"), (Y - .9, "SENSE−")):
    wire((1, y), (.3, y))
    tag((.3, y), s, left=True)
text((1.2, Y + .8), "+", 12)
text((1.2, Y - 1), "−", 12)
wire((2.4, Y + 1.8), (2.4, Y + 2.7))
wire((4.6, Y + 1.8), (4.6, Y + 2.7))
res((2.4, Y + 2.7), (4.6, Y + 2.7), "R5 2.2k", "top")
text((3.5, Y - 1.5), "REF", 10, ha="center")
wire((3.5, Y - 1.8), (3.5, Y - 2.7), (3, Y - 2.7))
tag((3, Y - 2.7), "ZERO", left=True)
text((5.8, Y - 1.5), "±12V", 10, ha="right")
wire((6, Y), (6.6, Y))
res((6.6, Y), (9.4, Y), "R6 1k", "top")
wire((9.4, Y), (13.2, Y))
tag((13.2, Y), "IOUT")
dot((10.2, Y), (12.4, Y))
d.add(e.Schottky().at((10.2, Y)).to((10.2, Y + 2.2)).label("D2 BAT85", loc="top", fontsize=11))
d.add(e.Vdd().right().at((10.2, Y + 2.2)).label("+3V3", fontsize=10))
d.add(e.Schottky().at((10.2, Y - 2.2)).to((10.2, Y)).label("D3 BAT85", loc="top", fontsize=11))
gnd((10.2, Y - 2.2))
part(e.Capacitor, (12.4, Y), (12.4, Y - 2.2), "C2 220pF", "bottom")
gnd((12.4, Y - 2.2))

# 3 Gate drivers
text((18.5, Y + 4.6), "3  GATE DRIVERS", 13, "navy")
box(24, Y - 3, 5, 6.2, "U2, U3 TC4427", "4 drivers, +12V supply")
for i in range(4):
    y = Y + 1.2 - 1.15 * i
    wire((24, y), (20.8, y))
    tag((20.8, y), "EN%d" % (i + 1), left=True)
    wire((29, y), (29.6, y))
    tag((29.6, y), "G%d" % (i + 1))
dot((22.6, Y - 2.25))
res((22.6, Y - 2.25), (22.6, Y - 4.7), "R7 to R10  100k,", "top")
text((22.2, Y - 4.2), "one per input", 10.5, ha="right")
gnd((22.6, Y - 4.7))

# 4 Supplies
Y = -27
text((-3.5, Y + 3), "4  SUPPLIES FROM USB", 13, "navy")
terminal((-1, Y))
text((-1.3, Y - .1), "Board 5V", 11, ha="right")
wire((-.9, Y), (3, Y))
dot((1, Y))
box(3, Y - 1.2, 4.6, 2.6, "U4 TMA 0512D", "±12 V converter")
for y, s, c in ((Y + .7, "+12V", "C3 10µF"), (Y - .7, "−12V", "C4 10µF")):
    wire((7.6, y), (8.6, y))
    tag((8.6, y), s)
text((11.2, Y - .1), "C3, C4 10µF to ground", 10.5)
wire((1, Y), (1, Y - 4), (3, Y - 4))
box(3, Y - 5.2, 4.6, 2.6, "U5 LF33CV", "3.3 V regulator")
wire((7.6, Y - 4), (8.6, Y - 4))
tag((8.6, Y - 4), "3V3 USB")
text((11.2, Y - 4.1), "C5 10µF to ground", 10.5)
text((-3.5, Y - 6.4), "C6 to C9: 100nF next to U1, U2, U3 and U4.", 10.5)

# 5 Base board and logic inputs
text((18.5, Y + 3), "5  NUCLEO-G474RE", 13, "navy")
box(22, Y - 6.2, 7, 8.4, "NUCLEO-G474RE", "USB to PC")
for i, (p, s) in enumerate((("PA1, PA0", "IOUT"), ("PB0", "VSUP"), ("PA4", "ZERO"))):
    y = Y - .2 - 1.2 * i
    text((22.2, y - .1), p, 11)
    wire((22, y), (21.4, y))
    tag((21.4, y), s, left=True)
for i, (p, s) in enumerate((("PA8", "EN1"), ("PA9", "EN2"), ("PA10", "EN3"), ("PC6", "EN4"))):
    y = Y - .2 - 1.2 * i
    text((28.8, y - .1), p, 11, ha="right")
    wire((29, y), (29.6, y))
    tag((29.6, y), s)
y = Y - 5.3
text((22.2, y - .1), "PC0 to PC5, PB2, PB11", 11)
wire((22, y), (20.6, y))
res((20.6, y), (17, y), "R13 to R20  10k each", "bottom")
terminal((16.8, y))
wire((17, y), (16.9, y))
text((16.5, y + .35), "LOGIC", 11, "firebrick", "right")
text((16.5, y - .35), "D0 to D7", 11, "firebrick", "right")
d.save(out)
