"""The application: keys, mouse, device and files."""

import asyncio
import contextlib
import itertools
import math
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar, TypeVar

import numpy as np
from rich.text import Text
from textual import events, work
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal
from textual.widget import Widget
from textual.widgets import Static

from amperehunter.calibration import HOT, MEASURE_OHMS, MEASURE_VOLTS, REMOVE, RESISTORS, UNPLUG, measured
from amperehunter.device import OUTPUTS, AmpereHunter
from amperehunter.errors import AmpereHunterError, DeviceLostError
from amperehunter.phases import INPUTS, OTHER, Rule, as_mapping, rules
from amperehunter.project import NAME, Project
from amperehunter.protocol import SLOT, Info
from amperehunter.recording import Recording
from amperehunter.report import Phase, Report
from amperehunter.units import quantity, text

from .dialogs import Choice, Names, Output, Question
from .overview import ZOOMS, Pulse, View
from .plot import CURRENT, DIM, FRONT, INPUT_COLORS, LABELS, OUTPUT_COLOR, Channel, Layout, Window, draw

RATE = 1 / 8  # s between two pictures
SIDE_FROM = (120, 38)  # columns and rows
FIGURES = (("average", "A"), ("peak", "A"), ("charge", "C"))
GREEN, RED = "#7fd6a4", "#ff6b6b"
KEYS = (
    ("r", "record"), ("space", "pause"), ("+ -", "zoom"), ("← →", "move"), ("n p", "edges"), ("m", "marker"),
    ("0-3", "outputs"), ("e", "names"), ("w", "save"), ("o", "open"), ("c", "calibrate"), ("f", "fine range"),
    ("i", "figures"), ("q", "quit"),
)  # fmt: skip
T = TypeVar("T")


@dataclass
class Measured:
    """Results for the side panel, calculated in the background."""

    pulse_at: tuple[Any, ...] | None = None  # what they belong to
    pulse: Pulse | None = None
    pulse_report: Report | None = None
    span_at: tuple[Any, ...] | None = None
    span: Report | None = None


class Graph(Widget):
    """The signals and the current."""

    DEFAULT_CSS = "Graph { width: 1fr; height: 1fr; }"
    app: "Tui"

    def __init__(self) -> None:
        """Start without a drag."""
        super().__init__()
        self._pressed: int | None = None

    def render(self) -> Text:
        """Draw."""
        app = self.app
        return draw(app.view, app.window, app.channels, self.size.width, self.size.height)

    @property
    def dots(self) -> int:
        """Dots from left to right."""
        return max(2, 2 * (self.size.width - LABELS))

    def slot(self, x: int) -> int:
        """Convert a column."""
        window = self.app.window
        return max(0, window.start + (x - LABELS) * 2 * window.dot)

    def on_mouse_move(self, event: events.MouseMove) -> None:
        """Point at something, or draw a selection."""
        if event.x < LABELS:
            return
        slot = self.slot(event.x)
        if self._pressed is not None and slot != self._pressed:
            self.app.set_markers(sorted((self._pressed, slot)))
        layout = Layout.of(self.app.channels, self.size.height)
        self.app.point(slot, layout.channel(event.y))

    def on_mouse_down(self, event: events.MouseDown) -> None:
        """Begin a selection."""
        if event.x >= LABELS:
            self.app.pause()
            self._pressed = self.slot(event.x)
            self.capture_mouse()

    def on_mouse_up(self) -> None:
        """End a selection."""
        self._pressed = None
        self.release_mouse()

    def on_mouse_scroll_up(self, event: events.MouseScrollUp) -> None:
        """Zoom in."""
        self.app.zoom(-1, self.slot(event.x))

    def on_mouse_scroll_down(self, event: events.MouseScrollDown) -> None:
        """Zoom out."""
        self.app.zoom(1, self.slot(event.x))


class Tui(App[None]):
    """The terminal interface."""

    TITLE = "Ampere Hunter"
    ENABLE_COMMAND_PALETTE = False
    CSS = """
    Screen { background: #0f141c; color: #dde3ee; padding: 0 1; }
    ModalScreen { background: #0f141c 60%; padding: 0; }
    Button { background: #2a3546; color: #dde3ee; border: none; height: 1; }
    Button:focus { background: #4da3ff; color: #0f141c; text-style: bold; }
    Input { background: #0f141c; border: none; height: 1; padding: 0 1; }
    Input:focus { background: #243349; }
    #top { height: 1; margin-bottom: 1; }
    #side { width: 31; height: 100%; padding-left: 2; border-left: solid #3a4456; margin-left: 1; }
    #same { height: 1; margin-top: 1; }
    #keys { height: auto; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("r", "record", "Record"),
        Binding("space", "pause", "Pause"),
        Binding("plus,equals_sign", "zoom(-1)", "Zoom in"),
        Binding("minus", "zoom(1)", "Zoom out"),
        Binding("left", "move(-1)", "Move"),
        Binding("right", "move(1)", "Move"),
        Binding("home", "move(-1000000000)", "Start"),
        Binding("end", "follow", "End"),
        Binding("up", "channel(-1)", "Channel"),
        Binding("down", "channel(1)", "Channel"),
        Binding("n", "edge(True)", "Next edge"),
        Binding("p", "edge(False)", "Previous edge"),
        Binding("m", "marker", "Marker"),
        *(Binding(str(i), f"output({i})", f"Output {i}") for i in range(OUTPUTS)),
        Binding("e", "names", "Names"),
        Binding("w", "save", "Save"),
        Binding("o", "open", "Open"),
        Binding("c", "calibrate", "Calibrate"),
        Binding("f", "fine", "Fine range"),
        Binding("i", "side", "Figures"),
        Binding("q,ctrl+c", "leave", "Quit"),
    ]

    def __init__(
        self,
        connect: Callable[[], AmpereHunter] | None,
        *,
        file: str | None = None,
        project: Project | None = None,
        demo: bool = False,
    ) -> None:
        """Use a device, a file, or both. `connect` opens the device."""
        super().__init__()
        self._demo = demo
        self._connect_to = connect
        self._file = file
        self.rules: tuple[Rule, ...] = rules(project.phases) if project else ()
        self.meter: AmpereHunter | None = None
        self.info: Info | None = None
        self.view: View | None = None
        self.window = Window()
        self.channels: list[Channel] = []
        self.measured = Measured()
        self.following = True
        self.path: Path | None = None  # of a file that was opened or saved
        self.unsaved = False
        self._session: contextlib.AbstractContextManager[Recording] | None = None  # while recording
        self._device_lock = asyncio.Lock()
        self._busy = ""  # what the device is doing
        self._same = "amperehunter info"
        self._pulse_time = "50ms"
        self._side: bool | None = None  # None: if there is room
        self._figures: threading.Thread | None = None
        self._fit = False  # show the whole recording as soon as its length is known

    # --- Start and end ---

    def compose(self) -> ComposeResult:
        """Create the widgets."""
        yield Static(id="top")
        with Horizontal():
            yield Graph()
            yield Static(id="side")
        yield Static(id="same")
        yield Static(id="keys")

    def on_mount(self) -> None:
        """Connect, open the file, and draw regularly."""
        self._top, self._side_panel, self._same_line, self._key_line = (
            self.query_one(f"#{name}", Static) for name in ("top", "side", "same", "keys")
        )
        self._graph = self.query_one(Graph)
        self.set_interval(RATE, self.refresh_all)
        if self._file:
            self.load(self._file)
        if self._connect_to:
            self.connect()
        self.refresh_all()

    @work
    async def connect(self) -> None:
        """Look for the device."""
        if self._connect_to and not self.meter:
            self.meter = await self._run("connecting", self._connect_to)
            if self.meter:
                await self._name_inputs()
                await self._update_info()

    async def _update_info(self) -> None:
        if self.meter and not self.recording:
            self.info = await self._run("asking the device", self.meter.info) or self.info

    async def _name_inputs(self) -> None:
        """Let the device know which inputs are connected. Without any name, all of them may be."""
        named = [r.input for r in self.rules if r.input is not None]
        if self.meter and named and not self.recording:
            await self._run("naming the inputs", self.meter.use_inputs, named)

    def shut_down(self) -> None:
        """Turn the outputs off. Call it after the application has ended, in every case."""
        if self._session:
            with contextlib.suppress(AmpereHunterError):
                self._session.__exit__(None, None, None)
            self._session = None
        if self.meter:
            self.meter.close()
        if self.view:
            self.view.close()

    async def _run(self, what: str, function: Callable[..., T], *arguments: Any) -> T | None:
        """Use the device without blocking the screen. Return None after an error, which is shown."""
        async with self._device_lock:
            self._busy = what
            try:
                return await asyncio.to_thread(function, *arguments)
            except (AmpereHunterError, ValueError, OSError) as error:
                self._show_error(error)
                if isinstance(error, DeviceLostError) and self.meter and not self._session:
                    self._forget_device()
                return None
            finally:
                self._busy = ""

    def _forget_device(self) -> None:
        if self.meter:
            self.meter.close()
        self.meter = self.info = None

    def _show_error(self, error: object) -> None:
        self.notify(str(error), severity="error", timeout=10, markup=False)

    # --- Recording ---

    @property
    def recording(self) -> bool:
        """The device is recording."""
        return self._session is not None

    def _idle(self) -> bool:
        """Return False, and say so, while the device is occupied."""
        if self._busy:
            self.notify(f"Please wait: {self._busy}.")
        return not self._busy

    def _free(self) -> bool:
        """Return True if the device is there and does nothing."""
        if self.recording:
            self.notify("Stop the recording first.")
        elif not self.meter:
            self.notify("This needs a device.")
        else:
            return self._idle()
        return False

    @work
    async def action_record(self) -> None:
        """Start or stop."""
        if not self._idle():
            return
        if self.recording:
            await self._stop()
            return
        if not self.meter:
            if self._connect_to:
                self.connect()
            else:
                self.notify("Only a file is open: start without a file to record.")
            return
        if not await self._may_discard():
            return
        context = self.meter.recording(phases=as_mapping(self.rules))
        recording = await self._run("starting", context.__enter__)
        if recording:
            self._session = context
            self._show(recording, live=True)
            self.unsaved = True
            self.path = None
            self._same = "amperehunter record"

    @work
    async def stop_failed(self) -> None:
        """End a recording that failed, and show why."""
        await self._stop()

    async def _stop(self) -> None:
        context, self._session = self._session, None
        if context:
            await self._run("stopping", context.__exit__, None, None, None)
        if self.view:
            self.view.end()
            self._same = f"amperehunter record {self.view.length * SLOT:.0f}s"
        self.following = False
        self.window.live = False

    def _show(self, recording: Recording, *, live: bool) -> None:
        if self.view:
            self.view.close()
        self.view = View(recording, live=live)
        self.measured = Measured()
        lowest = -7 if recording.info.lowest_range == "fine" else -6
        self.window = Window(dot=self.window.dot, live=live, lowest=lowest)
        self.following = live

    async def _may_discard(self) -> bool:
        if not self.unsaved:
            return True
        answer = await self.push_screen_wait(
            Choice("The recording is not saved.", {"save": "Save", "discard": "Discard", "cancel": "Cancel"})
        )
        return answer == "discard" or (answer == "save" and await self._save())

    @work
    async def action_leave(self) -> None:
        """Quit."""
        if not self._idle():
            return
        if self.recording:
            await self._stop()
        if await self._may_discard():
            self.exit()

    # --- Files ---

    def load(self, path: str) -> bool:
        """Open a file."""
        try:
            recording = Recording(path)
        except AmpereHunterError as error:
            self._show_error(error)
            return False
        self._show(recording, live=False)
        self.path, self.unsaved = Path(path), False
        if not self.rules:
            self.rules = recording.rules
        self._fit = True
        self._same = f"amperehunter report {path}"
        return True

    @work
    async def action_open(self) -> None:
        """Ask for a file."""
        if self.recording:
            self.notify("Stop the recording first.")
            return
        found = _recordings()
        listed = "".join(f"\n  {p.name}" for p in found[:10]) or "\n  none"
        path = await self.push_screen_wait(
            Question(f"Open which recording? In this folder:{listed}", found[0].name if found else "")
        )
        if path and await self._may_discard():
            self.load(path)

    @work
    async def action_save(self) -> None:
        """Ask for a name, and save."""
        if self.recording:
            self.notify("Stop the recording first.")
        elif self.view:
            await self._save()

    async def _save(self) -> bool:
        if not self.view:
            return False
        while path := await self.push_screen_wait(
            Question("Save as? A name with .csv gives a table with averages over 1 ms.", "recording.ampere")
        ):
            target = Path(path)
            if not target.suffix:
                target = target.with_suffix(".ampere")
            if target.exists():
                self._show_error(f"{target} exists. Choose another name")
                continue
            if await self._run("saving", self._write, self.view.recording, target) is None:
                continue
            self.notify(f"Saved in {target}", markup=False)
            if target.suffix == ".csv":
                self._same = f"amperehunter export {self.path or 'recording.ampere'} --every 1ms -o {target}"
            else:
                self._same = f"amperehunter record -o {target}"
                self.path, self.unsaved = target, False
            return True
        return False

    def _write(self, recording: Recording, target: Path) -> bool:
        try:
            if target.suffix == ".csv":
                recording.to_csv(target, "1 ms")
            else:
                recording.save(target, as_mapping(self.rules))
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        return True

    # --- Device ---

    @work
    async def action_output(self, number: int) -> None:
        """Ask what an output should do."""
        if not self.meter or not self._idle():
            self.notify("Outputs need a device." if not self.meter else "Try again in a moment.")
            return
        answer = await self.push_screen_wait(Output(number, self._output_state(number), self._pulse_time))
        if not answer or not self.meter:
            return
        state, length = answer
        if state == "pulse low":
            try:
                seconds = quantity(length, "s")
            except ValueError as error:
                self._show_error(error)
                return
            ms = round(seconds * 1000)
            self._pulse_time = length
            command = f"amperehunter output {number} low {length}"
            await self._run("setting the output", self.meter.output, number, "low", ms)
        else:
            command = f'meter.output({number}, "{state}")   (Python: an output lasts as long as the program)'
            await self._run("setting the output", self.meter.output, number, state)
        self._same = command
        await self._update_info()

    def _output_state(self, number: int) -> str:
        if self.recording and self.view:
            return self.view.outputs[-1].outputs[number]
        return self.info.outputs[number] if self.info else "off"

    @work
    async def action_fine(self) -> None:
        """Switch detail in sleep on and off."""
        if not self._free() or not self.meter:
            return
        name = "auto" if self.info and self.info.lowest_range == "fine" else "auto fine"
        await self._run("changing the range", self.meter.set_range, name)
        await self._update_info()
        self._same = f'amperehunter record --range "{name}"'
        if name == "auto fine":
            self.notify("Fine range: less noise in sleep, but it can hide pulses of a few milliseconds.")

    @work
    async def action_calibrate(self) -> None:
        """Lead through zero and calibration."""
        if not self._free() or not self.meter:
            return
        needs = "\n".join(f"  {name}: about {value}" for name, value in RESISTORS.items())
        answer = await self.push_screen_wait(
            Choice(
                "Calibration is needed once. It takes about 5 minutes, a multimeter, and one resistor for each range:\n"
                f"{needs}\n\nFirst step, zero. {UNPLUG}",
                {"zero": "It is unplugged", "skip": "Skip zero", "cancel": "Cancel"},
            )
        )
        if answer == "zero":
            if not (info := await self._run("measuring zero, about 20 s", self.meter.zero)):
                return
            self.info = info
            self._same = "amperehunter zero"
            self.notify(f"Zero is stored: offset {text(info.offset, 'V')}, leakage {text(info.leak, 'A')}")
        elif answer != "skip":
            return
        for name in RESISTORS:
            if not await self._calibrate_range(name):
                return
        self.notify("Calibration is finished, and stored in the device.")

    async def _calibrate_range(self, name: str) -> bool:
        """Return False to stop."""
        while self.meter:
            warning = f"\n{HOT}" if name == "high" else ""
            start = f"Range {name}: use a resistor of about {RESISTORS[name]}.{warning}\n\n"
            if (ohms := await self._ask_quantity(f"{start}1. {MEASURE_OHMS}", "ohm")) is None:
                return False
            if (volts := await self._ask_quantity(f"{start}2. {MEASURE_VOLTS}", "V")) is None:
                return False
            answer = await self.push_screen_wait(
                Choice(f"{start}3. {REMOVE}", {"measure": "It is removed", "cancel": "Cancel"})
            )
            if answer != "measure":
                return False
            amps = volts / ohms
            info = await self._run(f"measuring {text(amps, 'A')}, about 10 s", self.meter.calibrate, name, amps)
            if info:
                self.info = info
                self._same = f"amperehunter calibrate {name} {amps * 1e6:.6g}uA"
                self.notify(f"Range {name} is calibrated.")
                return True
            question = f"Range {name} was not calibrated. Finished ranges are kept."
            if await self.push_screen_wait(Choice(question, {"repeat": "Repeat", "cancel": "Stop"})) != "repeat":
                return False
        return False

    async def _ask_quantity(self, question: str, unit: str) -> float | None:
        problem = ""
        while (answer := await self.push_screen_wait(Question(problem + question))) is not None:
            with contextlib.suppress(ValueError):
                return measured(answer, unit)
            problem = f"Please type a number, with {unit} as its unit.\n\n"
        return None

    @work
    async def action_names(self) -> None:
        """Ask for the names of the inputs."""
        names = await self.push_screen_wait(Names({r.input: r.name for r in self.rules if r.input is not None}))
        if names is None:
            return
        others = {r.name: {"above": r.above} for r in self.rules if r.input is None}
        try:
            if len(set(names.values()) | set(others)) < len(names) + len(others):
                raise ValueError("two phases cannot have the same name")  # noqa: TRY301
            self.rules = rules({name: number for number, name in names.items()} | others)
        except ValueError as error:
            self._show_error(error)
            return
        lines = ", ".join(f"{name} = {number}" for number, name in names.items())
        self._same = f"[phases] in {NAME}: {lines}"
        await self._name_inputs()

    # --- Looking around ---

    @property
    def columns(self) -> int:
        """Dots from left to right."""
        return self._graph.dots

    def pause(self) -> None:
        """Stand still. The recording goes on."""
        self.following = False
        self.window.live = False

    def action_pause(self) -> None:
        """Stand still, or go on."""
        if self.following:
            self.pause()
        else:
            self.action_follow()

    def action_follow(self) -> None:
        """Go to the end, and stay there while recording."""
        self.following = self.window.live = self.recording
        if self.view:
            self._move_to(self.view.length)

    def _move_to(self, slot: int) -> None:
        """Move the window. It stays within the recording."""
        window, length = self.window, self.view.length if self.view else 0
        last = math.ceil(length / window.dot) - self.columns
        window.start = max(0, min(round(slot / window.dot), last)) * window.dot

    def action_move(self, direction: int) -> None:
        """Move by a quarter of the window."""
        self.pause()
        self._move_to(self.window.start + direction * (self.columns // 4) * self.window.dot)

    def zoom(self, direction: int, anchor: int | None = None) -> None:
        """Zoom out (1) or in (-1). The anchor stays in its place."""
        window = self.window
        end = window.start + self.columns * window.dot
        if anchor is None:
            pointer = window.pointer
            visible = pointer is not None and window.start <= pointer < end
            anchor = pointer if visible and pointer is not None else (window.start + end) // 2
        self._fit = False
        part = (anchor - window.start) / window.dot
        window.dot = ZOOMS[min(max(ZOOMS.index(window.dot) + direction, 0), len(ZOOMS) - 1)]
        self._move_to(round(anchor - part * window.dot))

    def action_zoom(self, direction: int) -> None:
        """Zoom around the pointer."""
        self.zoom(direction)

    def point(self, slot: int, channel: Channel | None) -> None:
        """Point at something."""
        self.window.pointer, self.window.channel = slot, channel

    def action_channel(self, direction: int) -> None:
        """Select the next channel."""
        if self.channels:
            now = self.channels.index(self.window.channel) if self.window.channel in self.channels else None
            number = 0 if now is None else min(max(now + direction, 0), len(self.channels) - 1)
            self.window.channel = self.channels[number]
            if self.window.pointer is None:
                self.window.pointer = self.window.start + self.columns // 2 * self.window.dot

    def action_edge(self, forward: bool) -> None:  # noqa: FBT001
        """Jump to an edge of the selected channel."""
        if not self.view or not self.channels:
            return
        self.pause()
        window = self.window
        if window.channel not in self.channels:
            window.channel = self.channels[0]
        end = window.start + self.columns * window.dot
        pointer = window.pointer
        if pointer is None or not window.start <= pointer < end:
            pointer = window.start if forward else min(end, self.view.length) - 1
        elif not forward:
            pointer -= 1
        edge = _edge(self.view, window.channel, pointer, forward=forward)
        if edge is None:
            self.notify("No more edges on this channel.", timeout=2)
            return
        window.pointer = edge
        if not window.start <= edge < end:
            self._move_to(edge - self.columns // 2 * window.dot)

    def set_markers(self, places: list[int]) -> None:
        """Set none, one or both markers."""
        self.window.markers = places
        if len(places) == 2 and places[0] < places[1]:  # noqa: PLR2004
            span = f"--from {places[0] * SLOT:.5f}s --to {places[1] * SLOT:.5f}s"
            self._same = f"amperehunter report {self.path or 'recording.ampere'} {span}"

    def action_marker(self) -> None:
        """Set A1, then A2, then remove both."""
        if not self.view:
            return
        if len(self.window.markers) == 2:  # noqa: PLR2004
            self.set_markers([])
            return
        place = self.window.pointer
        if place is None:
            place = self.window.start + self.columns // 2 * self.window.dot
        self.set_markers(sorted({*self.window.markers, min(place, self.view.length)}))

    def action_side(self) -> None:
        """Show or hide the figures."""
        self._side = not self._side_visible()

    def _side_visible(self) -> bool:
        width, height = self.size
        return self._side if self._side is not None else width >= SIDE_FROM[0] and height >= SIDE_FROM[1]

    # --- Drawing ---

    def refresh_all(self) -> None:
        """Draw everything that may have changed."""
        if self.recording and self.meter:
            try:
                self.meter.sleep(0)
            except AmpereHunterError:
                self.stop_failed()
        if self.view:
            if self.view.error:
                self._show_error(self.view.error)
                self.view.error = None
            self.channels = self._channels(self.view)
            if self._fit and self.view.length:
                needed = self.view.length / self.columns
                self.window.dot = next((z for z in ZOOMS if z >= needed), ZOOMS[-1])
                self.window.start = 0
                self._fit = not self.view.loaded
            if self.following:
                self._move_to(self.view.length)
            self._measure()
            pointer, pulse = self.window.pointer, self.measured.pulse
            self.window.pulse = None
            if pointer is not None and pulse and pulse.start is not None and pulse.stop is not None:  # noqa: SIM102
                if pulse.start <= pointer < pulse.stop:
                    self.window.pulse = pulse.start, pulse.stop
        self._top.update(self._status())
        self._side_panel.display = self._side_visible()
        self._side_panel.update(self._side_text())
        self._same_line.update(Text.assemble(("Same as: ", DIM), self._same, no_wrap=True, overflow="ellipsis"))
        self._key_line.update(_keys(self.size.width - 2))
        self._graph.refresh()

    def _channels(self, view: View) -> list[Channel]:
        """Return the inputs that have a name or were high, and the outputs that were used."""
        names = {r.input: r.name for r in self.rules if r.input is not None}
        used = view.overview.used
        found = [
            Channel("in", i, names.get(i, ""), INPUT_COLORS[i])
            for i in reversed(range(INPUTS))
            if i in names or used >> i & 1
        ]
        changes = view.outputs
        found.extend(
            Channel("out", i, changes[-1].outputs[i], OUTPUT_COLOR)
            for i in range(OUTPUTS)
            if any(change.outputs[i] != "off" for change in changes)
        )
        selected = self.window.channel
        if selected and selected not in found:  # its name changed
            same = (c for c in found if (c.kind, c.number) == (selected.kind, selected.number))
            self.window.channel = next(same, None)
        return found

    def _status(self) -> Text:
        info = self.view.recording.info if self.view and (self.recording or not self.info) else self.info
        parts: list[tuple[str, str]] = [("Ampere Hunter", f"bold {FRONT}")]
        if self._busy:
            parts.append((f"   ● {self._busy}", "#ffb454"))
        elif self.meter:
            parts.append(("   ●", GREEN))
            parts.append((" simulated device" if self._demo else " connected", FRONT))
        else:
            parts.append(("   ○ no device", DIM))
        if info:
            lowest = " fine" if info.range == "auto" and info.lowest_range == "fine" else ""
            parts += [
                ("   supply ", DIM),
                (f"{info.supply:.2f} V", FRONT),
                ("   range ", DIM),
                (info.range + lowest, FRONT),
            ]
            if not info.calibrated:
                parts.append(("   not calibrated: press c", "#ffb454"))
        if self.view:
            view = self.view
            minutes, seconds = divmod(int(view.length * SLOT), 60)
            if self.recording:
                parts.append(("   ● REC", RED))
            elif not view.loaded:
                parts.append(("   loading", DIM))
            parts.append((f"   {minutes:02}:{seconds:02}", f"bold {FRONT}"))
            if self.recording and not self.following:
                parts.append((" paused", "#ffb454"))
            parts.append((f"   lost {text(view.lost * SLOT, 's')}", RED if view.lost else DIM))
            if self.path or not self.recording:
                parts.append((f"   {self.path.name if self.path else 'not saved'}", DIM))
        return Text.assemble(*parts, no_wrap=True, overflow="ellipsis")

    def _measure(self) -> None:
        """Calculate the figures for the pointer and the markers, one after the other, in the background."""
        view, window, result = self.view, self.window, self.measured
        if not view or (self._figures and self._figures.is_alive()):
            return
        growing = None if view.loaded else view.length
        pulse_at = None
        if window.pointer is not None and window.channel:
            open_end = result.pulse is None or result.pulse.stop is None or result.pulse.period is None
            channel = (window.channel.kind, window.channel.number)
            known = result.pulse_at and result.pulse_at[:2] == (channel, window.pointer)
            pulse_at = (channel, window.pointer, growing if open_end or not known else result.pulse_at[2])
        span_at = None
        if len(window.markers) == 2 and window.markers[1] <= view.length:  # noqa: PLR2004
            span_at = (tuple(window.markers), self.rules)
        if pulse_at == result.pulse_at and span_at == result.span_at:
            return
        channel = window.channel

        def work() -> None:
            try:
                if pulse_at != result.pulse_at:
                    pulse = _pulse(view, channel, pulse_at[1]) if pulse_at and channel else None
                    report = None
                    if pulse and pulse.start is not None and pulse.stop is not None:
                        # With the input as a phase, a sample across its edge is divided
                        found = (Rule("pulse", input=channel.number),) if channel and channel.kind == "in" else ()
                        report = _report(view, pulse.start, pulse.stop, found)
                    result.pulse, result.pulse_report, result.pulse_at = pulse, report, pulse_at
                if span_at != result.span_at:
                    result.span = _report(view, *span_at[0], span_at[1]) if span_at else None
                    result.span_at = span_at
            except Exception as error:  # noqa: BLE001
                view.error = error
                result.pulse_at, result.span_at = pulse_at, span_at

        self._figures = threading.Thread(target=work, name="amperehunter figures", daemon=True)
        self._figures.start()

    def _side_text(self) -> Text:
        if not self.view:
            return Text("Press r to record." if self._connect_to else "", DIM)
        sections = (self._pointer_lines(), *self._marker_lines(), self._window_lines(self.view))
        return Text("\n\n").join(Text("\n").join(lines) for lines in sections if lines)

    def _pointer_lines(self) -> list[Text]:
        window, result = self.window, self.measured
        channel, pulse, report = window.channel, result.pulse, result.pulse_report
        if window.pointer is None:
            return []
        at = _line("at", f"{window.pointer * SLOT:.5f} s")
        if not channel:
            return [_head("Pointer"), at]
        name = channel.name if channel.kind == "in" and channel.name else f"{channel.kind}put {channel.number}"
        lines = [_head(f"Pointer: {name}", channel.color), at]
        if not pulse or not result.pulse_at or result.pulse_at[0] != (channel.kind, channel.number):
            return lines
        if channel.kind == "in":
            lines.append(_line("level", "high" if pulse.high else "low"))
        if pulse.start is not None and pulse.stop is not None:
            lines.append(_line("width", text((pulse.stop - pulse.start) * SLOT, "s")))
        if pulse.period and pulse.on is not None:
            lines.append(_line("period", text(pulse.period * SLOT, "s")))
            lines.append(_line("frequency", _hertz(1 / (pulse.period * SLOT))))
            lines.append(_line("duty cycle", f"{100 * pulse.on / pulse.period:.1f} %"))
        if report:
            lines.append(_line("average", text(report.total.average, "A")))
            lines.append(_line("charge", text(report.total.charge, "C")))
        return lines

    def _marker_lines(self) -> tuple[list[Text], list[Text]]:
        markers, result = self.window.markers, self.measured
        if not markers:
            return [], []
        if len(markers) == 1:
            return [_head("Marker A1"), _line("at", f"{markers[0] * SLOT:.5f} s")], []
        lines = [_head("Markers A1 to A2"), _line("time", text((markers[1] - markers[0]) * SLOT, "s"))]
        span = result.span
        if not span or not result.span_at or result.span_at[0] != tuple(markers):
            return [*lines, _line("", "calculating" if markers[0] < markers[1] else "")], []
        lines += [_line(name, text(getattr(span.total, name), unit)) for name, unit in FIGURES]
        if span.lost_time:
            lines.append(Text(f"{text(span.lost_time, 's')} of data missing", RED))
        if span.unusable_time:
            lines.append(Text(f"{text(span.unusable_time, 's')} unusable: too high", RED))
        phases = [_head("Phases A1 to A2"), *map(self._phase_line, span.phases)] if len(span.phases) > 1 else []
        return lines, phases

    def _window_lines(self, view: View) -> list[Text]:
        dots = view.dots(self.window.start, self.window.dot, self.columns)
        slots, total = int(dots.count.sum()), float(dots.total.sum())
        lines = [_head("Visible window"), _line("time", text(slots * SLOT, "s"))]
        if slots:
            lines.append(_line("average", text(total / slots, "A")))
            lines.append(_line("peak", text(float(np.max(dots.peak)), "A")))
            lines.append(_line("charge", text(total * SLOT, "C")))
        return lines

    def _phase_line(self, phase: Phase) -> Text:
        colors = {r.name: INPUT_COLORS[r.input] for r in self.rules if r.input is not None}
        return Text.assemble(
            (f"{phase.name[:9]:<10}", colors.get(phase.name, DIM if phase.name == OTHER else CURRENT)),
            (f"{text(phase.charge, 'C'):>8}", FRONT),
            (f"{100 * phase.share:>7.1f} %", DIM),
        )


def _head(title: str, style: str = FRONT) -> Text:
    return Text(title, f"bold {style}")


def _line(name: str, value: str) -> Text:
    return Text.assemble((f"{name:<13}", DIM), (value, FRONT))


def _recordings() -> list[Path]:
    """Return the files in this folder, the newest first."""
    return sorted(Path().glob("*.ampere"), key=lambda p: p.stat().st_mtime, reverse=True)


def _report(view: View, start: int, stop: int, found: tuple[Rule, ...]) -> Report | None:
    if stop <= start:
        return None
    phases = as_mapping(found) or {"all": {"above": 1e6}}  # not the phases in the file
    return view.recording.phases(phases, between=(start * SLOT, stop * SLOT), accept_lost_data=True)


def _changes(view: View, number: int) -> list[int]:
    changes = view.outputs
    return [round(b.time / SLOT) for a, b in itertools.pairwise(changes) if a.outputs[number] != b.outputs[number]]


def _edge(view: View, channel: Channel, slot: int, *, forward: bool) -> int | None:
    if channel.kind == "in":
        return view.edge(channel.number, slot, forward=forward)
    edges = _changes(view, channel.number)
    return next((e for e in edges if e > slot), None) if forward else next((e for e in edges[::-1] if e <= slot), None)


def _pulse(view: View, channel: Channel, slot: int) -> Pulse | None:
    if channel.kind == "in":
        return view.pulse(channel.number, slot)
    before, after = (_edge(view, channel, slot, forward=forward) for forward in (False, True))
    return Pulse(high=False, start=before, stop=after)


def _hertz(value: float) -> str:
    return f"{text(value / 1e3, 'Hz').removesuffix(' Hz')} kHz" if value >= 1e3 else text(value, "Hz")  # noqa: PLR2004


def _keys(width: int) -> Text:
    """List the keys. A key stays on the same line as its meaning."""
    result, used = Text(), 0
    for key, what in KEYS:
        length = len(key) + 1 + len(what)
        if used:
            result.append("\n" if used + 2 + length > width else "  ")
            used = 0 if used + 2 + length > width else used + 2
        result.append(key, "bold").append(f" {what}", DIM)
        used += length
    return result
