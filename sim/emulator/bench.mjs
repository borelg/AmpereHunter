// The bench program on an emulated RP2040, connected to a simulated circuit.
import fs from 'node:fs';
import { after } from 'node:test';
import { Board } from './board.mjs';
import { Repl } from './repl.mjs';

const PROGRAM = fs.readFileSync(new URL('../../bench/autorange_bench.py', import.meta.url), 'utf8');

export function start(options) {
  const repl = new Repl(), board = new Board(repl.mcu, options);
  repl.boot();
  repl.run(PROGRAM);
  return { repl, board };
}

// Rows for the report: name, result, limit
export const rows = [];

after(() => {
  const table = ['| Emulated bench program | Result | Limit |', '|---|---|---|', ...rows.map((r) => `| ${r.join(' | ')} |`)].join('\n');
  if (rows.length) {
    console.log(table);
    if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, `${table}\n\n`);
  }
  setImmediate(() => process.exit());
});
