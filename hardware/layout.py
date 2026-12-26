"""Perfboard layout of the Ampere Hunter v2 shield.

Positions are (column, row) holes on a 2.54 mm grid, seen from the top, with
(0, 0) at the bottom left. Running this file checks every connection and
draws layout.svg.
"""
import os

BOARD = (70.0, 50.0)           # mm, the common 5 x 7 cm perfboard
COLS, ROWS = 25, 18
ORIGIN = (4.52, 3.41)          # position of hole (0, 0), mm
MOUNT = [(2, 2), (68, 2), (2, 48), (68, 48)]


def mm(p):
    return ORIGIN[0] + 2.54 * p[0], ORIGIN[1] + 2.54 * p[1]


# RP2040-Zero, USB-C towards the bottom edge
A1 = {f"GP{i}": (7, 1 + i) for i in range(9)}
A1.update({n: (13, 1 + i) for i, n in
           enumerate("5V GND 3V3 GP29 GP28 GP27 GP26 GP15 GP14".split())})
A1.update({f"GP{9 + i}": (8 + i, 9) for i in range(5)})

RN1 = {}
for _i in range(8):
    RN1[f"L{_i}"] = (2, 1 + _i)
    RN1[f"G{_i}"] = (5, 1 + _i)

PARTS = {
    "A1": ("RP2040-Zero", A1),
    "J1": ("SUPPLY IN", {"+": (19, 17), "-": (20, 17)}),
    "J2": ("TARGET OUT", {"+": (3, 17), "-": (4, 17)}),
    "J3": ("LOGIC header", {**{f"L{i}": (0, 1 + i) for i in range(8)}, "GND": (0, 9)}),
    "JP1": ("source jumper", {"5V": (22, 12), "3V3": (22, 13), "EXT": (22, 14),
                              "C1": (21, 14), "C2": (21, 12), "C3": (21, 13)}),
    "F1": ("1.1 A PTC", {"1": (17, 13), "2": (15, 13)}),
    "D1": ("P6KE6.8A", {"K": (14, 15), "A": (19, 15)}),
    "C1": ("470 uF", {"+": (10, 14), "-": (10, 16)}),
    "R1": ("0.15 ohm 3 W", {"+": (15, 11), "-": (7, 11)}),
    "K1": ("TLP3543A", {"1": (5, 12), "2": (5, 13), "3": (5, 14),
                        "4": (2, 14), "5": (2, 13), "6": (2, 12)}),
    "R2": ("220 ohm", {"1": (12, 8), "2": (9, 8)}),
    "RN1": ("8 x 1k", RN1),
    "U1": ("INA228 module", {"GND": (17, 1), "3V3": (18, 1), "SDA": (19, 1),
                             "SCL": (20, 1), "ALERT": (21, 1)}),
}
_u = (mm((17, 1))[0] - 7.62, mm((17, 1))[1] - 1.27)
U1_POS = _u
# Screw terminals on the sensor module, positions in mm (off the grid)
OFFGRID = {"U1.IN+": (_u[0] + 16.2, _u[1] + 21.59), "U1.IN-": (_u[0] + 9.2, _u[1] + 21.59)}

NETS = {
    "GND": ["A1.GND", "J1.-", "J2.-", "J3.GND", "D1.A", "C1.-", "K1.2", "U1.GND"],
    "EXT": ["J1.+", "JP1.EXT"],
    "VUSB": ["A1.5V", "JP1.5V"],
    "3V3": ["A1.3V3", "JP1.3V3", "U1.3V3"],
    "SEL": ["JP1.C1", "JP1.C2", "JP1.C3", "F1.1"],
    "IN+": ["F1.2", "D1.K", "C1.+", "R1.+", "U1.IN+"],
    "IN-": ["R1.-", "K1.6", "U1.IN-"],
    "TARGET": ["K1.4", "J2.+"],
    "SDA": ["A1.GP26", "U1.SDA"],
    "SCL": ["A1.GP27", "U1.SCL"],
    "SWITCH": ["A1.GP15", "R2.1"],
    "LED": ["R2.2", "K1.1"],
}
for _i in range(8):
    NETS[f"L{_i}"] = [f"J3.L{_i}", f"RN1.L{_i}"]
    NETS[f"G{_i}"] = [f"RN1.G{_i}", f"A1.GP{_i}"]

# (net, width mm, path) on the underside, soldered at every listed hole
UNDER = [
    ("GND", 1.0, [(4, 17), (4, 16), (6, 16), (10, 16), (16, 16), (19, 16), (20, 17)]),
    ("GND", 1.0, [(19, 15), (19, 16)]),
    ("GND", .6, [(5, 13), (6, 13), (6, 16)]),
    ("GND", .6, [(0, 9), (0, 16), (4, 16)]),
    ("GND", .6, [(13, 2), (16, 2), (16, 16)]),
    ("GND", .6, [(16, 2), (17, 1)]),
    ("EXT", 1.0, [(19, 17), (21, 16), (22, 15), (22, 14)]),
    ("VUSB", 1.0, [(13, 1), (13, 0), (23, 0), (23, 12), (22, 12)]),
    ("3V3", .6, [(13, 3), (18, 3), (18, 1)]),
    ("3V3", .6, [(18, 3), (24, 3), (24, 13), (22, 13)]),
    ("SEL", 1.0, [(21, 14), (21, 13), (21, 12)]),
    ("SEL", 1.0, [(21, 13), (17, 13)]),
    ("IN+", 1.0, [(15, 13), (15, 11)]),
    ("IN+", 1.0, [(15, 13), (14, 14), (14, 15)]),
    ("IN+", 1.0, [(14, 14), (10, 14)]),
    ("IN+", .4, [(15, 11), (15, 10), (20, 10), (20, 11)]),
    ("IN-", 1.0, [(7, 11), (2, 11), (2, 12)]),
    ("IN-", .4, [(7, 11), (7, 12), (18, 12), (18, 11)]),
    ("TARGET", 1.0, [(2, 14), (2, 17), (3, 17)]),
    ("SDA", .6, [(13, 7), (19, 7), (19, 1)]),
    ("SCL", .6, [(13, 6), (20, 6), (20, 1)]),
    ("SWITCH", .6, [(13, 8), (12, 8)]),
    ("LED", .6, [(9, 8), (10, 10), (6, 10), (5, 12)]),
]
for _i in range(8):
    UNDER.append((f"L{_i}", .6, [(0, 1 + _i), (2, 1 + _i)]))
    UNDER.append((f"G{_i}", .6, [(5, 1 + _i), (7, 1 + _i)]))

# (net, hole, module terminal) insulated wires on the top side
TOP = [("IN+", (20, 11), "U1.IN+"), ("IN-", (18, 11), "U1.IN-")]


def check():
    """Return a list of errors: open nets, shorts and shared holes."""
    err, pin_at = [], {}
    pins = {f"{r}.{p}": h for r, (_, ps) in PARTS.items() for p, h in ps.items()}
    for n, h in pins.items():
        if h in pin_at:
            err.append(f"hole {h} used by {pin_at[h]} and {n}")
        pin_at[h] = n
        if not (0 <= h[0] < COLS and 0 <= h[1] < ROWS):
            err.append(f"{n} is off the board")
    net_of = {p: n for n, ps in NETS.items() for p in ps}
    holes = {}
    links = {}

    def link(a, b):
        links.setdefault(a, set()).add(b)
        links.setdefault(b, set()).add(a)

    def use(net, h):
        if holes.setdefault(h, net) != net:
            err.append(f"short at {h}: {holes[h]} and {net}")
        if h in pin_at and net_of.get(pin_at[h]) != net:
            err.append(f"{net} wire lands on {pin_at[h]}")

    for net, _, path in UNDER:
        for h in path:
            use(net, h)
        for a, b in zip(path, path[1:]):
            link(a, b)
    for net, h, t in TOP:
        use(net, h)
        link(h, t)
        if net_of.get(t) != net:
            err.append(f"{net} wire goes to {t}")
    for net, ps in NETS.items():
        nodes = [pins.get(p, p) for p in ps]
        seen, todo = set(), [nodes[0]]
        while todo:
            x = todo.pop()
            if x not in seen:
                seen.add(x)
                todo += links.get(x, ())
        err += [f"{net}: {p} is not connected" for p, n in zip(ps, nodes) if n not in seen]
    return err


COLORS = {"GND": "#222222", "EXT": "#d62828", "VUSB": "#a0308c", "SEL": "#d62828",
          "IN+": "#d62828", "IN-": "#e07a00", "TARGET": "#e07a00", "3V3": "#c2185b",
          "SDA": "#1565c0", "SCL": "#00838f",
          "SWITCH": "#6a4fb3", "LED": "#6a4fb3"}
BODY = {  # outlines in mm: x, y, w, h
    "A1": (mm((7, 1))[0] - 1.38, mm((7, 1))[1] - 1.59, 18.0, 23.5), "U1": (_u[0], _u[1], 25.4, 25.4),
    "J1": (51.2, 43.5, 5.6, 6.2), "J2": (10.6, 43.5, 5.6, 6.2), "J3": (.6, 4.7, 2.6, 23),
    "JP1": (56.6, 32.6, 5.1, 7.6), "F1": (39.2, 34.9, 12, 3.2), "D1": (42.6, 39.7, 7.6, 3.6),
    "C1": (24.9, 36.5, 10, 10), "R1": (24.7, 28.8, 15.5, 5), "K1": (10.4, 32.6, 6.4, 8),
    "R2": (28.1, 22.5, 6.3, 2.5), "RN1": (10.4, 4.7, 6.4, 20),
}


def draw(path):
    import matplotlib
    matplotlib.use("svg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, Rectangle
    plt.rcParams.update({"svg.hashsalt": "ah", "font.family": "DejaVu Sans"})
    fig, axes = plt.subplots(2, 1, figsize=(11, 17))
    for ax, under in zip(axes, (False, True)):
        ax.add_patch(Rectangle((0, 0), *BOARD, fc="#e9f0e4", ec="#557", lw=1.5))
        for c in range(COLS):
            for r in range(ROWS):
                x, y = mm((c, r))
                if all((x - a) ** 2 + (y - b) ** 2 > 9 for a, b in MOUNT):
                    ax.add_patch(Circle((x, y), .42, fc="white", ec="#b89b55", lw=.7))
        for x, y in MOUNT:
            ax.add_patch(Circle((x, y), 1.6, fc="white", ec="#557"))
        for ref, (x, y, w, h) in BODY.items():
            ax.add_patch(Rectangle((x, y), w, h, fc="none" if under else "#ffffffb0",
                                   ec="#99a" if under else "#334", lw=1, ls=":" if under else "-"))
            name = PARTS[ref][0]
            tall = h > 1.5 * w
            ax.text(x + w / 2, y + h / 2, ref if under or min(w, h) < 6 else f"{ref}\n{name}",
                    ha="center", va="center", rotation=90 if tall else 0,
                    fontsize=8, color="#99a" if under else "#112", zorder=6)
        if under:
            for net, w, p in UNDER:
                xy = [mm(h) for h in p]
                col = COLORS.get(net, "#2e7d32")
                ax.plot(*zip(*xy), color=col, lw=1.6 + 2 * w, solid_joinstyle="round", alpha=.85)
                ax.plot(*zip(*xy), "o", color=col, ms=4)
        else:
            for net, h, t in TOP:
                a, b = mm(h), OFFGRID[t]
                ax.plot([a[0], b[0]], [a[1], b[1]], color=COLORS[net], lw=2.4, zorder=5)
                ax.plot(*a, "o", color=COLORS[net], ms=5, zorder=5)
                ax.text(b[0], b[1] + 1, t.split(".")[1], fontsize=7, ha="center", zorder=7)
            for ref, (_, ps) in PARTS.items():
                for h in ps.values():
                    ax.plot(*mm(h), "s", color="#334", ms=2.6, zorder=4)
        ax.set_xlim((BOARD[0] + 1, -6) if under else (-6, BOARD[0] + 1))
        ax.set_ylim(-1, BOARD[1] + 2)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title("Underside (mirrored, as seen when soldering)" if under else "Top side", fontsize=13)
    fig.tight_layout()
    fig.savefig(path, metadata={"Date": None})
    return fig


if __name__ == "__main__":
    errors = check()
    print("\n".join(errors) or f"OK: {len(NETS)} nets connected, no shorts")
    here = os.path.dirname(os.path.abspath(__file__))
    fig = draw(os.path.join(here, "layout.svg"))
    if os.environ.get("PNG"):
        fig.savefig(os.environ["PNG"], dpi=75)
    raise SystemExit(bool(errors))
