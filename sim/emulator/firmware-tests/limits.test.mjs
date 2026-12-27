// A slow processor and a slow PC.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { rows } from '../bench.mjs';
import { compare, Device } from '../firmware.mjs';

test('the same with a processor three times slower', () => {
  const r = compare(1, { slowdown: 3 });
  rows.push(['Same, processor three times slower: lost, repeated or wrong', r.wrong + r.missing, '0'],
    ['Same, processor in use', `${(r.busy * 100).toFixed(0)} %`, 'for information']);
  assert.equal(r.wrong + r.missing, 0);
});

test('this test notices lost samples: a processor twenty times slower', () => {
  const device = new Device({ load: 0.1, slowdown: 20 });
  device.board.lost.length = 0;
  let r;
  try { r = device.capture(() => device.run(.1)); } catch { return; }       // too slow even to answer
  assert.ok(device.board.lost.length > 2 || r.missing > 0);
});

test('a PC that stops reading: a short pause loses nothing, a long one is reported', () => {
  for (const [pause, loses] of [[.5, false], [2, true]]) {
    const r = compare(0, {}, (device) => {
      const release = device.machine.pausePC();
      device.run(pause);
      release();
      device.run(.3);
    });
    if (loses) {
      assert.ok(r.missing > 100, `${r.missing}`);
      assert.equal(r.missing, r.end.lost_frames);
    } else assert.equal(r.wrong + r.missing, 0);
  }
});
