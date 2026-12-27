# Ampere Hunter

[![Ampere Hunter on a perfboard and as a PCB](docs/img/versions.jpg)](https://borelg.github.io/AmpereHunter/)

An open-source current profiler with USB-C for devices of 1.8 to 5 V. It measures from sleep current to 2 A and reads eight digital signals at the same time. You control it from Python, the command line or a terminal interface.

> [!CAUTION]
> **You build and use this device at your own risk.** It is an experimental hobby project, provided "as is" and without any warranty. To the maximum extent permitted by law, the authors and contributors accept no liability for injury, death, or damage of any kind. Never connect it to mains voltage, to a person or animal, or to equipment on which safety depends.

**Status:** tested in simulation only. Nobody has built it yet, and the pictures are renderings.

## Expected performance

Calculated and simulated, not yet measured on hardware.

| | Ampere Hunter | Nordic PPK2 |
|---|---|---|
| Current samples | about 11,900 per second | 100,000 per second |
| Digital inputs | 8, read 100,000 times per second | 8, read 100,000 times per second |
| Maximum current | 2 A, peaks to about 2.5 A | 1 A |

| Range | Smallest step | Noise of one sample | Error of a 100 ms average | PPK2 resolution |
|---|---|---|---|---|
| Fine, up to about 0.3 mA | 0.003 µA | 0.08 µA | 0.004 µA | 0.2 µA |
| Medium, up to about 30 mA | 0.3 µA | 7 µA | 0.4 µA | 0.5 to 50 µA |
| High, up to 2 A | 5 µA | 140 µA | 7 µA | 1 mA |

- Noise is an RMS value. The error is not exceeded in 95 % of simulated runs. Calibration error, leakage and supply ripple come on top.
- The range changes automatically between high and medium. For sleep currents, switch on the fine range as well.
- Noise and resolution are different measures, so the comparison is approximate. The PPK2 figures come from its [user guide](https://www.mouser.com/pdfDocs/Nordic_PPK2_UG.pdf).

[How these figures are calculated](docs/plan.md#expected-performance)

## Build it

**[Open the interactive build guide](https://borelg.github.io/AmpereHunter/)**. It covers both versions, from the parts to the first measurement:

| Version | What it is |
|---|---|
| Perfboard | wired by hand, mostly through-hole parts, about €62 |
| Custom PCB | 70 × 44 mm, surface-mount parts. **[Download the PCB files](https://github.com/borelg/AmpereHunter/raw/master/hardware/pcb/ampere_hunter_gerbers.zip)** (Gerber, ZIP) or open the [KiCad project](hardware/pcb) |

## Use it

![Two wake-ups of a simulated device in the terminal interface](docs/img/tui.png)

Try it without the device. You need Python 3.11 or later:

```
pip install "amperehunter[tui] @ git+https://github.com/borelg/AmpereHunter#subdirectory=python"
amperehunter tui --demo
```

## More

[Software](python/README.md) · [Firmware](firmware/README.md) · [Circuit](docs/autorange-design.md) · [Technical plan](docs/plan.md) · [Requirements](docs/prd.md) · [Version 1](docs/v1.md)

## License

Code: [MIT](LICENSE). Hardware design files and documentation: [CERN-OHL-P-2.0](LICENSE-HARDWARE).
