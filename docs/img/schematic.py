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


# Power path: source, protection, sensor, relay, target
terminal((-1, 1))
text((-1.3, .9), "SUPPLY +", 11, "firebrick", "right")
terminal((-1, -1))
wire((-1.1, -1), (-1.4, -1))
tag((-1.4, -1), "3V3", left=True)
terminal((.4, 0))
wire((-.9, .95), (.3, .05))
text((-.4, 1.1), "JP1", 11)
part(e.Fuse, (.5, 0), (3.2, 0), "F1 1.1A PTC", "top")
wire((3.2, 0), (9, 0))
dot((4, 0), (7, 0), (9, 0))
d.add(e.Zener().at((4, -2.6)).to((4, 0)).label("D1 P6KE6.8A", loc="top", fontsize=11))
gnd((4, -2.6))
part(e.Capacitor, (7, 0), (7, -2.6), "C1 470µF", "top", polar=True)
gnd((7, -2.6))
res((9, 0), (14, 0), "R1  0.15Ω 3W", "top")
dot((14, 0))
wire((9, 0), (9, -2.4))
wire((14, 0), (14, -2.4))
box(8, -6, 7, 3.6, "", "")
text((11.5, -4.2), "U1 INA228 module", 12, ha="center")
text((11.5, -4.9), "amplifier + 20-bit converter", 10, ha="center")
text((8.6, -3), "IN+, VBUS", 10)
text((14.4, -3), "IN−", 10, ha="right")
text((11.5, -5.7), "I2C", 10, ha="center")
wire((14, 0), (17, 0))
d.add(e.Rect(corner1=(0, 0), corner2=(4, 2.6)).right().at((17, -1.3)))
text((19, .6), "K1 relay module", 12, ha="center")
wire((17, 0), (18, 0))
wire((18, 0), (19.7, .35))
wire((20, 0), (21, 0))
wire((21, 0), (22.4, 0))
terminal((22.5, 0))
text((22.8, -.1), "TARGET +", 11, "firebrick")
terminal((22.5, -2.6))
wire((22.4, -2.6), (21.8, -2.6))
gnd((21.8, -2.6))
text((22.8, -2.7), "TARGET − and SUPPLY −", 11, "firebrick")

# Base board
box(8, -14, 14, 5, "ARDUINO NANO ESP32", "USB to PC: power and data")
wire((11.5, -6), (11.5, -9))
wire((19, -1.3), (19, -9))
text((11.7, -8.7), "A4, A5", 10)
text((19.2, -8.7), "A0", 10)
text((21.8, -11.9), "VUSB 5V", 10, ha="right")
text((8.2, -12.9), "D2 to D9", 10)
wire((8, -12.8), (6.6, -12.8))
box(2.4, -13.9, 4.2, 2.4, "U3 74LVC245", "input buffer, C3 100nF")
wire((2.4, -12.8), (1.3, -12.8))
dot((1.8, -12.8))
part(e.Resistor, (1.8, -12.8), (1.8, -15.4), "RN1  8 × 100k", "bottom")
gnd((1.8, -15.4))
terminal((1.2, -12.8))
text((.9, -12.9), "LOGIC D0 to D7", 11, "firebrick", "right")

# Built-in 3.3 V
wire((22, -11.8), (24, -11.8))
box(24, -13, 4, 2.4, "U2 LF33CV", "3.3 V regulator")
wire((28, -11.8), (30.4, -11.8))
dot((29.2, -11.8))
part(e.Capacitor, (29.2, -11.8), (29.2, -14.2), "C2 10µF", "bottom", polar=True)
gnd((29.2, -14.2))
tag((30.4, -11.8), "3V3")
d.save(out)
