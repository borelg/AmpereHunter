"""Open frame for the Ampere Hunter PCB: one ring below the board and one above. Sizes in mm.

Run: uv run --with cadquery python enclosure.py       (writes the STL and STEP files here)
Origin: top left corner of the board, z = 0 at its top side. y grows downwards, as in KiCad.
"""
import os
import sys
import cadquery as cq

W, H, T = 70.0, 44.0, 1.6            # board
R = 4.0                              # its corner radius
HOLES = [(x, y) for x in (4.0, 66.0) for y in (4.0, 40.0)]
GAP = 0.3                            # around the board
RIM = 3.0                            # frame outside the board
LAP = 1.5                            # frame over the board's edge
OUT = 0.8                            # screw centre outside the board's corner, on x and y
EAR = 4.6                            # radius around the screws
STAND = 6.5                          # free height below the board
TOP = 6.5                            # height above the board
SCREW = 10.0                         # M3 screw length; for longer screws raise STAND by the same amount
TAP, PASS, HEAD, HEAD_DEEP = 2.7, 3.4, 6.4, 3.1
SCREWS = [(x, y) for x in (-OUT, W + OUT) for y in (-OUT, H + OUT)]


def box(x0, y0, x1, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, H - y1, z0))


def rounded(grow, r, z0, z1):
    return (cq.Workplane("XY").box(W + 2 * grow, H + 2 * grow, z1 - z0, centered=False)
            .edges("|Z").fillet(r).translate((-grow, -grow, z0)))


def pins(points, d, z0, z1):
    return cq.Workplane("XY").pushPoints([(x, H - y) for x, y in points]).circle(d / 2).extrude(z1 - z0).translate((0, 0, z0))


def body(z0, z1):
    """Rim with a round ear at each screw."""
    s = rounded(RIM, R + RIM - .5, z0, z1).union(pins(SCREWS, 2 * EAR, z0, z1))
    return s.edges("|Z").edges(Concave()).fillet(3)


class Concave(cq.Selector):
    """Vertical edges where an ear meets the rim."""
    def filter(self, edges):
        keep = []
        for e in edges:
            c = e.Center()
            x, y = c.x, H - c.y
            d = min(((x - a) ** 2 + (y - b) ** 2) ** .5 for a, b in SCREWS)
            seam = min(abs(y - b) for _, b in SCREWS) < 1e-3
            if abs(d - EAR) < 1e-3 and not seam:
                keep.append(e)
        return keep


def bottom(stand=STAND, screw=SCREW):
    floor, rim = -T - stand, -0.4
    s = body(floor, rim).faces("<Z").chamfer(.6)
    s = s.cut(rounded(GAP, R + GAP, -T, 1))                          # the board lies here
    ring = rounded(-LAP, R - LAP, floor - 1, 1)
    pads = pins(HOLES, 6.4, floor, -T).intersect(rounded(0, R, floor, -T))
    s = s.cut(ring).union(pads)
    s = s.cut(box(-GAP, 12, LAP + 1, 32, -T - 3.5, 1))                # solder joints of the RP2040-Zero
    s = s.cut(box(7.1, -9, 48.3, -GAP + .01, -2.4, 1))                # plugs on J2 and J3
    s = s.cut(box(W + GAP - .01, 15.4, W + 9, 28.7, -2.4, 1))         # plugs on J1
    s = s.cut(box(-9, 14, -GAP + .01, 30, -2.4, 1))                   # USB plug
    s = s.union(pins(HOLES, 2.4, -T - .5, -.2).faces(">Z").chamfer(.3))
    tip = TOP - HEAD_DEEP - screw
    s = s.cut(pins(SCREWS, TAP, tip - .6, 1))
    for x, y in SCREWS:                                               # countersink that guides the screw
        s = s.cut(cq.Workplane(cq.Solid.makeCone(TAP / 2, TAP / 2 + .6, .6, cq.Vector(x, H - y, rim - .6))))
    return s


def top():
    s = body(0, TOP).faces(">Z").chamfer(.8)
    pads = pins(HOLES, 5.6, 0, TOP).intersect(rounded(0, R, 0, TOP))
    s = s.cut(rounded(-LAP, R - LAP, -1, TOP + 1)).union(pads)
    s = s.cut(box(7.1, -9, 48.3, 7, -1, 3.3))                         # J2 and J3 pass below
    s = s.cut(box(50.4, .4, 56.7, 7, -1, 4))                          # C3
    s = s.cut(box(63, 15.4, W + 9, 28.7, -1, 3.3))                    # J1 passes below
    s = s.cut(box(-9, 12, 8, 32, -1, TOP + 1))                        # USB and the RP2040-Zero
    return s.cut(pins(SCREWS, PASS, -1, TOP + 1)).cut(pins(SCREWS, HEAD, TOP - HEAD_DEEP, TOP + 1))


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
    parts = {"bottom": bottom(), "top": top()}
    for name, part in parts.items():
        cq.exporters.export(part, f"{out}/ampere_hunter_frame_{name}.step")
        flat = part.rotate((0, 0, 0), (1, 0, 0), 180) if name == "top" else part      # printing position
        b = flat.val().BoundingBox()
        flat = flat.translate((-b.xmin, -b.ymin, -b.zmin))
        cq.exporters.export(flat, f"{out}/ampere_hunter_frame_{name}.stl", tolerance=.02, angularTolerance=.1)
        print(name, "solids", part.solids().size(), "valid", part.val().isValid(), f"{b.xlen:.1f} x {b.ylen:.1f} x {b.zlen:.1f} mm", f"{part.val().Volume() / 1000:.1f} cm3")
