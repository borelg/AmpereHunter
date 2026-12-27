"""Charge, average and peak for each phase."""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from .analysis import Piece
from .phases import OTHER, TOTAL
from .protocol import SLOT
from .units import quantity, text

UNITS = {"charge": "C", "energy": "J", "average": "A", "peak": "A", "time": "s"}


@dataclass(frozen=True)
class Phase:
    """One line of a report, in A, C, J and s."""

    name: str
    count: int  # how often it occurred
    time: float  # all occurrences together
    average: float
    peak: float
    charge: float
    energy: float  # at the supply voltage measured at the start
    share: float  # of the total charge, 0 to 1

    @property
    def average_time(self) -> float:
        """Time per occurrence."""
        return self.time / self.count if self.count else 0.0


@dataclass(frozen=True)
class Violation:
    """A limit that was exceeded. `value` is None if the phase did not occur at all."""

    phase: str
    quantity: str
    value: float | None
    limit: float

    def __str__(self) -> str:
        """Return a sentence."""
        unit = UNITS[self.quantity]
        if self.value is None:
            return f"{self.phase} did not occur"
        return f"{self.phase}: {self.quantity} {text(self.value, unit)}, limit {text(self.limit, unit)}"


@dataclass(frozen=True)
class Report:
    """The phases of a recording. `report["radio"].charge` is the charge of one phase in C."""

    phases: tuple[Phase, ...]
    total: Phase
    supply: float  # V, at the start
    lost_time: float  # s, missing data
    unusable_time: float  # s, overload or sensor errors. The current was at least as high as shown
    warnings: tuple[str, ...]

    def __getitem__(self, name: str) -> Phase:
        """Return the phase of this name."""
        for phase in (*self.phases, self.total):
            if phase.name == name:
                return phase
        raise KeyError(name)

    def __iter__(self) -> Iterator[Phase]:
        """Go through all phases, without the total."""
        return iter(self.phases)

    def check(self, limits: Mapping[str, Mapping[str, str | float]]) -> list[Violation]:
        """Compare with limits such as {"radio": {"charge": "4 mC"}}. An empty list means that all are met.

        A phase that did not occur is a violation: a loose wire must not pass a test.
        """
        found = []
        for name, wanted in check_limits(limits, [p.name for p in self.phases]).items():
            phase = self[name]
            for what, limit in wanted.items():
                missing = phase.count == 0 and name not in (OTHER, TOTAL)
                value = getattr(phase, what)
                if missing or value > limit:
                    found.append(Violation(name, what, None if missing else value, limit))
        return found

    def to_dict(self) -> dict[str, Any]:
        """Return everything as plain values, for example for JSON."""
        return asdict(self)

    def __str__(self) -> str:
        """Return a table."""
        rows = [("Phase", "Count", "Avg time", "Average", "Peak", "Charge", "Share")]
        rows += [
            (
                p.name,
                str(p.count),
                text(p.average_time, "s"),
                text(p.average, "A"),
                text(p.peak, "A"),
                text(p.charge, "C"),
                f"{100 * p.share:.1f} %",
            )
            for p in (*self.phases, self.total)
        ]
        widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
        lines = [
            "  ".join([row[0].ljust(widths[0]), *(c.rjust(w) for c, w in zip(row[1:], widths[1:], strict=True))])
            for row in rows
        ]
        return "\n".join([*lines, *(f"Warning: {w}" for w in self.warnings)])


def check_limits(limits: Mapping[str, Mapping[str, Any]], phases: Iterable[str]) -> dict[str, dict[str, float]]:
    """Convert limits to basic units. A name that does not exist is an error, because its limit would never apply."""
    known = {*phases, OTHER, TOTAL}
    result = {}
    for name, wanted in limits.items():
        if name not in known:
            raise ValueError(f"there is a limit for {name}, but no phase of that name")
        if not isinstance(wanted, Mapping) or not wanted or set(wanted) - set(UNITS):
            raise ValueError(f"limit for {name}: use one or more of {', '.join(UNITS)}")
        result[name] = {what: quantity(value, UNITS[what]) for what, value in wanted.items()}
    return result


class Totals:
    """Adds up pieces."""

    def __init__(self, names: list[str]) -> None:
        """Use these names, in the order of the phase numbers."""
        self._names = names
        self._slots = np.zeros(len(names))
        self._sums = np.zeros(len(names))
        self._peaks = np.full(len(names), -np.inf)
        self._counts = np.zeros(len(names), np.int64)
        self._highest = -np.inf
        self._last = -1
        self._held: float | None = None  # last sample

    def add(self, piece: Piece) -> None:
        """Add one piece."""
        phase, n = piece.phase, len(self._names)
        self._slots += np.bincount(phase, minlength=n)
        self._sums += np.bincount(phase, weights=piece.amps, minlength=n)
        changes = np.flatnonzero(phase[1:] != phase[:-1]) + 1
        if phase[0] != self._last:
            changes = np.insert(changes, 0, 0)
        elif self._held is not None and phase[min(1, len(phase) - 1)] == self._last:
            self._peaks[self._last] = max(self._peaks[self._last], self._held)
        self._counts += np.bincount(phase[changes], minlength=n)
        self._last = int(phase[-1])
        # A sample ends up to one slot later than its time says, and an input reads up to one slot late. So a sample
        # next to a change of phase may contain some of the other phase. The peak comes from the samples in between
        starts = piece.sample_starts
        stops = np.append(starts[1:], len(phase))
        within = np.searchsorted(changes, starts, "left") == np.searchsorted(changes, stops + 1, "right")
        self._held = float(piece.sample_amps[-1]) if within[-1] else None  # depends on the next piece
        within[-1] = False
        np.maximum.at(self._peaks, phase[starts[within]], piece.sample_amps[within])
        self._highest = max(self._highest, float(np.max(piece.sample_amps)))

    def report(self, supply: float, lost: int, unusable: int, warnings: list[str]) -> Report:
        """Return the result."""
        if self._held is not None:
            self._peaks[self._last] = max(self._peaks[self._last], self._held)
            self._held = None
        all_slots, everything = self._slots.sum(), self._sums.sum()

        def line(name: str, slots: float, amps: float, peak: float, count: int) -> Phase:
            average = amps / slots if slots else 0.0
            return Phase(
                name=name,
                count=count,
                time=float(slots * SLOT),
                average=float(average),
                peak=float(max(peak, average)) if slots else 0.0,
                charge=float(amps * SLOT),
                energy=float(amps * SLOT * supply),
                share=float(amps / everything) if everything else 0.0,
            )

        phases = [
            line(name, self._slots[i], self._sums[i], self._peaks[i], int(self._counts[i]))
            for i, name in enumerate(self._names)
        ]
        total = line(TOTAL, all_slots, everything, self._highest, int(all_slots > 0))
        return Report(tuple(phases), total, supply, lost * SLOT, unusable * SLOT, tuple(warnings))
