"""Perfboard layout of the Ampere Hunter v2 shield, auto-ranging version.

Positions are (column, row) holes on a 2.54 mm grid, seen from the top, with
(0, 0) at the bottom left. Running this file checks the layout and draws layout.svg.
"""
import math
import os

BOARD = (80.0, 60.0)           # mm, the common 6 x 8 cm perfboard with 27 x 22 holes
COLS, ROWS = 27, 22
ORIGIN = (6.98, 3.33)          # position of hole (0, 0), mm
MOUNT = [(2.5, 2.5), (77.5, 2.5), (2.5, 57.5), (77.5, 57.5)]


def mm(p):
    return ORIGIN[0] + 2.54 * p[0], ORIGIN[1] + 2.54 * p[1]


# RP2040-Zero, USB-C towards the bottom edge
A1 = {f"GP{i}": (7, 1 + i) for i in range(9)}
A1.update({n: (13, 1 + i) for i, n in
           enumerate("5V GND 3V3 GP29 GP28 GP27 GP26 GP15 GP14".split())})
A1.update({f"GP{9 + i}": (8 + i, 9) for i in range(5)})

PARTS = {
    "A1": ("RP2040-Zero", A1),
    "J1": ("MEASURE", {"GND1": (26, 17), "VIN": (26, 16), "VOUT": (26, 15), "GND2": (26, 14)}),
    "J2": ("LOGIC", {**{f"L{i}": (0, 1 + i) for i in range(8)}, "GND": (0, 9)}),
    "J3": ("OUTPUTS", {"GND": (0, 10), **{f"O{i}": (0, 11 + i) for i in range(4)}}),
    "F1": ("2.5 A PTC", {"1": (23, 19), "2": (21, 19)}),
    "D1": ("P6KE6.8A", {"K": (18, 21), "A": (23, 21)}),
    "C1": ("10 uF", {"1": (24, 14), "2": (24, 12)}),
    "C2": ("100 nF", {"1": (15, 14), "2": (15, 12)}),
    "C3": ("10 uF", {"1": (20, 17), "2": (22, 17)}),
    "R1": ("0.05 ohm", {"1": (17, 18), "2": (9, 18)}),
    "R2": ("1 ohm", {"1": (7, 20), "2": (4, 20)}),
    "R3": ("100 ohm", {"1": (4, 21), "2": (1, 21)}),
    "R4": ("10k", {"1": (9, 16), "2": (12, 16)}),
    "R5": ("10k", {"1": (13, 16), "2": (16, 16)}),
    "R6": ("1k", {"1": (17, 16), "2": (20, 16)}),
    "R7": ("100k", {"1": (19, 13), "2": (22, 13)}),
    "R8": ("10k", {"1": (12, 7), "2": (9, 7)}),
    # Chips on adapter boards, numbered like a DIP package
    "Q1": ("FDS4465", {"S1": (5, 15), "S2": (6, 15), "S3": (7, 15), "G": (8, 15),
                       "D5": (8, 18), "D6": (7, 18), "D7": (6, 18), "D8": (5, 18)}),
    "Q2": ("DMP2035U", {"G": (3, 16), "2": (3, 17), "S": (3, 18),
                        "4": (0, 18), "D": (0, 17), "6": (0, 16)}),
    "U2": ("TLV7021", {"OUT": (16, 11), "GND": (17, 11), "IN+": (18, 11),
                       "IN-": (18, 14), "5": (17, 14), "V+": (16, 14)}),
    "Q3": ("2N7000", {"S": (9, 12), "G": (10, 12), "D": (11, 12)}),
    "Q4": ("2N7000", {"S": (12, 12), "G": (13, 12), "D": (14, 12)}),
    # In series with the logic inputs (R15 to R22) and the digital outputs (R23 to R26). Pin 2 faces the header
    **{f"R{15 + i}": ("1k", {"1": (5, 1 + i), "2": (2, 1 + i)}) for i in range(8)},
    **{f"R{23 + i}": ("1k", {"1": (4, 11 + i), "2": (1, 11 + i)}) for i in range(4)},
    "U1": ("INA228 module", {"GND": (19, 1), "3V3": (20, 1), "SDA": (21, 1),
                             "SCL": (22, 1), "ALERT": (23, 1)}),
}
_u = (mm((19, 1))[0] - 7.62, mm((19, 1))[1] - 1.27)
U1_POS = _u
# Screw terminals on the sensor module, positions in mm (off the grid)
OFFGRID = {"U1.IN+": (_u[0] + 16.2, _u[1] + 21.59), "U1.IN-": (_u[0] + 9.2, _u[1] + 21.59)}

NETS = {
    "GND": ["J1.GND1", "J1.GND2", "A1.GND", "J2.GND", "J3.GND", "D1.A", "C1.2", "C2.2", "C3.2", "R7.2",
            "U1.GND", "U2.GND", "Q3.S", "Q4.S"],
    "SUPPLY": ["J1.VIN", "F1.1"],
    "VIN": ["F1.2", "D1.K", "C3.1", "R1.1", "R4.2", "R5.2", "R6.1", "C2.1", "U2.V+", "U1.IN+"],
    "A": ["R1.2", "R2.1", "Q1.D5", "Q1.D6", "Q1.D7", "Q1.D8"],
    "B": ["R2.2", "R3.1", "Q2.D"],
    "OUT": ["Q1.S1", "Q1.S2", "Q1.S3", "Q2.S", "R3.2", "C1.1", "U2.IN+", "J1.VOUT", "U1.IN-"],
    "3V3": ["A1.3V3", "U1.3V3", "R8.2"],
    "SDA": ["A1.GP26", "U1.SDA"],
    "SCL": ["A1.GP27", "U1.SCL"],
    "ALERT": ["A1.GP28", "U1.ALERT"],
    "CMP": ["A1.GP29", "U2.OUT"],
    "REF": ["R6.2", "R7.1", "U2.IN-"],
    "QH": ["A1.GP15", "Q3.G", "R8.1"],
    "QM": ["A1.GP14", "Q4.G"],
    "G1": ["Q3.D", "R4.1", "Q1.G"],
    "G2": ["Q4.D", "R5.1", "Q2.G"],
}
for _i in range(8):
    NETS[f"L{_i}"] = [f"J2.L{_i}", f"R{15 + _i}.2"]
    NETS[f"G{_i}P"] = [f"R{15 + _i}.1", f"A1.GP{_i}"]

for _i in range(4):
    NETS[f"O{_i}"] = [f"J3.O{_i}", f"R{23 + _i}.2"]
    NETS[f"G{8 + _i}P"] = [f"R{23 + _i}.1", f"A1.GP{8 + _i}"]

THICK, THIN = 1.0, .6           # 1.0: at least 0.5 mm2 (AWG 20). 0.6: hook-up wire. 0.4: sense wire
# (net, width, path) on the underside: insulated wire, soldered at every listed hole
UNDER = [
    # Target current
    ("SUPPLY", THICK, [(26, 16), (25, 16), (23, 18), (23, 19)]),
    ("VIN", THICK, [(21, 19), (19, 19), (18, 18), (17, 18)]),
    ("VIN", THICK, [(18, 21), (19, 20), (19, 19)]),
    ("VIN", THICK, [(20, 17), (19, 18), (18, 18)]),
    ("A", THICK, [(9, 18), (8, 18), (7, 18), (6, 18), (5, 18)]),
    ("OUT", THICK, [(5, 15), (6, 15), (7, 15), (8, 14), (9, 15), (21, 15), (24, 15), (26, 15)]),
    ("OUT", THICK, [(24, 14), (24, 15)]),
    ("GND", THICK, [(26, 14), (25, 14), (24, 16), (22, 17), (22, 20), (23, 21), (25, 21), (26, 20), (26, 17)]),
    ("GND", THIN, [(24, 12), (25, 13), (26, 14)]),
    # Medium and sleep ranges
    ("A", THIN, [(7, 18), (7, 20)]),
    ("B", THIN, [(4, 20), (1, 20), (1, 18), (0, 17)]),
    ("B", THIN, [(4, 20), (4, 21)]),
    ("OUT", THIN, [(3, 18), (4, 17), (4, 16), (5, 15)]),
    ("OUT", THIN, [(1, 21), (3, 18)]),
    # Sense wires: nothing else may join them on the way
    ("VIN", .4, [(17, 18), (18, 17), (21, 14), (21, 12), (22, 11)]),
    ("OUT", .4, [(6, 15), (6, 13), (17, 13), (18, 12), (20, 11)]),
    # Wake-up detector
    ("VIN", THIN, [(17, 18), (17, 16), (16, 16), (15, 14), (16, 14)]),
    ("VIN", THIN, [(12, 16), (12, 17), (16, 17), (16, 16)]),
    ("REF", THIN, [(20, 16), (19, 14), (18, 14)]),
    ("REF", THIN, [(19, 14), (19, 13)]),
    ("OUT", THIN, [(18, 11), (19, 11), (20, 12), (20, 13), (21, 15)]),
    ("CMP", THIN, [(13, 4), (16, 4), (16, 11)]),
    # Gate drivers
    ("G1", THIN, [(11, 12), (11, 14), (9, 16), (8, 15)]),
    ("G2", THIN, [(14, 12), (14, 14), (13, 16)]),
    ("G2", THIN, [(14, 14), (8, 12), (3, 16)]),
    ("QH", THIN, [(13, 8), (12, 8), (11, 8), (10, 11), (10, 12)]),
    ("QH", THIN, [(12, 8), (12, 7)]),
    ("QM", THIN, [(13, 9), (13, 12)]),
    # Signal ground
    ("GND", THIN, [(13, 2), (15, 2), (15, 10), (15, 12), (17, 12), (17, 11)]),
    ("GND", THIN, [(19, 1), (18, 2), (15, 2)]),
    ("GND", THIN, [(15, 10), (23, 10), (23, 12), (24, 12)]),
    ("GND", THIN, [(22, 13), (23, 12)]),
    ("GND", THIN, [(15, 10), (12, 10), (12, 12)]),
    ("GND", THIN, [(12, 10), (10, 10), (9, 12)]),
    ("GND", THIN, [(10, 10), (0, 10), (0, 9)]),
    # Sensor
    ("3V3", THIN, [(13, 3), (20, 3), (20, 1)]),
    ("3V3", THIN, [(13, 3), (9, 3), (9, 7)]),
    ("SDA", THIN, [(13, 7), (21, 7), (21, 1)]),
    ("SCL", THIN, [(13, 6), (22, 6), (22, 1)]),
    ("ALERT", THIN, [(13, 5), (23, 5), (23, 1)]),
]
for _i in range(8):
    UNDER.append((f"L{_i}", THIN, [(0, 1 + _i), (2, 1 + _i)]))
    UNDER.append((f"G{_i}P", THIN, [(5, 1 + _i), (7, 1 + _i)]))

for _i in range(4):
    UNDER.append((f"O{_i}", THIN, [(0, 11 + _i), (1, 11 + _i)]))
    UNDER.append((f"G{8 + _i}P", THIN, [(4, 11 + _i), (7 + _i, 9)]))

# (net, hole, module terminal) insulated wires on the top side
TOP = [("VIN", (22, 11), "U1.IN+"), ("OUT", (20, 11), "U1.IN-")]

# Pads that carry the target current, in order: joined by thick wire only
CURRENT = [("J1.VIN", "F1.1"), ("F1.2", "R1.1"), ("F1.2", "D1.K"), ("F1.2", "C3.1"),
           ("R1.2", "Q1.D5"), ("R1.2", "Q1.D8"), ("Q1.S1", "J1.VOUT"), ("Q1.S3", "J1.VOUT"),
           ("C1.1", "J1.VOUT"), ("J1.GND2", "J1.GND1"), ("D1.A", "J1.GND1"), ("C3.2", "J1.GND1")]


def box_at(a, b, length, width):
    """Outline of a body centred between two holes."""
    (xa, ya), (xb, yb) = mm(a), mm(b)
    x, y = (xa + xb) / 2, (ya + yb) / 2
    w, h = (length, width) if abs(xb - xa) >= abs(yb - ya) else (width, length)
    return x - w / 2, y - h / 2, w, h


def body(ref, length, width):
    pins = list(PARTS[ref][1].values())
    return box_at(pins[0], pins[-1], length, width)


def adapter(ref):
    xs, ys = zip(*(mm(h) for h in PARTS[ref][1].values()))
    return min(xs) - 1.27, min(ys) - 1.27, max(xs) - min(xs) + 2.54, max(ys) - min(ys) + 2.54


BODY = {  # outlines in mm: x, y, w, h
    "A1": (mm((7, 1))[0] - 1.38, mm((7, 1))[1] - 1.59, 18.0, 23.5), "U1": (_u[0], _u[1], 25.4, 25.4),
    "J1": (mm((26, 14))[0] + 1.5, mm((26, 14))[1] - 1.27, 2.54, 10.16),
    "J2": (mm((0, 1))[0] - 4.04, mm((0, 1))[1] - 1.27, 2.54, 22.86),
    "J3": (mm((0, 10))[0] - 4.04, mm((0, 10))[1] - 1.27, 2.54, 12.7),
    "F1": body("F1", 12, 3), "D1": body("D1", 7.6, 3.6),
    "C1": body("C1", 5.5, 3.5), "C2": body("C2", 4, 2.5), "C3": body("C3", 5.5, 3.5),
    "R1": body("R1", 15.5, 5),
    **{r: body(r, 6.3, 2.5) for r in PARTS if r[0] == "R" and r != "R1"},
    **{r: adapter(r) for r in ("Q1", "Q2", "U2")},
    **{r: (mm(PARTS[r][1]["G"])[0] - 2.4, mm(PARTS[r][1]["G"])[1] - 1.4, 4.8, 3.7) for r in ("Q3", "Q4")},
}
STACKED = {("A1", "R8")}        # R8 lies under the RP2040-Zero, which is raised by its sockets


def check():
    """Return a list of errors."""
    err, pin_at = [], {}
    pins = {f"{r}.{p}": h for r, (_, ps) in PARTS.items() for p, h in ps.items()}
    for n, h in pins.items():
        if h in pin_at:
            err.append(f"hole {h} used by {pin_at[h]} and {n}")
        pin_at[h] = n
        if not (0 <= h[0] < COLS and 0 <= h[1] < ROWS):
            err.append(f"{n} is off the board")
        if any(math.dist(mm(h), m) < 3.2 for m in MOUNT):
            err.append(f"{n} is under a screw")
    net_of = {p: n for n, ps in NETS.items() for p in ps}
    err += [f"{p} does not exist" for p in net_of if p not in pins and p not in OFFGRID]
    holes, links, thick = {}, {}, {}

    def link(a, b, to):
        to.setdefault(a, set()).add(b)
        to.setdefault(b, set()).add(a)

    def reach(start, through):
        seen, todo = set(), [start]
        while todo:
            x = todo.pop()
            if x not in seen:
                seen.add(x)
                todo += through.get(x, ())
        return seen

    def use(net, h):
        if holes.setdefault(h, net) != net:
            err.append(f"short at {h}: {holes[h]} and {net}")
        if h in pin_at and net_of.get(pin_at[h]) != net:
            err.append(f"{net} wire lands on {pin_at[h]}")

    for net, width, path in UNDER:
        for h in path:
            use(net, h)
        for a, b in zip(path, path[1:]):
            link(a, b, links)
            if width == THICK:
                link(a, b, thick)
    for net, h, t in TOP:
        use(net, h)
        link(h, t, links)
        if net_of.get(t) != net:
            err.append(f"{net} wire goes to {t}")

    # Every connection of the circuit exists
    for net, ps in NETS.items():
        nodes = [pins.get(p, p) for p in ps]
        seen = reach(nodes[0], links)
        err += [f"{net}: {p} is not connected" for p, n in zip(ps, nodes) if n not in seen]

    # No wire runs across a solder joint of another net
    for net, _, path in UNDER:
        for a, b in zip(path, path[1:]):
            for h in holes.keys() | pin_at.keys():
                other = holes.get(h) or pin_at[h]
                if h in (a, b) or other == net:
                    continue
                span = math.dist(a, b)
                along = ((h[0] - a[0]) * (b[0] - a[0]) + (h[1] - a[1]) * (b[1] - a[1])) / span
                off = abs((h[0] - a[0]) * (b[1] - a[1]) - (h[1] - a[1]) * (b[0] - a[0])) / span
                if 0 < along < span and off < .3:
                    err.append(f"{net} wire {a}-{b} crosses the joint of {other} at {h}")

    # Target current on thick wire only
    for a, b in CURRENT:
        if pins[b] not in reach(pins[a], thick):
            err.append(f"no thick wire between {a} and {b}")

    # Kelvin sensing: each sense wire joins other wires only at its start, on the leg of R1 or Q1
    for (net, width, path), start in zip([w for w in UNDER if w[1] == .4], ("R1.1", "Q1.S2")):
        if path[0] != pins[start]:
            err.append(f"{net} sense wire does not start at {start}")
        for h in path[1:]:
            if h in pin_at or sum(h in p for _, _, p in UNDER) != 1:
                err.append(f"{net} sense wire is joined at {h}")

    # Room for every part
    refs = sorted(BODY)
    if set(refs) != set(PARTS):
        err.append("a part has no outline")
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            (xa, ya, wa, ha), (xb, yb, wb, hb) = BODY[a], BODY[b]
            if min(xa + wa, xb + wb) - max(xa, xb) > .05 and min(ya + ha, yb + hb) - max(ya, yb) > .05 \
                    and (a, b) not in STACKED:
                err.append(f"{a} and {b} overlap")
    return err


COLORS = {"GND": "#222222", "SUPPLY": "#a0308c", "VIN": "#d62828", "A": "#b5651d", "B": "#c9a200",
          "OUT": "#e07a00", "3V3": "#c2185b", "SDA": "#1565c0", "SCL": "#00838f", "ALERT": "#5c6bc0",
          "CMP": "#0097a7", "REF": "#8d6e63", "QH": "#6a4fb3", "QM": "#6a4fb3", "G1": "#9c27b0", "G2": "#9c27b0"}


def draw(path):
    import matplotlib
    matplotlib.use("svg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.patches import Circle, Rectangle
    plt.rcParams.update({"svg.hashsalt": "ah", "font.family": "DejaVu Sans"})
    fig, axes = plt.subplots(2, 1, figsize=(12, 19))
    used = {h for _, _, p in UNDER for h in p} | {h for _, ps in PARTS.values() for h in ps.values()}
    for ax, under in zip(axes, (False, True)):
        ax.add_patch(Rectangle((0, 0), *BOARD, fc="#e9f0e4", ec="#557", lw=1.5))
        for c in range(COLS):
            for r in range(ROWS):
                ax.add_patch(Circle(mm((c, r)), .42, fc="white", ec="#b89b55", lw=.7))
        for c in range(COLS):
            ax.text(mm((c, 0))[0], -1.4, c, ha="center", va="center", fontsize=7, color="#667")
        for r in range(ROWS):
            ax.text(BOARD[0] + 1.6 if under else -6.5, mm((0, r))[1], r, ha="center", va="center", fontsize=7, color="#667")
        for x, y in MOUNT:
            ax.add_patch(Circle((x, y), 1.6, fc="white", ec="#557"))
        for ref, (x, y, w, h) in BODY.items():
            ax.add_patch(Rectangle((x, y), w, h, fc="none" if under else "#ffffffb0",
                                   ec="#99a" if under else "#334", lw=1, ls=":" if under else "-"))
            name, tall = PARTS[ref][0], h > 1.5 * w
            label = f"{ref}\n{name}" if min(w, h) >= 6 else f"{ref} {name}" if max(w, h) > 7 else ref
            ax.text(x + w / 2, y + h / 2, ref if under else label, ha="center", va="center",
                    rotation=90 if tall else 0, fontsize=8, color="#99a" if under else "#112", zorder=6)
        if under:
            for net, w, p in UNDER:
                xy = [mm(h) for h in p]
                col = COLORS.get(net, "#2e7d32")
                ax.plot(*zip(*xy), color=col, lw=1.2 + 3.4 * max(0, w - .4), solid_joinstyle="round", alpha=.85)
                ax.plot(*zip(*xy), "o", color=col, ms=4)
            ax.legend(handles=[Line2D([], [], color=COLORS[n], lw=3, label=n) for n in COLORS]
                      + [Line2D([], [], color="#2e7d32", lw=3, label="logic and outputs")],
                      loc="upper center", bbox_to_anchor=(.5, -.02), ncol=9, fontsize=8, frameon=False)
        else:
            for net, h, t in TOP:
                a, b = mm(h), OFFGRID[t]
                ax.plot([a[0], b[0]], [a[1], b[1]], color=COLORS[net], lw=2.4, zorder=5)
                ax.plot(*a, "o", color=COLORS[net], ms=5, zorder=5)
                ax.text(b[0], b[1] - 1.6, t.split(".")[1], fontsize=7, ha="center", zorder=7)
            for ref, (_, ps) in PARTS.items():
                for h in ps.values():
                    ax.plot(*mm(h), "s", color="#334", ms=2.6, zorder=4)
                x, y = mm(next(iter(ps.values())))
                if ref in ("Q1", "Q2", "U2"):
                    ax.add_patch(Circle((x, y), .95, fc="none", ec="#d62828", lw=1.3, zorder=7))
            for n, h in PARTS["J1"][1].items():
                ax.text(BOARD[0] + .8, mm(h)[1], n.rstrip("12"), fontsize=8, va="center")
            for n, h in [*PARTS["J2"][1].items(), *PARTS["J3"][1].items()]:
                ax.text(-.8, mm(h)[1], n.replace("L", ""), fontsize=8, va="center", ha="right")
            ax.text(BOARD[0] / 2, -3.6, "Red circle: pin 1 of an adapter. Q3 and Q4: flat side towards the bottom edge. "
                    "R8 lies under A1.", fontsize=9, ha="center")
        ax.set_xlim((BOARD[0] + 6, -8) if under else (-8, BOARD[0] + 6))
        ax.set_ylim(-5, BOARD[1] + 2)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title("Underside (mirrored, as seen when soldering)" if under else "Top side", fontsize=13)
    fig.tight_layout()
    fig.savefig(path, metadata={"Date": None})
    return fig, used


if __name__ == "__main__":
    errors = check()
    print("\n".join(errors) or f"OK: {len(NETS)} nets connected, no shorts, all parts fit")
    here = os.path.dirname(os.path.abspath(__file__))
    fig, _ = draw(os.path.join(here, "layout.svg"))
    if os.environ.get("PNG"):
        fig.savefig(os.environ["PNG"], dpi=95)
    raise SystemExit(bool(errors))
