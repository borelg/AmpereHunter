"""The connection, tested with the simulated device, also behind a real (pseudo) serial port."""

import contextlib
import gc
import os
import sys
import threading
import time

import pytest
import serial

from amperehunter import (
    AmpereHunter,
    AmpereHunterError,
    DeviceError,
    DeviceLostError,
    DeviceNotFoundError,
    Recording,
    device,
)
from amperehunter.simulated import SimulatedPort


@pytest.fixture
def connect(monkeypatch):
    """Connect to a simulated device that runs 20 times faster, so that time counts 20-fold."""

    def connect(**options):
        port = SimulatedPort(**{"speed": 20.0, **options})
        monkeypatch.setattr(device, "open_port", lambda _: port)
        meter = AmpereHunter()
        return meter, port

    return connect


def test_measure(connect, tmp_path):
    meter, _ = connect()
    with meter:
        recording = meter.record(0.4, tmp_path / "a.ampere", phases={"radio": 0, "sensor": 1})
    report = recording.phases()
    assert report.lost_time == 0
    assert recording.complete
    assert report["radio"].average == pytest.approx(0.16, rel=0.01)
    assert report["radio"].peak == pytest.approx(0.28, rel=0.02)
    assert report["sensor"].average == pytest.approx(5e-3, rel=0.01)
    assert report["other"].average == pytest.approx(8e-6, abs=1e-6)
    assert Recording(tmp_path / "a.ampere").phases().total.charge == report.total.charge


def test_press_a_button(connect):
    meter, port = connect()
    with meter:
        with meter.recording() as recording:
            meter.output(0, "low", ms=50)
            meter.sleep(0.05)
        assert meter.info().outputs[0] != "low"
    assert [c.outputs[0] for c in recording.output_changes] == ["off", "low", "off"]
    _, pressed, released = recording.output_changes
    assert released.time - pressed.time == pytest.approx(0.05, abs=1e-3)
    phase = recording.phases(button=2)["button"]
    assert phase.count == 1
    assert phase.charge == pytest.approx(1.2e-3, rel=0.02)
    assert not port.is_open


def test_outputs(connect):
    meter, port = connect()
    with meter:
        meter.output(1, "high")
        meter.output(2, "low")
        assert meter.info().outputs == ("off", "high", "low", "off")
        meter.outputs_off()
        assert meter.info().outputs == ("off",) * 4
        for wrong in [
            (4, "low"),
            (-1, "low"),
            (True, "low"),
            (0, "on"),
            (0, "low", 0),
            (0, "low", 60_001),
            (0, "low", 1.5),
        ]:
            with pytest.raises(ValueError):  # noqa: PT011
                meter.output(*wrong)
        meter.output(3, "high")
    assert [o.state for o in port._outputs] == [0] * 4


@pytest.mark.parametrize("recording", [True, False])
def test_outputs_go_off_after_an_error(connect, recording):
    meter, port = connect()
    states = []
    original = port.close
    port.close = lambda: (states.extend(o.state for o in port._outputs), original())
    with pytest.raises(KeyboardInterrupt), meter, meter.recording() if recording else contextlib.nullcontext():  # noqa: PT012
        meter.output(0, "low")
        raise KeyboardInterrupt
    assert states == [0] * 4, "off was sent before the port closed"


def test_high_needs_3_v(connect):
    meter, _ = connect(supply=2.5)
    with meter, meter.recording() as recording:
        with pytest.raises(DeviceError, match="3 V"):
            meter.output(0, "high")
        meter.output(0, "low")
        meter.sleep(0.02)
    assert recording.complete, "the refused command did not end the recording"


def test_not_while_recording(connect):
    meter, _ = connect()
    with meter, meter.recording():
        for call in (meter.info, meter.zero, lambda: meter.set_range("high"), lambda: meter.record(1)):
            with pytest.raises(DeviceError, match="recording"):
                call()


def test_settings(connect):
    meter, _ = connect()
    with meter:
        for name in ("high", "auto fine", "auto"):
            meter.set_range(name)
        assert meter.info().lowest_range == "medium"
        meter.use_inputs([0, 1])
        meter.zero()
        meter.calibrate("fine", "10.02 uA")
        meter.reset_calibration()
        for wrong in (
            lambda: meter.set_range("low"), lambda: meter.use_inputs([8]), lambda: meter.zero(0),
            lambda: meter.calibrate("auto", 1), lambda: meter.calibrate("fine", 0), lambda: meter.calibrate("fine", "4 A"),
            lambda: meter.record(0), lambda: meter.record("1 mA"),
        ):  # fmt: skip
            with pytest.raises(ValueError):  # noqa: PT011
                wrong()
    with pytest.raises(DeviceError, match="closed"):
        meter.info()
    meter.close()


def test_calibration_command(connect):
    meter, port = connect()
    sent = []
    original = port.write
    port.write = lambda data: (sent.append(data), original(data))[1]
    with meter:
        meter.calibrate("fine", "10.02 uA", seconds=3)
    assert sent[0] == b"cal fine 10020 3\n"


def test_files_are_not_overwritten(connect, tmp_path):
    path = tmp_path / "a.ampere"
    meter, _ = connect()
    with meter:
        meter.record(0.01, path)
        before = path.read_bytes()
        with pytest.raises(FileExistsError):
            meter.record(0.01, path)
        assert path.read_bytes() == before
        meter.record(0.02, path, overwrite=True)
        assert path.read_bytes() != before


def test_temporary_recordings_are_deleted(connect):
    meter, _ = connect()
    with meter:
        recording = meter.record(0.01)
    path = recording.path
    assert path.exists()
    del recording
    gc.collect()
    assert not path.exists()


def test_recording_while_reading(connect):
    meter, _ = connect()
    with meter, meter.recording() as recording:
        first = recording.duration
        assert first > 0
        end = time.monotonic() + 5
        while recording.duration == first and time.monotonic() < end:
            meter.sleep(0.01)
        assert recording.duration > first
        assert not recording.complete


def test_connection_breaks(connect, tmp_path):
    meter, port = connect()
    path = tmp_path / "a.ampere"
    with pytest.raises(DeviceLostError, match="unplugged"), meter, meter.recording(path) as live:  # noqa: PT012
        end = time.monotonic() + 5
        while live.duration <= 1.5 and time.monotonic() < end:
            meter.sleep(0.01)

        def broken(*_):
            raise serial.SerialException("unplugged")

        port.read = port.write = broken
        began = time.monotonic()
        try:
            meter.sleep(10)
        finally:
            assert time.monotonic() - began < 1, "the error came at once"
    recording = Recording(path)
    assert not recording.complete
    assert recording.duration > 1.5


def test_device_ends_the_recording(connect):
    meter, port = connect()
    with pytest.raises(DeviceError, match="sensor stopped"), meter, meter.recording():  # noqa: PT012
        port._reply = lambda **_: port._out.extend(b'{"ok":false,"error":"the sensor stopped"}\n')
        port.write(b"stop\n")
        meter.sleep(1)


def test_device_cannot_start(connect, tmp_path):
    meter, port = connect()
    original = port._run

    def run(words):
        if words[0] == "start":
            port._out.extend(b'{"ok":false,"error":"the sensor does not answer"}\n')
        else:
            original(words)

    port._run = run
    with meter:
        with pytest.raises(DeviceError, match="does not answer"):
            meter.record(1, tmp_path / "a")
        assert list(tmp_path.iterdir()) == []
        meter.info()


def test_left_over_data(connect):
    """A program that was killed a moment ago left a running stream and an output on."""
    port = SimulatedPort(speed=20.0)
    port.write(b"start\noutput 0 low\n")
    time.sleep(0.02)
    port.write(b"half a comm")
    original = SimulatedPort._run
    device_open = device.open_port
    device.open_port = lambda _: port
    port._run = lambda words: original(port, words) if words[0] in ("stop", "output", "info") else None
    try:
        with AmpereHunter() as meter:
            assert meter.info().outputs == ("off",) * 4
    finally:
        device.open_port = device_open


def test_silent_device(monkeypatch):
    monkeypatch.setattr(device, "ANSWER_TIME", 0.05)
    port = SimulatedPort(timeout=0.01)
    port._run = lambda _: None
    monkeypatch.setattr(device, "open_port", lambda _: port)
    with pytest.raises(DeviceError, match="does not answer"):
        AmpereHunter()
    assert not port.is_open


def test_old_firmware(monkeypatch):
    port = SimulatedPort()
    port._info = lambda: port._reply(firmware="0.1")
    monkeypatch.setattr(device, "open_port", lambda _: port)
    with pytest.raises(DeviceError, match="update both"):
        AmpereHunter()


class _Listed:
    def __init__(self, name, vid=0x2FE3, pid=4, product="Ampere Hunter"):
        self.device, self.vid, self.pid, self.product = name, vid, pid, product


def test_find(monkeypatch):
    listed = []
    monkeypatch.setattr(device.list_ports, "comports", lambda: listed)
    with pytest.raises(DeviceNotFoundError, match="cable"):
        AmpereHunter()
    listed += [_Listed("COM1", vid=None), _Listed("COM2", product="Other Zephyr device"), _Listed("COM4", product=None)]
    assert device.find_ports() == ["COM4"]
    listed.append(_Listed("COM3"))
    with pytest.raises(DeviceNotFoundError, match="COM3, COM4"):
        AmpereHunter()
    with pytest.raises(AmpereHunterError, match="cannot open"):
        AmpereHunter("no such port")


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no pseudo-terminals")
def test_through_a_serial_port():
    import pty  # noqa: PLC0415
    import tty  # noqa: PLC0415

    master, slave = pty.openpty()
    tty.setraw(slave)
    port, stop, lock = SimulatedPort(timeout=0), threading.Event(), threading.Lock()

    def move(read):
        while not stop.is_set():
            if read:
                with contextlib.suppress(OSError):
                    data = os.read(master, 1000)
                    with lock:
                        port.write(data)
            else:
                with lock:
                    data = port.read(min(port.in_waiting, 2000))
                os.write(master, data) if data else time.sleep(0.001)

    threads = [threading.Thread(target=move, args=(read,), daemon=True) for read in (True, False)]
    for thread in threads:
        thread.start()
    try:
        with AmpereHunter(os.ttyname(slave)) as meter:
            recording = meter.record(1)
        assert recording.lost_time == 0
        assert 0.9 < recording.duration < 3, "a busy computer stops it late"
    finally:
        stop.set()
        threads[1].join()
        os.close(slave)
        os.close(master)


def test_demo():
    with AmpereHunter(demo=True) as meter:
        assert meter.info().firmware == "simulated"
        assert meter.record(0.1).phases().total.average == pytest.approx(8e-6, abs=1e-6)


def test_no_access_to_usb(monkeypatch):
    """As in the snap before it is connected."""

    def comports():
        raise TypeError("int() argument must be a string")

    monkeypatch.setattr(device.list_ports, "comports", comports)
    with pytest.raises(DeviceNotFoundError, match="name the port"):
        AmpereHunter()
    monkeypatch.setenv("SNAP_NAME", "amperehunter")
    with pytest.raises(DeviceNotFoundError, match="snap connect amperehunter:raw-usb"):
        AmpereHunter()

    def refused(*_, **__):
        raise serial.SerialException("[Errno 1] could not open port: Operation not permitted")

    monkeypatch.setattr(device.serial, "Serial", refused)
    with pytest.raises(DeviceNotFoundError, match="snap connect amperehunter:raw-usb"):
        AmpereHunter("/dev/ttyACM0")
