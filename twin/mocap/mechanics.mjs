// Isolate mechanical terms at sensor bandwidth on the exact held-out keys.
// All counterfactuals use identical solved joints and 16 decision ticks.
import { createInterface } from 'node:readline';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { defaults } from '../acquisition.mjs';
import {
  add,
  basis,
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
import { specificForceAndRate } from '../sensor.mjs';
import profile from '../profiles/lsm6ds3tr-c.json' with { type: 'json' };

const layout = process.env.TWIN_LAYOUT
  ? JSON.parse(readFileSync(process.env.TWIN_LAYOUT))
  : JSON.parse(execFileSync(process.env.TWIN_BRIDGE ?? 'bazel-bin/twin-bridge', ['layout']));
const scale = [0, 1, 2, 3, 4, 5].map((i) => (i < 3 ? profile.accel : profile.gyro));
// Recover the pre-wobble carrier from the measured segment convention.
function rigid(rig, p, d, t) {
  const j = d === 0 ? 1 : 0,
    seg = d === 5 ? null : sub(p.joints[j + 1], p.joints[j]);
  const axes =
    d === 5
      ? rig.palmAxes
      : basis(Math.atan2(seg[0], seg[1]), Math.atan2(seg[2], Math.hypot(...seg.slice(0, 2))), 0);
  const base = d === 5 ? add(rig.dorsal, sub(p.wrist, rig.wrist)) : add(p.joints[j], mul(seg, 0.48));
  return { ...mountBoard(base, axes, rig.mounts[d], t), shock: 0 };
}
const rigs = subject(layout, defaults);
for await (const line of createInterface({ input: process.stdin })) {
  const cycle = JSON.parse(line);
  if (cycle.cohort !== 'heldOut') continue;
  const { digit, hand, person, press, label } = cycle;
  if (!layout.some((s) => s.hand === hand && fingers[digit] === s.finger && s.label === label)) continue;
  const options = { ...defaults, seed: press + Number(person) * 101 + hands.indexOf(hand) };
  const rig = rigs[hands.indexOf(hand)];
  const contact = 0.17 + (options.seed % 5000) / 1e6;
  const track = motionTrack(schedule(layout, options, [{ label, time: contact }]));
  const centered = { ...rig, mounts: rig.mounts.map((m) => ({ ...m, offset: [0, 0, 0] })) };
  const scores = {},
    clipped = [0, 0];
  const dt = 0.0005;
  for (let tick = 0; tick < 16; tick++) {
    const t = contact + 0.012 + (tick - 15) * 0.005;
    const vectors = {};
    for (let d = 0; d < 6; d++) {
      const poses = (model) => [-dt, 0, dt].map((offset) => pose(model, track, t + offset, d, 'wood'));
      const [a, b, c] = poses(rig),
        [l, m, r] = poses(centered);
      const native = specificForceAndRate(a, b, c, dt);
      const noImpact = specificForceAndRate(a, { ...b, shock: 0 }, c, dt);
      const withoutArm = specificForceAndRate(l, m, r, dt);
      const rigidBoard = specificForceAndRate(
        rigid(rig, a, d, t - dt),
        rigid(rig, b, d, t),
        rigid(rig, c, d, t + dt),
        dt,
      );
      const variants = {
        native,
        noImpact,
        withoutArm,
        rigidBoard,
        noGravity: native.map((x, i) => x - (i < 3 ? b.axes[i][2] : 0)),
        hardClip: native.map((x, i) => Math.max(-scale[i].range, Math.min(scale[i].range, x))),
      };
      for (const [kind, v] of Object.entries(variants))
        (vectors[kind] ??= []).push(v.map((x, i) => x / scale[i].lsb));
      native.forEach((x, i) => {
        if (Math.abs(x) > scale[i].range) clipped[Number(i >= 3)]++;
      });
    }
    vectors.noDorsal = [...vectors.native.slice(0, 5), [0, 0, 0, 0, 0, 0]];
    for (const [kind, v] of Object.entries(vectors)) {
      const energies = (scores[kind] ??= Array(5).fill(0));
      v.slice(0, 5).forEach((f, i) => {
        energies[i] = Math.max(
          energies[i],
          f.reduce((s, x, j) => s + (x - v[5][j]) ** 2, 0),
        );
      });
    }
  }
  console.log(
    JSON.stringify({
      digit,
      hand,
      person,
      press,
      clipped,
      winners: Object.fromEntries(
        Object.entries(scores).map(([kind, e]) => [kind, e.indexOf(Math.max(...e))]),
      ),
    }),
  );
}
