// The firmware on an emulated RP2040 with the simulated circuit around it, used like a PC program would.
import { Board } from './board.mjs';
import { Machine } from './repl.mjs';

const UF2 = process.env.FIRMWARE ?? new URL('../../firmware/build/zephyr/zephyr.uf2', import.meta.url);
export const [HIGH, MEDIUM, FINE] = [0, 1, 2];
export const [VALID, SETTLING, WAKE_UP, UNUSABLE] = [0, 1, 2, 3];
const FRAME = 256;                  // logic readings of 10 us each

export class Device {
  constructor({ slowdown, flash, ...options } = {}) {
    this.machine = new Machine(UF2, { slowdown });
    if (flash) this.machine.mcu.flash.set(flash);
    this.board = new Board(this.machine.mcu, options);
    this.machine.until(() => this.machine.connected);
    this.machine.openPort(true);
  }

  get now() { return this.board.now(); }

  run(seconds) {
    const end = this.now + seconds;
    while (this.now < end) this.machine.step();
  }

  // Send a command and return the answer
  ask(command, seconds = 5) {
    this.machine.text = '';
    this.machine.send(command + '\n');
    this.machine.until(() => this.machine.text.includes('\n'), seconds);
    return JSON.parse(this.machine.text);
  }

  // Capture while `during` runs, and return everything that arrived
  capture(during) {
    this.machine.text = '';
    this.machine.send('start\n');
    this.machine.until(() => this.machine.text.length > 1000);
    during();
    this.machine.send('stop\n');
    this.machine.until(() => /"lost_frames":\d+}\n$/.test(this.machine.text.slice(-40)));
    return decode(Buffer.from(this.machine.text, 'latin1'));
  }
}

// The format in firmware/README.md. Return the settings, every sample, every logic reading and every output change.
export function decode(bytes) {
  let at = bytes.indexOf('\n') + 1, ended = false, next = 0, missing = 0;
  const info = JSON.parse(bytes.subarray(0, at)), samples = [], logic = [], changes = [];
  while (!ended) {
    if (bytes.toString('latin1', at, at + 2) !== 'AH') throw new Error(`no frame at byte ${at}`);
    const type = bytes[at + 2], count = bytes[at + 3], number = bytes.readUInt32LE(at + 4);
    if (type === 2) {                                    // number: logic reading; count: two bits per output
      changes.push({ at: number, outputs: [0, 2, 4, 6].map((shift) => ['off', 'low', 'high'][count >> shift & 3]) });
      at += 8;
      continue;
    }
    missing += number - next;
    next = number + 1;
    at += 8;
    ended = type === 1;
    if (ended) break;
    for (let i = 0; i < FRAME; i++) logic[number * FRAME + i] = bytes[at + i];
    at += FRAME;
    for (let i = 0; i < count; i++, at += 4) {
      const word = bytes.readUInt32LE(at);
      samples.push({ raw: (word << 12) >> 12, range: word >>> 20 & 3, status: word >>> 22 & 3,
        end: (number * FRAME + (word >>> 24)) * info.logic_us });          // us since the start
    }
  }
  return { info, samples, logic, changes, missing, end: JSON.parse(bytes.subarray(at)) };
}

export function amps(info, raw, range) {
  return ((raw * info.lsb_pv - info.offset_pv) / info.uohm[range] - info.leak_pa * 1e-6) * 1e-6;
}

// Charge in uC for every logic reading (10 us). Samples without a value are filled in from the next valid one.
export function charge({ info, samples }) {
  const slots = new Float64Array(samples.at(-1).end / info.logic_us), edges = new Set();
  let start = samples[0].end / info.logic_us, extra = 0;
  slots.fill(NaN, 0, start);
  for (const s of samples.slice(1)) {
    if (s.status === WAKE_UP) extra += info.wake_charge_pc * 1e-6;
    if (s.status !== VALID) continue;
    const end = s.end / info.logic_us;
    slots.fill(amps(info, s.raw, s.range) * info.logic_us + extra / (end - start), start, end);
    edges.add(start);
    [start, extra] = [end, 0];
  }
  return { slots: slots.subarray(0, start), edges: edges.add(start) };
}

// Average current in A while `wanted(logic level)` holds.
// A sample of 84 us that contains the end of a burst holds more charge than a second of sleep. So the side with the
// lower current gets what its neighbouring sample shows, and the other side gets the rest.
export function average(capture, wanted = () => true) {
  const { slots, edges } = charge(capture), { logic, info } = capture;
  const inside = Array.from(slots, (_, i) => Boolean(wanted(logic[i])));
  for (let e = 1; e < slots.length; e++) {
    if (inside[e] === inside[e - 1]) continue;
    let from = e - 2, to = e + 2;                         // sample times are exact to about 10 us
    while (from > 0 && !edges.has(from)) from--;
    while (to < slots.length && !edges.has(to)) to++;
    const before = slots[from - 1], after = slots[to];
    if (!(from > 0 && to < slots.length) || Number.isNaN(before)) continue;
    const total = slots.subarray(from, to).reduce((a, b) => a + b);
    if (before < after) {
      slots.fill(before, from, e);
      slots.fill((total - before * (e - from)) / (to - e), e, to);
    } else {
      slots.fill(after, e, to);
      slots.fill((total - after * (to - e)) / (e - from), from, e);
    }
  }
  let sum = 0, count = 0;
  slots.forEach((q, i) => { if (inside[i] && !Number.isNaN(q)) { sum += q; count++; } });
  return sum / count / info.logic_us;
}

// Capture for a while, then compare every sample with the sensor's own list
export function compare(seconds, options, during) {
  const device = new Device({ load: 0.1, noise: 8e-6, ...options });
  const { machine, board } = device;
  let idle, from;
  const capture = device.capture(() => {
    idle = machine.idle;
    from = device.now;
    board.results.length = 0;
    board.keep = true;
    if (during) during(device); else device.run(seconds);
    board.keep = false;
    device.run(.005);                        // a capture ends with a whole frame: the rest of the last one is dropped
    idle = 1 - (machine.idle - idle) / 1e9 / (device.now - from);
  });
  // Line up the stream with the sensor's own list, then compare one by one
  const values = capture.samples.map((s) => s.raw), truth = board.results.slice(2, -2);
  const first = values.findIndex((_, i) => truth.slice(0, 5).every((v, k) => v === values[i + k]));
  const differing = truth.map((v, i) => (v === values[first + i] ? -1 : i)).filter((i) => i >= 0);
  const wrong = first < 0 ? truth.length : differing.length;
  return { ...capture, wrong, differing, count: truth.length, busy: idle, device };
}
