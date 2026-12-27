"""The terminal interface with a simulated device, operated with keys and the mouse."""

import asyncio
import contextlib
import json
import time

import pytest
from textual.widgets import Input

from amperehunter import AmpereHunter, Recording
from amperehunter.cli import main
from amperehunter.errors import DeviceLostError
from amperehunter.project import Project
from amperehunter.tui import Tui
from amperehunter.tui.dialogs import Choice, Names, Output, Question

PHASES = Project({"radio": 0, "sensor": 1, "button": 2})


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


@pytest.fixture(scope="module")
def file(tmp_path_factory):
    """5 s, with a button press."""
    path = tmp_path_factory.mktemp("tui") / "five.ampere"
    with AmpereHunter(demo=True) as meter, meter.recording(path, phases=PHASES.phases):
        meter.sleep(1.2)
        meter.output(0, "low", ms=50)
        meter.sleep(3.8)
    return path


async def until(condition, seconds=15):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "timeout"
        await asyncio.sleep(0.02)


@contextlib.asynccontextmanager
async def running(size=(134, 40), **options):
    app = Tui(options.pop("connect", None), **options)
    try:
        async with app.run_test(size=size) as pilot:
            yield app, pilot
    finally:
        app.shut_down()


def device():
    return AmpereHunter(demo=True)


async def dialog(app, *kinds):
    """Wait until it is complete: then something has the focus."""
    await until(lambda: isinstance(app.screen, kinds) and app.screen.focused)


async def keys(app, *names):
    """Press keys. Unlike pilot.press(), this does not wait until the computer is idle."""
    for name in names:
        app.simulate_key(name)
        await asyncio.sleep(0.05)


def screen(app):
    """Everything visible as text."""
    app.refresh_all()
    return "\n".join("".join(s.text for s in line) for line in app.screen._compositor.render_strips())


async def loaded(app):
    await until(lambda: app.view and app.view.loaded and not app._fit)


async def test_live_recording(tmp_path):
    async with running(connect=device, project=PHASES, demo=True) as (app, _):
        await until(lambda: app.info)
        await keys(app, "r")
        await until(lambda: app.recording and app.view.length > 100_000)
        pictures = []
        for _ in range(10):  # T1: at least 5 pictures per second
            pictures.append(app.view.length)
            await asyncio.sleep(0.2)
        assert len(set(pictures)) == 10
        assert "REC" in screen(app)
        assert app.window.start + app.columns * app.window.dot >= app.view.length - 150_000
        await keys(app, "space")
        start = app.window.start
        await asyncio.sleep(0.5)
        assert app.window.start == start
        assert app.recording
        await keys(app, "space")
        await until(lambda: app.window.start > start)
        await keys(app, "r")
        await until(lambda: not app.recording and app.view.loaded)
        assert app.view.lost == 0
        await keys(app, "w")
        await dialog(app, Question)
        app.screen.query_one(Input).value = "a"
        await keys(app, "enter")
        await until(lambda: (tmp_path / "a.ampere").exists() and not app.unsaved)
    saved = Recording(tmp_path / "a.ampere")
    assert saved.complete
    assert saved.lost_time == 0
    assert [p.name for p in saved.phases()] == ["radio", "sensor", "button", "other"]


async def test_outputs(tmp_path):
    async with running(connect=device, project=PHASES) as (app, _):
        await until(lambda: app.info)
        await keys(app, "r")
        await until(lambda: app.recording and app.view.length > 20_000)
        await keys(app, "0")
        await dialog(app, Output)
        await keys(app, "p")
        await until(lambda: len(app.view.outputs) == 3)
        assert app._same == "amperehunter output 0 low 50ms"
        assert app.view.outputs[2].time - app.view.outputs[1].time == pytest.approx(0.05, abs=0.001)
        await keys(app, "3")
        await dialog(app, Output)
        await keys(app, "h")
        await until(lambda: app.view.outputs[-1].outputs[3] == "high")
        assert "OUT 3" in screen(app)  # this also refreshes the channels
        assert [c.number for c in app.channels if c.kind == "out"] == [0, 3]
        assert "high" in screen(app)
        app.unsaved = False


async def test_examine_a_file(file, capsys):
    async with running(file=str(file)) as (app, _):
        await loaded(app)
        assert app.columns * app.window.dot >= app.view.length
        shown = screen(app)
        for word in ("radio", "sensor", "button", "OUT 0", "low", "Visible window", "100 mA", "five.ampere"):
            assert word in shown
        await keys(app, "down", "down")  # button is first
        assert app.window.channel.name == "sensor"
        app.window.pointer = 0
        await keys(app, "n")
        begin = app.window.pointer
        await until(lambda: app.measured.pulse_report and app.measured.pulse_at[1] == begin)
        pulse = app.measured.pulse
        assert (pulse.stop - pulse.start, pulse.period) == (10_000, 200_000)
        assert app.measured.pulse_report.total.charge == pytest.approx(500e-6, rel=0.01), "without the radio"
        shown = screen(app)
        for word in ("Pointer: sensor", "100 ms", "2.00 s", "500 mHz", "5.0 %"):
            assert word in shown
        await keys(app, "m", "n", "n", "m")
        assert app.window.markers == [begin, begin + 200_000]
        await until(lambda: app.measured.span)
        assert "Phases A1 to A2" in screen(app)
        command = app._same
        span = app.measured.span
    # T6: the command that is shown gives the same result
    words = command.split()
    assert words[0] == "amperehunter"
    assert main([*words[1:], "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["total"]["charge"] == pytest.approx(span.total.charge, rel=1e-9)
    assert result["phases"][0]["charge"] == pytest.approx(span["radio"].charge, rel=1e-9)


async def test_zoom_and_move(file):
    async with running(file=str(file)) as (app, _):
        await loaded(app)
        await keys(app, "down", "down")
        app.window.pointer = 0
        await keys(app, "n")
        place = app.window.pointer
        for _ in range(12):
            before = (place - app.window.start) / app.window.dot
            await keys(app, "plus")
            assert (place - app.window.start) / app.window.dot == pytest.approx(before, abs=1)
            screen(app)
        assert app.window.dot == 10
        start = app.window.start
        await keys(app, "right")
        assert app.window.start > start
        await keys(app, "end")
        assert app.window.start + app.columns * app.window.dot >= app.view.length
        for _ in range(30):
            await keys(app, "minus")
        assert app.window.start == 0
        screen(app)


async def test_mouse(file):
    async with running(file=str(file)) as (app, pilot):
        await loaded(app)
        await pilot.hover("Graph", offset=(40, 6))
        assert app.window.channel.name == "sensor"
        assert app.window.pointer == app._graph.slot(40)
        await pilot.mouse_down("Graph", offset=(30, 20))
        await pilot.hover("Graph", offset=(50, 20))
        await pilot.mouse_up("Graph", offset=(50, 20))
        assert app.window.markers == [app._graph.slot(30), app._graph.slot(50)]
        await pilot.hover("Graph", offset=(60, 20))
        assert app.window.markers[1] == app._graph.slot(50)


async def test_names(file):
    async with running(file=str(file)) as (app, _):
        await loaded(app)
        await keys(app, "e")
        await dialog(app, Names)
        app.screen.query_one("#input0", Input).value = "wifi"
        app.screen.query_one("#input1", Input).value = ""
        await keys(app, "enter")
        await until(lambda: app.rules[0].name == "wifi")
        assert app._same == "[phases] in ampere.toml: wifi = 0, button = 2"
        shown = screen(app)
        assert "wifi" in shown
        assert "sensor" not in shown
        assert "IN 1" in shown, "it was high, so it stays visible"


async def test_guided_calibration():
    async with running(connect=device) as (app, _):
        await until(lambda: app.info)
        asked, answers = [], iter(["zero", "22k", "nonsense", "3.28", "measure", "cancel"])
        # Measuring takes 50 s with the real times
        app.meter.zero = app.meter.info
        app.meter.calibrate = lambda name, amps: asked.append((name, amps)) or app.meter.info()
        await keys(app, "c")
        for answer in answers:
            await until(lambda: app.screen not in asked)
            await dialog(app, Choice, Question)
            asked.append(app.screen)
            app.screen.dismiss(answer)
        await until(lambda: ("fine", pytest.approx(3.28 / 22e3)) in asked)
        assert app._same.startswith("amperehunter calibrate fine 149.09")


async def test_lost_device():
    async with running(connect=device) as (app, _):
        await until(lambda: app.info)
        await keys(app, "r")
        await until(lambda: app.recording and app.view.length > 20_000)

        def broken(*_):
            raise OSError("unplugged")

        app.meter._port.read = app.meter._port.write = broken
        await until(lambda: not app.recording and app.meter is None)
        assert "no device" in screen(app)
        assert app.view.length > 0, "the recording remains"
        app.unsaved = False


async def test_no_device():
    def connect():
        raise DeviceLostError("no Ampere Hunter found")

    async with running(connect=connect) as (app, _):
        await until(lambda: app._notifications)
        assert "no Ampere Hunter found" in next(iter(app._notifications)).message
        await keys(app, "0", "c", "f", "space", "n", "m", "left", "plus", "w", "i")
        screen(app)


async def test_quit_asks_to_save():
    async with running(connect=device) as (app, _):
        await until(lambda: app.info)
        await keys(app, "r")
        await until(lambda: app.recording and app.view.length > 20_000)
        await keys(app, "q")
        await dialog(app, Choice)
        assert not app.recording
        app.screen.dismiss("cancel")
        await asyncio.sleep(0.1)
        assert app.is_running
        await keys(app, "q")
        await dialog(app, Choice)
        app.screen.dismiss("discard")
        await until(lambda: app._exit)


@pytest.mark.parametrize("size", [(100, 30), (80, 24), (30, 10), (200, 60)])
async def test_sizes(file, size):
    async with running(size=size, file=str(file)) as (app, _):
        await loaded(app)
        assert "five.ampere" in screen(app) or size[0] < 100
        assert ("Visible window" in screen(app)) == (size[0] >= 120)
        await keys(app, "i")
        await asyncio.sleep(0.1)
        assert ("Visible window" in screen(app)) == (100 <= size[0] < 120) or size[0] < 100


def test_needs_a_terminal(capsys):
    assert main(["tui", "--demo"]) == 2
    assert "needs a terminal" in capsys.readouterr().err
