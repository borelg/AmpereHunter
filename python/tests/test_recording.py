"""Reports, traces and files, on streams with a known content."""

import csv
import itertools
import json

import numpy as np
import pytest
from stream import data_frames, end_frame, output_change, random_frames, write

from amperehunter import LostDataError, Recording, RecordingError, recording
from amperehunter.analysis import Charge
from amperehunter.protocol import FRAME, SLOT, blocks

LSB_HIGH = 312.5e-9 / 0.06  # A per step


def steady(tmp_path, amps, logic, *, status=None, name="a.ampere", **options):
    """A recording whose samples of 8 slots have these currents."""
    slots = len(logic) // FRAME * FRAME
    ends = np.arange(1, slots // 8) * 8
    raw = np.rint(np.asarray(amps)[: len(ends)] / LSB_HIGH).astype(int)
    status = np.zeros(len(ends), int) if status is None else status[: len(ends)]
    return Recording(write(tmp_path / name, data_frames(logic, ends, raw, 0, status), **options))


def burst(tmp_path, first=3200, last=6400, **options):
    """10 mA, and 200 mA while input 2 is high."""
    logic = np.zeros(40 * FRAME, np.uint8)
    logic[first:last] = 4
    current = np.where(logic, 0.2, 0.01)
    amps = current[: len(current) // 8 * 8].reshape(-1, 8).mean(1)
    return steady(tmp_path, amps, logic, **options)


@pytest.mark.parametrize("shift", range(8))
def test_report(tmp_path, shift):
    """The samples in which the burst begins and ends contain both currents."""
    report = burst(tmp_path, 3200 + shift, 6400 + shift).phases(burst=2)
    phase, other = report["burst"], report["other"]
    assert phase.count == 1
    assert phase.time == pytest.approx(0.032)
    assert phase.average == pytest.approx(0.2, rel=1e-3)
    assert phase.charge == pytest.approx(6.4e-3, rel=1e-3)
    assert phase.energy == pytest.approx(6.4e-3 * 3.3, rel=1e-3)
    assert phase.peak == pytest.approx(0.2, rel=1e-3)
    assert other.count == 2
    assert other.average == pytest.approx(0.01, rel=1e-3)
    assert other.peak == pytest.approx(0.01, rel=2e-3)
    assert report.total.charge == pytest.approx(phase.charge + other.charge)
    assert phase.share + other.share == pytest.approx(1)
    assert phase.average_time == pytest.approx(0.032)
    json.dumps(report.to_dict())
    assert "200 mA" in str(report)
    with pytest.raises(KeyError):
        report["radio"]


def test_peak_does_not_contain_the_next_phase(tmp_path):
    """The logic input reads 10 us late, so the last sample of the low phase contains some of the high current."""
    logic = np.zeros(40 * FRAME, np.uint8)
    logic[3201:6401] = 4
    amps = np.where(np.arange(1280) * 8 >= 3200, 0.2, 0.01)
    amps[399] = 0.03
    amps[800:] = 0.01
    assert steady(tmp_path, amps, logic).phases(burst=2)["other"].peak == pytest.approx(0.01, rel=1e-3)


def test_phase_by_current(tmp_path):
    report = burst(tmp_path).phases(active={"above": "50 mA"})
    assert report["active"].average == pytest.approx(0.2, rel=1e-3)
    assert report["active"].time == pytest.approx(0.032, abs=1e-4)


def test_first_phase_wins(tmp_path):
    report = burst(tmp_path).phases(active={"above": "50 mA"}, burst=2)
    assert report["burst"].count == 0
    assert report["burst"].average == report["burst"].peak == 0


def test_phases_from_the_file(tmp_path):
    recording = burst(tmp_path, phases={"burst": {"input": 2}})
    assert recording.phases()["burst"].count == 1


@pytest.mark.parametrize("phases", [{"a": 8}, {"a": -1}, {"a": True}, {"a": "1"}, {"other": 1}, {"": 1}, {"a": {}},
                                    {"a": {"input": 1, "above": "1 mA"}}, {"a": {"above": 0}}, {"a": {"abov": 1}}])  # fmt: skip
def test_wrong_phases(tmp_path, phases):
    with pytest.raises(ValueError):  # noqa: PT011
        burst(tmp_path).phases(phases)


def test_limits(tmp_path):
    report = burst(tmp_path).phases(burst=2, radio=0)
    assert report.check({"burst": {"charge": "6.5 mC", "average": 0.21}, "other": {"peak": "11 mA"}}) == []
    (too_much,) = report.check({"burst": {"charge": "6 mC", "time": "1 s"}})
    assert str(too_much) == "burst: charge 6.40 mC, limit 6.00 mC"
    (missing,) = report.check({"radio": {"charge": "1 C"}})
    assert str(missing) == "radio did not occur"
    for wrong in ({"brust": {"charge": 1}}, {"burst": {"chrge": 1}}, {"burst": {}}, {"burst": {"charge": "1 A"}}):
        with pytest.raises(ValueError):  # noqa: PT011
            report.check(wrong)


def test_samples_that_are_not_valid(tmp_path):
    """They get the value of the next valid one, and a wake-up adds what C1 supplied."""
    logic = np.zeros(4 * FRAME)
    amps, status = np.full(200, 0.01), np.zeros(200, int)
    amps[50:53], status[50:53] = 0.5, [1, 2, 1]
    report = steady(tmp_path, amps, logic, status=status).phases()
    slots = 126 * 8
    assert report.total.charge == pytest.approx(0.01 * slots * SLOT + 250e-9, rel=1e-3)
    assert report.unusable_time == 0
    assert report.total.peak == pytest.approx(0.01, rel=5e-3)
    status[50:53] = 3
    report = steady(tmp_path, amps, logic, status=status, name="b.ampere").phases()
    assert report.unusable_time == pytest.approx(3 * 8 * SLOT)
    assert "too high" in report.warnings[0]
    assert "Warning" in str(report)


def test_lost_data(tmp_path):
    frames = random_frames(30)
    path = write(tmp_path / "a", [f for i, f in enumerate(frames) if i not in (10, 11)])
    content = path.read_bytes().replace(b"AH\x01\x00\x1c", b"AH\x01\x00\x1e")
    path.write_bytes(content)
    found = Recording(path)
    # The frame before a gap cannot be confirmed, so it counts as lost too
    assert found.lost_time == pytest.approx(3 * FRAME * SLOT)
    with pytest.raises(LostDataError, match="8 ms"):
        found.phases(a=0)
    report = found.phases(a=0, accept_lost_data=True)
    assert report.lost_time == pytest.approx(3 * FRAME * SLOT)
    assert "missing" in report.warnings[0]
    assert report.total.time == pytest.approx(27 * FRAME * SLOT, abs=3e-4)
    times = found.trace("1 ms").time
    assert not ((times > 9.5 * FRAME * SLOT) & (times < 11.5 * FRAME * SLOT)).any()


def test_interrupted(tmp_path):
    path = write(tmp_path / "a", random_frames(30), end=False)
    path.write_bytes(path.read_bytes()[:-50])
    found = Recording(path)
    assert not found.complete
    assert found.duration == pytest.approx(28 * FRAME * SLOT)
    assert found.phases().warnings[-1] == "the recording was interrupted"


@pytest.mark.parametrize("content", [b"", b"hello\nworld\n", b"{}\n{}\n", b"[1]\n[1]\n", b"\xff\xfe\n"])
def test_other_files(tmp_path, content):
    (tmp_path / "a").write_bytes(content)
    with pytest.raises(RecordingError):
        Recording(tmp_path / "a")
    with pytest.raises(RecordingError):
        Recording(tmp_path / "missing")


def test_newer_file(tmp_path):
    path = write(tmp_path / "a", random_frames(3))
    path.write_bytes(path.read_bytes().replace(b'"version": 1', b'"version": 2'))
    with pytest.raises(RecordingError, match="newer"):
        Recording(path)


def test_result_does_not_depend_on_the_pieces(tmp_path, monkeypatch):
    path = write(tmp_path / "a", random_frames(100))
    results = []
    for chunk in (1 << 20, 5000, 700, 97):
        monkeypatch.setattr(recording, "CHUNK", chunk)
        found = Recording(path)
        report, trace = found.phases(a=0, b=1), found.trace("0.7 ms")
        results.append([*itertools.chain(*((p.count, p.time, p.average, p.peak, p.charge) for p in report)),
                        *np.concatenate([np.asarray(c, float) for c in trace])])  # fmt: skip
    for other in results[1:]:
        assert other == pytest.approx(results[0], rel=1e-9)


def test_trace(tmp_path):
    found = burst(tmp_path)
    trace = found.trace("1 ms")
    assert np.diff(trace.time) == pytest.approx(1e-3)
    assert trace.average[40] == pytest.approx(0.2, rel=1e-3)
    assert trace.inputs[[10, 40]].tolist() == [0, 4]
    report = found.phases()
    lengths = np.full(len(trace.time), 1e-3)
    lengths[0] -= 8 * SLOT  # the first sample only marks where the second begins
    lengths[-1] = report.total.time - lengths[:-1].sum()
    assert (trace.average * lengths).sum() == pytest.approx(report.total.charge)


def test_short_pulse_is_visible_in_long_steps(tmp_path):
    trace = burst(tmp_path, 3200, 3300).trace("50 ms")
    assert trace.maximum.max() == pytest.approx(0.2, rel=1e-3)
    assert trace.inputs[0] == 4


@pytest.mark.parametrize("step", ["10 us", "0.105 ms", 0, "1 mA"])
def test_wrong_step(tmp_path, step):
    with pytest.raises(ValueError):  # noqa: PT011
        burst(tmp_path).trace(step)


def test_csv(tmp_path):
    found = burst(tmp_path)
    found.to_csv(tmp_path / "all.csv")
    rows = list(csv.DictReader((tmp_path / "all.csv").read_text().splitlines()))
    samples = found.samples()
    assert len(rows) == len(samples.time)
    assert [float(r["time_s"]) for r in rows] == pytest.approx(samples.time)
    assert [float(r["current_a"]) for r in rows] == pytest.approx(samples.current, rel=1e-4)
    assert {r["input2"] for r in rows[410:790]} == {"1"}
    assert {r["input1"] for r in rows} == {"0"}
    found.to_csv(tmp_path / "steps.csv", every="1 ms")
    rows = list(csv.DictReader((tmp_path / "steps.csv").read_text().splitlines()))
    assert [float(r["average_a"]) for r in rows] == pytest.approx(found.trace("1 ms").average, rel=1e-4)
    assert rows[40]["time_s"] == "0.04000"


def test_output_changes(tmp_path):
    frames = random_frames(10)
    path = write(tmp_path / "a", [*frames[:5], output_change(1200, 0b1001), *frames[5:]])
    path.write_bytes(path.read_bytes().replace(b"AH\x01\x00\x0b", b"AH\x01\x00\x0a"))
    changes = Recording(path).output_changes
    assert changes[1].time == pytest.approx(0.012)
    assert changes[1].outputs == ("low", "high", "off", "off")


def test_many_changes_in_few_samples(tmp_path):
    """A fast signal on an input must not lose or create charge."""
    logic = np.tile([1, 0, 0], 40 * FRAME // 3 + 1)[: 40 * FRAME]
    found = steady(tmp_path, np.full(2000, 0.05), logic)
    report = found.phases(fast=0)
    assert report["fast"].charge + report["other"].charge == pytest.approx(report.total.charge)
    assert report["fast"].average == pytest.approx(0.05, rel=1e-2)


def test_no_samples(tmp_path):
    found = Recording(write(tmp_path / "a", data_frames(np.zeros(3 * FRAME), np.array([], int), np.array([], int))))
    assert found.phases(a=0).total.time == 0
    assert len(found.trace("1 ms").time) == 0
    assert list(Charge(found.info).run(blocks([]))) == []
    assert "total" in str(found.phases())


def test_part_of_a_recording(tmp_path):
    """A part gives the same as the whole, also deep in a long file, and the parts add up."""
    path = write(tmp_path / "a", random_frames(3000), phases={"a": 0, "b": {"input": 1}})
    found = Recording(path)
    whole = found.phases(accept_lost_data=True)
    cuts = [0, 0.4, 1.23456, 5, 5.00001, 7.3, found.duration]
    parts = [found.phases(between=pair) for pair in itertools.pairwise(cuts)]
    for name in ("a", "b", "other", "total"):
        for what in ("time", "charge"):
            assert sum(getattr(p[name], what) for p in parts) == pytest.approx(getattr(whole[name], what), rel=1e-9)
    assert max(p.total.peak for p in parts) == whole.total.peak
    assert sum(p.unusable_time for p in parts) == pytest.approx(whole.unusable_time)
    assert parts[1].warnings[0].startswith("for "), "not: interrupted"


def test_part_next_to_a_gap(tmp_path):
    frames = random_frames(2000)
    path = write(tmp_path / "a", [f for i, f in enumerate(frames) if i != 1500])
    path.write_bytes(path.read_bytes().replace(end_frame(1999), end_frame(2000)))
    found = Recording(path)
    assert found.phases(between=(0, 3.8)).lost_time == 0
    assert found.phases(between=(3.9, 5)).lost_time == 0
    with pytest.raises(LostDataError):
        found.phases(between=(3.8, 3.9))
    middle = 1500 * FRAME * SLOT
    assert found.phases(between=(middle, 5), accept_lost_data=True).lost_time == pytest.approx(FRAME * SLOT)


@pytest.mark.parametrize("between", [(1, 1), (2, 1), (-1, 1), ("1 A", 2)])
def test_wrong_part(tmp_path, between):
    with pytest.raises(ValueError):  # noqa: PT011
        burst(tmp_path).phases(between=between)
