// Commands, calibration and faults of the firmware.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { rows } from '../bench.mjs';
import { average, Device } from '../firmware.mjs';

test('zero and cal correct a badly built device, and survive a restart', () => {
  const parts = { r1: .054, r2: 1.05, r3: 104, q1: 11e-3, offset: 4e-6, leak: 20e-9, noise: 8e-6 };
  const device = new Device({ load: 0, ...parts }), { board } = device;
  board.setLoad(10e-6);
  device.ask('range fine');
  const raw = device.capture(() => device.run(.2));
  const before = Math.abs(average({ ...raw, samples: raw.samples.filter((s) => s.end > 2e4) }) / 10e-6 - 1);
  assert.ok(before > .03, `${before}: this device needs no calibration`);
  board.setLoad(0);
  const zero = device.ask('zero 2', 20);
  assert.ok(zero.ok && Math.abs(zero.offset_pv - 4e6) < 3e5 && Math.abs(zero.leak_pa - 20e3) < 5e3, JSON.stringify(zero));
  for (const [name, amps] of [['fine', 10e-6], ['medium', 5e-3], ['high', .5]]) {
    board.setLoad(amps);
    assert.ok(device.ask(`cal ${name} ${amps * 1e9} 1`, 10).ok, name);
  }
  const flash = device.machine.mcu.flash.slice();
  let worst = 0;
  for (const [mode, amps] of [['auto fine', 3e-6], ['auto', 3e-6], ['auto', 8e-3], ['auto', 1.5]]) {
    const again = new Device({ load: amps, flash, ...parts });
    assert.ok(again.ask('info').calibrated);
    again.ask(`range ${mode}`);
    const result = again.capture(() => again.run(.5));
    const error = average({ ...result, samples: result.samples.filter((s) => s.end > 5e3) }) - amps;
    worst = Math.max(worst, (Math.abs(error) - (mode === 'auto' && amps < 1e-3 ? .3e-6 : 0)) / amps);
  }
  rows.push(['Same device before calibration, 10 µA, error', `${(before * 100).toFixed(1)} %`, 'over 3 %']);
  rows.push(['Averages of a badly built device after calibration, error', `${(worst * 100).toFixed(2)} %`, '2 %']);
  assert.ok(worst < .02, `${worst}`);
  const reset = new Device({ load: 0, flash });
  assert.ok(reset.ask('cal reset').ok);
  assert.equal(reset.ask('info').calibrated && reset.ask('info').uohm[0], 60000);
});

test('calibration refuses wrong conditions and keeps the old values', () => {
  const device = new Device({ load: 1e-3 }), { board } = device;
  assert.match(device.ask('zero 1', 10).error, /unplug the target|too high/);
  assert.match(device.ask('cal medium 1000 1', 10).error, /25 %/);           // uA given instead of nA
  board.setLoad(.1);
  assert.match(device.ask('cal medium 100000000 1', 10).error, /too high/);
  assert.equal(device.ask('info').calibrated, false);
});

test('commands: bad input is refused, and any command ends a stream', () => {
  const device = new Device({ load: 1e-3 });
  for (const text of ['hello', 'range', 'range ultra', 'range auto coarse', 'inputs', 'inputs 256', 'inputs x', 'zero 0', 'zero 1000',
    'cal', 'cal fine', 'cal fine -5', 'cal fine 1.5', 'cal fine 0x', 'x'.repeat(300)]) {
    assert.equal(device.ask(text).ok, false, text);
  }
  assert.ok(device.ask('stop').ok);
  device.machine.text = '';
  device.machine.send('start\n');
  device.run(.1);
  device.machine.send('info\n');
  device.machine.until(() => /"outputs":\[[^\]]*\]}\n$/.test(device.machine.text.slice(-60)) && device.machine.text.length > 5000);
  const length = device.machine.text.length;
  device.run(.1);
  assert.equal(device.machine.text.length, length, 'still streaming');
});

test('pull-downs only on inputs declared as unused', () => {
  const device = new Device({ load: 1e-3 }), { gpio } = device.machine.mcu;
  const pulled = () => gpio.slice(0, 8).map((p) => (p.padValue & 4 ? 1 : 0)).join('');
  assert.equal(pulled(), '00000000');
  device.ask('inputs 0x03');
  assert.equal(pulled(), '00111111');
});

test('faults are reported: no sensor, no ready signal, sensor lost during a capture', () => {
  const missing = new Device({ load: 1e-3, address: 0x41 });
  assert.match(missing.ask('info').error, /no INA228/);
  assert.ok(missing.board.on.q1, 'the target must stay supplied');

  const silent = new Device({ load: 1e-3 });
  silent.board.alerts = false;
  assert.match(silent.ask('zero 1', 10).error, /GP28/);

  const lost = new Device({ load: 1e-3 }), { machine, board } = lost;
  machine.text = '';
  machine.send('start\n');
  lost.run(.1);
  board.alerts = false;
  machine.until(() => /the sensor stopped.*\n$/.test(machine.text.slice(-120)));
  assert.ok(board.on.q1);
  board.alerts = true;
  assert.ok(lost.ask('info').ok, 'does not recover');
});

test('a capture ends when the program on the PC goes away', () => {
  const device = new Device({ load: 1e-3 }), { machine } = device;
  machine.send('start\n');
  device.run(.25);
  machine.openPort(false);
  device.run(.3);
  machine.openPort(true);
  const { length } = machine.text;
  assert.ok(length > 5000);
  device.run(.1);
  assert.equal(machine.text.length, length, 'still streaming');
  assert.ok(device.ask('info').ok);
});
