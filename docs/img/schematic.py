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


# Source selection
terminal((-1, 2))
wire((-1.1, 2), (-1.4, 2))
tag((-1.4, 2), "5V", left=True)
terminal((-1, 0))
text((-1.3, -.1), "J1 external supply +, 1.8 to 5 V", 11, "firebrick", "right")
terminal((-1, -2))
wire((-1.1, -2), (-1.4, -2))
tag((-1.4, -2), "3V3", left=True)
terminal((.4, 0))
wire((-.9, 1.9), (.3, .08))
text((-.4, 1.7), "JP1 source jumper", 11)

# Power path: protection, sensor, switch, target
part(e.Fuse, (.5, 0), (3.2, 0), "F1 1.1A PTC", "bottom")
wire((3.2, 0), (9, 0))
dot((4, 0), (7, 0), (9, 0))
d.add(e.Zener().at((4, -2.6)).to((4, 0)).label("D1", loc="top", fontsize=11))
gnd((4, -2.6))
part(e.Capacitor, (7, 0), (7, -2.6), "C1 470µF", "top", polar=True)
gnd((7, -2.6))
res((9, 0), (14, 0), "R1  0.15Ω", "top")
dot((14, 0))
wire((9, 0), (9, -2.4))
wire((14, 0), (14, -2.4))
box(8, -6, 7, 3.6, "", "")
text((11.5, -4.2), "U1 INA228", 12, ha="center")
text((11.5, -4.9), "amplifier + 20-bit converter", 10, ha="center")
text((8.6, -3), "IN+, VBUS", 10)
text((14.4, -3), "IN−", 10, ha="right")
text((11.5, -5.7), "I2C", 10, ha="center")
wire((14, 0), (17, 0))
box(17, -1.6, 4.4, 3.2, "K1 TLP3543A", "solid-state switch")
wire((17, -.6), (18.4, -.6), (19.7, -.2))
wire((20, -.6), (21.4, -.6))
wire((17, 0), (17, -.6))
wire((21.4, -.6), (23.4, -.6))
terminal((23.5, -.6))
text((23.8, -.7), "J2 target +", 11, "firebrick")
terminal((23.5, -2.6))
wire((23.4, -2.6), (22.8, -2.6))
gnd((22.8, -2.6))
text((23.8, -2.7), "ground of J1, J2, J3", 11, "firebrick")

# Base board
box(8, -13, 14, 4, "A1 RP2040-ZERO", "USB-C to the PC: power and data")
wire((11.5, -6), (11.5, -9))
text((11.7, -8.7), "26 SDA, 27 SCL", 10)
res((19.2, -9), (19.2, -5), "R2 220Ω", "bottom")
wire((19.2, -5), (19.2, -1.6))
text((18.9, -8.7), "15", 10, ha="right")
text((21.8, -11), "3V3 out", 10, ha="right")
text((21.8, -12.3), "5V out", 10, ha="right")
wire((22, -12.2), (23.4, -12.2))
tag((23.4, -12.2), "5V")
wire((22, -10.9), (23.4, -10.9))
tag((23.4, -10.9), "3V3")
text((8.2, -12), "0 to 7", 10)
res((8, -11.9), (3, -11.9), "RN1  8 × 1k", "bottom")
wire((3, -11.9), (1.3, -11.9))
terminal((1.2, -11.9))
text((.9, -12), "J3 logic 0 to 7, 3.3 V only", 11, "firebrick", "right")
d.save(out)
