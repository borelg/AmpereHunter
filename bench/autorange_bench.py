"""Bench test program for the auto-ranging front end (see docs/autorange-design.md).

Runs on an RP2040-Zero with MicroPython. Copy it to the board and use the REPL:

    from autorange_bench import *
    check()             # is everything wired correctly?
    zero()              # target unplugged, supply connected
    lock('L'); noise()  # noise with the range fixed
    cal('L', 10.02e-6)  # tell it the true current
    auto(); measure(10) # normal use: 10 s average, automatic ranges

The range logic does not touch hardware, so it is also tested on a PC.
"""
import json
import time

LSB = 312.5e-9                     # V per step of the shunt reading
FULL_SCALE = 0.16384               # V
C1 = 8.5e-6                        # F, target-side capacitor: 10 uF, less the usual loss under voltage
CONVERSION_US = (50, 84, 150, 280, 540, 1052, 2074, 4120)
THRESHOLD = 1 / 101                # comparator threshold, as a share of the supply
NOMINAL = {"L": 101.08, "M": 1.08, "H": 0.06}      # ohm, including the MOSFET
LOWER = {"H": "M", "M": "L"}
DOWN_SHARE = 0.5                   # go down only well below the comparator threshold
DOWN_COUNT = 8                     # consecutive samples needed to go down
SKIP = 2                           # samples dropped after each range change
CAL_FILE = "autorange_cal.json"


class Meter:
    """Turns raw readings into current and decides when to change range."""

    def __init__(self, board, supply=None):
        self.board = board
        self.lowest = "L"          # automatic ranges stop here
        self.ohms = dict(NOMINAL)
        self.offset = 0.0          # V, the sensor's own offset
        self.leak = 0.0            # A, leakage with the target unplugged
        self.locked = None
        self.quiet = 0
        self.skip = SKIP
        self.trips = 0
        self.before_trip = 0.0     # A, highest reading before the last trip
        self.peak = 0.0
        self.supply = supply or board.supply()
        # Until a wake-up is noticed, C1 feeds the target. It refills during the dropped samples.
        self.wake_charge = C1 * THRESHOLD * self.supply     # C

    def amps(self, raw, name):
        return (raw * LSB - self.offset) / self.ohms[name] - self.leak

    def change(self, name):
        self.board.set_range(name)
        self.quiet = 0
        self.skip = SKIP
        self.peak = 0.0

    def lock(self, name):
        self.locked = name
        self.change(name or "H")

    def sample(self):
        """Return (range, raw, microseconds, valid) for the next conversion. `valid` is None at a wake-up."""
        name = self.board.range
        raw, micros = self.board.conversion()
        if self.board.take_trip():
            self.trips += 1
            self.before_trip = self.peak
            # Even when locked, the hardware has already moved to H to protect the target.
            self.locked = "H" if self.locked else None
            self.quiet, self.skip, self.peak = 0, SKIP - 1, 0.0
            return "H", raw, micros, None
        if self.skip:
            self.skip -= 1
            return name, raw, micros, False
        if self.locked:
            return name, raw, micros, abs(raw * LSB) < 0.99 * FULL_SCALE
        now = self.amps(raw, name)
        self.peak = max(self.peak, now)
        if name != "H" and raw * LSB > 0.9 * FULL_SCALE:    # comparator missing or broken
            self.change("H")
            return name, raw, micros, False
        lower = LOWER.get(name) if name != self.lowest else None
        if lower and now * self.ohms[lower] < DOWN_SHARE * THRESHOLD * self.supply:
            self.quiet += 1
            if self.quiet >= DOWN_COUNT:
                self.change(lower)
        else:
            self.quiet = 0
        return name, raw, micros, True


class Totals:
    """Adds up charge as integers: the RP2040's 32-bit floats would lose precision."""

    def __init__(self):
        self.buckets = {}          # (mark, range) -> [raw x us, us, n, raw, raw^2]
        self.wakes = {}            # mark -> wake-ups
        self.pending = 0

    def add(self, mark, name, raw, micros, valid):
        if not valid:              # filled in with the next valid reading
            self.pending += micros
            if valid is None:
                self.wakes[mark] = self.wakes.get(mark, 0) + 1
            return
        bucket = self.buckets.setdefault((mark, name), [0, 0, 0, 0, 0])
        bucket[0] += raw * (micros + self.pending)
        bucket[1] += micros + self.pending
        bucket[2] += 1
        bucket[3] += raw
        bucket[4] += raw * raw
        self.pending = 0

    def average(self, meter, mark=None):
        """Average current in A over all samples, or over those with this mark."""
        charge = total = 0
        for (which, name), (raw_us, micros, _, _, _) in self.buckets.items():
            if mark is None or which == mark:
                charge += meter.amps(raw_us / micros, name) * micros
                total += micros
        for which, count in self.wakes.items():
            if mark is None or which == mark:
                charge += count * meter.wake_charge * 1e6
        return charge / total if total else None

    def spread(self, meter, name):
        """Standard deviation of single samples in one range, in A."""
        n = total = squares = 0
        for (_, which), (_, _, count, raw, raw2) in self.buckets.items():
            if which == name:
                n, total, squares = n + count, total + raw, squares + raw2
        if not n:
            return None
        variance = (n * squares - total * total) / (n * n)
        return variance ** 0.5 * LSB / meter.ohms[name]


try:
    import rp2
    from machine import I2C, Pin
except ImportError:
    rp2 = None                     # running on a PC

if rp2:
    ADDRESS = 0x40

    # Waits for the comparator, then turns Q1 on without help from the processor.
    @rp2.asm_pio(set_init=rp2.PIO.OUT_HIGH)
    def _trip():
        pull(block)                # armed by the program
        wait(0, pin, 0)            # comparator output low: over the threshold
        set(pins, 1)               # Q1 on: high range
        push(noblock)              # tell the program

    class Board:
        def __init__(self, conversion=4):
            self.range = "H"
            self.armed = False
            self.mark = Pin(0, Pin.IN, Pin.PULL_DOWN)
            self.q2 = Pin(14, Pin.OUT, value=1)
            trip = Pin(29, Pin.IN, Pin.PULL_UP)
            self.sm = rp2.StateMachine(0, _trip, in_base=trip, set_base=Pin(15))
            self.sm.active(1)
            self.trip_pin = trip
            self.i2c = I2C(1, sda=Pin(26), scl=Pin(27), freq=1_000_000)
            self.speed(conversion)

        def write(self, register, value):
            self.i2c.writeto_mem(ADDRESS, register, value.to_bytes(2, "big"))

        def read(self, register, size):
            return int.from_bytes(self.i2c.readfrom_mem(ADDRESS, register, size), "big")

        def speed(self, conversion):
            self.conversion_code = conversion
            self.write(0x00, 0x0000)                       # +-163.84 mV range
            self.write(0x0B, 0x8001)                       # ALATCH: reading clears the ready flag
            self.write(0x01, 0xA000 | conversion << 6)     # shunt only, continuous
            self.last = time.ticks_us()

        def conversion(self):
            while not self.read(0x0B, 2) & 0x0002:         # conversion ready flag
                pass
            now = time.ticks_us()
            raw = self.read(0x04, 3) >> 4
            if raw & 0x80000:
                raw -= 1 << 20
            micros = time.ticks_diff(now, self.last)
            self.last = now
            return raw, micros

        def supply(self):
            self.write(0x01, 0x9000 | 5 << 9)              # bus voltage only
            time.sleep_ms(5)
            volts = (self.read(0x05, 3) >> 4) * 195.3125e-6
            self.speed(self.conversion_code)
            return volts

        def set_range(self, name):
            self.q2.value(1)                               # make before break
            if name == "H":
                self.sm.exec("set(pins, 1)")
            elif self.range == "H":
                time.sleep_us(20)
                self.sm.exec("set(pins, 0)")
            if name != "H" and not self.armed:             # protect before Q1 is fully off
                while self.sm.rx_fifo():
                    self.sm.get()
                self.sm.put(0)
                self.armed = True
            if name != "H" and self.range == "H":
                time.sleep_us(500)                         # Q1 turns off slowly
            if name == "L":
                self.q2.value(0)
            self.range = name

        def take_trip(self):
            if not self.sm.rx_fifo():
                return False
            self.sm.get()
            self.armed = False
            if self.range == "H":                          # expected at high current
                return False
            self.q2.value(1)
            self.range = "H"
            return True

    meter = None

    def _meter():
        global meter
        if meter is None:
            meter = Meter(Board())
            try:
                with open(CAL_FILE) as file:
                    saved = json.load(file)
                meter.ohms, meter.offset, meter.leak = saved["ohms"], saved["offset"], saved["leak"]
            except OSError:
                print("No calibration yet: using nominal values")
        return meter

    def _save():
        with open(CAL_FILE, "w") as file:
            json.dump({"ohms": meter.ohms, "offset": meter.offset, "leak": meter.leak}, file)

    def collect(seconds):
        """Collect for a number of seconds and return the totals."""
        m, totals = _meter(), Totals()
        m.sample()
        end = time.ticks_add(time.ticks_ms(), int(seconds * 1000))
        while time.ticks_diff(end, time.ticks_ms()) > 0:
            totals.add(m.board.mark.value(), *m.sample())
        return totals

    def check():
        """Print what the wiring looks like from the RP2040."""
        m = _meter()
        m.supply = m.board.supply()
        maker, device = m.board.read(0x3E, 2), m.board.read(0x3F, 2) >> 4
        print("Sensor:", "INA228 found" if (maker, device) == (0x5449, 0x228) else "NOT an INA228")
        print("Supply: %.3f V" % m.supply)
        print("Comparator:", "idle" if m.board.trip_pin.value() else "TRIPPED: above 0.5 A, or wired wrongly")
        m.sample()                                         # notice a wake-up since the last command
        print("Range:", m.board.range)

    def lock(name):
        _meter().lock(name)

    def auto(lowest="L"):
        """Automatic ranges. 'M' leaves out the sleep range: better averages of short phases, less sleep detail."""
        _meter().lowest = lowest
        _meter().lock(None)

    def zero(seconds=10):
        """Target unplugged, supply connected: store offset and leakage."""
        m = _meter()
        m.offset = m.leak = 0.0
        m.lock("H")
        m.offset = collect(seconds).average(m) * m.ohms["H"]
        m.lock("L")
        time.sleep(1)
        m.leak = collect(seconds).average(m)
        _save()
        print("Offset %.2f uV, leakage %.1f nA" % (m.offset * 1e6, m.leak * 1e9))
        m.lock(None)

    def cal(name, true_amps, seconds=10):
        """Store the real resistance of one range from a known current."""
        m = _meter()
        m.lock(name)
        time.sleep(1)
        seen = collect(seconds).average(m)
        if m.board.range != name:
            print("The current is too high for range", name)
            return
        m.ohms[name] *= (seen + m.leak) / (true_amps + m.leak)
        _save()
        print("%s: %.5f ohm (nominal %.5f)" % (name, m.ohms[name], NOMINAL[name]))

    def noise(seconds=5):
        m = _meter()
        totals = collect(seconds)
        for name in ("L", "M", "H"):
            value = totals.spread(m, name)
            if value is not None:
                print("%s: average %.4f uA, noise %.4f uA RMS per sample"
                      % (name, totals.average(m) * 1e6, value * 1e6))

    def measure(seconds=10):
        """Average current, split by the level of the marker input on GP0."""
        m = _meter()
        trips = m.trips
        totals = collect(seconds)
        print("Average %.4f uA, %d wake-ups" % (totals.average(m) * 1e6, m.trips - trips))
        for mark in (0, 1):
            value = totals.average(m, mark)
            if value is not None:
                print("  GP0 = %d: %.4f uA" % (mark, value * 1e6))
        if m.trips > trips:
            print("  Highest reading before the last trip: %.1f uA" % (m.before_trip * 1e6))

    def log(seconds=2):
        """Print time_us,range,current_uA,valid. Slow: use it for short captures."""
        m, rows = _meter(), []
        while seconds > 0 and len(rows) < 4000:
            name, raw, micros, valid = m.sample()
            rows.append((micros, name, raw, valid))
            seconds -= micros / 1e6
        now = 0
        print("time_us,range,current_uA,valid")
        for micros, name, raw, valid in rows:
            now += micros
            print("%d,%s,%.4f,%d" % (now, name, m.amps(raw, name) * 1e6, valid))
