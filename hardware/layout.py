"""Perfboard layout of the Ampere Hunter v2 shield.

Positions are (column, row) holes on a 2.54 mm grid, seen from the top, with
(0, 0) at the bottom left. Running this file checks every connection and
draws layout.svg.
"""
import os

BOARD = (100.0, 80.0)          # mm
COLS, ROWS = 38, 30
ORIGIN = (3.01, 3.17)          # position of hole (0, 0), mm
MOUNT = [(3.5, 3.5), (96.5, 3.5), (3.5, 76.5), (96.5, 76.5)]
K1_POS = (18.0, 61.2)          # relay module, bottom left corner, 70 x 17 mm


def mm(p):
    return ORIGIN[0] + 2.54 * p[0], ORIGIN[1] + 2.54 * p[1]


_left = "D12 D11 D10 D9 D8 D7 D6 D5 D4 D3 D2 GND RST D0 D1".split()
_right = "D13 3V3 B0 A0 A1 A2 A3 A4 A5 A6 A7 VUSB B1 GND VIN".split()
A1 = {("GND2" if n == "GND" else n): (16, 1 + i) for i, n in enumerate(_left)}
A1.update({n: (22, 1 + i) for i, n in enumerate(_right)})

U3 = {"DIR": (10, 13), "GND": (10, 4), "VCC": (13, 13), "OE": (13, 12)}
for _i in range(8):
    U3[f"A{_i}"] = (10, 12 - _i)
    U3[f"B{_i}"] = (13, 11 - _i)

PARTS = {
    "A1": ("Arduino Nano ESP32", A1),
    "J1": ("SUPPLY terminal", {"+": (36, 24), "-": (36, 26)}),
    "JP1": ("source jumper", {"EXT": (36, 21), "OUT": (36, 20), "3V3": (36, 19)}),
    "F1": ("1.1 A PTC", {"1": (34, 20), "2": (32, 20)}),
    "D1": ("P6KE6.8A", {"K": (30, 20), "A": (30, 15)}),
    "C1": ("470 uF", {"+": (27, 20), "-": (27, 18)}),
    "R1": ("0.15 ohm 3 W", {"+": (24, 20), "-": (16, 20)}),
    "U1": ("INA228 module", {"GND": (27, 3), "3V3": (28, 3), "SDA": (29, 3),
                             "SCL": (30, 3), "ALERT": (31, 3)}),
    "J2": ("TARGET terminal", {"+": (2, 25), "-": (2, 23)}),
    "U2": ("LF33CV", {"IN": (36, 15), "GND": (36, 16), "OUT": (36, 17)}),
    "C2": ("10 uF", {"+": (33, 17), "-": (33, 16)}),
    "U3": ("74LVC245", U3),
    "C3": ("100 nF", {"1": (12, 15), "2": (10, 15)}),
    "RN1": ("8 x 100k", {"COM": (5, 4), **{f"R{i}": (5, 12 - i) for i in range(8)}}),
    "J3": ("LOGIC header", {"GND": (1, 4), **{f"L{i}": (1, 12 - i) for i in range(8)}}),
    # Screw terminals and pins on the modules, positions in mm (off the grid)
    "K1": ("relay module", {}),
}
_k = K1_POS
_u = (mm((27, 3))[0] - 7.62, mm((27, 3))[1] - 1.27)
U1_POS = _u
OFFGRID = {
    "K1.NO": (_k[0] + 5.5, _k[1] + 13.58), "K1.COM": (_k[0] + 5.5, _k[1] + 8.5),
    "K1.VCC": (_k[0] + 66.5, _k[1] + 11.04), "K1.GND": (_k[0] + 66.5, _k[1] + 8.5),
    "K1.IN": (_k[0] + 66.5, _k[1] + 5.96),
    "U1.IN+": (_u[0] + 16.2, _u[1] + 21.59), "U1.IN-": (_u[0] + 9.2, _u[1] + 21.59),
}

NETS = {
    "GND": ["J1.-", "J2.-", "D1.A", "C1.-", "U2.GND", "C2.-", "K1.GND", "U1.GND",
            "U3.GND", "U3.OE", "RN1.COM", "J3.GND", "A1.GND", "A1.GND2", "C3.2"],
    "EXT": ["J1.+", "JP1.EXT"],
    "SEL": ["JP1.OUT", "F1.1"],
    "IN+": ["F1.2", "D1.K", "C1.+", "R1.+", "U1.IN+"],
    "IN-": ["R1.-", "U1.IN-", "K1.COM"],
    "TARGET": ["K1.NO", "J2.+"],
    "VUSB": ["A1.VUSB", "U2.IN"],
    "VAUX": ["U2.OUT", "C2.+", "JP1.3V3"],
    "3V3": ["A1.3V3", "U1.3V3", "U3.VCC", "U3.DIR", "C3.1", "K1.VCC"],
    "SDA": ["A1.A4", "U1.SDA"],
    "SCL": ["A1.A5", "U1.SCL"],
    "RELAY": ["A1.A0", "K1.IN"],
}
for _i in range(8):
    NETS[f"L{_i}"] = [f"J3.L{_i}", f"RN1.R{_i}", f"U3.A{_i}"]
    NETS[f"B{_i}"] = [f"U3.B{_i}", f"A1.D{_i + 2}"]

# (net, width mm, path) on the underside, soldered at every listed hole
UNDER = [
    ("GND", 1.0, [(36, 26), (35, 26), (35, 22), (31, 22), (27, 22), (2, 22), (2, 23)]),
    ("GND", .6, [(31, 22), (31, 16), (31, 15), (30, 15)]),
    ("GND", .6, [(36, 16), (33, 16), (31, 16)]),
    ("GND", .6, [(27, 22), (27, 18), (25, 18), (25, 14), (25, 3), (27, 3)]),
    ("GND", .6, [(25, 14), (22, 14), (19, 14), (19, 12), (16, 12), (13, 12), (11, 12),
                 (11, 4), (10, 4), (5, 4), (1, 4)]),
    ("GND", .6, [(10, 15), (11, 15), (11, 12)]),
    ("EXT", 1.0, [(36, 24), (36, 21)]),
    ("SEL", 1.0, [(36, 20), (34, 20)]),
    ("IN+", 1.0, [(32, 20), (30, 20), (27, 20), (24, 20)]),
    ("IN+", .6, [(24, 20), (24, 19)]),
    ("IN-", 1.0, [(16, 20), (14, 20)]),
    ("IN-", .6, [(16, 20), (16, 19)]),
    ("TARGET", 1.0, [(5, 25), (2, 25)]),
    ("VUSB", .6, [(22, 12), (26, 12), (26, 14), (36, 14), (36, 15)]),
    ("VAUX", .6, [(33, 17), (36, 17), (36, 19)]),
    ("3V3", .6, [(22, 2), (20, 2), (20, 15), (12, 15), (12, 13), (13, 13)]),
    ("3V3", .6, [(10, 13), (12, 13)]),
    ("3V3", .6, [(22, 2), (28, 2), (28, 3)]),
    ("3V3", .6, [(20, 15), (20, 21), (30, 21), (30, 22)]),
    ("SDA", .6, [(22, 8), (24, 8), (24, 1), (29, 1), (29, 3)]),
    ("SCL", .6, [(22, 9), (23, 9), (23, 0), (30, 0), (30, 3)]),
    ("RELAY", .6, [(22, 4), (21, 4), (21, 23), (32, 23), (32, 22)]),
]
for _i in range(8):
    UNDER.append((f"L{_i}", .6, [(1, 12 - _i), (5, 12 - _i), (10, 12 - _i)]))
    UNDER.append((f"B{_i}", .6, [(13, 11 - _i), (16, 11 - _i)]))

# (net, hole, module terminal) insulated wires on the top side
TOP = [
    ("IN-", (14, 20), "K1.COM"), ("TARGET", (5, 25), "K1.NO"),
    ("IN+", (24, 19), "U1.IN+"), ("IN-", (16, 19), "U1.IN-"),
    ("3V3", (30, 22), "K1.VCC"), ("GND", (31, 22), "K1.GND"), ("RELAY", (32, 22), "K1.IN"),
]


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


COLORS = {"GND": "#222222", "EXT": "#d62828", "SEL": "#d62828", "IN+": "#d62828",
          "IN-": "#e07a00", "TARGET": "#e07a00", "VUSB": "#a0308c", "VAUX": "#b05a2c",
          "3V3": "#c2185b", "SDA": "#1565c0", "SCL": "#00838f", "RELAY": "#6a4fb3"}
BODY = {  # outlines in mm: x, y, w, h, label
    "A1": (mm((16, 0))[0] - 1.27, 1.90, 17.78, 43.18), "U1": (_u[0], _u[1], 25.4, 25.4),
    "K1": (_k[0], _k[1], 70, 17), "J1": (89.3, 60.8, 9.8, 11.8), "J2": (3, 58.2, 9.8, 11.8),
    "JP1": (93.2, 50.1, 2.54, 7.62), "F1": (79.6, 52.2, 12, 3.6), "D1": (77.4, 43.8, 3.6, 7.6),
    "C1": (66.6, 46.4, 10, 10), "R1": (46.1, 51.5, 15.5, 5), "U2": (91.8, 38.7, 4.5, 10.3),
    "C2": (84.3, 42.6, 5, 5), "U3": (28.7, 11.1, 7, 26), "C3": (28.4, 39.9, 5.1, 2.6),
    "RN1": (14.5, 12.0, 2.5, 23), "J3": (.6, 11.8, 2.6, 23),
}


def draw(path):
    import matplotlib
    matplotlib.use("svg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, Rectangle
    plt.rcParams.update({"svg.hashsalt": "ah", "font.family": "DejaVu Sans"})
    fig, axes = plt.subplots(2, 1, figsize=(11, 18.2))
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
            ax.add_patch(Rectangle((x, y), w, h, fc="none" if under else "#ffffffd0",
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
        ax.set_xlim((101, -5) if under else (-5, 101))
        ax.set_ylim(-1, 81)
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
