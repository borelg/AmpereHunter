// The parts around the RP2040-Zero: three ranges, comparator and INA228, connected to the emulator's pins.
// Between two events the load is constant, so voltages follow exact exponentials and no time step is needed.
import { GPIOPinState } from 'rp2040js';

const PIN = { QM: 14, QH: 15, CMP: 29, ALERT: 28 };
const LSB = 312.5e-9;
const VBUS_LSB = 195.3125e-6;
const CONVERSION_US = [50, 84, 150, 280, 540, 1052, 2074, 4120];

export class Board {
  constructor(mcu, { supply = 3.3, load = 8e-6, r1 = 0.05, r2 = 1, r3 = 100, q1 = 9e-3, q2 = 27e-3,
    cap = 10e-6, comparatorDelay = 0.3e-6, noise = 0, address = 0x40,
    offset = 0, leak = 0 } = {}) {     // the sensor's offset in V, and leakage in A
    Object.assign(this, { mcu, supply, load, r1, r2, r3, q1, q2, cap, comparatorDelay, noise, address, offset, leak });
    this.clock = mcu.clock;
    this.drop = 0;                 // V across the resistors in use
    this.integral = 0;             // V s since the conversion started
    this.time = this.now();
    this.registers = new Map([[0x00, 0], [0x01, 0xfb68], [0x3e, 0x5449], [0x3f, 0x2281]]);
    this.raw = this.bus = 0;
    this.ready = false;
    this.conversions = 0;
    this.lost = [];                         // when a conversion was overwritten before being read, s
    this.reads = [];                        // when a conversion was read, s
    this.repeated = 0;                      // times a conversion was read again
    this.results = [];                      // every conversion, if `keep` is set
    this.keep = false;
    this.alerts = true;                     // false: the ALERT wire is broken
    this.events = [];                       // [seconds, name], for the tests
    this.comparator = mcu.clock.createAlarm(() => this.updateComparator());
    this.output = mcu.clock.createAlarm(() => this.setPin());
    this.input = mcu.clock.createAlarm(() => mcu.gpio[PIN.CMP].setInputValue(!this.above));
    this.sensor = mcu.clock.createAlarm(() => this.convert());
    mcu.gpio[PIN.CMP].setInputValue(true);
    mcu.gpio[PIN.ALERT].setInputValue(true);
    // Assumption from Figure 7-6: with ALATCH = 0, the ALERT pin releases by itself.
    this.release = mcu.clock.createAlarm(() => mcu.gpio[PIN.ALERT].setInputValue(true));
    for (const pin of [PIN.QM, PIN.QH]) mcu.gpio[pin].addListener(() => this.change(() => {}));
    this.on = this.switches();
    this.connectI2C(mcu.i2c[1]);
    this.start();
  }

  now() { return this.clock.nanos * 1e-9; }

  switches() {                     // R8 pulls QH up; the RP2040's own reset state pulls QM down
    const { gpio } = this.mcu;
    return { q1: gpio[PIN.QH].value !== GPIOPinState.Low, q2: gpio[PIN.QM].value === GPIOPinState.High };
  }

  get ohms() {
    const parallel = (a, b) => a * b / (a + b);
    const lower = this.on.q2 ? parallel(this.r3, this.q2) : this.r3;
    return this.r1 + (this.on.q1 ? parallel(this.r2 + lower, this.q1) : this.r2 + lower);
  }

  advance() {
    const dt = this.now() - this.time, final = (this.load + this.leak) * this.ohms, tau = this.ohms * this.cap;
    const left = (this.drop - final) * Math.exp(-dt / tau);
    this.integral += final * dt + (this.drop - final - left) * tau;
    this.drop = final + left;
    this.time += dt;
  }

  change(action) {                 // something in the circuit changes now
    this.advance();
    action();
    const on = this.switches();
    if (on.q1 !== this.on.q1) this.events.push([this.time, on.q1 ? 'Q1 on' : 'Q1 off']);
    if (on.q2 !== this.on.q2) this.events.push([this.time, on.q2 ? 'Q2 on' : 'Q2 off']);
    this.on = on;
    this.updateComparator();
  }

  setLoad(amps) {
    this.change(() => { this.load = amps; });
    this.events.push([this.time, 'load']);
  }

  updateComparator() {
    this.advance();
    const threshold = this.supply / 101, final = (this.load + this.leak) * this.ohms;
    const above = this.drop >= threshold * (1 - 1e-9);
    if (above !== this.above) {
      this.above = above;
      this.output.schedule(this.comparatorDelay * 1e9);
    }
    this.comparator.cancel();
    if (final > threshold !== above) {              // it will cross the threshold later
      const wait = this.ohms * this.cap * Math.log((final - this.drop) / (final - threshold));
      this.comparator.schedule(Math.max(1, wait * 1e9));
    }
  }

  setPin() {
    this.events.push([this.now(), this.above ? 'comparator low' : 'comparator high']);
    this.input.schedule(16);       // the RP2040's inputs pass through two flip-flops
  }

  start() {
    this.advance();
    this.integral = 0;
    this.started = this.now();
    const config = this.registers.get(0x01), mode = config >> 12;
    this.period = 0;
    if (mode & 2) this.period += CONVERSION_US[config >> 6 & 7];
    if (mode & 1) this.period += CONVERSION_US[config >> 9 & 7];
    this.sensor.cancel();
    if (this.period) this.sensor.schedule(this.period * 1e3);
  }

  convert() {
    this.advance();
    const average = this.integral / (this.now() - this.started);
    const volts = average + this.offset + this.noise * Math.sqrt(-2 * Math.log(1 - Math.random())) * Math.cos(2 * Math.PI * Math.random());
    const mode = this.registers.get(0x01) >> 12;
    if (mode & 2) this.raw = Math.max(-0x80000, Math.min(0x7ffff, Math.round(volts / LSB)));
    if (mode & 1) this.bus = Math.round(this.supply / VBUS_LSB);
    if (this.unread) this.lost.push(this.now());
    this.conversions++;
    if (this.keep) this.results.push(this.raw);
    const alerts = this.registers.get(0x0b) ?? 0;
    if (alerts & 0x4000 && this.alerts) {
      this.mcu.gpio[PIN.ALERT].setInputValue(false);
      if (!(alerts & 0x8000)) this.release.schedule(5e3);
    }
    this.ready = this.unread = true;
    if (mode & 8) this.start();
  }

  bytes(register) {
    const three = (value) => [value >> 12 & 0xff, value >> 4 & 0xff, value << 4 & 0xf0];
    if (register === 0x04) {
      if (!this.unread) this.repeated++;
      this.unread = false;
      this.reads.push(this.now());
      return three(this.raw);
    }
    if (register === 0x05) return three(this.bus);
    let value = this.registers.get(register) ?? 0;
    if (register === 0x0b) {
      // The datasheet says both that reading clears the flag, and that it does so only with ALATCH (bit 15).
      // The stricter version is simulated.
      const latch = value & 0x8000;
      value = latch | 1 | (this.ready ? 2 : 0);
      if (latch) { this.ready = false; this.mcu.gpio[PIN.ALERT].setInputValue(true); }
    }
    return [value >> 8, value & 0xff];
  }

  connectI2C(i2c) {                // real time per byte: 9 clocks at the programmed speed
    const later = (clocks, action) => {
      // RP2040 datasheet, 4.3.14.1: the controller adds these cycles of 8 ns to the programmed ones
      const bit = (i2c.fsClockHighPeriod + i2c.spikelen + 7 + i2c.fsClockLowPeriod + 1) * 8;
      const alarm = this.clock.createAlarm(action);
      alarm.schedule(clocks * bit);
    };
    let pointer = 0, buffer = [], first = true;
    i2c.onStart = () => later(1, () => i2c.completeStart());
    i2c.onConnect = (address, mode) => later(9, () => {
      first = true;
      buffer = mode === 1 ? this.bytes(pointer) : [];
      i2c.completeConnect(address === this.address);
    });
    i2c.onWriteByte = (value) => later(9, () => {
      if (first) pointer = value; else buffer.push(value);
      first = false;
      if (buffer.length === 2) {
        this.registers.set(pointer, buffer[0] << 8 | buffer[1]);
        if (pointer === 0x01) { this.ready = this.unread = false; this.start(); }
      }
      i2c.completeWrite(true);
    });
    i2c.onReadByte = () => later(9, () => i2c.completeRead(buffer.shift() ?? 0xff));
    i2c.onStop = () => later(1, () => i2c.completeStop());
  }
}
