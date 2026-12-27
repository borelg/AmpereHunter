"""Questions to the user."""

from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label

from amperehunter.phases import INPUTS

STYLE = """
{name} {{ align: center middle; background: #0f141c 60%; }}
{name} > Vertical {{ width: 72; height: auto; max-height: 90%; padding: 1 2; }}
{name} > Vertical {{ background: #18202c; border: round #3a4456; }}
{name} Label {{ width: 100%; margin-bottom: 1; }}
{name} Input {{ margin-bottom: 1; }}
{name} Horizontal {{ height: auto; margin-bottom: 1; }}
{name} Button {{ margin-right: 1; min-width: 10; }}
"""


NAMES_STYLE = """
Names VerticalScroll { height: auto; }
Names Horizontal { height: 1; margin: 0; }
Names Horizontal Label { width: 10; margin: 0; }
Names Horizontal Input { width: 1fr; margin: 0; }
"""


class Choice(ModalScreen[str | None]):
    """A question with buttons. The answer is the id of the button; Escape gives None."""

    DEFAULT_CSS = STYLE.format(name="Choice")
    BINDINGS: ClassVar[list[BindingType]] = [
        ("escape", "dismiss(None)", "Cancel"),
        Binding("left,up", "app.focus_previous", show=False),
        Binding("right,down", "app.focus_next", show=False),
    ]

    def __init__(self, question: str, buttons: dict[str, str]) -> None:
        """Use ids and labels of the buttons. The first one has the focus."""
        super().__init__()
        self._question = question
        self._buttons = buttons

    def compose(self) -> ComposeResult:
        """Create the widgets."""
        with Vertical():
            yield Label(self._question, markup=False)
            with Horizontal():
                for name, label in self._buttons.items():
                    yield Button(label, id=name)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Answer."""
        self.dismiss(event.button.id)


class Question(ModalScreen[str | None]):
    """A question with a text as the answer. Escape gives None."""

    DEFAULT_CSS = STYLE.format(name="Question")
    BINDINGS: ClassVar[list[BindingType]] = [("escape", "dismiss(None)", "Cancel")]

    def __init__(self, question: str, value: str = "") -> None:
        """Propose a value."""
        super().__init__()
        self._question = question
        self._value = value

    def compose(self) -> ComposeResult:
        """Create the widgets."""
        with Vertical():
            yield Label(self._question, markup=False)
            yield Input(self._value)
            yield Label("Enter: continue   Esc: cancel", markup=False)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Answer."""
        self.dismiss(event.value.strip())


class Output(ModalScreen[tuple[str, str] | None]):
    """What to do with an output: ("pulse low", "50ms"), ("low", ""), ("high", "") or ("off", "")."""

    DEFAULT_CSS = STYLE.format(name="Output")
    BINDINGS: ClassVar[list[BindingType]] = [
        ("escape", "dismiss(None)", "Cancel"),
        ("p", "press('pulse low')", "Pulse low"),
        ("l", "press('low')", "Low"),
        ("h", "press('high')", "High"),
        ("o", "press('off')", "Off"),
    ]

    def __init__(self, number: int, state: str, pulse: str) -> None:
        """Show the state, and propose the length of a pulse."""
        super().__init__()
        self._number = number
        self._state = state
        self._pulse = pulse

    def compose(self) -> ComposeResult:
        """Create the widgets."""
        with Vertical():
            yield Label(f"Output {self._number} is {self._state}. High is 3.3 V, off means disconnected.")
            with Horizontal():
                yield Button("Pulse low (p)", id="pulse-low")
                yield Button("Low (l)", id="low")
                yield Button("High (h)", id="high")
                yield Button("Off (o)", id="off")
            yield Label("Length of the pulse:")
            yield Input(self._pulse)

    def on_mount(self) -> None:
        """Let the keys work at once."""
        self.query_one("#pulse-low").focus()

    def action_press(self, state: str) -> None:
        """Answer."""
        self.dismiss((state, self.query_one(Input).value))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Answer."""
        self.action_press((event.button.id or "").replace("-", " "))

    def on_input_submitted(self) -> None:
        """Send the pulse."""
        self.action_press("pulse low")


class Names(ModalScreen[dict[int, str] | None]):
    """Names of the logic inputs."""

    AUTO_FOCUS = "Input"
    DEFAULT_CSS = STYLE.format(name="Names") + NAMES_STYLE
    BINDINGS: ClassVar[list[BindingType]] = [("escape", "dismiss(None)", "Cancel")]

    def __init__(self, names: dict[int, str]) -> None:
        """Show the names so far."""
        super().__init__()
        self._names = names

    def compose(self) -> ComposeResult:
        """Create the widgets."""
        with Vertical():
            yield Label("Name each input that is connected. Its name is also the name of a phase. Enter saves.")
            with VerticalScroll():
                for number in range(INPUTS):
                    with Horizontal():
                        yield Label(f"input {number}")
                        yield Input(self._names.get(number, ""), placeholder="not connected", id=f"input{number}")

    def on_input_submitted(self) -> None:
        """Answer."""
        values = {n: self.query_one(f"#input{n}", Input).value.strip() for n in range(INPUTS)}
        self.dismiss({number: name for number, name in values.items() if name})
