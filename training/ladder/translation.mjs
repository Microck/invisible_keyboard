// Counterfactual on actual trajectories, with no press, actor or key annotations.
import { createHash } from 'node:crypto';
import { readFile, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { random } from '../../twin/motion.mjs';
import { recordedMounts, sourceSignals } from '../../twin/mocap/session.mjs';

const [splitsPath, library, output] = process.argv.slice(2);
if (!output) throw Error('Expected frozen splits.json, private sessions-v1 directory, and output JSON');
const splits = JSON.parse(await readFile(splitsPath));
const manifest = JSON.parse(await readFile(join(library, 'sha256.json')));
const pitch = 19.05;
const frames = 64;
const result = { pitchMm: pitch, framesPerHand: frames, participants: 0, hands: 0,
  unavailableHands: 0, comparisons: 0, changedFloat32: 0, maxAccelG: 0, maxGyroDps: 0 };

async function load(person, file, Type) {
  const key = `${person}/${file}`;
  const data = await readFile(join(library, key));
  if (createHash('sha256').update(data).digest('hex') !== manifest[key])
    throw Error(`Private source hash mismatch for ${key}`);
  return new Type(data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength));
}

function firstCompleteRun(points, times) {
  let run = 0;
  for (let i = 0; i < times.length; i++) {
    if (i && times[i] - times[i - 1] >= 0.008) run = 0;
    const valid = points.subarray(i * 48, (i + 1) * 48).every(Number.isFinite);
    run = valid ? run + 1 : 0;
    if (run === frames) return i - frames + 1;
  }
  return null;
}

for (const person of splits.test) {
  const times = await load(person, 'time.bin', Float64Array);
  const placement = random(2 * Number(person)); // reference mount
  for (const side of ['L', 'R']) {
    const mounts = recordedMounts(placement);
    const points = await load(person, side + '.bin', Float32Array);
    const start = firstCompleteRun(points, times);
    if (start === null) { result.unavailableHands++; continue; }
    const time = times.subarray(start, start + frames);
    const original = Float64Array.from(points.subarray(start * 48, (start + frames) * 48));
    const shifted = original.map((value, k) => value + (k % 3 === 0 ? pitch : 0));
    const a = sourceSignals(original, time, mounts);
    const b = sourceSignals(shifted, time, mounts);
    for (let i = 0; i < a.length; i++) {
      const axis = i % 6;
      if (Number.isFinite(a[i]) !== Number.isFinite(b[i])) throw Error('Validity changed');
      if (!Number.isFinite(a[i])) continue;
      const field = axis < 3 ? 'maxAccelG' : 'maxGyroDps';
      result[field] = Math.max(result[field], Math.abs(a[i] - b[i]));
      result.comparisons++;
      if (a[i] !== b[i]) result.changedFloat32++;
    }
    result.hands++;
  }
  result.participants++;
}
if (!result.comparisons || result.maxAccelG > 3e-6 || result.maxGyroDps > 5e-4)
  throw Error(`Translation invariance failed: ${JSON.stringify(result)}`);
await writeFile(output, JSON.stringify(result, null, 2) + '\n');
console.log(JSON.stringify(result));
