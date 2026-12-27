"""Turns the KiCad schematic into an ngspice circuit, for the PCB and for the perfboard.

Everything between J1 and the RP2040-Zero comes from the schematic. The perfboard version leaves out
the PCB's filters; hardware/test_perfboard.py checks that the rest is the same circuit.
Requires: kicad-cli, ngspice and the models saved by downloads.py
"""
import functools
import os
import random
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ElementTree

import spice

SCHEMATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hardware", "pcb", "ampere_hunter.kicad_sch")
SOURCE = 0.05                  # ohm: supply and its wires (assumption)
FUSE = (.015, .047)            # ohm: F1, new to after a trip (Littelfuse 1812L260)
UNITS = {"k": 1e3, "u": 1e-6, "n": 1e-9, "p": 1e-12}
PACKS = {"RN3": {"R5": (1, 8), "R8": (2, 7), "R14": (3, 6), "R4": (4, 5)}}     # R14: comparator pull-up


@functools.cache
def netlist():
    """Return {part: {pin: net}} and {part: value} from the schematic."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "netlist.xml")
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml", "-o", path, SCHEMATIC],
                       check=True, capture_output=True)
        root = ElementTree.parse(path).getroot()
    pins = {}
    for net in root.iter("net"):
        name = net.get("name").strip("/").replace("+", "p").replace("-", "n").lower()
        for node in net:
            pins.setdefault(node.get("ref"), {})[int(node.get("pin"))] = "0" if name == "gnd" else name
    return pins, {c.get("ref"): c.findtext("value") for c in root.iter("comp")}


def number(text):
    """'0.05R 1%' -> 0.05, '4x10k' -> 10000, '220uF 10V' -> 0.00022"""
    value, unit = re.match(r"(?:\dx)?([\d.]+)([kunpR]?)", text).groups()
    return float(value) * UNITS.get(unit, 1)


class Parts:
    """The spread of real parts. Parts() is the nominal circuit; Parts(seed) one random device."""

    def __init__(self, seed=None, supply=3.3, perfboard=False, **override):
        rng = random.Random(seed)
        spread = (lambda a, b: rng.uniform(a, b)) if seed is not None else (lambda a, b: (a + b) / 2)
        self.supply, self.perfboard = supply, perfboard
        self.temperature = 25 if seed is None else rng.choice((0, 25, 50))
        self.resistor = {r: 1 + spread(-.01, .01) for r in ("R1", "R2", "R3", "R6", "R7")}
        # 10 uF 16 V ceramic: tolerance 20 %, and up to about 30 % lost at 5 V (assumption)
        self.c1 = spread(.8, 1.2) * (1 - .3 * supply / 5 * (1 if seed is None else rng.uniform(.5, 1)))
        self.offset = spread(-8e-3, 8e-3)              # V, U2, datasheet limits
        self.hysteresis = 4.2e-3 if seed is None else rng.uniform(1.2e-3, 14e-3)
        self.delay = 260e-9 * (1 if seed is None else rng.uniform(.7, 2))       # no maximum is specified
        self.q1_threshold = spread(-.15, .15)          # V, around the model's value
        self.fuse = spread(*FUSE)
        self.missing, self.reversed = (), False
        for name, value in override.items():
            assert hasattr(self, name), name
            setattr(self, name, value)


def build(parts, load="Iload out 0 8u", qh="0", qm="0", supply=None):
    """Return the circuit as ngspice text. `qh` and `qm` are the voltages of the gate signals, or 'trip'
    for a QH that the RP2040 switches on when the comparator fires."""
    pins, values = netlist()
    lines = [f".temp {parts.temperature}", f"Vt tj 0 {parts.temperature}", "V33 3v3 0 3.3", load,
             supply or f"Vs src 0 DC {parts.supply}", f"Rs src supply {SOURCE}"]
    skipped = set(parts.missing) | {"A1", "J1", "J2", "D1", "U1", "RN1", "RN2", "R9", "R10"}
    skipped |= {"C4", "C5", "R13"} if parts.perfboard else set()
    for ref, value in values.items():
        p = pins[ref]
        if ref in skipped:
            continue
        if ref in PACKS:
            lines += [f"{r} {p[a]} {p[b]} {number(value)}" for r, (a, b) in PACKS[ref].items()]
        elif ref == "F1":
            lines.append(f"RF1 {p[1]} {p[2]} {parts.fuse}")
        elif ref in ("R11", "R12") and parts.perfboard:
            lines.append(f"{ref} {p[1]} {p[2]} 1u")
        elif ref[0] == "R":
            lines.append(f"{ref} {p[1]} {p[2]} {number(value) * parts.resistor.get(ref, 1)}")
        elif ref == "C1":
            lines.append(f"C1 {p[1]} n_c1 {number(value) * parts.c1}\nRc1 n_c1 0 5m")
        elif ref == "C3":
            size, esr = (10e-6, 5e-3) if parts.perfboard else (number(value), .1)
            lines.append(f"C3 {p[1]} n_c3 {size}\nRc3 n_c3 0 {esr}")
        elif ref[0] == "C":
            lines.append(f"{ref} {p[1]} {p[2]} {number(value)}")
        elif ref == "Q1":
            assert len({p[i] for i in (1, 2, 3)}) == len({p[i] for i in (5, 6, 7, 8)}) == 1
            drain, source = (p[1], p[5]) if parts.reversed else (p[5], p[1])
            lines.append(f"XQ1 {drain} {p[4]} {source} tj FDS4465")
        elif ref == "Q2":
            lines.append(f"XQ2 {p[3]} {p[1]} {p[2]} DMP2035U")
        elif ref == "Q3":                              # 2N7002DW: simple model, 1.6 V and about 2 ohm
            for name, (s, g, d) in {"MQ3b": (1, 2, 6), "MQ3a": (4, 5, 3)}.items():
                lines.append(f"{name} {p[d]} {p[g]} {p[s]} {p[s]} N7002 W=1 L=1\nC{name} {p[g]} {p[s]} 50p")
            lines.append(".model N7002 NMOS (LEVEL=1 VTO=1.6 KP=0.3 RD=1 RS=.5)")
        elif ref == "U2":
            lines.append(f"Vos {p[4]} n_ref {parts.offset}\nXU2 {p[3]} n_ref {p[5]} {p[2]} {p[1]} TLV7021\nCcmp {p[1]} 0 15p")
        else:
            raise ValueError(f"{ref} is not simulated")
    if qh == "trip":                                   # the state machine: stays on after the first trip
        lines += ["Bset 0 lat I = (V(cmp) < 1.65 && V(lat) < 1) ? 1m : 0", "Clat lat 0 10p", "Rlat lat 0 1G",
                  "Blog lg 0 V = V(lat) > 0.5 ? 3.3 : 0", "Rlg lg qh 50", ".ic V(lat)=0"]
    else:
        lines.append(f"Vqh qh 0 {qh}")
    lines.append(f"Vqm qm 0 {qm}")
    return "\n".join(lines)


# These settings let the manufacturers' models converge. ngspice's KLU solver with default tolerances gives
# the same voltages within 0.1 mV, but takes 100 times longer. A few random devices need the next tolerance.
TOLERANCES = (3e-3, 2e-3, 5e-3, 1e-3)


def simulate(parts, commands, **options):
    models = ["FDS4465", "DMP2035U"]
    changes = {".MODEL DMOS PMOS(VTO=-0.5": f".MODEL DMOS PMOS(VTO={-.5 - parts.q1_threshold}"}
    if "U2" not in parts.missing:
        models.append("TLV7021")
        changes |= {"V_VHYST         N852568 0 4.2m": f"V_VHYST N852568 0 {parts.hysteresis}", "TD=260n": f"TD={parts.delay}"}
    for tolerance in TOLERANCES:
        solver = f".options method=gear reltol={tolerance} abstol=1e-9 vntol=1e-5 chgtol=1e-13\n"
        try:
            return spice.run(solver + build(parts, **options), commands, models, changes)
        except RuntimeError as problem:
            if "Timestep too small" not in str(problem) or tolerance == TOLERANCES[-1]:
                raise


def ohms(parts, name):
    """Resistance that the sensor sees in range L, M or H, at the parts' temperature."""
    amps = {"L": 1e-4, "M": 5e-3, "H": 1}[name]
    out = simulate(parts, "op\nlet r = (v(snsp)-v(snsn))/i(vload)\nprint r", qh=3.3 if name == "H" else 0,
                   qm=0 if name == "L" else 3.3, load=f"Vload out n_l 0\nIload n_l 0 {amps}")
    return out["r"]


GATES = {"L": {"qh": 0, "qm": 0}, "M": {"qh": 0, "qm": 3.3}, "H": {"qh": 3.3, "qm": 3.3}}
TYPICAL = {"L": 8e-6, "M": 5e-3, "H": 1}               # A, one current for each range


def ripple(parts, name, hertz, target=0.0, inductor=0.0):
    """Return (sensor, comparator) volts for 1 V of supply ripple in range L, M or H.

    `target`: extra capacitance of the target. `inductor`: H, a filter in series with the supply."""
    load = f"Iload out 0 {TYPICAL[name]}" + (f"\nCt out n_ct {target}\nRct n_ct 0 20m" if target else "")
    source = f"Vs {'ideal' if inductor else 'src'} 0 DC {parts.supply} AC 1"
    source += f"\nLf ideal n_lf {inductor}\nRlf n_lf src 30m" if inductor else ""
    out = simulate(parts, f"ac lin 1 {hertz} {hertz}\nlet s=vm(snsp,snsn)\nlet t=vm(ref,out)\nprint s t",
                   load=load, supply=source, **GATES[name])
    return out["s"], out["t"]


def noise(parts, name, window=84e-6):
    """Return the circuit's own noise at the sensor, V RMS, averaged over one conversion like the INA228 does."""
    return simulate(parts, f"noise v(snsp,snsn) Vs dec 50 1 1meg\nsetplot noise1\nlet x=3.14159265*frequency*{window}\n"
                    "let i=integ((onoise_spectrum*sin(x)/x)^2)\nlet n=sqrt(i[length(i)-1])\nprint n",
                    supply=f"Vs src 0 DC {parts.supply} AC 1", load=f"Iload out 0 {TYPICAL[name]}", **GATES[name])["n"]
