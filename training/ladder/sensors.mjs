// Generate all boards continuously from optical landmarks and time alone.
// Usage: node sensors.mjs geometryDir participant mountIndex profileName privateOut
// The API has no contact, key, acting finger or surface impulse input.
import { openSync, writeSync, closeSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { defaults, acquisitionStats, controller } from '../../twin/acquisition.mjs';
import { recordedMounts, sourceSignals } from '../../twin/mocap/session.mjs';
import { random } from '../../twin/motion.mjs';

const [geometry, participant, mountIndex, profileName, out] = process.argv.slice(2);
if (!/^\d{6}$/.test(participant) || !/^[01]$/.test(mountIndex) ||
    !['lsm6ds3tr-c', 'lsm6dsv16x', 'lsm6dsv80x', 'bmi270'].includes(profileName)) {
  throw Error('Expected recording ID, mount 0 or 1, and recorded sensor profile');
}
const options = {
  ...defaults, subject: Number(participant), mount: 2 * Number(participant) + Number(mountIndex),
  bootInstance: `hwt-v3-${participant}-${mountIndex}`,
};
const profile = JSON.parse(readFileSync(new URL('../../twin/profiles/' + profileName + '.json', import.meta.url)));
const rng = random(options.mount);

function array(path, Type) {
  const bytes = readFileSync(path);
  return new Type(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length));
}

// Flush packed scratch records in blocks, so histories do not scale JS heap use.
function sink(path, width) {
  const fd = openSync(path, 'wx');
  const data = Buffer.alloc(width * 4096);
  let pos = 0;
  return {
    record(fill) {
      fill(data, pos);
      pos += width;
      if (pos === data.length) {
        writeSync(fd, data, 0, pos);
        pos = 0;
      }
    },
    close() {
      if (pos) writeSync(fd, data, 0, pos);
      closeSync(fd);
    },
  };
}

const times = array(join(geometry, 'time.bin'), Float64Array);
if (times.length < 8) throw Error('Expected at least eight recorded optical samples');
// Smoothing looks two rows ahead, the central difference one more, and linear
// interpolation one more. At raw row i+4 both endpoints i and i+1 are known.
// Replay this curve on that delayed clock. Never bridge a tracking gap.
const available = times.slice(4);
writeFileSync(join(out, 'optical-time.bin'), Buffer.from(available.buffer));
for (const [h, letter] of ['L', 'R'].entries()) {
  const points = array(join(geometry, letter + '.bin'), Float32Array);
  if (points.length !== 48 * times.length) throw Error('Landmark and clock length mismatch');
  const source = sourceSignals(points, times, recordedMounts(rng));
  const ideal = source.subarray(0, available.length * 36);
  for (let i = 0; i < available.length; i++) {
    const continuous = [0, 1, 2, 3].every((n) => times[i+n+1] - times[i+n] < 0.008);
    if (!continuous) ideal.fill(NaN, i * 36, (i + 1) * 36);
  }
  writeFileSync(join(out, letter + '-ideal.bin'), Buffer.from(ideal.buffer, ideal.byteOffset, ideal.byteLength));
  const converted = Array.from({length: 6}, (_, i) => sink(join(out, letter + '-adc-' + i + '.bin'), 21));
  const aggregates = sink(join(out, letter + '-firmware.bin'), 168);
  const cursors = Array(6).fill(0), warmUntil = Array(6).fill(0.1);
  const stats = acquisitionStats();
  const stream = controller(
    {hand: h ? 'right' : 'left'}, options, profile, times.at(-1), stats,
    (t, d, period) => (phase) => {
      const at = t - (1 - phase) * period;
      let i = cursors[d];
      while (i + 2 < available.length && available[i+1] <= at) i++;
      cursors[d] = i;
      const a = (i * 6 + d) * 6, b = a + 36;
      // Finite checks cover every axis, including a partially occluded board.
      let valid = at >= available[i] && at <= available[i+1] &&
        available[i+1] - available[i] < 0.008;
      for (let j = 0; valid && j < 6; j++) valid = Number.isFinite(ideal[a+j] + ideal[b+j]);
      if (!valid) {
        warmUntil[d] = Math.max(warmUntil[d], at + 0.1);
        return [0, 0, 1, 0, 0, 0];
      }
      const u = (at - available[i]) / (available[i+1] - available[i]);
      return Array.from({length: 6}, (_, j) => ideal[a+j] + u * (ideal[b+j] - ideal[a+j]));
    },
    (t, d, counts) => converted[d].record((bytes, p) => {
      bytes.writeDoubleLE(t, p);
      for (let j = 0; j < 6; j++) bytes.writeInt16LE(counts[j], p + 8 + 2*j);
      bytes[p + 20] = Number(t >= warmUntil[d]);
    }),
  );
  for (const frame of stream) {
    if (frame.time < Math.max(...warmUntil)) continue;
    if (frame.transport !== 'ok') throw Error('Unexpected transport error on clean twin run');
    aggregates.record((bytes, p) => {
      bytes.writeBigUInt64LE(BigInt(frame.receipt_ns), p);
      bytes.write(frame.wire, p + 8, 160, 'hex');
    });
  }
  aggregates.close();
  converted.forEach(s => s.close());
}
