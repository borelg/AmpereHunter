"""Names for parts of a recording, by logic input or by current."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt

from .units import quantity

OTHER, TOTAL = "other", "total"
INPUTS = 8


@dataclass(frozen=True)
class Rule:
    """A phase lasts while a logic input is high, or while the current is above a value."""

    name: str
    input: int | None = None
    above: float | None = None  # A


def rules(phases: Mapping[str, Any]) -> tuple[Rule, ...]:
    """Check phases such as {"radio": 0, "sensor": {"input": 1}, "active": {"above": "5 mA"}}."""
    found = []
    for name, value in phases.items():
        if not isinstance(name, str) or not name.strip() or name in (OTHER, TOTAL):
            raise ValueError(f"{name!r} cannot be the name of a phase")
        settings = value if isinstance(value, Mapping) else {"input": value}
        if len(settings) != 1 or next(iter(settings)) not in ("input", "above"):
            raise ValueError(f"phase {name}: use either input = 0 to 7, or above = a current")
        if "above" in settings:
            above = quantity(settings["above"], "A")
            if above <= 0:
                raise ValueError(f"phase {name}: the current must be positive")
            found.append(Rule(name, above=above))
        else:
            number = settings["input"]
            if isinstance(number, bool) or not isinstance(number, int) or not 0 <= number < INPUTS:
                raise ValueError(f"phase {name}: the input must be a number from 0 to 7, not {number!r}")
            found.append(Rule(name, input=number))
    return tuple(found)


def as_mapping(found: tuple[Rule, ...]) -> dict[str, dict[str, float]]:
    """Return the opposite of rules(), for files."""
    return {r.name: {"input": r.input} if r.input is not None else {"above": r.above or 0.0} for r in found}


def classify(
    found: tuple[Rule, ...], logic: npt.NDArray[np.uint8], amps: npt.NDArray[np.float64]
) -> npt.NDArray[np.int64]:
    """Return the number of the phase for each slot. The first rule that fits wins; no fit gives len(found)."""
    result = np.full(len(logic), len(found), np.int64)
    for i, rule in reversed(list(enumerate(found))):
        fits = (logic >> rule.input & 1).astype(bool) if rule.input is not None else amps > (rule.above or 0.0)
        result[fits] = i
    return result
