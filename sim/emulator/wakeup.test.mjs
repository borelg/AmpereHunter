// Run: npm test      Before that: python3 ../downloads.py and npm ci
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { rows, start } from './bench.mjs';

test('a wake-up turns Q1 on within 2 us of the comparator', () => {
  const { repl, board } = start({ load: 8e-6 });
  repl.run('auto(); collect(.1)');
  assert.ok(!board.on.q1 && !board.on.q2, 'not in the sleep range');
  const wake = repl.mcu.clock.nanos * 1e-9 + .05;
  let awake = false;
  board.events.length = 0;
  const text = repl.run('measure(.2)', { during: () => {
    if (!awake && repl.mcu.clock.nanos * 1e-9 >= wake) { awake = true; board.setLoad(.05); }
  } });
  assert.match(text, /1 wake-ups/);
  const at = (name) => board.events.find((e) => e[1] === name)[0] * 1e6;
  const reaction = at('Q1 on') - at('comparator low'), total = at('Q1 on') - at('load');
  rows.push(['Comparator to Q1 gate signal', `${reaction.toFixed(3)} µs`, '2 µs']);
  rows.push(['Wake-up with 50 mA to Q1 gate signal', `${total.toFixed(1)} µs`, 'for information']);
  assert.ok(reaction > 0 && reaction < 2, `${reaction} us`);
});

test('without the comparator the program still reaches the high range, but later', () => {
  const { repl, board } = start({ load: 8e-6, comparatorDelay: 1e3 });
  repl.run('auto(); collect(.1)');
  board.events.length = 0;
  board.setLoad(.05);
  repl.run('collect(.05)');
  const wait = (board.events.find((e) => e[1] === 'Q1 on')[0] - board.events[0][0]) * 1e6;
  assert.ok(wait > 100, `${wait} us`);
  assert.ok(board.on.q1);
});
