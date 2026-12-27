// Ranges, wake-ups and averages of the firmware against the simulated circuit.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { rows } from '../bench.mjs';
import { average, Device, FINE, HIGH, MEDIUM, VALID, WAKE_UP } from '../firmware.mjs';

const NOISE = 8e-6;

function onlyValid(samples) { return new Set(samples.filter((s) => s.status === VALID).map((s) => s.range)); }

for (const [mode, currents] of [['auto', [[2e-6, MEDIUM], [8e-6, MEDIUM], [1e-3, MEDIUM], [.05, HIGH], [2, HIGH]]],
  ['auto fine', [[2e-6, FINE], [8e-6, FINE], [1e-3, MEDIUM], [.3, HIGH]]]]) {
  test(`range ${mode}: right range and right average`, () => {
    let worst = 0;
    for (const [amps, range] of currents) {
      const device = new Device({ load: amps, noise: NOISE });
      assert.ok(device.ask(`range ${mode}`).ok);
      device.capture(() => device.run(.02));                              // the first milliseconds find the range
      const result = device.capture(() => device.run(.3));
      const settled = result.samples.filter((s) => s.end > 5e3);
      assert.deepEqual([...onlyValid(settled)], [range], `${amps} A`);
      const error = average({ ...result, samples: settled }) - amps;
      worst = Math.max(worst, Math.abs(error) / ((amps <= .05 ? .1 : .15) * amps + 1.5e-6));
    }
    rows.push([`Averages with range ${mode}, share of the allowed error`, `${(worst * 100).toFixed(0)} %`, '100 %']);
    assert.ok(worst < 1);
  });
}

test('a fixed range stays, whatever the current', () => {
  for (const [name, range, amps] of [['high', HIGH, 1e-6], ['medium', MEDIUM, .01], ['fine', FINE, 1e-6]]) {
    const device = new Device({ load: amps });
    device.ask(`range ${name}`);
    const { samples } = device.capture(() => device.run(.05));
    assert.deepEqual([...onlyValid(samples.filter((s) => s.end > 5e3))], [range]);
    assert.equal(device.board.on.q1, true, 'not in the high range after the capture');
  }
});

test('a wake-up is caught in hardware, marked, and the target is never left without a path', () => {
  for (const mode of ['auto', 'auto fine', 'fine']) {
    const device = new Device({ load: 8e-6 }), { board } = device;
    device.ask(`range ${mode}`);
    const { samples } = device.capture(() => {
      device.run(.05);
      board.events.length = 0;
      board.setLoad(.3);
      device.run(.01);
      board.setLoad(8e-6);
      device.run(.05);
    });
    assert.equal(samples.filter((s) => s.status === WAKE_UP).length, 1, mode);
    const at = (name) => board.events.find((e) => e[1] === name)[0] * 1e6;
    const reaction = at('Q1 on') - at('comparator low');
    assert.ok(reaction > 0 && reaction < 2, `${reaction} us`);
    if (mode === 'auto') rows.push(['Comparator to Q1 gate signal', `${reaction.toFixed(3)} µs`, '2 µs']);
    let q2 = mode === 'auto';                             // make before break: Q1 goes off only while Q2 is on
    for (const [, name] of board.events) {
      if (name.startsWith('Q2')) q2 = name === 'Q2 on';
      if (name === 'Q1 off') assert.ok(q2, `${mode}: Q1 went off with Q2 off`);
    }
    if (mode === 'fine') assert.equal(samples.at(-1).range, HIGH, 'a fixed range must give way and stay away');
  }
});

test('without the comparator the firmware still reaches the high range', () => {
  const device = new Device({ load: 8e-6, comparatorDelay: 1e3 }), { board } = device;
  device.capture(() => {
    device.run(.05);
    board.events.length = 0;
    board.setLoad(.2);
    device.run(.02);
  });
  const wait = (board.events.find((e) => e[1] === 'Q1 on')[0] - board.events[0][0]) * 1e3;
  rows.push(['Same without the comparator', `${wait.toFixed(1)} ms`, 'for information']);
  assert.ok(wait > .1 && wait < 5, `${wait} ms`);
});

test('phases of 1 ms, split by a logic input', () => {
  for (const [target, limit] of [[0, .15], [20e-6, .15], [100e-6, null]]) {
    let worst = 0;
    // C1 differs from the 7.5 uF that the firmware expects, and the phases begin at different points of a sample
    for (const [amps, c1] of [1e-3, 3e-3, .02, .3].flatMap((a) => [[a, 5e-6], [a, 10e-6]])) {
      const device = new Device({ load: 8e-6, noise: NOISE, cap: c1 + target }), { board, machine } = device;
      const result = device.capture(() => {
        device.run(.03);
        for (let i = 0; i < 4; i++) {
          board.setLoad(amps);
          machine.mcu.gpio[0].setInputValue(true);
          device.run(.001);
          board.setLoad(8e-6);
          machine.mcu.gpio[0].setInputValue(false);
          device.run(.02 + i * 2.1e-5);
        }
      });
      worst = Math.max(worst, Math.abs(average(result, (level) => level & 1) / amps - 1));
    }
    rows.push([`Phases of 1 ms, 1 to 300 mA, ${target * 1e6} µF in the target, error`, `${(worst * 100).toFixed(1)} %`,
      limit ? `${limit * 100} %` : 'for information']);
    if (limit) assert.ok(worst < limit, `${worst}`);
  }
});

test('sleep between bursts: 1 s at 8 uA next to 300 mA', () => {
  for (const [mode, seconds] of [['auto', 1], ['auto fine', 1]]) {
    const device = new Device({ load: 8e-6, noise: NOISE, cap: 28.5e-6 }), { board, machine } = device;
    device.ask(`range ${mode}`);
    const result = device.capture(() => {
      device.run(.03);
      for (let i = 0; i < 2; i++) {
        board.setLoad(.3);
        machine.mcu.gpio[0].setInputValue(true);
        device.run(.00503 + i * 4e-5);                    // ends at different points of a sample
        board.setLoad(8e-6);
        machine.mcu.gpio[0].setInputValue(false);
        device.run(seconds / 2);
      }
      machine.mcu.gpio[0].setInputValue(true);
      device.run(.002);
    });
    const start = result.logic.findIndex((level) => level & 1);
    const later = { ...result, samples: result.samples.filter((s) => s.end > start * 10 - 1000) };
    const error = average(later, (level) => !(level & 1)) - 8e-6;
    rows.push([`Sleep of 8 µA between bursts of 300 mA, range ${mode}, error`, `${(error * 1e6).toFixed(2)} µA`, '2.3 µA']);
    assert.ok(Math.abs(error) < .1 * 8e-6 + 1.5e-6, `${error}`);
  }
});
