// Replay both hands from optical poses. Press annotations are scoring truth only.
import { readFile, realpath } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { join, relative, sep } from 'node:path';
import { controller, acquisitionStats } from '../acquisition.mjs';
import {
  add,
  basis,
  cross,
  mul,
  sub,
  mountBoard,
  random,
  fingers,
  hands,
  keyPoint,
} from '../motion.mjs';
import { specificForceAndRate } from '../sensor.mjs';

const unit = (v) => mul(v, 1 / Math.hypot(...v));
const lerp = (a, b, f) => a.map((v, i) => v + f * (b[i] - v));

function outside(repo, path) {
  const rel = relative(repo, path);
  if (rel !== '..' && !rel.startsWith('..' + sep))
    throw Error('Use private storage outside the checkout');
}

export function recordedMounts(rng) {
  return [8.3, 7.3, 7.6, 7, 5.8, 0].map((radius) => ({
    yaw: 0,
    pitch: 0,
    roll: 0,
    loose: 0,
    offset: [0.25 * rng.signed(), 0.25 * rng.signed(), radius + 2.8],
  }));
}

export function sourceSignals(points, times, mounts) {
  const signals = new Float32Array(times.length * 6 * 6).fill(NaN);
  let prev, mid;
  for (let i = 0; i < times.length; i++) {
    const point = (k) => Array.from(points.subarray(i * 48 + k * 3, i * 48 + k * 3 + 3));
    const wrist = point(0),
      middle = point(7);
    const palm = unit(sub(middle, wrist));
    let normal = unit(cross(palm, sub(point(4), point(13))));
    if (normal[2] < 0) normal = mul(normal, -1);
    const next = mounts.map((mount, d) => {
      let axes, origin;
      if (d === 5) {
        axes = [cross(palm, normal), palm, normal];
        origin = add(lerp(wrist, middle, 0.5), mul(normal, 7));
      } else {
        const a = point(1 + d * 3),
          b = point(2 + d * 3),
          seg = sub(b, a);
        axes = basis(Math.atan2(seg[0], seg[1]), Math.atan2(seg[2], Math.hypot(seg[0], seg[1])), 0);
        origin = lerp(a, b, 0.48);
      }
      return { ...mountBoard(origin, axes, mount, times[i]), shock: 0 };
    });
    // The archive rounds absolute timestamps to milliseconds. Differences
    // use the optical sampling period; interpolation uses the recorded clock.
    if (prev && times[i] - times[i - 1] < 0.008 && times[i - 1] - times[i - 2] < 0.008) {
      mid.forEach((board, d) =>
        signals.set(
          specificForceAndRate(prev[d], board, next[d], 1 / 240),
          ((i - 1) * 6 + d) * 6,
        ),
      );
    }
    prev = mid;
    mid = next;
  }
  return signals;
}

function handFrames(hand, points, times, mounts, options, profile, stats, coverage) {
  const signals = sourceSignals(points, times, mounts);
  // Sensors tick asynchronously. Each cursor advances on its own clock.
  const index = Array(6).fill(0);
  let unusableUntil = 0.1;
  const raw = controller(
    { hand },
    options,
    profile,
    times.at(-1),
    stats,
    (t, d, period) => (phase) => {
      const at = t - (1 - phase) * period;
      let i = index[d];
      while (i + 2 < times.length && times[i + 1] <= at) i++;
      index[d] = i;
      const lo = (i * 6 + d) * 6,
        hi = lo + 36;
      if (
        times[i + 1] - times[i] > 0.008 ||
        !Number.isFinite(signals[lo] + signals[hi] + signals[lo + 5] + signals[hi + 5])
      ) {
        // Never publish frames backed by missing poses. Warm the filters on
        // observed data for 100 ms before allowing this hand onto the wire.
        unusableUntil = Math.max(unusableUntil, at + 0.1);
        return [0, 0, 1, 0, 0, 0];
      }
      const fraction = (at - times[i]) / (times[i + 1] - times[i]);
      const val = (k) => signals[lo + k] + fraction * (signals[hi + k] - signals[lo + k]);
      return Array.from({ length: 6 }, (_, k) => val(k));
    },
  );
  return (function* () {
    for (const row of raw) {
      if (row.time < unusableUntil) {
        coverage[hand]++;
        continue;
      }
      yield row;
    }
  })();
}

export async function replaySession(repo, out, participant, layout, options, profile) {
  if (!/^\d{6}$/.test(participant ?? '') || !process.env.TWIN_MOCAP_DIR)
    throw Error('Expected a six-digit --participant and TWIN_MOCAP_DIR');
  outside(repo, await realpath(out));
  const cache = await realpath(join(process.env.TWIN_MOCAP_DIR, 'sessions-v1'));
  outside(repo, cache);
  const manifest = await readFile(join(cache, 'sha256.json'));
  const hashes = JSON.parse(manifest);
  const load = async (name) => {
    const key = participant + '/' + name;
    const bytes = await readFile(join(cache, key));
    if (createHash('sha256').update(bytes).digest('hex') !== hashes[key])
      throw Error('Private cache hash mismatch: ' + key);
    return bytes;
  };
  const array = async (name, Type) => {
    const bytes = await load(name);
    return new Type(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length));
  };
  const times = await array('time.bin', Float64Array);
  const quiet = JSON.parse(await load('quiet.json'));
  const events = [],
    unassigned = [];
  const slotsByLabel = new Map(layout.map(slot => [slot.label, slot]));
  for (const press of JSON.parse(await load('presses.json'))) {
    const actor = /^Hands_([LR])_([TIMRL])4$/.exec(press.actor);
    if (!actor) {
      unassigned.push(press);
      continue;
    }
    const hand = hands[Number(actor[1] === 'R')],
      finger = fingers['TIMRL'.indexOf(actor[2])];
    // Look up the recorded key first. An off-finger press remains negative
    // even when that finger owns another target on the same row.
    const physicalKey = slotsByLabel.get(press.symbol);
    const slot = physicalKey?.hand === hand && physicalKey.finger === finger ? physicalKey : null;
    events.push({
      kind: slot?.key ? 'key' : 'reserved',
      hand,
      finger,
      slot: slot?.slot ?? null,
      key: slot?.key ?? null,
      label: slot?.label ?? '_',
      start: press.time,
      contact: press.time,
      release: null,
      end: press.time,
      target: slot ? keyPoint(slot) : null,
      travel: 1,
      recorded: { row: press.row, symbol: press.symbol },
    });
  }
  const rng = random(options.mount),
    stats = acquisitionStats(),
    omitted = { left: 0, right: 0 };
  const streams = [];
  for (const [h, hand] of hands.entries()) {
    const points = await array(h ? 'R.bin' : 'L.bin', Float32Array);
    if (points.length !== 48 * times.length) throw Error('Landmark/clock length mismatch');
    streams.push(handFrames(hand, points, times, recordedMounts(rng), options, profile, stats, omitted));
  }
  function* frames() {
    const next = streams.map((s) => s.next());
    while (!next.every((n) => n.done)) {
      const h = Number(
        next[0].done || (!next[1].done && next[1].value.receipt_ns < next[0].value.receipt_ns),
      );
      yield next[h].value;
      next[h] = streams[h].next();
    }
  }
  return {
    events,
    duration: times.at(-1),
    stats,
    frames,
    modelRevision: 'how-we-type-session-3',
    motionSource: {
      model: 'How We Type v2 recorded session',
      participant,
      unassigned,
      omitted,
      quiet,
      librarySha256: createHash('sha256').update(manifest).digest('hex'),
    },
  };
}
