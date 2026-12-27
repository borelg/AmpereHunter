"""The library against the real firmware on an emulated RP2040. Set FIRMWARE to a zephyr.uf2 file to run this.

The emulator is slower than real time, so times here are those of the PC.
"""

import asyncio
import contextlib
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from amperehunter import AmpereHunter, DeviceError, Project, Recording, cli, device

EMULATOR = Path(__file__).parents[2] / "sim" / "emulator"
pytestmark = pytest.mark.skipif("FIRMWARE" not in os.environ, reason="FIRMWARE is not set")


class Emulator:
    """Connects the emulator to a pseudo serial port."""

    def __init__(self, **options):
        import pty  # noqa: PLC0415
        import tty  # noqa: PLC0415

        self.process = subprocess.Popen(
            [shutil.which("node"), "serve.mjs", json.dumps(options)],
            cwd=EMULATOR, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )  # fmt: skip
        self.master, slave = pty.openpty()
        tty.setraw(slave)
        self.name = os.ttyname(slave)
        self.slave = slave
        self.is_open = False
        threading.Thread(target=self._to_device, daemon=True).start()
        threading.Thread(target=self._from_device, daemon=True).start()

    def tell(self, **message):
        self.process.stdin.write(json.dumps(message).encode() + b"\n")
        self.process.stdin.flush()

    def _to_device(self):
        with contextlib.suppress(OSError, ValueError):
            while data := os.read(self.master, 1000):
                if not self.is_open:
                    self.is_open = True
                    self.tell(open=True)
                self.tell(send=data.decode())

    def _from_device(self):
        with contextlib.suppress(OSError, ValueError):
            while data := self.process.stdout.read1(65536):
                while data:
                    data = data[os.write(self.master, data) :]

    def hang_up(self):
        """What the operating system tells the device when a program closes the port or is killed."""
        self.tell(open=False)
        self.is_open = False

    def outputs(self):
        self.tell(state=True)
        return json.loads(self.process.stderr.readline())["outputs"]

    def close(self):
        self.process.kill()
        self.process.wait()
        for stream in (self.process.stdout, self.process.stderr):
            stream.close()
        with contextlib.suppress(OSError):
            self.process.stdin.close()
        os.close(self.slave)
        os.close(self.master)


@pytest.fixture
def emulator(monkeypatch):
    monkeypatch.setattr(device, "ANSWER_TIME", 60)
    started = []

    def start(**options):
        started.append(Emulator(**options))
        return started[-1]

    yield start
    for each in started:
        each.close()


def test_phases_and_button(emulator, tmp_path):
    path = tmp_path / "a.ampere"
    with AmpereHunter(emulator().name) as meter:
        assert meter.info().supply == pytest.approx(3.3, rel=0.01)
        with meter.recording(path, phases={"radio": 0, "sensor": 1, "button": 2}) as recording:
            while recording.duration < 0.3:
                meter.sleep(0.1)
            meter.output(0, "low", ms=20)
            while recording.duration < 1.0:
                meter.sleep(0.1)
    assert recording.complete
    report = recording.phases()
    print(report)
    assert report.lost_time == 0
    assert report["radio"].count >= 4
    assert report["radio"].average == pytest.approx(0.16, rel=0.05)
    assert report["sensor"].average == pytest.approx(5e-3, rel=0.05)
    assert report["other"].average == pytest.approx(8e-6, abs=4e-6)
    assert report["button"].count == 1
    assert report["button"].time == pytest.approx(0.03, rel=0.05)
    assert report["button"].average == pytest.approx(0.04, rel=0.05)
    _, pressed, released = recording.output_changes
    assert released.time - pressed.time == pytest.approx(0.02, abs=1e-3)
    # The JavaScript of the firmware's own tests calculates the same
    result = subprocess.run(
        [shutil.which("node"), "reference.mjs", path], cwd=EMULATOR, check=True, capture_output=True
    )
    for name, average in json.loads(result.stdout).items():
        assert report[name].average == pytest.approx(average, rel=1e-6), name


def test_calibration(emulator):
    """A device with 4 % higher resistances, 1 uV of offset and 100 nA of leakage.

    It has little noise: with the usual 8 uV, 1 s of averaging leaves 0.07 uV, too much for the limits below.
    """
    emulated = emulator(r1=0.052, r2=1.04, r3=104, offset=1e-6, leak=1e-7, noise=1e-6, load=0)
    emulated.tell(load=0)
    with AmpereHunter(emulated.name) as meter:
        info = meter.zero(seconds=1)
        assert info.offset == pytest.approx(1e-6, abs=1e-7)
        assert info.leak == pytest.approx(1e-7, rel=0.1)
        emulated.tell(load=1e-4)
        info = meter.calibrate("fine", "100 uA", seconds=1)
        assert info.calibrated
        assert info.ohms[2] == pytest.approx(105.09, rel=1e-3)
        with pytest.raises(DeviceError, match="25 %"):
            meter.calibrate("fine", "200 uA", seconds=1)


def test_outputs_and_settings(emulator):
    emulated = emulator()
    with AmpereHunter(emulated.name) as meter:
        meter.set_range("auto fine")
        meter.use_inputs([0, 1, 2])
        meter.output(1, "high")
        meter.output(2, "low")
        info = meter.info()
        assert info.outputs == ("off", "high", "low", "off")
        assert info.lowest_range == "fine"
        assert emulated.outputs() == ["Input", "High", "Low", "Input"]
    assert emulated.outputs() == ["Input"] * 4


def test_killed_program(emulator):
    """The next program finds a device at rest."""
    emulated = emulator()
    meter = AmpereHunter(emulated.name)
    meter.output(1, "low")
    meter._send("start")
    meter._port.close()  # without any command
    emulated.hang_up()
    with AmpereHunter(emulated.name) as following:
        assert following.info().outputs == ("off",) * 4
        assert emulated.outputs() == ["Input"] * 4


def test_low_supply(emulator):
    with AmpereHunter(emulator(supply=2.5).name) as meter, pytest.raises(DeviceError, match="3 V"):
        meter.output(0, "high")


def test_command_line(emulator, tmp_path, monkeypatch, capsys):
    """A whole test of a target, as a script would run it."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "ampere.toml").write_text(
        '[phases]\nradio = { input = 0 }\nbutton = { input = 2 }\n[limits]\nbutton = { charge = "1.3 mC" }\n'
    )
    port = ("--port", emulator().name)
    assert cli.main(["info", *port]) == 0
    assert cli.main(["output", "0", "low", "5ms", *port]) == 0
    assert cli.main(["record", "3s", "--press", "0", "--check", "-o", "a.ampere", *port]) == 0
    capsys.readouterr()
    (tmp_path / "ampere.toml").write_text((tmp_path / "ampere.toml").read_text().replace("1.3 mC", "1.0 mC"))
    assert cli.main(["report", "a.ampere", "--check", "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["violations"][0]["value"] == pytest.approx(1.2e-3, rel=0.05)


async def test_terminal_interface(emulator, tmp_path, monkeypatch):
    """Record, press the button and save, all with keys."""
    from amperehunter.tui import Tui  # noqa: PLC0415

    async def until(condition):
        async with asyncio.timeout(100):
            while not condition():  # noqa: ASYNC110
                await asyncio.sleep(0.05)

    monkeypatch.chdir(tmp_path)
    device_port = emulator()
    app = Tui(lambda: AmpereHunter(device_port.name), project=Project({"radio": 0}))
    try:
        async with app.run_test(size=(134, 40)):
            await until(lambda: app.info)
            app.simulate_key("r")
            await until(lambda: app.recording and app.view.length > 5_000)
            app.simulate_key("0")
            await until(lambda: len(app.screen_stack) == 2 and app.screen.focused)
            app.simulate_key("p")
            await until(lambda: len(app.view.outputs) == 3)
            assert app.view.outputs[2].time - app.view.outputs[1].time == pytest.approx(0.05, abs=0.001)
            app.simulate_key("r")
            await until(lambda: not app.recording and app.view.loaded)
            app.simulate_key("w")
            await until(lambda: len(app.screen_stack) == 2 and app.screen.focused)
            app.simulate_key("enter")
            await until(lambda: not app.unsaved)
    finally:
        app.shut_down()
    saved = Recording(tmp_path / "recording.ampere")
    assert saved.complete
    assert saved.lost_time == 0
