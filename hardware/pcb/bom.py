"""Write bom.csv from the board file: python3 bom.py"""
import csv
import os

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
board = pcbnew.LoadBoard(os.path.join(HERE, "ampere_hunter.kicad_pcb"))
rows = {}
for f in board.GetFootprints():
    if not f.GetReference().startswith("H"):           # mounting holes
        rows.setdefault((f.GetValue(), str(f.GetFPID().GetLibItemName())), []).append(f.GetReference())
with open(os.path.join(HERE, "bom.csv"), "w", newline="") as out:
    w = csv.writer(out)
    w.writerow(["Reference", "Quantity", "Value", "Footprint"])
    for (value, footprint), refs in sorted(rows.items(), key=lambda r: sorted(r[1])):
        w.writerow([" ".join(sorted(refs)), len(refs), value, footprint])
