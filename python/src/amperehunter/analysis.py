"""From samples to charge. This applies the three averaging rules in firmware/README.md.

Works on a recording in pieces, so that its length does not matter. The result does not depend on the pieces.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from .phases import Rule, classify
from .protocol import SLOT, UNUSABLE, VALID, WAKE_UP, Block, Info

Floats = npt.NDArray[np.float64]
Ints = npt.NDArray[np.int64]


@dataclass(frozen=True)
class Piece:
    """Finished slots, always whole samples. `amps` holds the average current of each slot."""

    start: int
    amps: Floats
    phase: Ints
    logic: npt.NDArray[np.uint8]
    sample_starts: Ints  # within this piece
    sample_amps: Floats  # as measured
    after_gap: bool

    @property
    def stop(self) -> int:
        """The first slot after this piece."""
        return self.start + len(self.amps)

    def between(self, start: int, stop: int) -> "Piece | None":
        """Return the part within these slots. Samples at its ends may be cut."""
        a, b = max(start, self.start) - self.start, min(stop, self.stop) - self.start
        if a >= b:
            return None
        if a == 0 and b == len(self.amps):
            return self
        first = int(np.searchsorted(self.sample_starts, a, "right")) - 1
        last = int(np.searchsorted(self.sample_starts, b))
        return Piece(
            start=self.start + a,
            amps=self.amps[a:b],
            phase=self.phase[a:b],
            logic=self.logic[a:b],
            sample_starts=np.maximum(self.sample_starts[first:last] - a, 0),
            sample_amps=self.sample_amps[first:last],
            after_gap=self.after_gap and a == 0,
        )


class Charge:
    """Turns blocks into pieces."""

    def __init__(self, info: Info, rules: tuple[Rule, ...] = ()) -> None:
        """Use these phases. Without any, everything is one phase."""
        self._info = info
        self._rules = rules
        self._mask = np.uint8(sum({1 << r.input for r in rules if r.input is not None}))
        self._unusable: list[tuple[Ints, Ints]] = []
        self._reset(-1)

    def _reset(self, position: int) -> None:
        self._next = position  # expected start of the next block
        self._base = -1  # first slot of the arrays below, or -1 before the first sample
        self._previous = 0  # end of the last sample
        self._extra = 0.0  # C, from wake-ups since the last valid sample
        self._first = True
        self._from = 0  # first possible phase change that has not been handled
        self._amps: Floats = np.empty(0)
        self._phase: Ints = np.empty(0, np.int64)
        self._logic: npt.NDArray[np.uint8] = np.empty(0, np.uint8)  # may be longer than the others
        self._edges: Ints = np.empty(0, np.int64)  # where valid samples end; the first is where they begin
        self._values: Floats = np.empty(0)  # as measured, one less than edges

    def unusable(self, start: int = 0, stop: int | None = None) -> int:
        """Count the slots with overload or bus errors, whose value is a guess."""
        return sum(int((np.clip(b, start, stop) - np.clip(a, start, stop)).sum()) for a, b in self._unusable)

    def run(self, source: Iterable[Block]) -> Iterator[Piece]:
        """Convert a whole recording."""
        for block in source:
            yield from self.feed(block)
        yield from self.finish()

    def feed(self, block: Block) -> Iterator[Piece]:
        """Add a block. Return what is finished."""
        if block.start != self._next:
            yield from self.finish()
            self._reset(block.start)
        self._next = block.stop
        ends, status = block.ends, block.status
        amps = self._info.amps(block.raw, block.ranges)
        self._logic = np.concatenate([self._logic, block.logic])
        if self._base < 0:
            if not len(ends):
                self._logic = self._logic[:0]
                return
            # The first sample began at an unknown time, so it only marks where the next one begins
            self._base = self._previous = int(ends[0])
            self._edges = ends[:1]
            self._logic = self._logic[self._base - block.stop :] if self._base < block.stop else self._logic[:0]
            ends, status, amps = ends[1:], status[1:], amps[1:]
        if len(ends):
            self._add(ends, status, amps)
            yield from self._take(self._handle_changes())

    def finish(self) -> Iterator[Piece]:
        """Return the rest. A gap or the end follows."""
        if self._base >= 0:
            yield from self._take(int(self._edges[-1]))
        self._base = self._next = -1

    def _add(self, ends: Ints, status: Ints, amps: Floats) -> None:
        lengths = np.diff(ends, prepend=self._previous)
        self._previous = int(ends[-1])
        if (bad := status == UNUSABLE).any():
            self._unusable.append((ends[bad] - lengths[bad], ends[bad]))
        # Samples that are not valid get the value of the next valid one. A wake-up adds what C1 supplied
        extra = np.concatenate([[0.0], np.cumsum(status == WAKE_UP) * self._info.wake_charge]) + self._extra
        valid = np.flatnonzero(status == VALID)
        if not len(valid):
            self._extra = extra[-1]
            return
        lengths = np.diff(ends[valid], prepend=self._edges[-1])
        added = np.diff(extra[valid], prepend=0.0)
        self._extra = extra[-1] - extra[valid[-1]]
        measured = np.repeat(amps[valid], lengths)
        known = len(self._amps)
        logic = self._logic[known : known + len(measured)]
        self._amps = np.concatenate([self._amps, np.repeat(amps[valid] + added / (lengths * SLOT), lengths)])
        self._phase = np.concatenate([self._phase, classify(self._rules, logic, measured)])
        self._edges = np.concatenate([self._edges, ends[valid]])
        self._values = np.concatenate([self._values, amps[valid]])

    def _handle_changes(self) -> int:
        """Split the samples in which a logic input ends a phase. Return the slot up to which all is final.

        One sample at the end of a burst can hold more charge than a second of sleep. So the phase with the lower
        current gets the value of its neighbouring sample, and the other phase the rest.
        """
        amps, phase, edges, base = self._amps, self._phase, self._edges, self._base
        logic = self._logic[: len(phase)] & self._mask
        begin = max(self._from - base, 1)
        changed = (phase[begin:] != phase[begin - 1 : -1]) & (logic[begin:] != logic[begin - 1 : -1])
        changes = np.flatnonzero(changed) + begin + base
        # Times are exact to about one slot, so the split spans samples that end at least two slots away
        before = np.searchsorted(edges, changes - 2, "right") - 1
        after = np.searchsorted(edges, changes + 2)
        pending = int(edges[-1])
        for change, b, a in zip(changes.tolist(), before.tolist(), after.tolist(), strict=True):
            if a >= len(edges) - 1:
                pending = change
                break
            if b < 1:
                continue
            start, middle, stop = int(edges[b]) - base, change - base, int(edges[a]) - base
            low, high = amps[start - 1], amps[stop]
            total = amps[start:stop].sum()
            if low < high:
                amps[start:middle] = low
                amps[middle:stop] = (total - low * (middle - start)) / (stop - middle)
            else:
                amps[middle:stop] = high
                amps[start:middle] = (total - high * (stop - middle)) / (middle - start)
        self._from = pending
        # A later split may change samples back to the one before `pending`, and needs one more
        return int(edges[max(0, int(np.searchsorted(edges, pending - 2, "right")) - 2)])

    def _take(self, stop: int) -> Iterator[Piece]:
        count = stop - self._base
        if count <= 0:
            return
        samples = int(np.searchsorted(self._edges, stop))
        yield Piece(
            start=self._base,
            amps=self._amps[:count].copy(),
            phase=self._phase[:count].copy(),
            logic=self._logic[:count].copy(),
            sample_starts=self._edges[:samples] - self._base,
            sample_amps=self._values[:samples].copy(),
            after_gap=self._first,
        )
        self._first = False
        # One sample stays before the first possible split, whose rule needs to know that it is not at the start
        self._amps = self._amps[count:]
        self._phase = self._phase[count:]
        self._logic = self._logic[count:]
        self._edges = self._edges[samples:]
        self._values = self._values[samples:]
        self._base = stop
