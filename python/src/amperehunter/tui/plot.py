"""Draws the digital signals and the current as text, on one time axis."""

import math
from dataclasses import dataclass, field

import numpy as np
from rich.text import Text

from amperehunter.protocol import SLOT, STATES
from amperehunter.units import text

from .overview import Dots, View

LABELS = 12  # columns left of the graph
LEAST_ROWS = 8  # for the current
TOP_ROWS = 2  # time axis and markers
FRONT, DIM, FAINT, CURRENT = "#dde3ee", "#8a94a6", "#3a4456", "#4da3ff"
INPUT_COLORS = ("#ffb454", "#7fd6a4", "#d7a3ff", "#ffe066", "#6fd3e8", "#ff9ecb", "#b5cf6b", "#c9b18f")
OUTPUT_COLOR = "#ff8f8f"
BITS = np.array([[1, 8], [2, 16], [4, 32], [64, 128]])  # of a braille character


@dataclass(frozen=True)
class Channel:
    """One digital signal."""

    kind: str  # "in" or "out"
    number: int
    name: str
    color: str


@dataclass
class Window:
    """What is visible. All positions are slots."""

    start: int = 0
    dot: int = 2000  # slots per dot; a column has two dots
    pointer: int | None = None
    channel: Channel | None = None  # under the pointer
    pulse: tuple[int, int] | None = None  # under the pointer
    markers: list[int] = field(default_factory=list)
    live: bool = False  # times count back from now
    lowest: int = -6  # decade at the bottom


@dataclass(frozen=True)
class Layout:
    """Which row shows what."""

    rows: int  # for each channel, with the space below it
    channels: tuple[Channel, ...]
    current: int  # first row of the current
    height: int

    @classmethod
    def of(cls, channels: list[Channel], height: int) -> "Layout":
        """Give the current at least LEAST_ROWS, and the channels what fits: 3, 2 or 1 row each."""
        room = max(0, height - TOP_ROWS - LEAST_ROWS)
        rows = next((r for r in (3, 2) if r * len(channels) <= room), 1)
        shown = tuple(channels[: room // rows])
        return cls(rows, shown, TOP_ROWS + rows * len(shown), height)

    def channel(self, row: int) -> Channel | None:
        """Return the channel at this row."""
        number = (row - TOP_ROWS) // self.rows
        return self.channels[number] if row >= TOP_ROWS and number < len(self.channels) else None


class Canvas:
    """Characters with colors."""

    def __init__(self, width: int, height: int) -> None:
        """Start with spaces."""
        self.width, self.height = width, height
        self.characters = [[" "] * width for _ in range(height)]
        self.styles = [[FRONT] * width for _ in range(height)]

    def put(self, x: int, y: int, string: str, style: str) -> None:
        """Write from left to right. What does not fit is cut."""
        if 0 <= y < self.height:
            for i, character in enumerate(string, x):
                if 0 <= i < self.width:
                    self.characters[y][i] = character
                    self.styles[y][i] = style

    def text(self) -> Text:
        """Return everything."""
        result = Text(no_wrap=True, end="")
        for y, (row, styles) in enumerate(zip(self.characters, self.styles, strict=True)):
            begin = 0
            for x in range(1, self.width + 1):
                if x == self.width or styles[x] != styles[begin]:
                    result.append("".join(row[begin:x]), styles[begin])
                    begin = x
            if y < self.height - 1:
                result.append("\n")
        return result


def draw(view: View | None, window: Window, channels: list[Channel], width: int, height: int) -> Text:
    """Draw everything."""
    canvas = Canvas(width, height)
    layout = Layout.of(channels, height)
    columns = width - LABELS
    if columns < 10 or layout.current >= height:  # noqa: PLR2004
        return canvas.text()
    top = 0
    dots = None
    if view:
        dots = view.dots(window.start, window.dot, 2 * columns)
        top = 1 if (dots.peak > 1).any() else 0
        _axis(canvas, view, window, columns)
    for i, channel in enumerate(layout.channels):
        y = TOP_ROWS + i * layout.rows
        label = f"{channel.kind.upper()} {channel.number}"
        if layout.rows == 1:
            canvas.put(0, y, (channel.name or label)[: LABELS - 1], channel.color)
        else:
            canvas.put(0, y, label, channel.color)
            canvas.put(0, y + 1, channel.name[: LABELS - 1], FRONT)
        if view and dots and channel.kind == "in":
            _input(canvas, dots, channel, y, layout.rows)
        elif view:
            _output(canvas, view, window, channel, y, layout.rows, columns)
    _scale(canvas, layout, window.lowest, top)
    if dots:
        _current(canvas, dots, layout, window.lowest, top)
    _overlays(canvas, window, layout, columns)
    return canvas.text()


def _column(window: Window, slot: int) -> int:
    return LABELS + (slot - window.start) // (2 * window.dot)


def _axis(canvas: Canvas, view: View, window: Window, columns: int) -> None:
    span = columns * 2 * window.dot * SLOT
    least = 12 * span / columns  # labels are at least 12 columns apart
    decade = 10.0 ** math.floor(math.log10(least))
    tick = next(decade * n for n in (1, 2, 5, 10) if decade * n >= least)
    now = view.length * SLOT if window.live else 0.0
    begin = window.start * SLOT
    digits = max(0, -math.floor(math.log10(tick) + 1e-9))
    for n in range(math.ceil((begin - now) / tick), math.floor((begin - now + span) / tick) + 1):
        value = n * tick
        if value + now < 0:
            continue
        label = "now" if window.live and n == 0 else f"{value:.{digits}f} s"
        x = LABELS + round((value + now - begin) / span * columns)
        if label == "now":
            x = min(x, canvas.width - len(label))
        if x + len(label) <= canvas.width and canvas.characters[0][x - 1] == " ":
            canvas.put(x, 0, label, DIM)


def _input(canvas: Canvas, dots: Dots, channel: Channel, y: int, rows: int) -> None:
    bit = 1 << channel.number
    known = (dots.count > 0).reshape(-1, 2)
    high = (dots.high[::2] | dots.high[1::2]) & bit
    low = (dots.low[::2] | dots.low[1::2]) & bit
    ends = ((dots.last & bit) > 0).reshape(-1, 2)
    level: bool | None = None  # at the end of the column before
    for i, some in enumerate((known[:, 0] | known[:, 1]).tolist()):
        if not some:
            level = None
            continue
        end = bool(ends[i, 1] if known[i, 1] else ends[i, 0])
        begin = end if level is None else level
        busy = bool(high[i] and low[i]) if begin == end else False
        if rows == 1:
            glyphs = "█" if busy else "▀" if end else "▁"
        elif busy:
            glyphs = "┃┃"
        elif begin == end:
            glyphs = "━ " if end else " ━"
        else:
            glyphs = "┏┛" if end else "┓┗"
        for k, glyph in enumerate(glyphs):
            canvas.put(LABELS + i, y + k, glyph, channel.color)
        level = end


def _output(canvas: Canvas, view: View, window: Window, channel: Channel, y: int, rows: int, columns: int) -> None:
    """Off is a dashed line, because then the target decides about the level."""
    changes = [(round(c.time / SLOT), STATES.index(c.outputs[channel.number])) for c in view.outputs]
    end = min(_column(window, view.length - 1), LABELS + columns - 1)
    labels = []
    for i, (slot, state) in enumerate(changes):
        stop = changes[i + 1][0] if i + 1 < len(changes) else view.length
        first = max(_column(window, slot), LABELS)
        last = min(_column(window, max(stop - 1, slot)), end)
        if last < first or stop <= window.start:
            continue
        glyph = "╌━━"[state] if rows > 1 else "╌▁▀"[state]
        lower = y + (rows > 1)
        canvas.put(first, lower, " " * (last - first + 1), FRONT)
        canvas.put(first, y, " " * (last - first + 1), FRONT)
        canvas.put(
            first,
            y if state == STATES.index("high") else lower,
            glyph * (last - first + 1),
            channel.color if state else "#5a6476",
        )
        if state == STATES.index("low") and rows > 1:
            labels.append((first, y))
    for x, row in labels:
        canvas.put(x, row, "low", FRONT)


def _scale(canvas: Canvas, layout: Layout, lowest: int, top: int) -> None:
    rows = layout.height - layout.current
    canvas.put(0, layout.current, "Current", CURRENT)
    used = {layout.current} if LABELS < 14 else set()  # noqa: PLR2004
    for decade in range(top, lowest, -1):
        y = layout.current + int((top - decade) / (top - lowest) * rows)
        label = text(10.0**decade, "A").replace(".00", "").replace(".0", "")
        if y in used:
            canvas.put(8, y, label[: LABELS - 9], DIM)
        elif y < layout.height:
            canvas.put(LABELS - 2 - len(label), y, label, DIM)


def _current(canvas: Canvas, dots: Dots, layout: Layout, lowest: int, top: int) -> None:
    rows = layout.height - layout.current
    heights = rows * 4
    known = dots.count > 0

    def place(amps: np.ndarray) -> np.ndarray:
        logarithm = np.log10(np.clip(np.where(known, amps, 1.0), 10.0**lowest, None))
        return np.clip((top - logarithm) / (top - lowest) * heights, 0, heights - 1).astype(int)

    upper, lower = place(dots.most), place(dots.least)
    cells = np.zeros((rows, len(known) // 2), int)
    before: tuple[int, int] | None = None
    for x, (some, a, b) in enumerate(zip(known.tolist(), upper.tolist(), lower.tolist(), strict=True)):
        if not some:
            before = None
            continue
        # Connect it with the dot before
        first, last = (a, b) if before is None else (min(a, before[1]), max(b, before[0]))
        before = (a, b)
        for y in range(first, last + 1):
            cells[y // 4, x // 2] |= BITS[y % 4, x % 2]
    for y, x in zip(*np.nonzero(cells), strict=True):
        canvas.put(LABELS + int(x), layout.current + int(y), chr(0x2800 + int(cells[y, x])), CURRENT)


def _overlays(canvas: Canvas, window: Window, layout: Layout, columns: int) -> None:  # noqa: C901
    def line(x: int, glyph: str, style: str) -> None:
        if LABELS <= x < canvas.width:
            for y in range(TOP_ROWS, canvas.height):
                if canvas.characters[y][x] == " ":
                    canvas.put(x, y, glyph, style)

    places = [_column(window, slot) for slot in window.markers]
    for name, x in zip(("A1", "A2"), places, strict=False):
        line(x, "┊", FRONT)
        if LABELS <= x < canvas.width:
            canvas.put(x - 3 if name == "A1" else x + 2, 1, name, FRONT)
            canvas.put(x, 1, "┬", FRONT)
    if len(places) == 2:  # noqa: PLR2004
        first, last = max(places[0], LABELS), min(places[1], canvas.width - 1)
        if last > first:
            canvas.put(first, 1, "─" * (last - first + 1), FRONT)
            for x, glyph in zip(places, "├┤", strict=True):
                if LABELS <= x < canvas.width:
                    canvas.put(x, 1, glyph, FRONT)
            label = f" {text((window.markers[1] - window.markers[0]) * SLOT, 's')} "
            if len(label) < last - first:
                canvas.put((first + last - len(label)) // 2 + 1, 1, label, FRONT)
    if window.pointer is not None:
        line(_column(window, window.pointer), "│", "#5a6476")
    if window.pulse and window.channel in layout.channels and layout.rows > 1:
        first, last = (
            max(_column(window, window.pulse[0]), LABELS),
            min(_column(window, window.pulse[1]), LABELS + columns),
        )
        label = text((window.pulse[1] - window.pulse[0]) * SLOT, "s")
        y = TOP_ROWS + layout.channels.index(window.channel) * layout.rows
        middle = min(max((first + last) // 2, 0), canvas.width - 1)
        # On the empty row: below a high level, above a low one
        free = y + 1 if canvas.characters[y][middle] == "━" else y
        if len(label) < last - first - 1:
            canvas.put((first + last - len(label)) // 2 + 1, free, label, FRONT)
