// Save the firmware wire bytes for every row of the canonical recorded replay.
// This compact staging format also retains receipts omitted by the sparse NPZ.
import { open, mkdir, readFile, realpath, writeFile } from 'node:fs/promises';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defaults } from '../../twin/acquisition.mjs';
import { replaySession } from '../../twin/mocap/session.mjs';
import { frozenProfile } from '../frozen-profile.mjs';

const [participant, mount, profileName, surface, layoutPath, output] = process.argv.slice(2);
if (!output || !/^[0-9]{6}$/.test(participant) || !/^[0-9]+$/.test(mount)) {
  throw Error('Expected PARTICIPANT MOUNT PROFILE SURFACE LAYOUT OUTPUT');
}
const repo = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const parent = await realpath(dirname(resolve(output)));
if (parent === repo || parent.startsWith(repo + '/')) throw Error('Use private storage outside the checkout');
const layout = JSON.parse(await readFile(layoutPath));
const profile = await frozenProfile(profileName);
const condition = Number(mount) - 2 * Number(participant);
if (![0, 1].includes(condition)) throw Error('Expected the recorded participant mount seed');
const options = { ...defaults, subject: Number(participant), text: '', mount: Number(mount), surface,
  bootInstance: `hwt-v3-${participant}-${condition}` };
await mkdir(output);
const replay = await replaySession(repo, output, participant, layout, options, profile);
const wireFile = await open(join(output, 'wire.bin'), 'wx');
// An eight-byte receipt followed by the original 160-byte wire payload.
const size = 168;
const chunk = Buffer.allocUnsafe(2048 * size);
let offset = 0;
try {
  for (const row of replay.frames()) {
    if (row.transport !== 'ok') throw Error('Expected clean transport');
    chunk.writeBigUInt64LE(BigInt(row.receipt_ns), offset);
    if (chunk.write(row.wire, offset + 8, 160, 'hex') !== 160) throw Error('Truncated wire frame');
    offset += size;
    if (offset === chunk.length) {
      await wireFile.writeFile(chunk);
      offset = 0;
    }
  }
  if (offset) await wireFile.writeFile(chunk.subarray(0, offset));
} finally {
  await wireFile.close();
}
await writeFile(join(output, 'session.json'), JSON.stringify({
  duration: replay.duration, motionSource: replay.motionSource, options, profile, layout,
}));
await writeFile(join(output, 'events.ndjson'), replay.events.map(e => JSON.stringify(e) + '\n').join(''));
