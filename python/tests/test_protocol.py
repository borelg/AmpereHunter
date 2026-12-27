"""Missing bytes must be noticed, and must never produce a wrong sample."""

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from stream import data_frames, end_frame, output_change, random_frames

from amperehunter.protocol import FRAME, StreamParser, blocks

FRAMES = random_frames(60)
SENT = [(i, f[8:264], f[264:]) for i, f in enumerate(FRAMES)]


def parse(stream, sizes=(1 << 20,)):
    parser, found, at, i = StreamParser(), [], 0, 0
    while at < len(stream):
        size = sizes[i % len(sizes)]
        found += parser.feed(stream[at : at + size])
        at, i = at + size, i + 1
    found += parser.finish()
    return parser, found


@given(st.lists(st.integers(1, 700), min_size=1, max_size=5))
@settings(max_examples=30, deadline=None)
def test_complete_stream_in_any_pieces(sizes):
    stream = b"".join([*FRAMES[:20], output_change(20 * FRAME - 5, 0b01), *FRAMES[20:], end_frame(60)])
    parser, found = parse(stream, sizes)
    assert found == SENT
    assert parser.ended
    assert parser.gaps == []
    assert parser.answer == {"ok": True, "lost_frames": 0}
    assert [c.outputs[0] for c in parser.changes] == ["low"]


def check_damaged(stream):
    parser, found = parse(stream)
    assert all(frame == SENT[frame[0]] for frame in found), "a wrong frame was accepted"
    numbers = [f[0] for f in found]
    assert numbers == sorted(set(numbers))
    missing = {n for start, stop in parser.gaps for n in range(start // FRAME, stop // FRAME)}
    if parser.ended:
        assert missing == set(range(60)) - set(numbers), "a gap was not reported"
    else:  # the end itself was lost
        assert missing >= set(range(max(numbers, default=-1) + 1)) - set(numbers)
        assert not missing & set(numbers)
    return parser, found


@given(st.lists(st.tuples(st.floats(0, 1), st.integers(1, 3000)), min_size=1, max_size=6))
@settings(max_examples=400, deadline=None)
def test_missing_bytes_anywhere(cuts):
    stream = bytearray(b"".join(FRAMES) + end_frame(60))
    for where, size in cuts:
        at = int(where * len(stream))
        del stream[at : at + size]
    check_damaged(bytes(stream))


def test_missing_usb_packets():
    """Windows has been reported to lose whole packets of 64 bytes. Some losses are as long as a frame."""
    stream = b"".join(FRAMES) + end_frame(60)
    end = len(stream) - 100
    for count in range(1, 14):
        for first in range(0, end // 64 - count, 3):
            damaged = stream[: first * 64] + stream[(first + count) * 64 :]
            parser, _ = check_damaged(damaged)
            assert parser.ended
            assert parser.gaps


def test_loss_as_long_as_a_frame():
    """The end of one frame is replaced by the end of the next. Only the numbers show it."""
    ends = np.arange(8, 5 * FRAME, 8)
    frames = data_frames(np.arange(5 * FRAME) % 251, ends, ends)
    size = len(frames[2])
    assert size == len(frames[3])
    stream = b"".join(frames)
    at = len(frames[0]) + len(frames[1]) + 100
    parser, found = parse(stream[:at] + stream[at + size :] + end_frame(5))
    assert [f[0] for f in found] == [0, 1, 4]
    assert parser.gaps == [(2 * FRAME, 4 * FRAME)]


def test_interrupted_stream():
    parser, found = parse(b"".join(FRAMES[:10])[:-7])
    assert [f[0] for f in found] == list(range(8))
    assert not parser.ended


def test_blocks():
    parser = StreamParser()
    assert parser.finish() == []
    parser = StreamParser()
    frames = data_frames(np.zeros(3 * FRAME), [5, 260, 700], [-1, 0x7FFFF, -0x80000], [0, 1, 2], [0, 1, 3])
    found = parser.feed(b"".join(frames) + end_frame(3))
    (block,) = blocks(found)
    assert block.ends.tolist() == [5, 260, 700]
    assert block.raw.tolist() == [-1, 0x7FFFF, -0x80000]
    assert block.ranges.tolist() == [0, 1, 2]
    assert block.status.tolist() == [0, 1, 3]
    assert [b.start for b in blocks([found[0], found[2]])] == [0, 2 * FRAME]


@pytest.mark.parametrize("junk", [b"", b"AH", b"AHAHAHAH\0\0\0\0", bytes(1000)])
def test_junk(junk):
    parser, found = parse(junk)
    assert found == []
    assert not parser.ended
