// Run: npm test      Before that: python3 ../downloads.py and npm ci
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { start } from './bench.mjs';

test('check() finds the sensor, the supply and an idle comparator', () => {
  const { repl } = start();
  const text = repl.run('check()');
  assert.match(text, /INA228 found/);
  assert.match(text, /Supply: 3\.300 V/);
  assert.match(text, /Comparator: idle/);
  assert.match(text, /Range: H/);
});

test('check() reports a missing sensor', () => {
  const { repl } = start({ address: 0x41 });
  assert.throws(() => repl.run('check()'), /OSError/);
});
