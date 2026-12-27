// Run: npm test      Before that: python3 ../downloads.py and npm ci
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { rows, start } from './bench.mjs';

const average = (text) => Number(text.match(/Average (-?[\d.]+) uA/)[1]);
const close = (value, wanted, share) => assert.ok(Math.abs(value / wanted - 1) < share, `${value}, expected ${wanted}`);

for (const [range, amps] of [['L', 100e-6], ['M', 5e-3], ['H', 0.5]]) {
  test(`auto() settles in range ${range} and measures the right current`, () => {
    const { repl, board } = start({ load: amps, q1: 0.01, q2: 0.03 });
    repl.run('auto(); collect(.1)');
    board.reads.length = board.lost.length = 0;
    const text = repl.run('t = collect(.3); print("Average", t.average(meter) * 1e6, "uA", meter.board.range)');
    assert.match(text, new RegExp(` ${range}\n`));
    close(average(text), amps * 1e6, .01);
    const first = board.reads[0], last = board.reads.at(-1);
    const skipped = board.lost.filter((t) => t > first && t < last).length / (board.reads.length - 1);
    rows.push([`Conversions skipped by the bench program, range ${range}`, `${(skipped * 100).toFixed(0)} %`, '20 %']);
    assert.ok(skipped < .2, `${skipped * 100} % of the conversions are skipped`);
    const rate = (board.reads.length - 1) / (last - first);
    rows.push([`Bench program, samples per second, range ${range}`, rate.toFixed(0), 'over 1,500']);
    assert.ok(rate > 1500, `${rate} samples per second`);
  });
}
