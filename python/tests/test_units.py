import pytest

from amperehunter.units import quantity, text


@pytest.mark.parametrize(
    ("value", "unit", "expected"),
    [("10 uA", "A", 1e-5), ("10µA", "A", 1e-5), ("10 \u03bcA", "A", 1e-5), ("4 mC", "C", 4e-3), ("1.5e2 nA", "A", 1.5e-7),
     ("60s", "s", 60), ("10 min", "s", 600), ("1 h", "s", 3600), ("5 ms", "s", 5e-3), (2, "s", 2), (0.5, "A", 0.5)],
)  # fmt: skip
def test_quantity(value, unit, expected):
    assert quantity(value, unit) == pytest.approx(expected)


@pytest.mark.parametrize(
    "value", ["10", "10 mV", "ten mA", "1.2.3 mA", "-1 mA", "", "10 MA", True, None, float("nan"), "5 m"]
)
def test_wrong_quantity(value):
    with pytest.raises(ValueError):  # noqa: PT011
        quantity(value, "A")


@pytest.mark.parametrize(
    ("value", "expected"),
    [(8.05e-6, "8.05 µA"), (0.28, "280 mA"), (1.5, "1.50 A"), (0.9996, "1.00 A"), (0.9994, "999 mA"), (0, "0 A"),
     (-3e-6, "-3.00 µA"), (4e-13, "0.000 nA"), (12.34, "12.3 A"), (99.96e-3, "100 mA")],
)  # fmt: skip
def test_text(value, expected):
    assert text(value, "A") == expected
