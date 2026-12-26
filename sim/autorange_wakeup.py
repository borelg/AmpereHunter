"""Simulates the target's voltage when it wakes up behind the sleep resistor.

Run: python3 sim/autorange_wakeup.py      Requires: ngspice
Models are simplified: on-resistance, gate capacitance and body diode only.
"""
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

NETLIST = """wake-up
.param vin={vin} istep={istep} cout={cout} td={td}
Vs s 0 {{vin}}
Rs s in 0.05
Cin in 0 10u
R1 in a 0.05
R2 a b 1
R3 b out 100
* Q1: drain on the supply side, source on the target side, body diode a -> out
M1 a g1 out out PQ1 W=1 L=1
C1gs g1 out 7n
C1gd g1 a 0.8n
M2 b g2 out out PQ2 W=1 L=1
C2gs g2 out 1.4n
R4 in g1 10k
R5 in g2 10k
M3 g1 d1 0 0 NQ3 W=1 L=1
Vg2 g2x 0 0
Rg2 g2x 0 1
.model PQ1 PMOS (LEVEL=1 VTO=-0.6 KP=40 RD=3m RS=3m IS=1e-11)
.model PQ2 PMOS (LEVEL=1 VTO=-0.7 KP=18 RD=5m RS=5m IS=1e-12)
.model NQ3 NMOS (LEVEL=1 VTO=1.6 KP=0.08 RD=1 RS=1)
Cout out 0 {{cout}}
Iload out 0 PWL(0 8u 20u 8u 21u {{istep}} 1 {{istep}})
* comparator with a threshold of 1 % of the supply; the latch models the RP2040
Bset 0 lat I = (V(in)*{ratio} - V(out) > 0 && V(lat) < 1) ? 1m : 0
Clat lat 0 10p
Rlat lat 0 1G
Blog lg 0 V = V(lat) > 0.5 ? 3.3 : 0
Td lg 0 dx 0 Z0=50 TD={{td}}
Rt dx 0 50
Rg dx d1 50
.ic V(lat)=0
.tran 50n 600u 0 50n
.control
run
meas tran vmin MIN v(out) from=20u to=600u
meas tran vend FIND v(out) AT=595u
.endc
.end
"""


def lowest(vin, istep, cout, td):
    """Return the lowest and the final target voltage."""
    text = NETLIST.format(vin=vin, istep=istep, cout=cout, td=td, ratio=1 - 1 / 101)
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "wake.cir")
        with open(path, "w") as file:
            file.write(text)
        out = subprocess.run(["ngspice", "-b", path], capture_output=True, text=True).stdout
    values = {}
    for line in out.splitlines():
        words = line.split()
        if len(words) > 2 and words[0] in ("vmin", "vend") and words[1] == "=":
            values[words[0]] = float(words[2])
    return values["vmin"], values["vend"]


if __name__ == "__main__":
    cases = [(vin, istep, cout, td)
             for vin in (3.3, 1.8) for td in (1e-6, 150e-6)
             for istep in (0.05, 0.3, 1.0, 2.0) for cout in (4.7e-6, 10e-6, 22e-6)]
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        results = list(pool.map(lambda case: lowest(*case), cases))
    print("Supply  Trigger            Step     Capacitor  Dip      Dip once settled")
    for (vin, istep, cout, td), (vmin, vend) in zip(cases, results):
        name = "comparator, 1 us" if td < 1e-5 else "sensor, 150 us  "
        print(f"{vin:.1f} V   {name}   {istep * 1e3:5.0f} mA  {cout * 1e6:5.1f} uF"
              f"  {(vin - vmin) * 1e3:5.0f} mV  {(vin - vend) * 1e3:5.0f} mV")
