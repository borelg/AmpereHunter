"""Recordings on disk: one line of JSON, then the data exactly as the device sent it."""

import json
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any, NamedTuple, Self, TextIO

import numpy as np
import numpy.typing as npt

from .analysis import Charge, Piece
from .errors import LostDataError, RecordingError
from .phases import INPUTS, OTHER, rules
from .protocol import SLOT, VALID, Block, Info, OutputChange, StreamParser, blocks
from .report import Report, Totals
from .units import quantity

FORMAT = "amperehunter"
FORMAT_VERSION = 1
CHUNK = 1 << 20  # bytes, about 7 s
MAX_LINE = 100_000


class Samples(NamedTuple):
    """Current samples: when each one ended (s), and its value (A)."""

    time: npt.NDArray[np.float64]
    current: npt.NDArray[np.float64]


class Trace(NamedTuple):
    """Equal steps of time. Steps in which data is missing are left out."""

    time: npt.NDArray[np.float64]  # s, start of each step
    average: npt.NDArray[np.float64]  # A
    minimum: npt.NDArray[np.float64]  # A, lowest and highest sample
    maximum: npt.NDArray[np.float64]
    inputs: npt.NDArray[np.uint8]  # inputs that were high at any time in the step, input 0 in bit 0


class Recording:
    """A recording. It can be read while it is still being written, and is never loaded as a whole."""

    def __init__(self, path: str | Path) -> None:
        """Open a file."""
        self.path = Path(path)
        try:
            with self.path.open("rb") as file:
                first, second = file.readline(MAX_LINE), file.readline(MAX_LINE)
                self._data = file.tell()
        except OSError as error:
            raise RecordingError(f"cannot open {self.path}: {error.strerror}") from error
        try:
            about = json.loads(first)
            if about["format"] != FORMAT:
                raise ValueError("another format")  # noqa: TRY301
            version = about["version"]
            answer = json.loads(second)
            self.created: str = about["created"]
            self._phases = rules(about["phases"])
        except (ValueError, KeyError, TypeError) as error:
            raise RecordingError(f"{self.path} is not a recording of Ampere Hunter") from error
        if version != FORMAT_VERSION:
            raise RecordingError(f"{self.path} was written by a newer version of this software")
        self.info = Info.from_answer(answer)

    def __repr__(self) -> str:
        """Name the file."""
        return f"Recording({str(self.path)!r})"

    def _read(self, parser: StreamParser) -> Iterator[Block]:
        with self.path.open("rb") as file:
            file.seek(self._data)
            while not parser.ended and (data := file.read(CHUNK)):
                yield from blocks(parser.feed(data))
        yield from blocks(parser.finish())

    def _scan(self) -> StreamParser:
        parser = StreamParser()
        for _ in self._read(parser):
            pass
        return parser

    def blocks(self) -> Iterator[Block]:
        """Return the raw data in pieces without gaps."""
        return self._read(StreamParser())

    @property
    def duration(self) -> float:
        """Length in s."""
        return self._scan().slots * SLOT

    @property
    def lost_time(self) -> float:
        """How much data is missing, in s."""
        return _lost(self._scan()) * SLOT

    @property
    def complete(self) -> bool:
        """False if the recording was interrupted, so that its end is missing."""
        return self._scan().ended

    @property
    def output_changes(self) -> list[OutputChange]:
        """The outputs at the start, and every change."""
        return [OutputChange(0.0, self.info.outputs), *self._scan().changes]

    def phases(
        self, phases: Mapping[str, Any] | None = None, /, *, accept_lost_data: bool = False, **more: Any
    ) -> Report:
        """Report time, average, peak and charge of each phase.

        Phases are inputs, as in `phases(radio=0, sensor=1)`, or currents, as in `phases(active={"above": "5 mA"})`.
        The first one that fits wins. Everything else is "other". Without arguments, use the phases that were given
        when recording.
        """
        given = {**(phases or {}), **more}
        found = rules(given) if given else self._phases
        parser, charge = StreamParser(), Charge(self.info, found)
        totals = Totals([*(r.name for r in found), OTHER])
        for piece in charge.run(self._read(parser)):
            totals.add(piece)
        lost = _lost(parser)
        if lost and not accept_lost_data:
            raise LostDataError(
                f"{lost * SLOT * 1e3:.0f} ms of data are missing, so the report would be wrong. Record again, "
                "without a USB hub and with fewer programs running. To see a report anyway, accept lost data."
            )
        warnings = []
        if lost:
            warnings.append(f"{lost * SLOT * 1e3:.0f} ms of data are missing")
        if charge.unusable:
            warnings.append(
                f"for {charge.unusable * SLOT * 1e3:.1f} ms the current was too high to measure, or the sensor "
                "failed. The true charge may be higher"
            )
        if not parser.ended:
            warnings.append("the recording was interrupted")
        return totals.report(self.info.supply, lost, charge.unusable, warnings)

    def samples(self) -> Samples:
        """Return all valid samples. One hour takes 700 MB of memory: see trace() for less."""
        times, currents = [np.empty(0)], [np.empty(0)]
        for block in self.blocks():
            valid = block.status == VALID
            times.append(block.ends[valid] * SLOT)
            currents.append(self.info.amps(block.raw[valid], block.ranges[valid]))
        return Samples(np.concatenate(times), np.concatenate(currents))

    def trace(self, every: str | float) -> Trace:
        """Return average, lowest and highest current for each step of time, such as "1 ms"."""
        parts = [_empty_trace(), *self._trace(_step(every))]
        return Trace(*(np.concatenate(column) for column in zip(*parts, strict=True)))

    def _trace(self, step: int) -> Iterator[Trace]:
        held: _Steps | None = None  # the last step, which may go on in the next piece
        for piece in Charge(self.info).run(self.blocks()):
            steps = _Steps.of(piece, step)
            if held and held.number[0] == steps.number[0]:
                steps.join(held)
            elif held:
                yield held.trace(step)
            yield steps.part(slice(-1)).trace(step)
            held = steps.part(slice(-1, None))
        if held:
            yield held.trace(step)

    def to_csv(self, path: str | Path | TextIO, every: str | float | None = None) -> None:
        """Write a table: every valid sample, or one line for each step of time, such as "1 ms".

        With steps, an input counts as high if it was high at any time in the step.
        """
        step = None if every is None else _step(every)
        if isinstance(path, (str, Path)):
            with Path(path).open("w", newline="", encoding="utf-8") as file:
                self._to_csv(file, step)
        else:
            self._to_csv(path, step)

    def _to_csv(self, file: TextIO, step: int | None) -> None:
        columns = ["current_a"] if step is None else ["average_a", "minimum_a", "maximum_a"]
        file.write(",".join(["time_s", *columns, *(f"input{i}" for i in range(INPUTS))]) + "\r\n")
        if step is None:
            for block in self.blocks():
                valid = block.status == VALID
                ends = block.ends[valid]
                current = self.info.amps(block.raw[valid], block.ranges[valid])
                _write(file, ends, [current], block.logic[ends - block.start])
            return
        for part in self._trace(step):
            slots = np.rint(part.time / SLOT).astype(np.int64)
            _write(file, slots, [part.average, part.minimum, part.maximum], part.inputs)


def _lost(parser: StreamParser) -> int:
    return sum(stop - start for start, stop in parser.gaps)


def _step(every: str | float) -> int:
    seconds = quantity(every, "s")
    step = round(seconds / SLOT)
    if step < 10 or abs(step * SLOT - seconds) > 1e-9 * max(1.0, seconds):  # noqa: PLR2004
        raise ValueError("the step must be at least 0.1 ms, and a multiple of 0.01 ms")
    return step


class _Steps(NamedTuple):
    number: npt.NDArray[np.int64]
    total: npt.NDArray[np.float64]
    slots: npt.NDArray[np.int64]
    minimum: npt.NDArray[np.float64]
    maximum: npt.NDArray[np.float64]
    inputs: npt.NDArray[np.uint8]

    @classmethod
    def of(cls, piece: Piece, step: int) -> Self:
        number = np.arange(piece.start, piece.stop) // step
        starts = np.flatnonzero(np.diff(number, prepend=-1))
        samples = np.repeat(piece.sample_amps, np.diff(piece.sample_starts, append=len(number)))
        return cls(
            number[starts],
            np.add.reduceat(piece.amps, starts),
            np.diff(starts, append=len(number)),
            np.minimum.reduceat(samples, starts),
            np.maximum.reduceat(samples, starts),
            np.bitwise_or.reduceat(piece.logic, starts),
        )

    def part(self, which: slice) -> Self:
        return self._make(column[which] for column in self)

    def join(self, held: Self) -> None:
        """Add the beginning of the first step."""
        self.total[0] += held.total[0]
        self.slots[0] += held.slots[0]
        self.minimum[0] = min(self.minimum[0], held.minimum[0])
        self.maximum[0] = max(self.maximum[0], held.maximum[0])
        self.inputs[0] |= held.inputs[0]

    def trace(self, step: int) -> Trace:
        return Trace(
            (self.number * step * SLOT).astype(np.float64),
            self.total / self.slots,
            self.minimum,
            self.maximum,
            self.inputs,
        )


def _empty_trace() -> Trace:
    empty = np.empty(0)
    return Trace(empty, empty, empty, empty, np.empty(0, np.uint8))


def _write(
    file: TextIO, slots: npt.NDArray[np.int64], columns: list[npt.NDArray[np.float64]], logic: npt.NDArray[np.uint8]
) -> None:
    levels = [",".join(str(value >> i & 1) for i in range(INPUTS)) for value in range(1 << INPUTS)]
    form = "%d.%05d," + "%.6g," * len(columns) + "%s\r\n"
    whole, part = np.divmod(slots, round(1 / SLOT))
    rows = zip(whole.tolist(), part.tolist(), *(c.tolist() for c in columns), logic.tolist(), strict=True)
    file.write("".join([form % (*row[:-1], levels[row[-1]]) for row in rows]))
