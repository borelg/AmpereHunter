"""Quantities as text, such as "10 uA". Everywhere else, values are in A, C, V, J and s."""

import math
import re

PREFIXES = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "\u00b5": 1e-6, "\u03bc": 1e-6, "m": 1e-3, "": 1.0, "k": 1e3}
TIMES = {"min": 60.0, "h": 3600.0}
SHOWN = ((1.0, ""), (1e-3, "m"), (1e-6, "\u00b5"), (1e-9, "n"))


def quantity(value: str | float, unit: str) -> float:
    """Convert "4 mC" (with unit "C") or a plain number in the basic unit. A text needs its unit."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise ValueError(f"expected a value such as '10 m{unit}', not {value!r}")  # noqa: TRY004
    if isinstance(value, str):
        match = re.fullmatch(r"\s*([0-9.]+(?:[eE][+-]?[0-9]+)?)\s*(\D+?)\s*", value)
        factor = None
        if match:
            word = match[2]
            if unit == "s" and word in TIMES:
                factor = TIMES[word]
            elif word.endswith(unit):
                factor = PREFIXES.get(word.removesuffix(unit))
        if not match or factor is None:
            raise ValueError(f"expected a value such as '10 m{unit}', not {value!r}")
        try:
            value = float(match[1]) * factor
        except ValueError:
            raise ValueError(f"{match[1]!r} is not a number") from None
    if not math.isfinite(value):
        raise ValueError(f"{value!r} is not a finite number")
    return float(value)


def text(value: float, unit: str) -> str:
    """Show a value with three digits and a prefix: 8.05e-6 A becomes "8.05 µA"."""
    size = abs(value)
    if size == 0:
        return f"0 {unit}"
    # 0.9996 rounds to 1.00, so compare the rounded value
    factor, prefix = next((s for s in SHOWN if float(f"{size:.3g}") >= s[0]), SHOWN[-1])
    number = float(f"{value / factor:.3g}")
    digits = max(0, 2 - math.floor(math.log10(abs(number)))) if number else 0
    return f"{number:.{min(digits, 3)}f} {prefix}{unit}"
