"""The data behind the graph, compared with a direct calculation."""

import time

import numpy as np
import pytest
from stream import data_frames, end_frame, output_change, random_frames, write

from amperehunter import Recording
from amperehunter.protocol import FRAME, SLOT
from amperehunter.tui.overview import STEP, ZOOMS, View


def opened(path, **options):
    view = View(Recording(path), **options)
    deadline = time.monotonic() + 20
    while not view.loaded and time.monotonic() < deadline:
        time.sleep(0.005)
    assert view.error is None
    return view


@pytest.fixture
def noisy(tmp_path):
    """About 10 s with a gap."""
    frames = random_frames(4000)
    path = write(tmp_path / "a", [f for i, f in enumerate(frames) if i != 2000])
    path.write_bytes(path.read_bytes().replace(end_frame(3999), end_frame(4000)))
    return opened(path)


@pytest.mark.parametrize("size", ZOOMS[:10])
def test_every_zoom_level(noisy, size):
    count = 200
    start = 2000 * FRAME // size * size - 100 * size  # around the gap
    dots = noisy.dots(start, size, count)
    trace = noisy.recording.trace(min(size, STEP) * SLOT)
    number = np.rint(trace.time / SLOT).astype(int)
    for i in range(count):
        inside = (number >= start + i * size) & (number < start + (i + 1) * size)
        assert bool(dots.count[i]) == inside.any()
        if inside.any():
            assert dots.most[i] == pytest.approx(trace.average[inside].max(), rel=1e-4)
            assert dots.least[i] == pytest.approx(trace.average[inside].min(), rel=1e-4)
            assert dots.peak[i] == pytest.approx(trace.maximum[inside].max(), rel=1e-4)
            assert dots.high[i] == np.bitwise_or.reduce(trace.inputs[inside])


def test_charge_and_length(noisy):
    dots = noisy.dots(0, 500_000, 3)
    report = noisy.recording.phases(accept_lost_data=True)
    assert dots.total.sum() * SLOT == pytest.approx(report.total.charge, rel=1e-5)
    assert dots.count.sum() * SLOT == pytest.approx(report.total.time)
    assert noisy.length == pytest.approx(4000 * FRAME, abs=200)
    assert noisy.lost == 2 * FRAME


def test_window_outside_the_recording(noisy):
    for size in (10, 100, 5000):
        dots = noisy.dots(-10 * size, size, 20)
        assert (dots.count[:10] == 0).all()
        assert (dots.count[11:] > 0).all()
    assert (noisy.dots(10**7, 5000, 5).count == 0).all()


def square(tmp_path, edges, slots=40_000):
    logic = np.zeros(slots // FRAME * FRAME, np.uint8)
    for a, b in edges:
        logic[a:b] |= 2
    ends = np.arange(1, len(logic) // 8) * 8
    return opened(write(tmp_path / "s", data_frames(logic, ends, np.full(len(ends), 1000))))


def test_pulses(tmp_path):
    view = square(tmp_path, [(1000, 1500), (3000, 3001), (3003, 3004), (20_000, 25_000)])
    first = view.pulse(1, 1200)
    assert (first.high, first.start, first.stop, first.period, first.on) == (True, 1000, 1500, 2000, 500)
    assert view.pulse(1, 1000).start == 1000
    assert view.pulse(1, 999).start is None
    assert view.pulse(1, 999).stop == 1000
    pause = view.pulse(1, 2000)
    assert (pause.high, pause.start, pause.stop, pause.period, pause.on) == (False, 1500, 3000, 1501, 1)
    tiny = view.pulse(1, 3003)
    assert (tiny.start, tiny.stop, tiny.period, tiny.on) == (3003, 3004, 16_997, 1)
    last = view.pulse(1, 22_000)
    assert (last.start, last.stop, last.period, last.on) == (20_000, 25_000, 16_997, 1)
    assert view.pulse(1, 30_000).stop is None
    assert view.pulse(0, 1200).start is None
    assert view.pulse(1, 10**6) is None


def test_edges_forward_and_back(tmp_path):
    expected = [1000, 1500, 3000, 3001, 3003, 3004, 20_000, 25_000]
    view = square(tmp_path, [(1000, 1500), (3000, 3001), (3003, 3004), (20_000, 25_000)])
    found, at = [], 500
    while (at := view.edge(1, at, forward=True)) is not None:
        found.append(at)
    assert found == expected
    found, at = [], 30_000
    while (at := view.edge(1, at, forward=False)) is not None:
        found.append(at)
        at -= 1
    assert found == expected[::-1]


def test_short_pulse_is_visible_at_every_zoom_level(tmp_path):
    """1 ms at 100 mA in a recording with 10 uA. T2 of the requirements."""
    slots = 3_000_000
    ends = np.arange(1, slots // 8) * 8
    raw = np.full(len(ends), 2)
    raw[187_500:187_513] = 19_200
    view = opened(write(tmp_path / "p", data_frames(np.zeros(slots // FRAME * FRAME), ends, raw)))
    for size in ZOOMS:
        start = 1_500_000 // size * size - 50 * size
        assert view.dots(start, size, 100).most.max() > 0.04


def test_growing_file(tmp_path):
    frames = random_frames(400)
    path = write(tmp_path / "g", frames[:100], end=False)
    view = View(Recording(path), live=True)
    with path.open("ab", buffering=0) as file:
        for i in range(100, 400, 50):
            time.sleep(0.02)
            file.write(b"".join(frames[i : i + 50])[:-3])
            time.sleep(0.02)
            file.write(b"".join(frames[i : i + 50])[-3:])
        deadline = time.monotonic() + 5
        while view.length < 390 * FRAME and time.monotonic() < deadline:
            time.sleep(0.01)
        assert view.length >= 390 * FRAME
        assert not view.loaded
        file.write(output_change(400 * FRAME - 5, 1) + end_frame(400))
    view.end()
    view._finished.wait(5)
    assert view.loaded
    assert view.lost == 0
    assert view.outputs[-1].outputs[0] == "low"


def test_close_while_live(tmp_path):
    view = View(Recording(write(tmp_path / "g", random_frames(10), end=False)), live=True)
    view.close()
    assert not view._thread.is_alive()
