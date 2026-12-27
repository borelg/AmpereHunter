// The four digital outputs: safe states, commands, and their record in the data.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { GPIOPinState } from 'rp2040js';
import { rows } from '../bench.mjs';
import { average, compare, Device } from '../firmware.mjs';

const PINS = [8, 9, 10, 11];
const NAMES = { [GPIOPinState.Low]: 'low', [GPIOPinState.High]: 'high', [GPIOPinState.Input]: 'off',
  [GPIOPinState.InputPullUp]: 'pull-up', [GPIOPinState.InputPullDown]: 'pull-down', [GPIOPinState.InputBusKeeper]: 'keeper' };
const states = (device) => PINS.map((p) => NAMES[device.machine.mcu.gpio[p].value]);
const OFF = ['off', 'off', 'off', 'off'];

test('outputs are off after start-up, and each one can be off, low or high', () => {
  const device = new Device({ load: 1e-3 });
  assert.deepEqual(states(device), OFF);
  for (let i = 0; i < 4; i++) {
    for (const state of ['low', 'high', 'off', 'high', 'low']) {
      assert.ok(device.ask(`output ${i} ${state}`).ok);
      const expected = OFF.map((_, k) => (k < i ? 'low' : k === i ? state : 'off'));
      assert.deepEqual(states(device), expected);
      assert.deepEqual(device.ask('info').outputs, expected);
    }
  }
  assert.ok(device.ask('output off').ok);
  assert.deepEqual(states(device), OFF);
});

test('high is refused when the target has less than 3 V', () => {
  // 10 mV stands for a supply that is switched off: the circuit model needs a voltage above zero
  for (const [supply, allowed] of [[.01, false], [1.8, false], [2.95, false], [3.05, true], [5, true]]) {
    const device = new Device({ load: supply > 1 ? 1e-3 : 0, supply });
    assert.equal(device.ask('output 0 high').ok, allowed, `${supply} V`);
    assert.deepEqual(states(device), allowed ? ['high', 'off', 'off', 'off'] : OFF);
    assert.ok(device.ask('output 0 low').ok);
  }
});

test('wrong output commands change nothing', () => {
  const device = new Device({ load: 1e-3 });
  for (const text of ['output', 'output 4 low', 'output -1 low', 'output 0', 'output 0 on', 'output 0 low 0', 'output 0 low x',
    'output 0 low 60001', 'output low', 'output x low', 'output off low',
    `output 0 low${' '.repeat(51)}5`]) {                                        // cut after 63 characters, this was valid
    assert.equal(device.ask(text).ok, false, text);
    assert.deepEqual(states(device), OFF, text);
  }
});

test('a pulse has the right length and returns to the state before', () => {
  const device = new Device({ load: 1e-3 }), pin = device.machine.mcu.gpio[8], times = [];
  pin.addListener((state) => times.push([device.now, NAMES[state]]));
  let worst = 0;
  for (const [before, ms] of [['off', 1], ['off', 50], ['high', 20]]) {
    device.ask(`output 0 ${before}`);
    times.length = 0;
    device.ask(`output 0 low ${ms}`);
    device.run(ms / 1e3 + .005);
    const low = times.findIndex((t) => t[1] === 'low');
    worst = Math.max(worst, Math.abs(times[low + 1][0] - times[low][0] - ms / 1e3));
    assert.equal(states(device)[0], before);
  }
  rows.push(['Output pulse of 1 to 50 ms, error', `${(worst * 1e3).toFixed(2)} ms`, '1 ms']);
  assert.ok(worst < 1e-3, `${worst}`);
  // A second pulse during the first one starts again and still ends in the first state
  device.ask('output 0 low 40');
  device.run(.02);
  device.ask('output 0 low 40');
  device.run(.03);
  assert.equal(states(device)[0], 'low');
  device.run(.02);
  assert.equal(states(device)[0], 'high');
  // A plain command during a pulse ends it
  device.ask('output 0 low 20');
  device.ask('output 0 off');
  device.run(.03);
  assert.equal(states(device)[0], 'off');
});

test('changes during a capture are recorded in time, and no sample is lost', () => {
  let commands = 0;
  const result = compare(.4, {}, (device) => {
    const { gpio } = device.machine.mcu;
    // Wire every output to a logic input. A pull-up in the target makes "off" high
    PINS.forEach((p, i) => {
      gpio[i].setInputValue(true);
      gpio[p].addListener((state) => gpio[i].setInputValue(state !== GPIOPinState.Low));
    });
    for (let k = 0; k < 40; k++) {
      device.machine.send(k % 5 ? `output ${k % 4} ${k % 8 < 4 ? 'low' : 'off'}\n` : `output ${k % 4} low 3\n`);
      commands++;
      device.run(.0097);
    }
    device.machine.send('output off\n');
    device.run(.01);
  });
  assert.equal(result.missing + result.wrong + result.end.lost_frames, 0);
  let worst = 0, edges = 0, previous = 15;
  result.changes.forEach(({ at, outputs }) => {
    const level = outputs.reduce((sum, s, i) => sum | (s === 'low' ? 0 : 1 << i), 0);
    if (level !== previous) {
      const seen = [0, 1, -1, 2, -2, 3, -3, 4, -4].find((d) => (result.logic[at + d] & 15) === level && (result.logic[at + d - 1] & 15) === previous);
      assert.notEqual(seen, undefined, `no logic change near reading ${at}`);
      worst = Math.max(worst, Math.abs(seen));
      edges++;
    }
    previous = level;
  });
  let seen = 0;
  for (let i = result.changes[0].at - 5; i < result.logic.length; i++) if ((result.logic[i] ^ result.logic[i - 1]) & 15) seen++;
  assert.equal(edges, seen, 'every change of a pin is recorded');
  assert.ok(result.changes.length > commands && edges > 30, `${edges}`);
  rows.push(['Output changes recorded during a capture', `${edges} of ${seen}`, 'all']);
  rows.push(['Recorded time of an output change, error', `${worst * 10} µs`, '100 µs']);
  rows.push(['Samples lost or wrong meanwhile', `${result.missing + result.wrong}`, '0']);
  assert.ok(worst <= 10);
});

test('a script presses a button and measures what it costs', () => {
  const device = new Device({ load: 8e-6 }), { board, machine } = device, { gpio, clock } = machine.mcu;
  // This target wakes 1 ms after its button goes low, draws 40 mA for 30 ms and marks that time on logic input 0
  const wake = clock.createAlarm(() => { board.setLoad(40e-3); gpio[0].setInputValue(true); done.schedule(30e6); });
  const done = clock.createAlarm(() => { board.setLoad(8e-6); gpio[0].setInputValue(false); });
  gpio[8].addListener((state) => { if (state === GPIOPinState.Low) wake.schedule(1e6); });
  const result = device.capture(() => {
    device.run(.05);
    machine.send('output 0 low 10\n');
    device.run(.1);
  });
  assert.deepEqual(result.changes.map((c) => c.outputs[0]), ['low', 'off']);
  const from = result.changes[0].at, begin = result.logic.findIndex((level) => level & 1);
  assert.ok(Math.abs(begin - from - 100) <= 5, `woke after ${(begin - from) / 100} ms`);
  const active = average(result, (level) => level & 1);
  assert.ok(Math.abs(active / 40e-3 - 1) < .05, `${active}`);
});

test('outputs go off when the program on the PC goes away, also without a capture', () => {
  for (const capturing of [true, false]) {
    const device = new Device({ load: 1e-3 }), { machine } = device;
    device.run(.15);
    device.ask('output 1 high');
    device.ask('output 2 low 60000');
    if (capturing) machine.send('start\n');
    device.run(.25);
    assert.deepEqual(states(device), ['off', 'high', 'low', 'off']);
    machine.openPort(false);
    device.run(.25);
    assert.deepEqual(states(device), OFF);
    machine.openPort(true);
  }
});

test('a wrong output command during a capture ends it with an error', () => {
  const device = new Device({ load: 1e-3 }), { machine } = device;
  machine.send('start\n');
  device.run(.1);
  machine.send('output 9 low\n');
  machine.until(() => /"ok":false.*\n$/.test(machine.text.slice(-120)));
  assert.equal(decodeEnd(machine.text), 1);
});

const decodeEnd = (text) => text.charCodeAt(text.lastIndexOf('AH') + 2);
