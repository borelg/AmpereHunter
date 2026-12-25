"""Draws docs/img/schematic.svg. Requires: pip install schemdraw matplotlib"""
import sys
import schemdraw
import schemdraw.elements as e

out = sys.argv[1] if len(sys.argv) > 1 else "docs/img/schematic.svg"
d = schemdraw.Drawing(show=False)
d.config(fontsize=11, lw=1.4, bgcolor="white")
W = lambda a, b: d.add(e.Line().at(a).to(b))
dot = lambda p: d.add(e.Dot().at(p))
text = lambda p, s, size=11, color="black": d.add(
    e.Label().at(p).label(s, fontsize=size, color=color, halign="left"))
net = lambda p, s, way="right": d.add(
    (e.Tag().right() if way == "right" else e.Tag().left()).at(p).label(s, fontsize=10))
gnd = lambda p: d.add(e.Ground().at(p))
vcc = lambda p, s="+5V": d.add(e.Vdd().at(p).label(s, fontsize=10))

# 1. Measurement path
text((-1, 6.6), "1  CURRENT PATH AND ADC INPUT FILTER", 13, "navy")
text((-1, 0.35), "Target supply +", 10)
d.add(e.Dot(open=True).at((0, 0)).label("IN", loc="bottom"))
W((0, 0), (3, 0)); dot((3, 0))
d.add(e.Resistor().at((3, 0)).to((8, 0)).label("R1  50Ω (2 × 100Ω)", loc="bottom"))
dot((8, 0))
d.add(e.Resistor().at((8, 0)).to((13, 0)).label("R2  0.05Ω ≥1W", loc="bottom"))
dot((13, 0)); W((13, 0), (16, 0))
d.add(e.Dot(open=True).at((16, 0)).label("OUT", loc="bottom"))
text((14.9, 0.35), "Target +", 10)
W((13, 0), (13, -0.6)); gnd((13, -0.6))
text((13.5, -1.1), "Meter GND = OUT", 10, "firebrick")
W((3, 0), (3, 4)); W((8, 0), (8, 4)); dot((3, 1.9)); dot((8, 1.9))
d.add(e.Diode().at((3, 1.9)).to((8, 1.9)).label("D1  1N4007", loc="bottom"))
q = d.add(e.NFet(bulk=False).at((5.5, 4)).anchor("center").theta(90))
ends = sorted([q.absanchors["drain"], q.absanchors["source"]], key=lambda p: p[0])
W((3, 4), (3, ends[0][1])); W((3, ends[0][1]), ends[0])
W((8, 4), (8, ends[1][1])); W(ends[1], (8, ends[1][1]))
text((3.2, ends[0][1] + .3), "D", 10); text((7.5, ends[1][1] + .3), "S", 10)
g = q.absanchors["gate"]
W(g, (8.6, g[1])); net((8.6, g[1]), "GATE")
text((8.4, 3.6), "Q1  IRLZ44N", 11)

W((3, 0), (3, -2.6)); d.add(e.Resistor().at((3, -2.6)).to((3, -5.1)).label("R3 100Ω", loc="top"))
W((8, 0), (8, -2.6)); d.add(e.Resistor().at((8, -2.6)).to((8, -5.1)).label("R4 100Ω", loc="top"))
W((13, 0), (12, 0)); dot((12, 0)); W((12, 0), (12, -2.6))
d.add(e.Resistor().at((12, -2.6)).to((12, -5.1)).label("R5 100Ω", loc="top"))
for x, n in ((3, "AIN0"), (8, "AIN1"), (12, "AIN2")):
    W((x, -5.1), (x, -7)); W((x, -7), (x + .5, -7)); net((x + .5, -7), n)
for x in (8, 12): dot((x, -5.9))
d.add(e.Capacitor().at((8, -5.9)).to((12, -5.9)).label("C2 10nF"))
dot((3, -5.5))
W((3, -5.5), (4, -5.5)); d.add(e.Capacitor().at((4, -5.5)).to((7, -5.5)).label("C1 10nF"))
W((7, -5.5), (7, -6.4))
d.add(e.Line().at((7, -6.4)).to((7.75, -6.4))); d.add(e.Arc2(k=.8).at((7.75, -6.4)).to((8.25, -6.4)))
W((8.25, -6.4), (12, -6.4)); dot((12, -6.4))
net((2.2, -1.6), "IN", "left"); W((2.2, -1.6), (3, -1.6)); dot((3, -1.6))

# 2. Range switch
X = 20
text((X, 6.6), "2  RANGE SWITCH  (U1 = LM393, supply +5V / GND)", 13, "navy")
def stage(y, ref):
    a = d.add(e.Opamp(leads=False).right().at((X + 6, y)).anchor("center").flip())
    o = a.absanchors["out"]
    text((X + 5.35, y - .1), ref, 10)
    return a, o
def pins(a):
    # flip() puts the non-inverting input on top
    return a.absanchors["in2"], a.absanchors["in1"]
a, oa = stage(2.6, "U1A"); pa, ma = pins(a)
W(pa, (X + 2, pa[1])); net((X + 2, pa[1]), "IN", "left")
W(ma, (X + 3, ma[1])); dot((X + 3, ma[1]))
d.add(e.Resistor().at((X + 3, ma[1])).to((X + .6, ma[1])).label("R6 82k", loc="bottom", fontsize=10)); vcc((X + .6, ma[1]))
d.add(e.Resistor().at((X + 3, ma[1])).to((X + 3, ma[1] - 2)).label("R7 1k", loc="bottom", fontsize=10)); gnd((X + 3, ma[1] - 2))
text((X + 3.2, ma[1] - .35), "60 mV", 10, "firebrick")
W(oa, (X + 9, oa[1])); dot((X + 8.3, oa[1]))
d.add(e.Resistor().at((X + 8.3, oa[1])).to((X + 8.3, oa[1] + 2)).label("R8 1k", loc="top", fontsize=10)); vcc((X + 8.3, oa[1] + 2))
d.add(e.Diode().at((X + 9, oa[1])).to((X + 12, oa[1])).label("D2 1N4148", fontsize=10))
W((X + 8.3, oa[1]), (X + 8.3, oa[1] - .5))
d.add(e.Resistor().at((X + 8.3, oa[1] - .5)).to((X + 8.3, oa[1] - 2.3)).label("R9 10k", loc="bottom", fontsize=10))
dot((X + 8.3, oa[1] - 2.3)); W((X + 8.3, oa[1] - 2.3), (X + 9.2, oa[1] - 2.3)); net((X + 9.2, oa[1] - 2.3), "WAKE")
d.add(e.Resistor().at((X + 8.3, oa[1] - 2.3)).to((X + 8.3, oa[1] - 4)).label("R10 20k", loc="bottom", fontsize=10)); gnd((X + 8.3, oa[1] - 4))
b, ob = stage(-4.6, "U1B"); pb, mb = pins(b)
W(pb, (X + 2, pb[1])); net((X + 2, pb[1]), "HOLD", "left"); dot((X + 3, pb[1]))
d.add(e.Resistor().at((X + 3, pb[1])).to((X + 3, pb[1] + 1.7)).label("R11 100k", loc="top", fontsize=10)); vcc((X + 3, pb[1] + 1.7), "+3V3")
W(mb, (X + 3, mb[1])); dot((X + 3, mb[1]))
d.add(e.Resistor().at((X + 3, mb[1])).to((X + .6, mb[1])).label("R12 10k", loc="bottom", fontsize=10))
W((X + .6, mb[1]), (X - .4, mb[1])); vcc((X - .4, mb[1]), "+3V3")
d.add(e.Resistor().at((X + 3, mb[1])).to((X + 3, mb[1] - 1.8)).label("R13 10k", loc="bottom", fontsize=10)); gnd((X + 3, mb[1] - 1.8))
W(ob, (X + 9, ob[1])); dot((X + 8.3, ob[1]))
d.add(e.Resistor().at((X + 8.3, ob[1])).to((X + 8.3, ob[1] - 1.8)).label("R14 1k", loc="bottom", fontsize=10))
W((X + 8.3, ob[1] - 1.8), (X + 10.3, ob[1] - 1.8)); vcc((X + 10.3, ob[1] - 1.8))
d.add(e.Diode().at((X + 9, ob[1])).to((X + 12, ob[1])).label("D3 1N4148", fontsize=10))
gx = X + 12
W((gx, oa[1]), (gx, ob[1])); dot((gx, 0)); W((gx, 0), (gx + 1.6, 0)); net((gx + 1.6, 0), "GATE")
dot((gx + 1, 0)); d.add(e.Resistor().at((gx + 1, 0)).to((gx + 1, -2)).label("R15 100k", loc="bottom", fontsize=10)); gnd((gx + 1, -2))

# 3. Power and data
text((-1, -9.2), "3  POWER, ISOLATION AND DATA", 13, "navy")
def box(x, y, w, h, title, sub=""):
    d.add(e.Rect(corner1=(0, 0), corner2=(w, h)).right().at((x, y)))
    d.add(e.Label().at((x + w / 2, y + h - .55)).label(title, fontsize=12, halign="center"))
    if sub: d.add(e.Label().at((x + w / 2, y + h - 1.15)).label(sub, fontsize=9.5, halign="center"))
box(-1, -15.5, 3, 5, "PC", "USB port")
box(5, -15.5, 5.5, 5, "ADuM3160 module", "with isolated 5V converter")
box(16, -17.5, 7, 7, "ESP32-S3 board", "native USB port, radio off")
box(29, -17.5, 6, 7, "ADS1256 module", "5V, 2.5V reference")
W((2, -13.3), (5, -13.3)); text((2.4, -13), "USB cable", 10)
W((10.5, -13.3), (16, -13.3)); text((11.3, -13), "+5V, D+, D−, GND", 10)
text((11.3, -13.8), "(USB cable)", 10)
d.add(e.Line().at((7.75, -13.1)).to((7.75, -15.4)).linestyle("--").color("firebrick"))
text((5.2, -14.6), "PC side", 9.5); text((8.0, -14.6), "Meter side", 9.5)
for i, s in enumerate(("GPIO12  SCLK", "GPIO11  DIN", "GPIO13  DOUT", "GPIO10  CS", "GPIO9   DRDY", "GPIO14  PDWN")):
    y = -12.5 - i * .8
    W((23, y), (29, y)); g_, n = s.split()
    d.add(e.Label().at((22.8, y - .1)).label(g_, fontsize=10, halign="right"))
    d.add(e.Label().at((29.2, y - .1)).label(n, fontsize=10, halign="left"))
for y, n in ((-15, "HOLD"), (-16, "WAKE")):
    W((15, y), (16, y)); net((15, y), n, "left")
text((16.2, -15.1), "GPIO4", 10); text((16.2, -16.1), "GPIO5", 10)
for y, n in ((-13, "AIN0"), (-14, "AIN1"), (-15, "AIN2")):
    W((35, y), (35.6, y)); net((35.6, y), n)
dot((15.2, -13.3)); W((15.2, -13.3), (15.2, -9.6)); dot((15.2, -9.6)); vcc((15.2, -9.6))
W((15.2, -9.6), (21, -9.6))
d.add(e.Inductor2().at((21, -9.6)).to((25, -9.6)).label("L1 100µH"))
W((25, -9.6), (32, -9.6)); d.add(e.Line().at((32, -9.6)).to((32, -10.5)))
text((32.2, -10.2), "+5VA", 10); dot((26.3, -9.6))
d.add(e.Capacitor(polar=True).at((26.3, -9.6)).to((26.3, -11.4)).label("C3 100µF\n+ 100nF", loc="bottom", fontsize=10)); gnd((26.3, -11.4))
W((19.5, -17.5), (19.5, -18)); gnd((19.5, -18)); W((32, -17.5), (32, -18)); gnd((32, -18))
d.save(out, dpi=110)
