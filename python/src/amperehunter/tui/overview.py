"""A recording at any zoom level, in little memory, and also while it grows."""

import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, NamedTuple

import numpy as np
import numpy.typing as npt

from amperehunter.analysis import Charge, Piece
from amperehunter.protocol import SLOT, OutputChange, StreamParser
from amperehunter.recording import MARGIN, Recording

STEP = 100  # slots, 1 ms
COARSE = 50  # steps
ZOOMS = (
    10,
    20,
    50,
    100,
    200,
    500,
    1000,
    2000,
    *(n * COARSE * STEP for n in (1, 2, 4, 10, 20, 40, 100, 200, 400, 1000)),
)  # slots per dot

Table = npt.NDArray[np.void]


def _columns(**kinds: str) -> np.dtype[np.void]:
    result: Any = np.dtype(list(kinds.items()))
    return result


# 12 bytes for 1 ms: 43 MB per hour
FINE = _columns(total="f4", count="u1", peak="f4", high="u1", low="u1", last="u1")
WIDE = _columns(total="f8", count="i8", peak="f8", high="u1", low="u1", last="u1", least="f8", most="f8")


def _table(length: int, columns: np.dtype[np.void]) -> Table:
    return np.zeros(length, columns)


class Dots(NamedTuple):
    """Equal steps of time. Steps without data have a count of 0."""

    count: npt.NDArray[np.int64]  # slots with data
    total: npt.NDArray[np.float64]  # A x slots
    least: npt.NDArray[np.float64]  # A, lowest and highest average of 1 ms, so that noise does not hide the current
    most: npt.NDArray[np.float64]
    peak: npt.NDArray[np.float64]  # A, highest sample
    high: npt.NDArray[np.uint8]  # inputs that were high at any time
    low: npt.NDArray[np.uint8]  # inputs that were low at any time
    last: npt.NDArray[np.uint8]  # inputs at the end


class Steps:
    """Adds up pieces in steps of equal length."""

    def __init__(self, step: int = STEP, origin: int = 0) -> None:
        """Start at slot `origin`, a multiple of `step`."""
        self.step = step
        self.origin = origin
        self.length = 0  # steps
        self._steps = _table(1024, FINE)

    def add(self, piece: Piece) -> tuple[int, int]:
        """Add a piece. Return the first and last step that changed."""
        number = (np.arange(piece.start, piece.stop) - self.origin) // self.step
        starts = np.flatnonzero(np.diff(number, prepend=-1))
        first, stop = int(number[0]), int(number[-1]) + 1
        if stop > len(self._steps):
            larger = _table(max(stop, 2 * len(self._steps)), FINE)
            larger[: self.length] = self._steps[: self.length]
            self._steps = larger
        part = self._steps[first:stop]
        samples = np.repeat(piece.sample_amps, np.diff(piece.sample_starts, append=len(number)))
        ends = np.append(starts[1:], len(number))
        new = part["count"] == 0
        peaks = np.maximum.reduceat(samples, starts)
        part["peak"] = np.where(new, peaks, np.maximum(part["peak"], peaks))
        part["total"] += np.add.reduceat(piece.amps, starts)
        part["high"] |= np.bitwise_or.reduceat(piece.logic, starts)
        part["low"] |= ~np.bitwise_and.reduceat(piece.logic, starts)
        part["last"] = piece.logic[ends - 1]
        part["count"] += (ends - starts).astype(np.uint8)
        self.length = max(self.length, stop)
        return first, stop - 1

    def read(self, first: int, stop: int) -> Table:
        """Return these steps. Those outside the recording are empty."""
        result = _table(stop - first, FINE)
        a, b = max(first, 0), min(stop, self.length)
        if a < b:
            result[a - first : b - first] = self._steps[a:b]
        return result


def _group(steps: Table, size: int) -> Dots:
    """Combine every `size` steps."""
    table = steps.reshape(-1, size)
    count = table["count"].astype(np.int64)
    empty = count == 0
    starts = np.arange(0, len(steps), size)
    if "least" in (steps.dtype.names or ()):
        least, most = table["least"], table["most"]
    else:
        least = most = table["total"] / np.maximum(count, 1)
    known = np.where(empty, 0, np.arange(1, size + 1)).max(axis=1)  # last step with data
    return Dots(
        count=count.sum(axis=1),
        total=table["total"].sum(axis=1, dtype=np.float64),
        least=np.where(empty, np.inf, least).min(axis=1),
        most=np.where(empty, -np.inf, most).max(axis=1),
        peak=np.where(empty, -np.inf, table["peak"]).max(axis=1),
        high=np.bitwise_or.reduceat(steps["high"], starts),
        low=np.bitwise_or.reduceat(steps["low"], starts),
        last=table["last"][np.arange(len(table)), np.maximum(known - 1, 0)],
    )


class Overview:
    """All of a recording in steps of 1 ms, and once more in steps of 50 ms for long windows."""

    def __init__(self) -> None:
        """Start empty."""
        self.fine = Steps()
        self.used = 0  # inputs that were high at any time
        self._wide = _table(1024, WIDE)
        self._wide_length = 0

    def add(self, piece: Piece) -> None:
        """Add a piece."""
        first, last = (n // COARSE for n in self.fine.add(piece))
        if last >= len(self._wide):
            larger = _table(max(last + 1, 2 * len(self._wide)), WIDE)
            larger[: self._wide_length] = self._wide[: self._wide_length]
            self._wide = larger
        self.used |= int(np.bitwise_or.reduceat(piece.logic, [0])[0])
        dots = _group(self.fine.read(first * COARSE, (last + 1) * COARSE), COARSE)
        for name in WIDE.names or ():
            self._wide[name][first : last + 1] = getattr(dots, name)
        self._wide_length = max(self._wide_length, last + 1)

    def dots(self, start: int, size: int, count: int) -> Dots:
        """Return `count` steps of `size` slots. `start` and `size` must be multiples of 1 ms."""
        coarse = COARSE * STEP
        if size % coarse or start % coarse:
            return _group(self.fine.read(start // STEP, start // STEP + count * size // STEP), size // STEP)
        first, stop = start // coarse, start // coarse + count * size // coarse
        steps = _table(stop - first, WIDE)
        a, b = max(first, 0), min(stop, self._wide_length)
        if a < b:
            steps[a - first : b - first] = self._wide[a:b]
        return _group(steps, size // coarse)


@dataclass(frozen=True)
class Pulse:
    """The time an input stays at one level. Slots; None if the recording does not contain it."""

    high: bool
    start: int | None
    stop: int | None
    period: int | None = None
    on: int | None = None  # high time within the period


@dataclass
class View:
    """A recording that is being read in the background, also while it is written."""

    recording: Recording
    live: bool = False  # the file still grows
    overview: Overview = field(default_factory=Overview)
    parser: StreamParser = field(default_factory=StreamParser)
    error: Exception | None = None

    def __post_init__(self) -> None:
        """Start reading."""
        self._closed = threading.Event()
        self._finished = threading.Event()
        self._thread = threading.Thread(target=self._follow, name="amperehunter view", daemon=True)
        self._thread.start()

    @property
    def length(self) -> int:
        """Slots so far."""
        return self.overview.fine.length * STEP

    @property
    def loaded(self) -> bool:
        """Everything has been read."""
        return self._finished.is_set()

    @property
    def lost(self) -> int:
        """Missing slots."""
        return sum(b - a for a, b in self.parser.gaps)

    @property
    def outputs(self) -> list[OutputChange]:
        """The outputs at the start, and every change."""
        return [OutputChange(0.0, self.recording.info.outputs), *self.parser.changes]

    def end(self) -> None:
        """Take note that the file is complete."""
        self.live = False

    def close(self) -> None:
        """Stop reading."""
        self._closed.set()
        self._thread.join()

    def _wait(self) -> bool:
        """Return True if more data may follow."""
        live = self.live  # before the wait, so that the last bytes are read
        return not self._closed.wait(0.05 if live else 0) and live

    def _follow(self) -> None:
        try:
            for piece in Charge(self.recording.info).run(self.recording.follow(self.parser, self._wait)):
                if self._closed.is_set():
                    return
                self.overview.add(piece)
        except Exception as error:  # noqa: BLE001
            self.error = error
        finally:
            self._finished.set()

    # --- Details from the file ---

    def dots(self, start: int, size: int, count: int) -> Dots:
        """Return `count` steps of `size` slots, one of ZOOMS. `start` is a multiple of `size`."""
        if size >= STEP:
            return self.overview.dots(start, size, count)
        steps = Steps(size, start)
        for piece in self._pieces(start, start + size * count):
            steps.add(piece)
        return _group(steps.read(0, count), 1)

    def _pieces(self, start: int, stop: int) -> Iterator[Piece]:
        start = max(start, 0)
        source = self.recording.blocks_between(max(0, start - MARGIN), stop + MARGIN)
        for piece in Charge(self.recording.info).run(source):
            if part := piece.between(start, stop):
                yield part

    def edge(self, number: int, slot: int, *, forward: bool) -> int | None:
        """Return the first slot after an edge of this input: the next one after `slot`, or the last one up to it."""
        steps, bit = self.overview.fine.read(0, self.overview.fine.length), 1 << number
        known = steps["count"] > 0
        change = np.zeros(len(steps), bool)
        change[1:] = (steps["last"][1:] ^ steps["last"][:-1]) & bit != 0
        change |= steps["high"] & steps["low"] & bit != 0
        here = min(max(slot // STEP, 0), len(steps) - 1)
        if not len(steps) or not known[here]:
            return None
        if forward:
            gaps = np.flatnonzero(~known[here:])
            candidates = here + np.flatnonzero(change[here : here + gaps[0] if len(gaps) else None])
        else:
            gaps = np.flatnonzero(~known[: here + 1])
            begin = int(gaps[-1]) + 1 if len(gaps) else 0
            candidates = begin + np.flatnonzero(change[begin : here + 1])[::-1]
        for step in candidates[:3].tolist():
            edges = self._edges(bit, step * STEP, (step + 1) * STEP)
            edges = edges[edges > slot] if forward else edges[edges <= slot]
            if len(edges):
                return int(edges[0] if forward else edges[-1])
        return None

    def _edges(self, bit: int, start: int, stop: int) -> npt.NDArray[np.int64]:
        """Return the edges of an input within these slots."""
        found = [np.empty(0, np.int64)]
        for block in self.recording.blocks_between(max(0, start - 1), stop):
            level = block.logic & bit
            edges = np.flatnonzero(level[1:] != level[:-1]) + 1 + block.start
            found.append(edges[(edges >= start) & (edges < stop)])
        return np.concatenate(found)

    def pulse(self, number: int, slot: int) -> Pulse | None:
        """Describe the pulse, or the pause between two, at this slot."""
        if not 0 <= slot < self.length:
            return None
        level = None
        for block in self.recording.blocks_between(slot, slot + 1):
            if block.start <= slot < block.stop:
                level = bool(block.logic[slot - block.start] >> number & 1)
        if level is None:
            return None
        start, stop = self.edge(number, slot, forward=False), self.edge(number, slot, forward=True)
        if start is None or stop is None:
            return Pulse(level, start, stop)
        after = self.edge(number, stop, forward=True)
        if after is not None:
            return Pulse(level, start, stop, after - start, stop - start if level else after - stop)
        middle = self.edge(number, start - 1, forward=False)
        before = None if middle is None else self.edge(number, middle - 1, forward=False)
        if middle is None or before is None:
            return Pulse(level, start, stop)
        return Pulse(level, start, stop, start - before, middle - before if level else start - middle)


def seconds(slots: int) -> float:
    """Convert slots."""
    return slots * SLOT
