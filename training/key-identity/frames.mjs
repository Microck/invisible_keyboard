// Stream compact receipt + firmware-frame records for the private reach extractor.
import { openSync, closeSync, writeFileSync } from 'node:fs';
import { readFile, realpath } from 'node:fs/promises';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defaults, check } from '../../twin/acquisition.mjs';
import { replaySession } from '../../twin/mocap/session.mjs';
import { frozenProfile } from '../frozen-profile.mjs';

const [participant, mount, profileName, surface, layoutPath, out] = process.argv.slice(2);
const root = fileURLToPath(new URL('../../', import.meta.url));
const profile = await frozenProfile(profileName);
const layout = JSON.parse(await readFile(layoutPath));
const options = { ...defaults, subject: Number(participant), mount: 2 * Number(participant) + Number(mount),
  bootInstance: `hwt-v3-${participant}-${mount}`, text: '', surface };
check(options, profile);
const replay = await replaySession(root, await realpath(out), participant, layout, options, profile);
const streams = {};
for (const hand of ['left', 'right']) {
  streams[hand] = { fd: openSync(join(out, hand + '.bin'), 'wx'), chunk: Buffer.alloc(168 * 1024), pos: 0 };
}
for (const frame of replay.frames()) {
  if (frame.transport !== 'ok') throw Error('Unexpected transport fault in frozen replay');
  const s = streams[frame.hand];
  s.chunk.writeBigUInt64LE(BigInt(frame.receipt_ns), s.pos);
  s.chunk.write(frame.wire, s.pos + 8, 160, 'hex');
  s.pos += 168;
  if (s.pos === s.chunk.length) {
    writeFileSync(s.fd, s.chunk);
    s.pos = 0;
  }
}
for (const s of Object.values(streams)) {
  writeFileSync(s.fd, s.chunk.subarray(0, s.pos));
  closeSync(s.fd);
}
