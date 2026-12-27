"""The command line, with the simulated device."""

import csv
import functools
import io
import json
import os
import subprocess
import sys

import pytest
from stream import random_frames, write

from amperehunter import cli, device
from amperehunter.simulated import SimulatedPort

LIMITS = """
[phases]
radio = { input = 0 }
sensor = { input = 1 }
[limits]
radio = { charge = "%s" }
"""


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def fast(monkeypatch):
    """The simulated device runs 20 times faster."""
    ports = []

    def port():
        ports.append(SimulatedPort(speed=20.0))
        return ports[-1]

    monkeypatch.setattr(device, "SimulatedPort", port)
    return ports


@pytest.fixture
def run(capsys):
    def run(*arguments, code=0):
        try:
            found = cli.main(arguments)
        except SystemExit as error:
            found = error.code
        shown = capsys.readouterr()
        assert found == code, shown.err
        return shown

    return run


def answers(monkeypatch, *lines):
    typed = io.StringIO("".join(f"{line}\n" for line in lines))
    typed.isatty = lambda: True
    monkeypatch.setattr(sys, "stdin", typed)


@pytest.mark.parametrize("arguments", [("--demo", "--json", "info"), ("info", "--json", "--demo")])
def test_options_before_and_after_the_command(run, arguments):
    assert json.loads(run(*arguments).out)["firmware"] == "simulated"


def test_info(run):
    assert "3.30 V" in run("info", "--demo").out


def test_record_and_report(run, fast, folder):
    shown = run("record", "0.2s", "--demo", "-o", "a.ampere")
    assert shown.out.splitlines()[1].startswith("radio")
    assert "invented" in shown.err
    again = run("report", "a.ampere")
    assert again.out == shown.out, "the names are in the file"
    result = json.loads(run("report", "a.ampere", "--json").out)
    assert [p["name"] for p in result["phases"]] == ["radio", "sensor", "button", "other"]
    assert "violations" not in result
    run("record", "0.2s", "--demo", "-o", "a.ampere", code=2)
    run("record", "0.1s", "--demo", "-o", "a.ampere", "--overwrite")


def test_check(run, fast, folder):
    (folder / "ampere.toml").write_text(LIMITS % "100 mC")
    assert "all limits are met" in run("record", "0.2s", "--demo", "--check", "-o", "a.ampere").err
    (folder / "ampere.toml").write_text(LIMITS % "1 uC")
    assert "limit exceeded: radio: charge" in run("report", "a.ampere", "--check", code=1).err
    (violation,) = json.loads(run("report", "a.ampere", "--check", "--json", code=1).out)["violations"]
    assert violation["phase"] == "radio"
    run("report", "a.ampere")
    (folder / "other.toml").write_text(LIMITS % "1 C")
    run("report", "a.ampere", "--check", "--project", "other.toml")


def test_check_needs_limits_before_recording(run, fast, folder):
    run("record", "1h", "--demo", "--check", code=2)
    (folder / "ampere.toml").write_text("[phases]\nradio = 0\n")
    run("record", "1h", "--demo", "--check", code=2)
    assert fast == []


def test_lost_data(run, folder):
    frames = random_frames(30)
    path = write(folder / "a", [f for i, f in enumerate(frames) if i != 10])
    path.write_bytes(path.read_bytes().replace(b"AH\x01\x00\x1d", b"AH\x01\x00\x1e"))
    assert "missing" in run("report", "a", code=3).err
    assert "Warning" in run("report", "a", "--accept-lost-data").out
    (folder / "ampere.toml").write_text(LIMITS % "1 C")
    assert "cannot be checked" in run("report", "a", "--accept-lost-data", "--check", code=3).err
    assert "gap" in run("export", "a", "--every", "1ms").err


def test_press(run, fast, folder):
    # The first phase that fits wins, and a slow computer may press during the sensor phase. So use no other phase
    (folder / "ampere.toml").write_text("[phases]\nbutton = { input = 2 }")
    result = json.loads(run("record", "0.1s", "--demo", "--press", "0", "--json").out)
    assert result["phases"][0]["name"] == "button"
    assert result["phases"][0]["count"] == 1
    run("record", "0.1s", "--demo", "--press", "4", code=2)


@pytest.mark.parametrize("seconds", [None, "1h"])
def test_ctrl_c(run, fast, folder, monkeypatch, seconds):
    """Without a time it is the normal end. With one, the result would be incomplete."""

    def sleep(self, seconds):
        self._reader.wait(0.05)
        raise KeyboardInterrupt

    monkeypatch.setattr(device.AmpereHunter, "sleep", sleep)
    shown = run("record", *([seconds] if seconds else []), "--demo", "-o", "a.ampere", code=130 if seconds else 0)
    assert bool(shown.out) == (seconds is None)
    assert run("report", "a.ampere").out
    assert not fast[0].is_open


def test_export(run, fast, folder):
    run("record", "0.05s", "--demo", "-o", "a.ampere")
    shown = run("export", "a.ampere", "--every", "10ms").out
    rows = list(csv.DictReader(io.StringIO(shown)))
    assert float(rows[1]["time_s"]) == pytest.approx(0.01)
    run("export", "a.ampere", "--every", "10ms", "-o", "a.csv")
    assert (folder / "a.csv").read_bytes().decode().split() == shown.split()
    run("export", "a.ampere", "-o", "a.ampere", code=2)
    run("export", "a.ampere", "--every", "1us", "-o", "new.csv", code=2)
    assert not (folder / "new.csv").exists()
    assert run("report", "a.ampere").out


def test_output(run, fast):
    run("output", "0", "low", "50ms", "--demo")
    run("output", "1", "high", "0.1s", "--demo")
    for wrong in (
        ("4", "low", "50ms"),
        ("0", "low", "50"),
        ("0", "low", "0.5ms"),
        ("0", "low", "61s"),
        ("0", "off", "1s"),
    ):
        run("output", *wrong, "--demo", code=2)


def test_zero(run, fast, monkeypatch):
    monkeypatch.setattr(sys, "stdin", io.StringIO())
    assert "--yes" in run("zero", "--demo", code=2).err
    assert "offset" in run("zero", "--demo", "--yes").out
    answers(monkeypatch, "")
    assert "Unplug the target" in run("zero", "--demo").err


def test_calibrate(run, monkeypatch):
    sent = []
    port = SimulatedPort()
    original = port._run
    refuse = [True]

    def record(words):
        if words[0] == "cal" and words[1] == "medium" and refuse:
            refuse.clear()
            port._out.extend(b'{"ok":false,"error":"more than 25 %"}\n')
            return
        sent.append(" ".join(words))
        original(words)

    port._run = record
    monkeypatch.setattr(device, "SimulatedPort", lambda: port)
    answers(monkeypatch, "22.05k", "3.28", "", "300", "3.3 V", "", "", "abc", "330 \u03a9", "3.3V", "", "10", "3.2", "")
    shown = run("calibrate", "--demo").err
    assert "25 %" in shown
    assert "149 µA" in shown
    assert "please type a number" in shown
    assert [s for s in sent if s.startswith("cal")] == [
        "cal fine 148753 10",
        "cal medium 10000000 10",
        "cal high 320000000 10",
    ]


def test_calibrate_from_a_script(run, fast, monkeypatch):
    monkeypatch.setattr(sys, "stdin", io.StringIO())
    run("calibrate", "fine", "148.8uA", "--demo")
    run("calibrate", "--reset", "--demo")
    run("calibrate", "--demo", code=2)
    run("calibrate", "fine", "--demo", code=2)
    run("calibrate", "fine", "148.8", "--demo", code=2)
    run("calibrate", "fine", "--reset", "--demo", code=2)


def test_mistakes(run, folder, monkeypatch):
    monkeypatch.setattr(device, "find_ports", list)
    assert "cable" in run("info", code=3).err
    run(code=2)
    run("recrod", code=2)
    run("report", "missing", code=2)
    run("record", "60", "--demo", code=2)
    run("record", "0s", "--demo", code=2)
    (folder / "ampere.toml").write_text("[phase]")
    assert "unknown section" in run("record", "1s", "--demo", code=2).err


def test_installed_program(folder):
    program = functools.partial(subprocess.run, cwd=folder, capture_output=True, timeout=60, check=False)
    shown = program([sys.executable, "-m", "amperehunter", "--version"])
    assert shown.stdout.strip() == b"0.1.0"
    write(folder / "a", random_frames(300))
    full = program([sys.executable, "-m", "amperehunter", "export", "a"]).stdout
    assert full.count(b"\r\n") == full.count(b"\n") > 1000
    assert b"\r\r" not in full


@pytest.mark.skipif(sys.platform == "win32", reason="there is no head")
def test_reader_that_stops_early(folder):
    write(folder / "a", random_frames(300))
    command = f'"{sys.executable}" -m amperehunter export a | head -1'
    shown = subprocess.run(command, shell=True, cwd=folder, capture_output=True, timeout=60, check=True, env=os.environ)
    assert shown.stdout.startswith(b"time_s")
    assert shown.stderr == b""
