"""A simulated device, for trying the software and testing scripts without hardware.

The target sleeps at 8 uA. Every 2 s it reads a sensor for 100 ms (input 1 high, 5 mA) and transmits for 5 ms (input 0
high, 80 to 280 mA).
Output 0 is wired to its button, which has a pull-up resistor. A press wakes it for 30 ms (input 2 high, 40 mA).
"""

import json
import threading
import time
from dataclasses import dataclass, field

import numpy as np

from .protocol import DATA, END, FRAME, HEADER, OUTPUTS, RANGES, SLOT, STATES

OHMS = (0.06, 1.08, 101.08)
LSB = 312.5e-9  # V
NOISE = 8e-6  # V
SUPPLY = 3.3  # V
CONVERSION = 8.4  # slots
PULL_UP = 47e3  # ohm
MEDIUM_LIMIT = 0.02  # A
PERIOD = 200_000  # slots
SENSOR = (50_000, 60_000)
RADIO = (60_000, 60_500)
PRESS_DELAY, PRESS_TIME = 100, 3_000


@dataclass
class _Output:
    state: int = 0
    after: int = 0
    until: float | None = None


@dataclass
class SimulatedPort:
    """Behaves like the serial port of a device. `speed` lets time pass faster, for tests."""

    timeout: float = 0.1
    speed: float = 1.0
    supply: float = SUPPLY
    is_open: bool = True
    _out: bytearray = field(default_factory=bytearray)
    _outputs: list[_Output] = field(default_factory=lambda: [_Output() for _ in range(4)])
    _range: str = "auto"
    _lowest: str = "medium"
    _streaming: bool = False
    _number: int = 0
    _began: float = 0.0
    _sample: int = 0  # number of the next sample
    _used: float = 0.0  # charge of the slots before this frame that belongs to the next sample
    _presses: list[int] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Start the clock."""
        self._zero = time.monotonic()
        self._random = np.random.default_rng(1)
        self._lock = threading.RLock()  # one thread reads while another one writes

    def _now(self) -> float:
        return (time.monotonic() - self._zero) * self.speed

    @property
    def in_waiting(self) -> int:
        """Bytes that can be read at once."""
        with self._lock:
            self._advance()
            return len(self._out)

    def read(self, size: int = 1, /) -> bytes:
        """Return up to `size` bytes, or fewer after the timeout."""
        end = time.monotonic() + self.timeout
        while self.in_waiting < size and time.monotonic() < end:
            time.sleep(0.001)
        with self._lock:
            data = bytes(self._out[:size])
            del self._out[:size]
        return data

    def write(self, data: bytes, /) -> int:
        """Run commands."""
        with self._lock:
            self._advance()
            for line in data.decode().splitlines():
                if words := line.split():
                    self._run(words)
        return len(data)

    def close(self) -> None:
        """Turn the outputs off, as the device does."""
        self._streaming = False
        for output in self._outputs:
            output.state = 0
            output.until = None
        self.is_open = False

    # --- Commands ---

    def _reply(self, **values: object) -> None:
        self._out += json.dumps({"ok": True} | values, separators=(",", ":")).encode() + b"\n"

    def _run(self, words: list[str]) -> None:
        if words[0] == "output":
            self._set_output(words)
            return
        if self._streaming:
            self._streaming = False
            self._out += HEADER.pack(b"AH", END, 0, self._number)
            if words[0] == "stop":
                self._reply(lost_frames=0)
                return
        if words[0] == "stop":
            self._reply(lost_frames=0)
        elif words[0] == "range":
            automatic = words[1] == "auto"
            self._range = "auto" if automatic else words[1]
            self._lowest = ("fine" if len(words) > 2 else "medium") if automatic else words[1]  # noqa: PLR2004
            self._reply()
        elif words[0] in ("info", "start"):
            self._info()
            if words[0] == "start":
                self._streaming = True
                self._number = self._sample = 0
                self._used = 0.0
                self._began = self._now()
                self._presses = []
        else:  # inputs, zero and cal change nothing here
            self._reply()

    def _info(self) -> None:
        self._reply(
            firmware="simulated",
            supply_uv=round(self.supply * 1e6),
            range=self._range,
            lowest=self._lowest,
            calibrated=True,
            uohm=[round(ohms * 1e6) for ohms in OHMS],
            offset_pv=0,
            leak_pa=0,
            wake_charge_pc=0,
            lsb_pv=round(LSB * 1e12),
            logic_us=round(SLOT * 1e6),
            outputs=[STATES[output.state] for output in self._outputs],
        )

    def _set_output(self, words: list[str]) -> None:
        now = self._now()
        if words[1:] == ["off"]:
            for i, output in enumerate(self._outputs):
                output.until = None
                self._change(i, 0, now)
        else:
            i, state = int(words[1]), STATES.index(words[2])
            output = self._outputs[i]
            if output.until is None:
                output.after = output.state
            output.until = now + int(words[3]) * 1e-3 if len(words) > 3 else None  # noqa: PLR2004
            self._change(i, state, now)
        if not self._streaming:
            self._reply()

    def _change(self, i: int, state: int, now: float) -> None:
        was, self._outputs[i].state = self._outputs[i].state, state
        if not self._streaming or was == state:
            return
        slot = int((now - self._began) / SLOT)
        count = sum(output.state << 2 * k for k, output in enumerate(self._outputs))
        self._out += HEADER.pack(b"AH", OUTPUTS, count, slot)
        if i == 0 and state == STATES.index("low"):
            self._presses.append(slot)

    # --- Time ---

    def _advance(self) -> None:
        now = self._now()
        while True:
            due = [(o.until, i) for i, o in enumerate(self._outputs) if o.until is not None and o.until <= now]
            until, i = min(due) if due else (now, None)
            while self._streaming and self._began + (self._number + 1) * FRAME * SLOT <= until:
                self._frame()
            if i is None:
                return
            self._outputs[i].until = None
            self._change(i, self._outputs[i].after, until)

    def _frame(self) -> None:
        first = self._number * FRAME
        slots = np.arange(first, first + FRAME)
        phase = slots % PERIOD
        sensor = (phase >= SENSOR[0]) & (phase < SENSOR[1])
        radio = (phase >= RADIO[0]) & (phase < RADIO[1])
        button = np.zeros(FRAME, bool)
        for press in self._presses:
            button |= (slots >= press + PRESS_DELAY) & (slots < press + PRESS_DELAY + PRESS_TIME)
        amps = np.full(FRAME, 8e-6)
        amps[sensor] = 5e-3
        amps[radio] = np.where(phase[radio] % 100 < 40, 0.28, 0.08)  # noqa: PLR2004
        amps[button] += 0.04
        if self._outputs[0].state == STATES.index("low"):
            amps += self.supply / PULL_UP
        # Charge up to any moment within the frame. Samples last 8.4 slots, so some span two frames
        total = np.concatenate([[0.0], np.cumsum(amps)]) + self._used
        count = int((first + FRAME) / CONVERSION - 1e-9) - self._sample
        ends = (np.arange(self._sample, self._sample + count) + 1) * CONVERSION - first
        charge = np.interp(ends, np.arange(FRAME + 1), total)
        means = np.diff(charge, prepend=0.0) / CONVERSION
        self._used = float(total[-1] - charge[-1])
        self._sample += count
        chosen = np.where(means < MEDIUM_LIMIT, RANGES.index(self._lowest), 0)
        if self._range != "auto":
            chosen[:] = RANGES.index(self._range)
        volts = means * np.array(OHMS)[chosen] + self._random.normal(0, NOISE, count)
        raw = np.clip(np.rint(volts / LSB), -0x80000, 0x7FFFF).astype(np.int64) & 0xFFFFF
        words = np.minimum(ends, FRAME - 1).astype(np.int64) << 24 | chosen << 20 | raw
        logic = (radio | sensor << 1 | button << 2).astype(np.uint8)
        self._out += HEADER.pack(b"AH", DATA, count, self._number) + logic.tobytes() + words.astype("<u4").tobytes()
        self._number += 1
