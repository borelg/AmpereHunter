// Runs the firmware and connects it to another program, for the tests of the Python library (python/tests).
// Input: lines of JSON. {"send": text}, {"open": true or false} (serial port), {"load": A} (replaces the target below),
// {"state": true} (answers on the error output). Output: the bytes that the device sends.
import readline from 'node:readline';
import { GPIOPinState } from 'rp2040js';
import { Device } from './firmware.mjs';

const device = new Device({ load: 8e-6, noise: 8e-6, ...JSON.parse(process.argv[2] ?? '{}') });
const { board, machine } = device, { gpio, clock } = machine.mcu;
machine.openPort(false);

// The target: every 200 ms, 10 ms of sensor (input 1, 5 mA) and 10 ms of radio (input 0, 80 and 280 mA).
// Output 0 is its button: after a press it is active for 30 ms (input 2, 40 mA), but never during sensor and radio
let cycle = 150, pressed = false, called = false, awake = 0, fixed = false;
const apply = () => {
  if (fixed) return;
  const radio = cycle >= 10 && cycle < 20;
  gpio[1].setInputValue(cycle < 10);
  gpio[0].setInputValue(radio);
  gpio[2].setInputValue(awake > 0);
  board.setLoad((cycle < 10 ? 5e-3 : radio ? (cycle % 10 < 4 ? .28 : .08) : 8e-6) + (awake ? .04 : 0) + (pressed ? 7e-5 : 0));
};
const tick = clock.createAlarm(() => {
  cycle = (cycle + 1) % 200;
  if (awake) awake--;
  if (called && cycle >= 20 && cycle < 165) { called = false; awake = 30; }
  apply();
  tick.schedule(1e6);
});
gpio[8].addListener((state) => {
  const low = state === GPIOPinState.Low;
  if (low && !pressed) called = true;
  pressed = low;
  apply();
});
tick.schedule(1e6);

const waiting = [];
readline.createInterface({ input: process.stdin }).on('line', (line) => waiting.push(JSON.parse(line)))
  .on('close', () => process.exit());

function run() {
  for (const { send, open, load, state } of waiting.splice(0)) {
    if (open !== undefined) machine.openPort(open);
    if (send) machine.send(send);
    if (load !== undefined) { fixed = true; board.setLoad(load); }
    if (state) process.stderr.write(JSON.stringify({ outputs: [8, 9, 10, 11].map((pin) => GPIOPinState[gpio[pin].value]) }) + '\n');
  }
  device.run(.001);
  if (machine.text) {
    process.stdout.write(Buffer.from(machine.text, 'latin1'));
    machine.text = '';
  }
  setImmediate(run);
}
run();
