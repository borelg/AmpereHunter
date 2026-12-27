"""Write the KiCad schematic, its symbol library and the library tables.

    python3 schematic.py      (needs KiCad's standard symbols in /usr/share/kicad/symbols)

check.py exports the netlist of this schematic with KiCad and compares it with the board, pin by pin.
"""
import copy
import math
import os
import re
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
SYMBOLS = "/usr/share/kicad/symbols/"
U = 2.54                    # drawing unit: positions below are in steps of 2.54 mm
PROJECT = "ampere_hunter"
ROOT = str(uuid.uuid5(uuid.NAMESPACE_URL, PROJECT))
count = 0


def uid():
    global count
    count += 1
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{PROJECT}/{count}"))


def parse(text):
    stack = [[]]
    for m in re.finditer(r'("(?:[^"\\]|\\.)*")|([()])|([^\s()"]+)', text):
        if m.group(2) == "(":
            stack.append([])
        elif m.group(2) == ")":
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(m.group(0))
    return stack[0][0]


def dump(x):
    return x if isinstance(x, str) else "(" + " ".join(map(dump, x)) + ")"


def library(name):
    return {s[1].strip('"'): s for s in parse(open(SYMBOLS + name + ".kicad_sym").read()) if s[0] == "symbol"}


LIBS = {n: library(n) for n in ("Device", "Sensor_Energy", "Comparator", "Transistor_FET", "Connector", "power")}


def rename(symbol, new, pins=None, types=None):
    """Copy a library symbol under a new name, optionally with other pin numbers or pin types."""
    s = copy.deepcopy(symbol)
    old = s[1].strip('"')
    s[1] = f'"{new}"'
    for part in s:
        if isinstance(part, list) and part[0] == "property" and part[1] in ('"Value"',):
            part[2] = f'"{new}"'
        if isinstance(part, list) and part[0] == "property" and part[1] in ('"Footprint"', '"Datasheet"', '"ki_description"'):
            part[2] = '""'
        if isinstance(part, list) and part[0] == "symbol":
            part[1] = part[1].replace(old, new)
            for p in part:
                if isinstance(p, list) and p[0] == "pin":
                    number = next(q for q in p if q[0] == "number")
                    if pins:
                        number[1] = f'"{pins[number[1].strip(chr(34))]}"'
                    if types and number[1].strip('"') in types:
                        p[1] = types[number[1].strip('"')]
    return s


def dual_nmos(name):
    base = LIBS["Device"]["Q_NMOS_GSD"]
    first = rename(base, name, {"1": "2", "2": "1", "3": "6"})
    second = rename(base, name, {"1": "5", "2": "4", "3": "3"})
    for part in second:
        if isinstance(part, list) and part[0] == "symbol":
            head, _, style = part[1].strip('"').rsplit("_", 2)
            part[1] = f'"{head}_2_{style}"'
            first.append(part)
    for part in first:
        if isinstance(part, list) and part[0] == "symbol" and part[1].endswith('_0_1"'):
            part[1] = part[1].replace("_0_1", "_1_1")
    merged = [p for p in first if not (isinstance(p, list) and p[0] == "symbol")]
    units = {}
    for p in first:                                   # one body and one pin set per unit
        if isinstance(p, list) and p[0] == "symbol":
            unit = p[1].strip('"').split("_")[-2]
            units.setdefault(unit, ["symbol", f'"{name}_{unit}_1"']).extend(p[2:])
    return merged + list(units.values())


RP = [("5V", 1, "R", 97, "power_out"), ("GND", 2, "B", 0, "power_in"), ("3V3", 3, "R", 80, "power_out"),
      ("GP29", 4, "R", 85, "bidirectional"), ("GP28", 5, "R", 84, "bidirectional"), ("GP27", 6, "R", 83, "bidirectional"),
      ("GP26", 7, "R", 82, "bidirectional"), ("GP15", 8, "R", 87, "bidirectional"), ("GP14", 9, "R", 88, "bidirectional")]
RP += [(f"GP{13 - i}", 10 + i, "R" if i < 2 else "L", (95 if i < 2 else 96) - i, "bidirectional") for i in range(6)]
RP += [(f"GP{7 - i}", 16 + i, "L", 89 - i, "bidirectional") for i in range(8)]


def rp2040_zero():
    pins = []
    for name, number, side, y, kind in RP:
        at = {"L": (-8 * U, (90 - y) * U, 0), "R": (8 * U, (90 - y) * U, 180), "B": (0, -10 * U, 90)}[side]
        pins.append(f'(pin {kind} line (at {at[0]:g} {at[1]:g} {at[2]}) (length 2.54) (name "{name}" (effects (font (size 1.27 1.27))))'
                    f' (number "{number}" (effects (font (size 1.27 1.27)))))')
    return parse(f'''((symbol "RP2040-Zero" (pin_names (offset 1.016)) (in_bom yes) (on_board yes)
        (property "Reference" "A" (at 0 29.21 0) (effects (font (size 1.27 1.27))))
        (property "Value" "RP2040-Zero" (at 0 0 0) (effects (font (size 1.27 1.27))))
        (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
        (property "Datasheet" "https://www.waveshare.com/wiki/RP2040-Zero" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
        (symbol "RP2040-Zero_0_1" (rectangle (start -17.78 27.94) (end 17.78 -22.86)
          (stroke (width 0.254) (type default)) (fill (type background))))
        (symbol "RP2040-Zero_1_1" {" ".join(pins)})))''')[0]


OWN = {
    "RP2040-Zero": rp2040_zero(),
    "INA228": rename(LIBS["Sensor_Energy"]["INA226"], "INA228"),
    "TLV7021": rename(LIBS["Comparator"]["MCP6561-OT"], "TLV7021", types={"1": "open_collector"}),
    "FDS4465": rename(LIBS["Transistor_FET"]["IRF7404"], "FDS4465"),
    "2N7002DW": dual_nmos("2N7002DW"),
}
used, body = {}, []


def definition(lib_id):
    lib, name = lib_id.split(":")
    return OWN[name] if lib == PROJECT else LIBS[lib][name]


def effects(size=1.27, justify="", hide=False):
    return f'(effects (font (size {size} {size})){f" (justify {justify})" if justify else ""}{" hide" if hide else ""})'


def xy(x, y):
    return f"{(x + 4) * U:.4f} {(y + 2) * U:.4f}"         # margin to the sheet border


def symbol(lib_id, ref, value, x, y, rot=0, unit=1, footprint="", ref_at=(0, -2), val_at=(0, 2), justify="", show_value=True,
           size=1.27, fields=()):
    used[lib_id] = definition(lib_id)
    hidden = ref.startswith("#")
    turn = -rot % 180                                   # keep the text horizontal
    if rot == 180:                                      # KiCad turns the alignment with the part
        justify = {"left": "right", "right": "left"}.get(justify, "")
    body.append(
        f'(symbol (lib_id "{lib_id}") (at {xy(x, y)} {rot}) (unit {unit}) (in_bom yes) (on_board yes) (dnp no) (uuid {uid()})\n'
        f'  (property "Reference" "{ref}" (at {xy(x + ref_at[0], y + ref_at[1])} {turn}) {effects(size, justify, hidden)})\n'
        f'  (property "Value" "{value}" (at {xy(x + val_at[0], y + val_at[1])} {turn}) {effects(size, justify, not show_value)})\n'
        f'  (property "Footprint" "{footprint}" (at {xy(x, y)} 0) {effects(hide=True)})\n'
        f'  (property "Datasheet" "" (at {xy(x, y)} 0) {effects(hide=True)})\n'
        + "".join(f'  (property "{k}" "{v}" (at {xy(x, y)} 0) {effects(hide=True)})\n' for k, v in fields) +
        f'  (instances (project "{PROJECT}" (path "/{ROOT}" (reference "{ref}") (unit {unit})))))')


wires, dots = [], []


def wire(*points):
    wires.extend(zip(points, points[1:]))


def write_wires():
    """KiCad connects wires only at their ends, so split them at every junction."""
    for a, b in wires:
        on = [p for p in dots if p not in (a, b) and abs(math.dist(a, p) + math.dist(p, b) - math.dist(a, b)) < 1e-9]
        path = [a] + sorted(on, key=lambda p: math.dist(a, p)) + [b]
        for p, q in zip(path, path[1:]):
            body.append(f'(wire (pts (xy {xy(*p)}) (xy {xy(*q)})) (stroke (width 0) (type default)) (uuid {uid()}))')


def dot(*points):
    dots.extend(points)
    for p in points:
        body.append(f"(junction (at {xy(*p)}) (diameter 0) (color 0 0 0 0) (uuid {uid()}))")


def label(name, x, y, rot=0):
    """Net name written on a wire."""
    body.append(f'(label "{name}" (at {xy(x, y)} {rot}) (fields_autoplaced) {effects(justify="left bottom")} (uuid {uid()}))')


def tag(name, x, y, rot=0):
    """Flag that joins all points of the same name."""
    body.append(f'(global_label "{name}" (shape passive) (at {xy(x, y)} {rot}) {effects(justify="right" if rot in (180, 270) else "left")}'
                f' (uuid {uid()}))')


def unused(x, y):
    body.append(f"(no_connect (at {xy(x, y)}) (uuid {uid()}))")


def note(text, x, y, size=1.27):
    text = text.replace("\n", "\\n")
    body.append(f'(text "{text}" (at {xy(x, y)} 0) {effects(size, "left bottom")} (uuid {uid()}))')


def block(title, x1, y1, x2, y2):
    body.append(f"(rectangle (start {xy(x1, y1)}) (end {xy(x2, y2)}) (stroke (width 0.15) (type dash)) (fill (type none)) (uuid {uid()}))")
    note(title, x1 + .6, y1 + 1.4, 2)


powers = 0


def ground(x, y, rot=0):
    power("GND", x, y, rot)


def power(name, x, y, rot=0):
    global powers
    powers += 1
    ref = ("#FLG" if name == "PWR_FLAG" else "#PWR") + f"{powers:02}"
    off = {0: (0, 1.6), 90: (2.2, 0)}[rot] if name == "GND" else (0, -1.6)
    symbol("power:" + name, ref, name, x, y, rot, val_at=off, show_value=name == "GND")


R08, C08 = "Resistor_SMD:R_0805_2012Metric", "Capacitor_SMD:C_0805_2012Metric"
HDR = "Connector_PinHeader_2.54mm:PinHeader_1x"
FLAT = dict(ref_at=(0, -1.1), val_at=(0, 1.3))           # horizontal parts: text above and below
SIDE = dict(ref_at=(.8, -.5), val_at=(.8, .5), justify="left")


def draw():
    # ---- Current path
    block("Current path and range switches", 3, 4, 86, 38)
    symbol("Connector:Conn_01x04_Pin", "J1", "MEASURE", 8, 31, footprint=HDR + "04_P2.54mm_Horizontal", ref_at=(0, -2.2), val_at=(0, 3.4))
    wire((10, 30), (11, 30)); ground(11, 30, 90)
    wire((10, 32), (11, 32)); tag("OUT", 11, 32)
    wire((10, 33), (11, 33), (11, 34)); ground(11, 34)
    wire((10, 31), (17, 31)); label("SUPPLY", 14, 31)
    symbol("Device:Polyfuse", "F1", "2.6A PTC", 18.5, 31, 90, footprint="Fuse:Fuse_1812_4532Metric", **FLAT)
    wire((20, 31), (34, 31))
    symbol("Device:D_Zener", "D1", "SMBJ5.0A", 23, 33.5, 270, footprint="Diode_SMD:D_SMB", **SIDE)
    wire((23, 31), (23, 32)); ground(23, 35)
    symbol("Device:C_Polarized", "C3", "220uF 10V", 30, 33.5, footprint="Capacitor_Tantalum_SMD:CP_EIA-7343-31_Kemet-D",
           ref_at=(1.1, -.5), val_at=(1.1, .7), justify="left")
    wire((30, 31), (30, 32)); ground(30, 35)
    power("PWR_FLAG", 25, 31); tag("VIN", 32, 31, 90)
    symbol("Device:R", "R1", "0.05R 1%", 35.5, 31, 90, footprint="Resistor_SMD:R_2512_6332Metric", **FLAT)
    wire((37, 31), (44, 31)); label("A", 38.5, 31)
    symbol("Device:R", "R2", "1R 1%", 45.5, 31, 90, footprint="Resistor_SMD:R_0805_2012Metric", **FLAT)
    wire((47, 31), (54, 31)); label("B", 48.5, 31)
    symbol("Device:R", "R3", "100R 1%", 55.5, 31, 90, footprint="Resistor_SMD:R_0805_2012Metric", **FLAT)
    wire((57, 31), (71, 31)); tag("OUT", 71, 31)
    symbol("Device:C", "C1", "10uF 16V", 66, 33.5, footprint="Capacitor_SMD:C_0805_2012Metric",
           ref_at=(1.1, -.5), val_at=(1.1, .7), justify="left")
    wire((66, 31), (66, 32)); ground(66, 35)
    symbol("Device:Q_PMOS_GSD", "Q2", "DMP2035U", 55.5, 23, 90, footprint="Package_TO_SOT_SMD:SOT-23", ref_at=(0, -2.9), val_at=(0, -2))
    wire((53.5, 22), (52, 22), (52, 31)); wire((57.5, 22), (59, 22), (59, 31)); wire((55.5, 25), (55.5, 26.5), (56.5, 26.5))
    label("G2", 55.5, 26.5)
    symbol(PROJECT + ":FDS4465", "Q1", "FDS4465", 49, 14, 90, footprint="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", ref_at=(0, -2.9), val_at=(0, -2))
    wire((47, 13), (41, 13), (41, 31)); wire((51, 13), (61, 13), (61, 31)); wire((49, 16), (49, 17.5), (50, 17.5))
    label("G1", 49, 17.5)
    dot((23, 31), (25, 31), (30, 31), (32, 31), (41, 31), (52, 31), (59, 31), (61, 31), (66, 31))
    note("High range: Q1 on. Medium: Q2 on. Sleep: both off.\nQ1 and Q2 have their source on the target side,\n"
         "so that the body diode of Q1 limits the wake-up dip.", 63, 10)

    # ---- Sensor
    block("Sensor", 3, 41, 56, 72)
    symbol(PROJECT + ":INA228", "U1", "INA228", 30, 60, footprint="Package_SO:VSSOP-10_3x3mm_P0.5mm", ref_at=(-2.4, -4.6), val_at=(1.2, 4.6),
           justify="left")
    symbol("Device:R", "R11", "10R", 18.5, 61, 270, footprint=R08, ref_at=(-1, -.8), val_at=(1.1, -.8))
    symbol("Device:R", "R12", "10R", 18.5, 64, 270, footprint=R08, ref_at=(-1, -.8), val_at=(1.1, -.8))
    symbol("Device:C", "C5", "1uF", 23, 62.5, 180, footprint=C08, ref_at=(-1, -.4), val_at=(-1, .5), justify="right")
    tag("VIN", 17, 61, 180); tag("OUT", 17, 64, 180)
    wire((20, 61), (26, 61)); wire((20, 64), (25, 64), (25, 62), (26, 62)); dot((23, 61), (23, 64))
    label("SNS+", 23.2, 61); label("SNS-", 23.2, 64)
    wire((26, 57), (25, 57)); tag("VIN", 25, 57, 180)
    symbol("Device:R", "R13", "10R", 30, 50.5, footprint=R08, **SIDE); tag("3V3", 30, 49, 90)
    wire((30, 52), (30, 55)); wire((30, 53), (37, 53)); dot((30, 53), (34, 53)); label("3V3A", 31, 53); power("PWR_FLAG", 34, 53)
    symbol("Device:C", "C4", "1uF", 37, 54.5, 180, footprint=C08, ref_at=(1, -.4), val_at=(1, .5), justify="left"); ground(37, 56)
    ground(30, 65)
    wire((34, 57), (35.5, 57), (35.5, 58)); wire((34, 58), (35.5, 58)); dot((35.5, 58)); ground(35.5, 58)
    for name, y, x, ref in (("SDA", 60, 43, "R9"), ("SCL", 61, 47, "R10")):
        wire((34, y), (50, y)); tag(name, 50, y)
        symbol("Device:R", ref, "2.2k", x, 56.5, footprint=R08, **SIDE)
        wire((x, 58), (x, y)); dot((x, y)); tag("3V3", x, 55, 90)
    wire((34, 63), (50, 63)); tag("ALERT", 50, 63)
    note("R11 and R12 connect to the edge of R1 and Q1 with\nseparate thin tracks (Kelvin sensing).", 5, 70)

    # ---- Wake-up detector
    block("Wake-up detector: trips at 1 % of VIN", 58, 41, 97, 72)
    symbol(PROJECT + ":TLV7021", "U2", "TLV7021", 78, 60, footprint="Package_TO_SOT_SMD:SOT-23-5", ref_at=(1.2, -2), val_at=(1.2, 2), justify="left")
    symbol("Device:R", "R6", "1k 1%", 67, 54.5, footprint=R08, **SIDE)
    symbol("Device:R", "R7", "100k 1%", 67, 64.5, 180, footprint=R08, ref_at=(.8, -.5), val_at=(.8, .5), justify="left")
    wire((67, 56), (67, 63)); wire((67, 61), (75, 61)); dot((67, 61)); label("REF", 68, 61); ground(67, 66)
    wire((75, 59), (74, 59)); tag("OUT", 74, 59, 180)
    wire((67, 53), (67, 51), (84, 51), (84, 53)); wire((77, 51), (77, 57)); dot((77, 51), (71, 51)); tag("VIN", 71, 51, 90)
    symbol("Device:C", "C2", "100nF", 84, 54.5, 180, footprint=C08, ref_at=(1, -.4), val_at=(1, .5), justify="left"); ground(84, 56)
    ground(77, 63)
    wire((81, 60), (91, 60)); tag("CMP", 91, 60); dot((89, 60))
    symbol("Device:R", "R14", "10k", 89, 56.5, footprint=R08, **SIDE); wire((89, 58), (89, 60)); tag("3V3", 89, 55, 90)

    # ---- Gate drivers
    block("Gate drivers: Q1 on by default", 99, 41, 146, 72)
    for x, gate, drive, ref, unit in ((108, "G1", "QH", "R4", 2), (134, "G2", "QM", "R5", 1)):
        symbol("Device:R", ref, "10k", x + 1, 52.5, footprint=R08, **SIDE); tag("VIN", x + 1, 51, 90)
        symbol(PROJECT + ":2N7002DW", "Q3", "2N7002DW", x, 61, unit=unit, footprint="Package_TO_SOT_SMD:SOT-363_SC-70-6",
               ref_at=(2, -.5), val_at=(2, .5), justify="left")
        wire((x + 1, 54), (x + 1, 59)); wire((x + 1, 57), (x + 4, 57)); dot((x + 1, 57)); label(gate, x + 2, 57)
        ground(x + 1, 63)
        wire((x - 2, 61), (x - 5, 61)); tag(drive, x - 5, 61, 180)
    symbol("Device:R", "R8", "10k", 104.5, 56.5, footprint=R08, **SIDE); wire((104.5, 58), (104.5, 61)); dot((104.5, 61)); tag("3V3", 104.5, 55, 90)

    # ---- Processor and logic port
    block("Processor, logic inputs and digital outputs (3.3 V only)", 3, 75, 97, 104)
    symbol("Connector:Conn_01x10_Pin", "J2", "LOGIC", 9, 86, footprint=HDR + "10_P2.54mm_Horizontal", ref_at=(0, -5.2), val_at=(0, 6.2))
    for i in range(8):
        y, x = 82 + i, 22 if i % 2 == 0 else 32
        wire((11, y), (x - 1.5, y)); wire((x + 1.5, y), (52, y))
        label(f"D{i}", 12, y); label(f"GP{i}", 47, y)
        in_line(f"R{15 + i}", "1k", x, y)
    wire((11, 90), (12, 90)); ground(12, 90, 90); unused(11, 91)
    symbol("Connector:Conn_01x05_Pin", "J3", "OUTPUTS", 9, 97, footprint=HDR + "05_P2.54mm_Horizontal", ref_at=(0, -3.2), val_at=(0, 4))
    for i in range(4):
        y, x = 95 + i, 22 if i % 2 == 0 else 32
        wire((11, y), (x - 1.5, y)); wire((x + 1.5, y), (39 + i, y), (39 + i, 91 + i), (52, 91 + i))
        label(f"DO{i}", 12, y); label(f"GP{8 + i}", 47, 91 + i)
        in_line(f"R{23 + i}", "1k", x, y)
    wire((11, 99), (12, 99)); ground(12, 99, 90)
    symbol(PROJECT + ":RP2040-Zero", "A1", "RP2040-Zero", 60, 90, footprint=PROJECT + ":RP2040-Zero", ref_at=(0, -11.8), val_at=(0, -.6))
    ground(60, 100); wire((60, 100), (63, 100)); power("PWR_FLAG", 63, 100)
    for name, y in (("3V3", 80), ("SDA", 82), ("SCL", 83), ("ALERT", 84), ("CMP", 85), ("QH", 87), ("QM", 88)):
        wire((68, y), (71, y)); tag(name, 71, y)
    for y in (94, 95, 97):
        unused(68, y)
    note("USB-C on the module: data, and power for the profiler only.\nThe target is powered from J1.", 72, 96)


def in_line(ref, value, x, y):
    """A series resistor on one of many parallel wires. Pin 1 is on the right."""
    symbol("Device:R", ref, value, x, y, 270, footprint=R08, ref_at=(0, -.65), val_at=(0, .7), show_value=False, size=1)


def main():
    draw()
    write_wires()
    symbols = []
    for lib_id, s in sorted(used.items()):
        s = copy.deepcopy(s)
        s[1] = f'"{lib_id}"'
        symbols.append("    " + dump(s))
    with open(os.path.join(HERE, PROJECT + ".kicad_sch"), "w") as f:
        f.write(f'(kicad_sch (version 20230121) (generator eeschema)\n  (uuid {ROOT})\n  (paper "A3")\n'
                '  (title_block (title "Ampere Hunter v2, auto-ranging PCB") (rev "2.0-draft") (company "github.com/borelg/AmpereHunter")\n'
                '    (comment 1 "Untested prototype") (comment 2 "CERN-OHL-P-2.0"))\n'
                "  (lib_symbols\n" + "\n".join(symbols) + "\n  )\n" + "\n".join(body) +
                '\n  (sheet_instances (path "/" (page "1")))\n)\n')
    with open(os.path.join(HERE, PROJECT + ".kicad_sym"), "w") as f:
        f.write("(kicad_symbol_lib (version 20220914) (generator kicad_symbol_editor)\n" + "\n".join("  " + dump(s) for s in OWN.values()) + "\n)\n")
    for kind, ext, tag_ in (("sym", ".kicad_sym", "sym_lib_table"), ("fp", ".pretty", "fp_lib_table")):
        with open(os.path.join(HERE, kind + "-lib-table"), "w") as f:
            f.write(f'({tag_}\n  (version 7)\n  (lib (name "{PROJECT}")(type "KiCad")(uri "${{KIPRJMOD}}/{PROJECT}{ext}")(options "")(descr "Ampere Hunter parts"))\n)\n')


if __name__ == "__main__":
    main()
