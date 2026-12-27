"""The command line. Results go to standard output, everything else to standard error."""

import argparse
import contextlib
import dataclasses
import importlib.metadata
import io
import json
import os
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from .calibration import HOT, MEASURE_OHMS, MEASURE_VOLTS, REMOVE, RESISTORS, UNPLUG, measured
from .device import OUTPUTS, AmpereHunter
from .errors import AmpereHunterError, ProjectError, RecordingError
from .project import NAME, Project
from .protocol import RANGES, Info
from .recording import Recording
from .report import Report
from .units import quantity, text

EXCEEDED, WRONG, PROBLEM, INTERRUPTED = 1, 2, 3, 130
PRESS = 50  # ms
DEMO_PHASES = {"radio": 0, "sensor": 1, "button": 2}
EXAMPLES = """\
examples:
  amperehunter --demo record 5s                 try it without a device
  amperehunter record 60s -o sleep.ampere       record, and keep the data
  amperehunter record 60s --press 0 --check     press a button, and apply the limits
  amperehunter export sleep.ampere --every 1ms > sleep.csv

Phases and limits come from ampere.toml in the current folder.

exit codes:
  0 success   1 limit exceeded   2 wrong command or file   3 device problem or lost data   130 stopped with Ctrl-C
"""


def main(arguments: Sequence[str] | None = None) -> int:
    """Run a command and return the exit code."""
    for stream in (sys.stdout, sys.stderr):  # some terminals cannot show every character
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
    options = _parser().parse_args(arguments, argparse.Namespace(port=None, demo=False, json=False))
    try:
        code = options.run(options)
        sys.stdout.flush()
    except KeyboardInterrupt:
        _say("stopped")
        return INTERRUPTED
    except BrokenPipeError:  # for example with "| head"
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
    except (ValueError, OSError, ProjectError, RecordingError) as error:
        _say(f"error: {error}")
        return WRONG
    except AmpereHunterError as error:
        _say(f"error: {error}")
        return PROBLEM
    return code


def _parser() -> argparse.ArgumentParser:
    # These may stand before or after the command
    common = argparse.ArgumentParser(add_help=False, argument_default=argparse.SUPPRESS)
    common.add_argument("--port", help="serial port, if more than one device is connected")
    common.add_argument("--demo", action="store_true", help="use a simulated device")
    common.add_argument("--json", action="store_true", help="print the result as JSON")

    parser = argparse.ArgumentParser(
        prog="amperehunter",
        description="Measure the current of embedded devices with the Ampere Hunter power profiler.",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        parents=[common],
    )
    parser.add_argument("--version", action="version", version=importlib.metadata.version("amperehunter"))
    commands = parser.add_subparsers(title="commands", metavar="COMMAND", required=True)

    def command(name: str, run: Any, about: str) -> argparse.ArgumentParser:
        added = commands.add_parser(name, help=about, description=f"{about[0].upper()}{about[1:]}.", parents=[common])
        added.set_defaults(run=run)
        return added

    command("info", _info, "show the device, supply voltage, calibration and outputs")

    record = command("record", _record, "record, then report each phase")
    record.add_argument("time", nargs="?", help="such as 60s or 10min. Without it, record until Ctrl-C")
    record.add_argument("-o", "--output", metavar="FILE", help="keep the recording in this file")
    record.add_argument("--overwrite", action="store_true", help="replace the file if it exists")
    record.add_argument("--press", type=int, metavar="OUTPUT", help=f"hold an output low for {PRESS} ms at the start")
    record.add_argument("--range", default="auto", help='"auto", "auto fine", "high", "medium" or "fine"')

    report = command("report", _report, "report each phase of a recording")
    report.add_argument("file")
    report.add_argument("--from", dest="start", metavar="TIME", help="report from here, such as 2s")
    report.add_argument("--to", dest="stop", metavar="TIME", help="report up to here, such as 3.5s")
    report.add_argument("--accept-lost-data", action="store_true", help="report even if data is missing")
    for each in (record, report):
        each.add_argument("--check", action="store_true", help="fail if a phase exceeds a limit in the project file")
        each.add_argument("--project", metavar="FILE", help=f"phases and limits. Default: {NAME}, if it exists")

    export = command("export", _export, "write a recording as CSV")
    export.add_argument("file")
    export.add_argument("-o", "--output", metavar="FILE", help="write here instead of to standard output")
    export.add_argument("--every", metavar="TIME", help="averages over steps such as 1ms, instead of every sample")

    output = command("output", _output, "pulse an output, then disconnect it")
    output.add_argument("number", type=int, help=f"0 to {OUTPUTS - 1}")
    output.add_argument("state", choices=["low", "high"])
    output.add_argument("time", help="1ms to 60s")

    zero = command("zero", _zero, "store offset and leakage, without a target")
    zero.add_argument("--yes", action="store_true", help="do not ask: the target is unplugged")

    calibrate = command("calibrate", _calibrate, "calibrate the ranges with resistors and a multimeter")
    calibrate.add_argument("range", nargs="?", choices=RANGES, help="only this range")
    calibrate.add_argument("current", nargs="?", help="the current that flows now, such as 148.8uA. Asks if missing")
    calibrate.add_argument("--reset", action="store_true", help="forget the calibration and the zero")

    tui = command("tui", _tui, "open the terminal interface")
    tui.add_argument("file", nargs="?", help="look at this recording instead of using a device")
    tui.add_argument("--project", metavar="FILE", help=f"names of the phases. Default: {NAME}, if it exists")
    tui.set_defaults(check=False)
    return parser


def _say(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def _print_json(value: Mapping[str, Any]) -> None:
    print(json.dumps(value, indent=2))


def _connect(options: argparse.Namespace) -> AmpereHunter:
    if options.demo:
        _say("simulated device: the results are invented")
    return AmpereHunter(options.port, demo=options.demo)


# --- Device ---


def _info(options: argparse.Namespace) -> int:
    with _connect(options) as meter:
        info = meter.info()
    _show(info, options)
    return 0


def _show(info: Info, options: argparse.Namespace) -> None:
    if options.json:
        _print_json(dataclasses.asdict(info))
        return
    ohms = ", ".join(f"{name} {value:.4g} ohm" for name, value in zip(RANGES, info.ohms, strict=True))
    print(f"Firmware     {info.firmware}")
    print(f"Supply       {info.supply:.2f} V")
    print(f"Range        {info.range}, down to {info.lowest_range}")
    print(f"Calibration  {'done' if info.calibrated else 'missing: run zero, then calibrate'}")
    print(f"             {ohms}")
    print(f"             offset {text(info.offset, 'V')}, leakage {text(info.leak, 'A')}")


def _output(options: argparse.Namespace) -> int:
    seconds = quantity(options.time, "s")
    ms = round(seconds * 1e3)
    if abs(ms - seconds * 1e3) > 1e-6:  # noqa: PLR2004
        raise ValueError("the time must be a whole number of milliseconds")
    with _connect(options) as meter:
        meter.output(options.number, options.state, ms=ms)
        time.sleep(seconds)
        # The pulse ends on the device, so wait until it says so
        while meter.info().outputs[options.number] != "off":
            time.sleep(0.01)
    if options.json:
        _print_json({"output": options.number, "state": options.state, "time": seconds})
    return 0


# --- Recording ---


def _load_project(options: argparse.Namespace) -> Project | None:
    if options.project or Path(NAME).exists():
        project = Project.load(options.project or NAME)
    else:
        project = Project(DEMO_PHASES) if options.demo else None
    if options.check and not (project and project.limits):
        raise ProjectError(f"--check needs limits: add a section [limits] to {options.project or NAME}")
    return project


def _record(options: argparse.Namespace) -> int:
    # Find mistakes before recording for an hour
    seconds = None if options.time is None else quantity(options.time, "s")
    if seconds is not None and seconds <= 0:
        raise ValueError("the time must be positive")
    project = _load_project(options)
    if options.output and Path(options.output).exists() and not options.overwrite:
        raise FileExistsError(f"{options.output} exists. Choose another name, or add --overwrite")
    phases = project.phases if project else None
    with _connect(options) as meter:
        meter.set_range(options.range)
        try:
            with meter.recording(options.output, phases=phases, overwrite=options.overwrite) as recording:
                if options.press is not None:
                    meter.output(options.press, "low", ms=PRESS)
                _wait(meter, seconds)
        except KeyboardInterrupt:
            if options.output and Path(options.output).exists():
                _say(f"kept in {options.output}")
            raise
    if options.output:
        _say(f"recorded in {options.output}")
    return _print_report(recording.phases(phases), project, options)


def _wait(meter: AmpereHunter, seconds: float | None) -> None:
    """Wait, and show the time if a person is watching. Without a time, Ctrl-C is the normal end."""
    began, watched = time.monotonic(), sys.stderr.isatty()
    end = f" of {seconds:.0f} s" if seconds else ". Ctrl-C stops"
    try:
        while seconds is None or time.monotonic() - began < seconds:
            passed = time.monotonic() - began
            if watched:
                print(f"\rrecording: {passed:.0f} s{end} ", end="", file=sys.stderr, flush=True)
            meter.sleep(0.5 if seconds is None else max(0.0, min(0.5, seconds - passed)))
    except KeyboardInterrupt:
        if seconds is not None:
            raise
    finally:
        if watched:
            _say("")


def _report(options: argparse.Namespace) -> int:
    project = _load_project(options)
    phases = project.phases if project else None
    recording, between = Recording(options.file), None
    if options.start or options.stop:
        between = (options.start or 0, options.stop or recording.duration)
    report = recording.phases(phases, between=between, accept_lost_data=options.accept_lost_data)
    return _print_report(report, project, options)


def _print_report(report: Report, project: Project | None, options: argparse.Namespace) -> int:
    violations = report.check(project.limits) if options.check and project else []
    if options.json:
        checked = {"violations": [dataclasses.asdict(v) for v in violations]} if options.check else {}
        _print_json(report.to_dict() | checked)
    else:
        print(report)
    if not report.phases[:-1]:
        _say(f"no phases are defined, so everything is other. Name them in {NAME}")
    for violation in violations:
        _say(f"limit exceeded: {violation}")
    if violations:
        return EXCEEDED
    if options.check and report.warnings:
        _say(f"error: the limits cannot be checked: {report.warnings[0]}")
        return PROBLEM
    if options.check:
        _say("all limits are met")
    return 0


def _export(options: argparse.Namespace) -> int:
    if options.json:
        raise ValueError("export writes CSV only")
    recording = Recording(options.file)
    if lost := recording.lost_time:
        _say(f"warning: {lost * 1e3:.0f} ms of data are missing. There is a gap in the time column")
    if options.output:
        if Path(options.output).exists() and Path(options.output).samefile(options.file):
            raise ValueError("the CSV file would replace the recording")
        recording.to_csv(options.output, options.every)
        return 0
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="")
    recording.to_csv(sys.stdout, options.every)
    return 0


# --- Terminal interface ---


def _tui(options: argparse.Namespace) -> int:
    if options.json:
        raise ValueError("tui has no JSON output")
    try:
        from .tui import Tui  # noqa: PLC0415
    except ModuleNotFoundError as error:
        if error.name not in ("textual", "rich"):
            raise
        raise ValueError('the terminal interface is not installed: uv tool install "amperehunter[tui]"') from None
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise ValueError("tui needs a terminal")
    project = _load_project(options)
    if options.file:
        Recording(options.file)  # an error is easier to read here
    use_device = options.demo or options.port or not options.file
    connect = (lambda: AmpereHunter(options.port, demo=options.demo)) if use_device else None
    app = Tui(connect, file=options.file, project=project, demo=options.demo)
    try:
        app.run()
    finally:
        app.shut_down()
    return app.return_code or 0


# --- Calibration ---


def _ask(question: str) -> str:
    print(question, end=" ", file=sys.stderr, flush=True)
    answer = sys.stdin.readline()
    if not answer:
        raise ValueError("no answer")
    return answer.strip()


def _ask_quantity(question: str, unit: str) -> float:
    while True:
        answer = _ask(question)
        with contextlib.suppress(ValueError):
            return measured(answer, unit)
        _say(f"please type a number, with {unit} as its unit")


def _need_person(alternative: str) -> None:
    if not sys.stdin.isatty():
        raise ValueError(f"this asks questions, but nobody can answer. Use {alternative}")


def _zero(options: argparse.Namespace) -> int:
    if not options.yes:
        _need_person("--yes")
        _ask(f"{UNPLUG} Then press Enter.")
    with _connect(options) as meter:
        _say("measuring for about 20 s")
        info = meter.zero()
    _show(info, options)
    return 0


def _calibrate(options: argparse.Namespace) -> int:
    if options.reset:
        if options.range:
            raise ValueError("--reset forgets all ranges: leave out the range")
    elif not options.current:
        _need_person('a range and a current, such as "calibrate fine 148.8uA"')
    with _connect(options) as meter:
        if options.reset:
            info = meter.reset_calibration()
        elif options.current:
            info = meter.calibrate(options.range, options.current)
        else:
            info = meter.info()
            for name in [options.range] if options.range else RESISTORS:
                info = _calibrate_range(meter, name)
    _show(info, options)
    return 0


def _calibrate_range(meter: AmpereHunter, name: str) -> Info:
    while True:
        _say(f"\nRange {name}: use a resistor of about {RESISTORS[name]}.")
        if name == "high":
            _say(HOT)
        ohms = _ask_quantity(f"1. {MEASURE_OHMS}", "ohm")
        volts = _ask_quantity(f"2. {MEASURE_VOLTS}", "V")
        _ask(f"3. {REMOVE} Then press Enter.")
        _say(f"measuring {text(volts / ohms, 'A')} for about 10 s")
        try:
            return meter.calibrate(name, volts / ohms)
        except (AmpereHunterError, ValueError) as error:
            _say(f"error: {error}")
            _ask("Press Enter to repeat this range, or Ctrl-C to stop. Finished ranges are kept.")
