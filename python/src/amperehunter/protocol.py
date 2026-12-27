"""The data that the device sends. firmware/README.md describes the format."""

import json
import struct
from dataclasses import dataclass
from typing import Any, Self

import numpy as np
import numpy.typing as npt

from .errors import DeviceError

SLOT = 10e-6  # s, between two readings of the logic inputs. Times are counted in these
FRAME = 256  # slots
HEADER = struct.Struct("<2sBBI")
DATA, END, OUTPUTS = 0, 1, 2
MAX_SAMPLES = 40
STATES = ("off", "low", "high")
RANGES = ("high", "medium", "fine")
VALID, SETTLING, WAKE_UP, UNUSABLE = range(4)
MAX_LOST = 40_000  # frames (100 s). A larger jump is not a loss but a misread number


@dataclass(frozen=True)
class Info:
    """The device's settings. All values in A, C, V, ohm and s."""

    firmware: str
    supply: float
    range: str
    lowest_range: str
    calibrated: bool
    ohms: tuple[float, float, float]
    offset: float
    leak: float
    wake_charge: float
    lsb: float
    outputs: tuple[str, ...]

    @classmethod
    def from_answer(cls, answer: dict[str, Any]) -> Self:
        """Convert the device's answer to `info` or `start`."""
        try:
            if answer["logic_us"] != 10:  # noqa: PLR2004
                raise DeviceError(f"unknown time base: {answer['logic_us']} us. Update this software")
            high, medium, fine = (value * 1e-6 for value in answer["uohm"])
            return cls(
                firmware=answer["firmware"],
                supply=answer["supply_uv"] * 1e-6,
                range=answer["range"],
                lowest_range=answer["lowest"],
                calibrated=answer["calibrated"],
                ohms=(high, medium, fine),
                offset=answer["offset_pv"] * 1e-12,
                leak=answer["leak_pa"] * 1e-12,
                wake_charge=answer["wake_charge_pc"] * 1e-12,
                lsb=answer["lsb_pv"] * 1e-12,
                outputs=tuple(answer["outputs"]),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise DeviceError(f"the device's firmware does not fit this software: update both ({error!r})") from error

    def amps(self, raw: npt.NDArray[np.int64], ranges: npt.NDArray[np.int64]) -> npt.NDArray[np.float64]:
        """Convert sensor readings to A."""
        return (raw * self.lsb - self.offset) / np.array([*self.ohms, np.nan])[ranges] - self.leak


@dataclass(frozen=True)
class OutputChange:
    """The state of all outputs from this moment on."""

    time: float
    outputs: tuple[str, ...]


@dataclass(frozen=True)
class Block:
    """Data without a gap. Positions count slots since the start of the recording."""

    start: int
    logic: npt.NDArray[np.uint8]
    ends: npt.NDArray[np.int64]
    raw: npt.NDArray[np.int64]
    ranges: npt.NDArray[np.int64]
    status: npt.NDArray[np.int64]

    @property
    def stop(self) -> int:
        """The first slot after this block."""
        return self.start + len(self.logic)


Frame = tuple[int, bytes, bytes]  # number, logic readings, samples


def blocks(frames: list[Frame]) -> list[Block]:
    """Join consecutive frames."""
    found = []
    first = 0
    for i in range(1, len(frames) + 1):
        if i < len(frames) and frames[i][0] == frames[i - 1][0] + 1:
            continue
        part = frames[first:i]
        first = i
        words = np.frombuffer(b"".join(f[2] for f in part), "<u4").astype(np.int64)
        numbers = np.repeat([f[0] for f in part], [len(f[2]) // 4 for f in part])
        found.append(
            Block(
                start=part[0][0] * FRAME,
                logic=np.frombuffer(b"".join(f[1] for f in part), np.uint8),
                ends=numbers.astype(np.int64) * FRAME + (words >> 24),
                raw=((words & 0xFFFFF) ^ 0x80000) - 0x80000,
                ranges=words >> 20 & 3,
                status=words >> 22 & 3,
            )
        )
    return found


def find_frame(data: bytes) -> tuple[int, int] | None:
    """Return position and number of the first complete frame. The next header must confirm it."""
    at = -1
    while (at := data.find(b"AH", at + 1)) >= 0:
        if len(data) < at + HEADER.size:
            return None
        _, kind, count, number = HEADER.unpack_from(data, at)
        following = at + HEADER.size + FRAME + 4 * count
        if kind != DATA or count > MAX_SAMPLES or len(data) < following + HEADER.size:
            continue
        magic, kind, _, after = HEADER.unpack_from(data, following)
        if magic == b"AH" and kind in (DATA, END) and after == number + 1:
            return at, number
    return None


class StreamParser:
    """Splits the stream into frames, and notices missing bytes.

    Frames have no checksum. But if bytes are missing, the next header is not where it should be, or its number is not
    the next one. So a frame counts only once the following header confirms it. Otherwise it is dropped.
    """

    def __init__(self, first: int = 0) -> None:
        """Start before this frame."""
        self._bytes = bytearray()
        self._at = 0  # of the next header
        self._held: tuple[int, int] | None = None  # position and samples of the frame that awaits confirmation
        self._next = first  # expected number
        self._good = first  # number after the last confirmed frame
        self._synced = True
        self.gaps: list[tuple[int, int]] = []  # missing slots: from, to
        self.changes: list[OutputChange] = []
        self.ended = False
        self.answer: dict[str, Any] | None = None  # what the device says after the end

    @property
    def slots(self) -> int:
        """Length of the recording so far."""
        return self._good * FRAME

    def feed(self, data: bytes) -> list[Frame]:
        """Add bytes. Return the frames that are complete and confirmed."""
        self._bytes += data
        found: list[Frame] = []
        while not self.ended and self._step(found):
            pass
        self._clean_up()
        return found

    def finish(self) -> list[Frame]:
        """Return the rest when no more bytes will come. A damaged last frame may hide the end behind it."""
        found: list[Frame] = []
        while not self.ended:
            if self._step(found):
                continue
            if not self._synced:
                break
            self._lose_sync()
        self._clean_up()
        return found

    def _clean_up(self) -> None:
        """Read the answer after the end, and forget the bytes that were used."""
        if self.ended and self.answer is None and (line := self._bytes.find(b"\n", self._at)) >= 0:
            try:
                self.answer = json.loads(self._bytes[self._at : line])
            except ValueError:
                self.answer = {"ok": False, "error": "the device's last answer is damaged"}
        keep = self._at if self._held is None else self._held[0]
        del self._bytes[:keep]
        self._at -= keep
        if self._held:
            self._held = (0, self._held[1])

    def _lose_sync(self) -> None:
        """Bytes are missing before this point. Look for the next header, also inside the unconfirmed frame."""
        self._at = self._held[0] + 1 if self._held else self._at + 1
        self._held = None
        self._synced = False

    def _step(self, found: list[Frame]) -> bool:
        """Handle one header. Return False if more bytes are needed."""
        if not self._synced and not self._search():
            return False
        if len(self._bytes) < self._at + HEADER.size:
            return False
        header = self._header(self._at)
        if header is None:
            self._lose_sync()
            return True
        kind, count, number = header
        if kind == OUTPUTS:
            states = tuple(STATES[count >> shift & 3] for shift in (0, 2, 4, 6))
            self.changes.append(OutputChange(number * SLOT, states))
            self._at += HEADER.size
            return True
        size = HEADER.size + (FRAME + 4 * count if kind == DATA else 0)
        if len(self._bytes) < self._at + size:
            return False
        if number == self._next and self._held:
            at, samples = self._held
            logic = at + HEADER.size
            end = logic + FRAME + 4 * samples
            found.append(
                (number - 1, bytes(self._bytes[logic : logic + FRAME]), bytes(self._bytes[logic + FRAME : end]))
            )
            self._good = number
        if number > self._good:  # frames are missing, or the held one was not confirmed
            self.gaps.append((self._good * FRAME, number * FRAME))
            self._good = number
        self._held = (self._at, count) if kind == DATA else None
        self._next = number + 1
        self._at += size
        self.ended = kind == END
        return True

    def _header(self, at: int) -> tuple[int, int, int] | None:
        """Read a header. Return None if it cannot be one."""
        magic, kind, count, number = HEADER.unpack_from(self._bytes, at)
        if magic != b"AH":
            return None
        if kind == OUTPUTS:
            possible = all(count >> shift & 3 < len(STATES) for shift in (0, 2, 4, 6))
            first, last = max(0, self._next - MAX_SAMPLES) * FRAME, (self._next + MAX_LOST) * FRAME
        else:
            possible = count <= (MAX_SAMPLES if kind == DATA else 0) and kind in (DATA, END)
            first, last = self._next, self._next + MAX_LOST
        return (kind, count, number) if possible and first <= number <= last else None

    def _search(self) -> bool:
        """Move to the next possible header."""
        while (at := self._bytes.find(b"AH", self._at)) >= 0:
            self._at = at
            if len(self._bytes) < at + HEADER.size:
                return False
            if self._header(at):
                self._synced = True
                return True
            self._at = at + 1
        self._at = max(self._at, len(self._bytes) - 1)  # the last byte may be an A
        return False
