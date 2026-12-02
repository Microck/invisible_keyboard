// Feed private matched-cycles.py output on stdin. Only aggregate the winners
// for publication. The source recordings contain no measurements of the die.
import { createInterface } from 'node:readline';
import { readFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { acquisitionStats, controller, defaults } from '../acquisition.mjs';
import {
  add,
  basis,
  cross,
  dot,
  fingers,
  hands,
  motionTrack,
  mountBoard,
  mul,
  pose,
  schedule,
  sub,
  subject,
} from '../motion.mjs';
import { ideal, specificForceAndRate } from '../sensor.mjs';
import profile from '../profiles/lsm6ds3tr-c.json' with { type: 'json' };

const layout = process.env.TWIN_LAYOUT
  ? JSON.parse(readFileSync(process.env.TWIN_LAYOUT))
  : JSON.parse(execFileSync(process.env.TWIN_BRIDGE ?? 'bazel-bin/twin-bridge', ['layout']));
const six = fingers.map((_, i) => i);
const rigs = subject(layout, defaults);
const scale = (v) => v.map((x, i) => x / (i < 3 ? profile.accel : profile.gyro).lsb);
const unit = (v) => mul(v, 1 / Math.hypot(...v));
const mix = (a, b, f) => a.map((v, i) => v + f * (b[i] - v));
function winner(samples) {
  if (samples.length !== 16) throw Error('Incomplete ownership window');
  const energies = fingers
    .slice(0, 5)
    .map((_, d) =>
      Math.max(...samples.map((row) => row[d].reduce((sum, x, j) => sum + (x - row[5][j]) ** 2, 0))),
    );
  return energies.indexOf(Math.max(...energies));
}
function recordedFrame(series, rig, t) {
  // Wrist, thumb markers 2..4, then four markers for each long finger.
  const wrist = series[0],
    knuckle = series[8];
  const palm = unit(sub(knuckle, wrist));
  let normal = unit(cross(palm, sub(series[4], series[16])));
  if (normal[2] < 0) normal = mul(normal, -1);
  return six.map((d) => {
    const j = d === 0 ? 1 : 4 * d;
    const a = d === 5 ? wrist : series[j],
      b = d === 5 ? knuckle : series[j + 1];
    const segment = sub(b, a),
      center = mix(a, b, 0.5);
    const axes =
      d === 5
        ? [cross(palm, normal), palm, normal]
        : basis(
            Math.atan2(segment[0], segment[1]),
            Math.atan2(segment[2], Math.hypot(...segment.slice(0, 2))),
            0,
          );
    const base = d === 5 ? add(center, mul(normal, 7)) : mix(a, b, 0.48);
    return {
      ...mountBoard(base, axes, rig.mounts[d], t),
      shock: 0,
      center,
      tip: d === 5 ? wrist : series[d === 0 ? 3 : j + 3],
    };
  });
}
function opticalSignals(frames) {
  return frames.slice(1, -1).map((row, i) =>
    row.map((p, d) => {
      const prev = frames[i][d],
        next = frames[i + 2][d];
      const accel = (key) =>
        mul(add(sub(prev[key], p[key]), sub(next[key], p[key])), 240 ** 2 / 9806.65);
      return {
        tip: accel('tip'),
        segment: accel('center'),
        imu: specificForceAndRate(prev, p, next, 1 / 240),
      };
    }),
  );
}
function jointMarkers(rig, track, t) {
  // Reobserve generated joint positions through the same optical kernel as
  // the archive and reconstruct the board only after filtering the landmarks.
  const poses = six.slice(0, 5).map((d) => pose(rig, track, t, d, 'wood'));
  return [poses[2].wrist, ...poses[0].joints.slice(1), ...poses.slice(1).flatMap((p) => p.joints)];
}
function twinOptics(rig, track, contact) {
  const points = Array.from({ length: 58 }, (_, i) =>
    jointMarkers(rig, track, contact + (i - 48) / 240),
  );
  return opticalSignals(
    points.slice(2, -2).map((_, i) => {
      const smoothed = points[i].map((point, k) =>
        point.map(
          (_, j) =>
            (points[i][k][j] +
              4 * points[i + 1][k][j] +
              6 * points[i + 2][k][j] +
              4 * points[i + 3][k][j] +
              points[i + 4][k][j]) /
            16,
        ),
      );
      return recordedFrame(smoothed, rig, contact + (i - 46) / 240);
    }),
  );
}
function interpolate(signals, index, d, key) {
  const x = Math.min(Math.max(index, 0), signals.length - 1);
  const lo = Math.min(Math.floor(x), signals.length - 2);
  return mix(signals[lo][d][key], signals[lo + 1][d][key], x - lo);
}
function evaluate(options, rig, contact, signals, origin, at, downstream) {
  const end = contact + 0.012,
    ticks = Array.from({ length: 16 }, (_, i) => end + (i - 15) * 0.005);
  const optic = (t, d, key) => interpolate(signals, (t - contact) * 240 + origin, d, key);
  const score = (f) => winner(ticks.map((t) => six.map((d) => f(t, d))));
  const out = {};
  for (const key of ['tip', 'segment', 'imu']) out[key] = score((t, d) => scale(optic(t, d, key)));
  if (!downstream) return { ...out, ideal: out.imu };
  const physical = at ?? ((t, d) => optic(t, d, 'imu'));
  out.ideal = score((t, d) => scale(physical(t, d)));
  const conversions = six.map(() => []);
  const stream = controller(
    rig,
    options,
    profile,
    end + 0.006,
    acquisitionStats(),
    (t, d, period) => (phase) => physical(t - (1 - phase) * period, d),
    (t, d, raw) => conversions[d].push({ t, raw }),
  );
  const frames = Array.from(stream);
  out.adc = score((t, d) => conversions[d].findLast((s) => s.t <= t).raw);
  for (const clock of ['device', 'host']) {
    const window = frames
      .filter((f) => (clock === 'device' ? f.time : f.receipt_ns / 1e9 - 1) <= end)
      .slice(-16);
    if (window.some((f) => f.mask !== 63)) throw Error('Invalid firmware selection');
    out[clock] = winner(window.map((f) => f.sensors.map((row) => row.slice(0, 6))));
  }
  return out;
}
for await (const line of createInterface({ input: process.stdin })) {
  const c = JSON.parse(line),
    { hand, digit, person, cohort } = c;
  const seed = c.press + Number(person) * 101 + hands.indexOf(hand);
  const options = { ...defaults, seed };
  const rig = rigs[hands.indexOf(hand)];
  // Observe exact-layout cycles only. A noncanonical typist/key assignment
  // cannot be replayed through this keyboard's public scheduling contract.
  const slot = layout.find((s) => s.hand === hand && s.finger === fingers[digit] && s.label === c.label);
  if (!slot) continue;
  const contact = 0.17 + (seed % 5000) / 1e6;
  const recorded = opticalSignals(
    c.markers.map((row, i) => recordedFrame(row, rig, contact + (i - c.hit) / 240)),
  );
  const held = cohort === 'heldOut';
  // Host-window cohort bands need firmware and electronics on the training
  // recordings as well as on the held-out observations.
  const scores = { recorded: evaluate(options, rig, contact, recorded, c.hit - 1, null, true) };
  if (held) {
    // Change only segment lengths. Keep each recorded base position,
    // orientation and timing; reconstruct downstream markers by forward kinematics.
    if (c.thumbBase) {
      const rigid = c.markers.map((row, i) => {
        const points = row.slice();
        for (const d of six.slice(0, 5)) {
          const first = d === 0 ? 0 : 4 * d;
          let start = d === 0 ? c.thumbBase[i] : row[first];
          for (let j = 0; j < 3; j++) {
            const from = j === 0 && d === 0 ? c.thumbBase[i] : row[first + j];
            const direction = unit(sub(row[first + j + 1], from));
            start = add(start, mul(direction, rig.digits[d].lengths[j]));
            points[first + j + 1] = start;
          }
        }
        return recordedFrame(points, rig, contact + (i - c.hit) / 240);
      });
      scores.constantLinks = evaluate(
        options,
        rig,
        contact,
        opticalSignals(rigid),
        c.hit - 1,
        null,
        true,
      );
    }
    const frames = c.frames;
    const n = frames.reduce((a, b) => a + b) + 1;
    const segment = c.markers.slice(c.start, c.start + n);
    const paths = six.map((d) => {
      const tip = d === 5 ? 0 : d === 0 ? 3 : 4 * d + 3;
      return segment.map((row) => {
        const displacement = sub(row[tip], segment[0][tip]);
        if (d === 5) return displacement;
        const u = unit(sub(row[tip - 1], row[tip - 2])),
          v = unit(sub(row[tip], row[tip - 1]));
        return [...displacement, Math.acos(Math.max(-1, Math.min(1, dot(u, v))))];
      });
    });
    for (const [name, token] of [
      ['paired', { recorded: { frames, paths } }],
      ['generated', {}],
    ]) {
      const events = schedule(layout, options, [{ label: c.label, time: contact, ...token }]);
      const track = motionTrack(events);
      const optics = twinOptics(rig, track, contact);
      scores[name] = evaluate(
        options,
        rig,
        contact,
        optics,
        45,
        (t, d) => ideal(rig, track, t, d, 'wood'),
        true,
      );
      if (name === 'generated')
        scores.opticalPlayback = evaluate(options, rig, contact, optics, 45, null, true);
    }
  }
  console.log(JSON.stringify({ cohort, person, hand, digit, press: c.press, scores }));
}
