// Every sample must reach the PC once, unchanged and at the right time.
// Run: npm run firmware      Before that: build ../../firmware, see its README
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { rows } from '../bench.mjs';
import { compare, UNUSABLE } from '../firmware.mjs';

const SECONDS = Number(process.env.SECONDS ?? 10);

test('every sample arrives once and unchanged', () => {
  const r = compare(SECONDS);
  rows.push([`Samples received in ${SECONDS} s`, r.count.toLocaleString('en'), `over ${(11_800 * SECONDS).toLocaleString('en')}`],
    ['Samples lost, repeated or wrong', r.wrong, '0'], ['Processor in use', `${(r.busy * 100).toFixed(0)} %`, '50 %']);
  assert.equal(r.wrong + r.missing + r.end.lost_frames, 0);
  assert.ok(r.count > 11_800 * SECONDS, `${r.count} samples`);
  assert.ok(!r.samples.some((s) => s.status === UNUSABLE));
  assert.ok(r.busy < .5, `${r.busy}`);
  const spans = r.samples.slice(1).map((s, i) => s.end - r.samples[i].end);
  // Conversions of 84 us, times in steps of 10 us, and up to 10 us of delay while the processor is busy
  assert.ok(spans.every((us) => us >= 70 && us <= 100), `${Math.min(...spans)} to ${Math.max(...spans)} us`);
  assert.equal(r.logic.length % 256, 0);
});
