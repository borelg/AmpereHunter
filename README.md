# Ampere Hunter

[![Ampere Hunter on a perfboard and as a PCB](docs/img/versions.jpg)](https://borelg.github.io/AmpereHunter/)

An open-source current profiler with USB-C for devices of 1.8 to 5 V. It measures from sleep current to 2 A and reads eight digital signals at the same time. You control it from Python, the command line or a terminal interface.

> [!CAUTION]
> **You build and use this device at your own risk.** It is an experimental hobby project, provided "as is" and without any warranty. To the maximum extent permitted by law, the authors and contributors accept no liability for injury, death, or damage of any kind. Never connect it to mains voltage, to a person or animal, or to equipment on which safety depends.

**Status:** tested in simulation only. Nobody has built it yet, and the pictures are renderings.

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
