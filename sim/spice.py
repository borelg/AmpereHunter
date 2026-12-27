"""Runs ngspice and loads the manufacturers' models saved by downloads.py."""
import os
import re
import subprocess
import tempfile

DOWNLOADS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "downloads")


def model(name):
    """Return a manufacturer's model as text. Pins: see each entry."""
    if name == "FDS4465":                      # drain, gate, source, temperature (V = degrees C)
        file, first, last = "fds4465.mod", ".SUBCKT FDS4465", ".ENDS FDS4465"
    elif name == "DMP2035U":                   # drain, gate, source
        file, first, last = "diodes-p-20v.txt", ".SUBCKT DMP2035U ", ".ENDS"
    elif name == "TLV7021":                    # IN+, IN-, V+, V-, OUT
        file, first, last = "tlv7021.lib", ".SUBCKT TLV7021", None
    else:
        raise ValueError(name)
    with open(os.path.join(DOWNLOADS, file), encoding="latin-1", newline=None) as source:
        text = source.read()
    start = text.index(first)
    text = text[start:text.index(last, start) + len(last)] if last else text[start:]
    return text.replace("D=10 G=20 S=30", "10 20 30") + "\n"      # this copy numbers its pins unusually


def run(circuit, commands, models=(), changes=None):
    """Simulate a circuit and return the values that the commands print or measure."""
    text = "\n".join(["* circuit", *map(model, models), circuit, ".control", commands, ".endc", ".end", ""])
    for old, new in (changes or {}).items():
        if old not in text:
            raise ValueError(f"not in the models: {old}")
        text = text.replace(old, new)
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "circuit.cir")
        with open(path, "w") as file:
            file.write(text)
        done = subprocess.run(["ngspice", "-D", "ngbehavior=psa", "-b", path], capture_output=True, text=True, timeout=120)
    output = done.stdout + done.stderr
    if re.search(r"^\s*(Error|Fatal)|unknown subckt|simulation\(s\) aborted|failed", output, re.M | re.I):
        lines = re.findall(r"^.*(?:error|fatal|unknown|too small|aborted|failed).*$", output, re.M | re.I)
        raise RuntimeError("\n".join(lines[-6:]))
    return {name: float(value) for name, value in
            re.findall(r"^\s*(\w+)\s*=\s*(-?[\d.]+(?:e[-+]?\d+)?)", output, re.M | re.I)}
