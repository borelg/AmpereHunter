// The eight logic inputs, and their timing against the current.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { rows } from '../bench.mjs';
import { Device, UNUSABLE, VALID } from '../firmware.mjs';

test('eight logic inputs at 100,000 readings per second', () => {
  const device = new Device({ load: 0.1 }), { gpio, clock } = device.machine.mcu;
  const changes = [];                                    // [ns, level], channel by channel, at unrelated rates
  let begin;
  const { logic, samples } = device.capture(() => {
    for (let pin = 0; pin < 8; pin++) {
      let level = false;
      const alarm = clock.createAlarm(() => {
        level = !level;
        gpio[pin].setInputValue(level);
        changes.push([clock.nanos, pin, level]);
        if (clock.nanos < begin + 1e8) alarm.schedule(40e3 + pin * 7.3e3);
      });
      begin = clock.nanos;
      alarm.schedule(1e6 + pin * 1e3);
    }
    device.run(.11);
  });
  // The first change of input 0 fixes the common time; all the others must then fit within one reading
  const seen = [];
  for (let i = 1; i < logic.length; i++) {
    for (let pin = 0; pin < 8; pin++) if ((logic[i] ^ logic[i - 1]) >> pin & 1) seen.push([i, pin]);
  }
  assert.equal(seen.length, changes.length);
  for (let pin = 0; pin < 8; pin++) {
    const truth = changes.filter((c) => c[1] === pin).map((c) => c[0] / 1e4);
    const found = seen.filter((s) => s[1] === pin).map((s) => s[0]);
    const shifts = truth.map((t, i) => found[i] - t - (seen[0][0] - changes[0][0] / 1e4));
    assert.ok(Math.max(...shifts.map(Math.abs)) <= 1.01, `input ${pin}: ${Math.max(...shifts.map(Math.abs))}`);
  }
  assert.ok(samples.every((s) => s.status !== UNUSABLE));
  rows.push(['Logic changes seen, 8 inputs', `${seen.length} of ${changes.length}`, 'all']);
});

test('logic and current line up within one sample', () => {
  const device = new Device({ load: 0.1, cap: 1e-7 }), { gpio } = device.machine.mcu;     // hardly any capacitance to delay it
  let worst = 0;
  const { logic, samples } = device.capture(() => {
    for (let i = 0; i < 40; i++) {
      device.board.setLoad(i % 2 ? .1 : .3);
      gpio[0].setInputValue(i % 2 === 0);
      device.run(.00237);
    }
  });
  const levels = samples.map((s) => s.raw * 312.5e-9 / .0589 > .11);
  for (let i = 1; i < logic.length; i++) {
    if (!(logic[i] & ~logic[i - 1] & 1)) continue;
    const sample = samples.find((s, k) => s.end > i * 10 - 300 && levels[k] && s.status === VALID);
    // The first sample that sees more current must end after the change, but less than one sample later
    worst = Math.max(worst, Math.abs(sample.end - i * 10 - 42));
  }
  rows.push(['Logic against current, largest shift', `${(worst / 1000).toFixed(2)} ms`, '0.1 ms']);
  assert.ok(worst > 0 && worst <= 100, `${worst} us`);
});
