// Prints the average current of each phase of a recording, calculated by firmware.mjs. The Python library must agree.
import fs from 'node:fs';
import { average, decode } from './firmware.mjs';

const bytes = fs.readFileSync(process.argv[2]), capture = decode(bytes.subarray(bytes.indexOf('\n') + 1));
const first = (level) => [0, 1, 2].find((i) => level >> i & 1);
console.log(JSON.stringify({ radio: average(capture, (l) => first(l) === 0), sensor: average(capture, (l) => first(l) === 1),
  button: average(capture, (l) => first(l) === 2), other: average(capture, (l) => first(l) === undefined) }));
process.exit();
