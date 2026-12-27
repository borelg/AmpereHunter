"""The calibration procedure, for the command line and the terminal interface."""

from .units import quantity

RESISTORS = {"fine": "22 kohm", "medium": "330 ohm", "high": "10 ohm, 5 W"}  # as in the bench test
UNPLUG = "Unplug the target, but keep the supply connected."
MEASURE_OHMS = "Measure the resistor before you connect it. Resistance, such as 330 or 22.05k:"
MEASURE_VOLTS = "Connect it in place of the target, and measure the voltage across it, such as 3.28:"
REMOVE = "Remove the multimeter, because it draws current too."
HOT = "It gets hot: do not touch it, and unplug it soon after the measurement."


def measured(answer: str, unit: str) -> float:
    """Convert "22.05 kohm", "22.05k" or "22050" to the unit "ohm" or "V"."""
    for name in ("\u03a9", "\u2126"):  # both characters look like the ohm sign
        answer = answer.replace(name, "ohm")
    value = quantity(answer if answer.endswith(unit) else answer + unit, unit)
    if value <= 0:
        raise ValueError(f"{answer} is not possible here")
    return value
