"""The connected device."""

import contextlib
import datetime as dt
import json
import os
import tempfile
import threading
import time
import weakref
from collections.abc import Generator, Iterable, Mapping
from pathlib import Path
from types import TracebackType
from typing import Any, BinaryIO, Protocol, Self

import serial
from serial.tools import list_ports

from .errors import DeviceError, DeviceLostError, DeviceNotFoundError
from .phases import INPUTS, as_mapping, rules
from .protocol import RANGES, STATES, Info, StreamParser
from .recording import FORMAT, FORMAT_VERSION, Recording
from .simulated import SimulatedPort
from .units import quantity

USB_IDS = {(0x2FE3, 0x0004)}  # of Zephyr's examples, so the product name counts if the system shows it
PRODUCT = "Ampere Hunter"
OUTPUTS = 4
LOWEST_FOR_HIGH = 3.0  # V
ANSWER_TIME = 3.0  # s
SETTINGS = {"auto": "auto", "auto fine": "auto fine", **{name: name for name in RANGES}}


class Port(Protocol):
    """The parts of a serial port that are used here."""

    @property
    def in_waiting(self) -> int: ...  # noqa: D102
    def read(self, size: int = 1, /) -> bytes: ...  # noqa: D102
    def write(self, data: bytes, /) -> int | None: ...  # noqa: D102
    def close(self) -> None: ...  # noqa: D102


def find_ports() -> list[str]:
    """Return the serial ports of all connected devices."""
    try:
        listed = list_ports.comports()
    except TypeError:  # pyserial, if it must not read the IDs
        hidden = "this system hides which USB devices are connected"
        hint = _snap_hint()
        raise DeviceNotFoundError(
            f"{hint}. If that is done, {hidden}: use --port /dev/ttyACM0"
            if hint
            else f"{hidden}: name the port, such as /dev/ttyACM0"
        ) from None
    # Windows does not show the product name
    return sorted(
        port.device for port in listed if (port.vid, port.pid) in USB_IDS and PRODUCT in (port.product or PRODUCT)
    )


def _snap_hint() -> str:
    """Say how to allow USB, if this runs as a snap."""
    if os.environ.get("SNAP_NAME") != "amperehunter":
        return ""
    return "the snap needs access to USB. Allow it once: sudo snap connect amperehunter:raw-usb"


def open_port(name: str | None) -> Port:
    """Open a serial port, or the only device if there is no name."""
    if name is None:
        found = find_ports()
        if not found:
            raise DeviceNotFoundError("no Ampere Hunter found: check the USB cable. Some cables only charge")
        if len(found) > 1:
            raise DeviceNotFoundError(f"more than one device found: choose one of {', '.join(found)}")
        name = found[0]
    try:
        port = serial.Serial(name, timeout=0.1, write_timeout=2, exclusive=True)
    except serial.SerialException as error:
        reason = str(error)
        if "ermission" in reason or "denied" in reason or "lock" in reason:
            reason += ". Another program may be using it. On Linux, your user must be in the group dialout"
        if "not permitted" in reason:  # by the sandbox of the snap
            reason = _snap_hint() or reason
        raise DeviceNotFoundError(f"cannot open {name}: {reason}") from error
    with contextlib.suppress(AttributeError, serial.SerialException):
        port.set_buffer_size(rx_size=1 << 20)  # Windows only: 7 s
    return port


class AmpereHunter:
    """A connection to the device. Use it in a `with` block, so that all outputs go off at the end."""

    def __init__(self, port: str | None = None, *, demo: bool = False) -> None:
        """Connect to the only device, to the one at `port`, or to a simulated one."""
        self._port: Port = SimulatedPort() if demo else open_port(port)
        self._reader: _Reader | None = None
        self._closed = False
        self._text = b""
        try:
            self._connect()
        except BaseException:
            self._port.close()
            raise

    def _connect(self) -> None:
        # A program that ended a moment ago may have left data and outputs behind
        self._send("\nstop")
        self._answer(ANSWER_TIME, last=b'"lost_frames":')
        self._ask("output off")
        self._info = self.info()

    def __enter__(self) -> Self:
        """Return itself."""
        return self

    def __exit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        """Turn all outputs off and disconnect."""
        self.close()

    def close(self) -> None:
        """Turn all outputs off and disconnect. The device also does this by itself when the connection ends."""
        if self._closed:
            return
        with contextlib.suppress(DeviceError):
            if self._reader:
                self._stop()
            self._ask("output off")
        self._closed = True
        self._port.close()

    # --- Commands ---

    def _send(self, command: str) -> None:
        if self._closed:
            raise DeviceError("the connection is closed")
        try:
            self._port.write(f"{command}\n".encode())
        except OSError as error:
            raise DeviceLostError(f"the connection broke: {error}") from error

    def _answer(self, seconds: float, last: bytes = b"{") -> dict[str, Any]:
        """Wait for a line of JSON that contains `last`."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                self._text += self._port.read(max(1, self._port.in_waiting))
            except OSError as error:
                raise DeviceLostError(f"the connection broke: {error}") from error
            *lines, self._text = self._text.split(b"\n")
            for line in lines:
                if last not in line:
                    continue
                try:
                    return json.loads(line[line.rindex(b'{"ok"') :])
                except ValueError:
                    continue
        raise DeviceError("the device does not answer: unplug it and plug it in again")

    def _ask(self, command: str, seconds: float = 0) -> dict[str, Any]:
        if self._reader:
            raise DeviceError("not possible while recording")
        self._text = b""
        self._send(command)
        answer = self._answer(seconds + ANSWER_TIME)
        if not answer.get("ok"):
            raise DeviceError(str(answer.get("error", "unknown error")))
        return answer

    def info(self) -> Info:
        """Return supply voltage, range, calibration and outputs."""
        self._info = Info.from_answer(self._ask("info"))
        return self._info

    def set_range(self, name: str) -> None:
        """Choose "auto", "auto fine" for detail in sleep, or a fixed range: "high", "medium" or "fine"."""
        if name not in SETTINGS:
            raise ValueError(f"unknown range {name!r}: use {', '.join(SETTINGS)}")
        self._ask(f"range {name}")

    def use_inputs(self, inputs: Iterable[int]) -> None:
        """Name the logic inputs that are connected. The others get a pull-down resistor, so that they read low."""
        mask = 0
        for number in inputs:
            _check_number(number, INPUTS, "input")
            mask |= 1 << number
        self._ask(f"inputs {mask}")

    def output(self, number: int, state: str, ms: int | None = None) -> None:
        """Set output 0 to 3 to "low", "high" (3.3 V) or "off" (disconnected), also while recording.

        With `ms`, return to the previous state after 1 to 60,000 ms. This does not wait.
        """
        _check_number(number, OUTPUTS, "output")
        if state not in STATES:
            raise ValueError(f"unknown state {state!r}: use {', '.join(STATES)}")
        if ms is not None and (isinstance(ms, bool) or not isinstance(ms, int) or not 1 <= ms <= 60_000):  # noqa: PLR2004
            raise ValueError(f"the time must be a whole number from 1 to 60000 ms, not {ms!r}")
        command = f"output {number} {state}" + (f" {ms}" if ms else "")
        if not self._reader:
            self._ask(command)
            return
        # A command that the device refuses would end the recording, so check first
        if state == "high" and self._reader.info.supply < LOWEST_FOR_HIGH:
            raise DeviceError("high needs a target supply of at least 3 V: use low and off")
        self._reader.check()
        self._send(command)

    def outputs_off(self) -> None:
        """Disconnect all outputs."""
        if self._reader:
            self._send("output off")
        else:
            self._ask("output off")

    def zero(self, seconds: int = 10) -> Info:
        """Store offset and leakage. Unplug the target first, but keep the supply connected."""
        _check_seconds(seconds)
        self._ask(f"zero {seconds}", 2 * (seconds + 1))
        return self.info()

    def calibrate(self, name: str, current: str | float, seconds: int = 10) -> Info:
        """Store the resistance of a range, from a known current such as "10.02 uA"."""
        if name not in RANGES:
            raise ValueError(f"unknown range {name!r}: use {', '.join(RANGES)}")
        _check_seconds(seconds)
        nanoamperes = round(quantity(current, "A") * 1e9)
        if not 1 <= nanoamperes <= 3_000_000_000:  # noqa: PLR2004
            raise ValueError("the current must be between 1 nA and 3 A")
        self._ask(f"cal {name} {nanoamperes} {seconds}", seconds + 1)
        return self.info()

    def reset_calibration(self) -> Info:
        """Forget offset, leakage and resistances."""
        self._ask("cal reset")
        return self.info()

    # --- Recording ---

    @contextlib.contextmanager
    def recording(
        self, path: str | Path | None = None, *, phases: Mapping[str, Any] | None = None, overwrite: bool = False
    ) -> Generator[Recording]:
        """Record while the `with` block runs. Without a path, the recording is deleted with the object.

        `phases` are stored in the file, as names for later reports.
        """
        if self._reader:
            raise DeviceError("already recording")
        about = {
            "format": FORMAT,
            "version": FORMAT_VERSION,
            "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "phases": as_mapping(rules(phases or {})),
        }
        temporary = path is None
        if path is None:
            with tempfile.NamedTemporaryFile(suffix=".ampere", delete=False) as created:
                path = created.name
        path = Path(path)
        with path.open("wb" if temporary or overwrite else "xb", buffering=0) as file:
            try:
                file.write(json.dumps(about).encode() + b"\n")
                self._start(file)
                recording = Recording(path)
            except BaseException:
                with contextlib.suppress(DeviceError):
                    self._stop()
                file.close()
                path.unlink()
                raise
            if temporary:
                weakref.finalize(recording, path.unlink, missing_ok=True)
            try:
                yield recording
            except BaseException:
                with contextlib.suppress(DeviceError):
                    self._stop()
                raise
            self._stop()

    def record(self, seconds: str | float, path: str | Path | None = None, **options: Any) -> Recording:
        """Record for some time, such as 60 or "10 min". Takes the same options as recording()."""
        length = quantity(seconds, "s")
        if length <= 0:
            raise ValueError("the time must be positive")
        with self.recording(path, **options) as recording:
            self.sleep(length)
        return recording

    def sleep(self, seconds: float) -> None:
        """Wait. While recording, this raises an error at once if the recording fails."""
        if self._reader:
            self._reader.wait(seconds)
        else:
            time.sleep(seconds)

    def _start(self, file: BinaryIO) -> None:
        self._text = b""
        self._reader = _Reader(self._port, file)
        self._send("start")
        self._reader.begin()

    def _stop(self) -> None:
        reader = self._reader
        if not reader:
            return
        try:
            if not reader.finished.is_set():
                self._send("stop")
            reader.end()
        finally:
            self._reader = None


class _Reader(threading.Thread):
    """Moves data from the device to the file. Nothing else may delay it: the device can only wait for 0.8 s."""

    def __init__(self, port: Port, file: BinaryIO) -> None:
        super().__init__(name="amperehunter reader", daemon=True)
        self._port = port
        self._file = file
        self._parser = StreamParser()
        self._stopping = False
        self._error: Exception | None = None
        self.started = threading.Event()
        self.finished = threading.Event()
        self.info: Info

    def begin(self) -> None:
        """Start, and wait for the first data."""
        self.start()
        self.started.wait(ANSWER_TIME)
        self.check()
        if not self.started.is_set():
            self._stopping = True
            raise DeviceError("the device does not send data")

    def end(self) -> None:
        """Wait for the rest of the data."""
        self._stopping = True
        self.finished.wait(2 * ANSWER_TIME)
        self.join(ANSWER_TIME)
        if self._error:
            raise self._error

    def check(self) -> None:
        """Raise an error if the recording has ended by itself."""
        if self.finished.is_set():
            raise self._error or DeviceError("the recording has ended")

    def wait(self, seconds: float) -> None:
        if self.finished.wait(seconds):
            self.check()

    def run(self) -> None:
        try:
            self._run()
        except serial.SerialException as error:
            self._error = DeviceLostError(f"the connection broke while recording: {error}")
        except OSError as error:
            self._error = DeviceLostError(f"recording failed: {error}")
        except Exception as error:  # noqa: BLE001
            self._error = error
        finally:
            self.finished.set()
            self.started.set()  # so that begin() does not wait any longer

    def _run(self) -> None:  # noqa: C901
        line = b""
        while b"\n" not in line:
            if self._stopping:
                return
            line += self._port.read(max(1, self._port.in_waiting))
        line, rest = line.split(b"\n", 1)
        answer = json.loads(line)
        if not answer.get("ok"):
            raise DeviceError(str(answer.get("error", "unknown error")))
        self.info = Info.from_answer(answer)
        self._file.write(line + b"\n")
        data, silent = rest, time.monotonic()
        while True:
            if data:
                silent = time.monotonic()
                self._file.write(data)
                self._parser.feed(data)
                if self._parser.slots:
                    self.started.set()
                if self._parser.answer is not None:
                    break
            elif time.monotonic() - silent > ANSWER_TIME:
                self._parser.finish()
                if self._parser.answer is None:
                    raise DeviceLostError("the device stopped sending data")
                break
            data = self._port.read(max(1, self._port.in_waiting))
        if not self._parser.answer.get("ok"):
            raise DeviceError(f"the recording ended early: {self._parser.answer.get('error', 'unknown error')}")
        if not self._stopping:
            raise DeviceError("the recording ended early")


def _check_number(number: object, limit: int, what: str) -> None:
    if isinstance(number, bool) or not isinstance(number, int) or not 0 <= number < limit:
        raise ValueError(f"the {what} must be a number from 0 to {limit - 1}, not {number!r}")


def _check_seconds(seconds: object) -> None:
    if isinstance(seconds, bool) or not isinstance(seconds, int) or not 1 <= seconds <= 60:  # noqa: PLR2004
        raise ValueError(f"the time must be a whole number from 1 to 60 s, not {seconds!r}")
