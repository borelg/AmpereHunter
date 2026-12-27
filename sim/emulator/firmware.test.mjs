// The Zephyr firmware on an emulated RP2040: every conversion must reach the PC once, unchanged.
// Run: npm run firmware      Before that: build ../../firmware, see its README
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { rows } from './bench.mjs';
import { Board } from './board.mjs';
import { Machine } from './repl.mjs';

const UF2 = process.env.FIRMWARE ?? new URL('../../firmware/build/zephyr/zephyr.uf2', import.meta.url);
const SECONDS = Number(process.env.SECONDS ?? 10);

function capture(seconds, options) {
  const machine = new Machine(UF2, options), board = new Board(machine.mcu, { load: 0.1, noise: 8e-6 });
  board.keep = true;
  machine.until(() => machine.connected);
  machine.send('g');
  machine.until(() => machine.text.length >= 4);
  const start = board.now(), idle = machine.idle;
  while (board.now() < start + seconds) machine.step();
  const bytes = Buffer.from(machine.text, 'latin1'), words = [];
  for (let at = 0; at + 4 <= bytes.length; at += 4) words.push(bytes.readUInt32LE(at));
  // Line up the stream with the sensor's own list, then compare one by one
  const values = words.map((w) => w & 0xfffff), first = board.results.findIndex((_, i) =>
    values.slice(0, 5).every((v, k) => v === board.results[i + k]));
  const wrong = first < 0 ? values.length : values.filter((v, i) => v !== board.results[first + i]).length;
  const jumps = words.filter((w, i) => i && w >>> 20 !== ((words[i - 1] >>> 20) + 1 & 0xfff)).length;
  return { count: words.length, wrong, jumps, seconds, waiting: board.results.length - first - words.length,
    busy: 1 - (machine.idle - idle) / 1e9 / (board.now() - start) };
}

test('every conversion arrives once and unchanged', () => {
  const r = capture(SECONDS);
  rows.push([`Zephyr, samples received in ${SECONDS} s`, r.count.toLocaleString('en'), `over ${(11_800 * SECONDS).toLocaleString('en')}`],
    ['Zephyr, samples lost, repeated or wrong', r.wrong + r.jumps, '0'],
    ['Zephyr, processor in use', `${(r.busy * 100).toFixed(0)} %`, '50 %']);
  assert.equal(r.wrong + r.jumps, 0);
  assert.ok(r.count > 11_800 * SECONDS, `${r.count} samples`);
  assert.ok(r.waiting < 100, `${r.waiting} samples not sent yet`);
  assert.ok(r.busy < .5);
});

test('the same with a processor three times slower', () => {
  const r = capture(1, { slowdown: 3 });
  rows.push(['Same, processor three times slower: lost, repeated or wrong', r.wrong + r.jumps, '0'],
    ['Same, processor in use', `${(r.busy * 100).toFixed(0)} %`, 'for information']);
  assert.equal(r.wrong + r.jumps, 0);
});

test('this test notices lost samples: a processor thirty times slower', () => {
  const r = capture(.2, { slowdown: 30 });
  assert.ok(r.wrong + r.jumps > 0 || r.waiting > 100);
});
