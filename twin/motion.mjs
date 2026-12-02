// All positions are millimetres. Y points away from the typist and Z is the
// surface normal. Renderers consume these same joints and mount transforms.
import timing from './timing-priors.json' with { type: 'json' };

import fit from './mocap/motion-fit.json' with { type: 'json' };

export const fingers = ['thumb', 'index', 'middle', 'ring', 'pinky', 'dorsal'];
export const hands = ['left', 'right'];
export const surfaces = {
  // Effective ring-down frequency (Hz), decay time (s), peak acceleration scale (g per unit load).
  wood: [73, 0.016, 2.1],
  laminate: [88, 0.012, 2.5],
  glass: [126, 0.01, 3.3],
  metal: [154, 0.021, 3.7],
  lap: [24, 0.045, 0.48],
};
export function random(seed) {
  let state = seed >>> 0;
  const unit = () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let n = Math.imul(state ^ (state >>> 15), 1 | state);
    n ^= n + Math.imul(n ^ (n >>> 7), 61 | n);
    return ((n ^ (n >>> 14)) + 0.5 + 0x80000000) / 0x100000000;
  };
  return {
    unit,
    signed: () => 2 * unit() - 1,
    normal: () => Math.sqrt(-2 * Math.log(unit())) * Math.cos(2 * Math.PI * unit()),
  };
}
export const add = (a, b) => a.map((x, i) => x + b[i]);
export const sub = (a, b) => a.map((x, i) => x - b[i]);
export const mul = (v, k) => v.map((x) => x * k);
export const dot = (a, b) => a.reduce((n, x, i) => n + x * b[i], 0);
const unit = (v) => mul(v, 1 / Math.hypot(...v));
export const cross = (a, b) => [
  a[1] * b[2] - a[2] * b[1],
  a[2] * b[0] - a[0] * b[2],
  a[0] * b[1] - a[1] * b[0],
];
const clamp = (x, l, h) => Math.max(l, Math.min(h, x));
const smooth = (x) => {
  x = clamp(x, 0, 1);
  return x * x * (3 - 2 * x);
};
const mix = (a, b, k) => add(a, mul(sub(b, a), k));
export function keyPoint(slot) {
  return [...slot.centerMm, 0];
}

export function subject(layout, options) {
  const rng = random(options.subject);
  const mountRng = random(options.mount);
  const donor = options.participant
    ? fit.donors.find(d => d.participant === options.participant)
    : fit.donors[Math.floor(rng.unit() * fit.donors.length)];
  if (!donor) throw Error('Unknown motion-capture participant');
  return hands.map((hand, h) => {
    const anatomy = donor.hands[h];
    const palmLength = anatomy.palm * options.size;
    const lengthMm = palmLength + anatomy.links[2].reduce((a, b) => a + b) * options.size;
    // Index-to-little MCP width excludes the soft tissue at the palm margins.
    const breadthMm = anatomy.knuckleSpan * options.size + 16 * options.size;
    const sign = h ? -1 : 1;
    const wristX = (h ? 1 : -1) * 61;
    const digits = fingers.slice(0, 5).map((finger, i) => {
      const group = layout.filter((k) => k.hand === hand && k.finger === finger);
      const home = keyPoint(group.find((k) => k.slot === 1));
      const lengths = anatomy.links[i].map((mm) => mm * options.size);
      const length = lengths.reduce((a, b) => a + b);
      // Thumb chain represents the metacarpal, proximal and distal links.
      const base = [
        i === 0
          ? home[0] - 0.49 * length * sign
          : wristX + ((home[0] - wristX) * breadthMm) / 84.95,
        home[1] - length * (i === 0 ? 0.69 : 0.51),
        length * (i === 0 ? 0.3 : 0.43),
      ];
      home[2] = fit.restHeight[i] * options.size;
      // External radius scales with palm breadth. These nominal soft-tissue
      // widths are drawing/lever-arm assumptions, not ANSUR finger measurements.
      const radius = ([8.3, 7.3, 7.6, 7.0, 5.8][i] * breadthMm) / 85;
      return { base, home, lengths, length, radius };
    });
    // The unfolded wrist-to-middle-tip length equals the subject measurement.
    // Place the wrist behind the MCP; otherwise short palms change every
    // board's lever arm for the same wrist rotation.
    const middle = digits[2];

    const wristZ = (28 * lengthMm) / 189.29;
    const wrist = [
      wristX,
      middle.base[1] -
        Math.sqrt(
          palmLength ** 2 - (middle.base[0] - wristX) ** 2 - (middle.base[2] - wristZ) ** 2,
        ),
      wristZ,
    ];
    // The commissioned dorsal carrier points along the palm. Its normal
    // follows the plane of the knuckles; both hands expose the dorsal face.
    const distal = unit(sub(middle.base, wrist));
    const across = sub(digits[1].base, digits[4].base);
    let normal = unit(cross(distal, across));
    if (normal[2] < 0) normal = mul(normal, -1);
    const palmAxes = [cross(distal, normal), distal, normal];
    const dorsal = add(mix(wrist, middle.base, 0.5), mul(normal, 7));
    const mounts = fingers.map((_, i) => ({
      yaw: 0.1 * mountRng.signed(),
      pitch: 0.1 * mountRng.signed(),
      roll: 0.14 * mountRng.signed(),
      offset: [
        2 * mountRng.signed(),
        3 * mountRng.signed(),
        (digits[i] ? digits[i].radius + 2.8 : 2.8) + mountRng.signed(),
      ],
      loose: 0.04 * mountRng.signed(),
    }));
    return { hand, wrist, dorsal, palmAxes, digits, mounts, lengthMm, breadthMm, size: options.size, participant: donor.participant };
  });
}

export function schedule(layout, options, script) {
  const rng = random(options.seed);
  const prior = timing.aalto_136m_typist_summaries;
  const typist = random(options.subject ^ 0x41ab2);
  const personMean = (p) => p.mean + p.sd * typist.normal();
  const correction = clamp(personMean(prior.error_correction_keystrokes_percent) / 100, 0, 0.18);
  const uncorrected = clamp(personMean(prior.uncorrected_error_percent) / 100, 0, 0.08);
  const rollover = clamp(personMean(prior.rollover_ratio), 0.02, 0.8);
  const tokens = script ?? [];
  if (!script) {
    for (const char of options.text) {
      const label =
        { ' ': 'Space', '⌫': 'Backspace', '\b': 'Backspace' }[char] ?? char.toUpperCase();
      const slot = layout.find((k) => k.label === label);
      const draw = rng.unit();
      // A corrected substitution adds two presses (wrong key and Backspace).
      if (slot && /^[A-Z]$/.test(label) && draw < correction / (1 - 2 * correction) + uncorrected) {
        const near = layout.filter(
          (k) =>
            /^[A-Z]$/.test(k.label) &&
            k !== slot &&
            // Edge neighbors on staggered rows are 19.05 to 23.8125 mm apart.
            Math.hypot(k.centerMm[0] - slot.centerMm[0], k.centerMm[1] - slot.centerMm[1]) < 24,
        );
        if (near.length) {
          tokens.push({ label: near[Math.floor(rng.unit() * near.length)].label, intended: label });
          if (draw < uncorrected) continue;
          tokens.push({ label: 'Backspace', intended: label });
        }
      }
      tokens.push({ label });
    }
  }
  const events = [],
    lastByDigit = new Map();
  for (const token of tokens) {
    const slot = layout.find((k) => k.label === token.label);
    const motion = token.label === '~',
      quiet = token.label === '_';
    if (!slot && !motion && !quiet) throw Error('Unsupported gesture ' + token.label);
    const hand = slot?.hand ?? token.hand ?? hands[Number(rng.unit() > 0.5)];
    const prev = events.at(-1);
    let t = token.time ?? 0.45;
    if (token.time == null && prev) {
      if (prev.contact == null) t = prev.end + 0.15;
      else {
        const group =
          hand !== prev.hand
            ? 'other_hand'
            : slot?.finger === prev.finger
              ? 'same_finger'
              : 'same_hand_other_finger';
        const priors = timing.how_we_type_v2_keyboard_events;
        const q = priors.quantile_probabilities,
          values = priors[group].iki_ms;
        const draw = rng.unit();
        // Give high-rollover typists more transitions from the fast quartile.
        // At the 136M mean the pooled How We Type quantiles are unchanged.
        const fast = group === 'same_finger' ? prior.rollover_ratio.mean : rollover;
        const u =
          draw < fast
            ? (draw * prior.rollover_ratio.mean) / fast
            : prior.rollover_ratio.mean +
              ((draw - fast) * (1 - prior.rollover_ratio.mean)) / (1 - fast);
        // Linear interpolation, extending the two outside segments to 0 and 1.
        let i = 0;
        while (i < q.length - 2 && u > q[i + 1]) i++;
        t =
          prev.contact +
          (values[i] + ((values[i + 1] - values[i]) * (u - q[i])) / (q[i + 1] - q[i])) / 1000;
      }
    }
    const bins = slot && fit.strokes[fingers.indexOf(slot.finger)][hand];
    let draw = rng.unit();
    const strokeBin = bins ? bins.findIndex(stroke => (draw -= stroke.weight) <= 1e-12) : null;
    const frames = (token.recorded ?? bins?.[strokeBin])?.frames;
    let approach = frames ? (frames[0] + frames[1]) / 240 : 0;
    const id = hand + ':' + slot?.finger;
    const last = slot && lastByDigit.get(id);
    if (last && last.end > t - approach) {
      // Scale the two adjoining reaches together to fit a same-digit repeat.
      const gap = t - last.contact;
      if (gap <= 0) throw Error('Repeated finger needs increasing contact times');
      const scale = gap / (last.end - last.contact + approach);
      approach *= scale;
      last.release = last.contact + (last.release - last.contact) * scale;
      last.end = t - approach;
    }
    const duration = token.duration ?? (motion ? 0.52 : 0.22);
    const event = {
      kind: motion ? 'ordinary-motion' : quiet ? 'quiet' : slot.key ? 'key' : 'reserved',
      hand,
      finger: slot?.finger ?? null,
      slot: slot?.slot ?? null,
      key: slot?.key ?? null,
      label: token.label,
      start: slot ? t - approach : t,
      contact: slot ? t : null,
      release: slot ? t + frames[2] / 240 : null,
      end: slot ? t + (frames[2] + frames[3] + frames[4]) / 240 : t + duration,
      target: slot ? keyPoint(slot) : null,
      travel: 1,
      strokeBin,
    };
    if (token.recorded) event.recorded = token.recorded;
    if (token.intended) event.intended = token.intended;
    events.push(event);
    if (slot) lastByDigit.set(id, event);
  }
  return events;
}

// Events for each hand can overlap. Binary search the end of the start-time
// prefix. prefixEnd lets long scripted gestures coexist with short taps.
export function motionTrack(events) {
  const track = events.slice().sort((a, b) => a.start - b.start);
  let end = -Infinity;
  const stances = fingers.map(() => []);
  const spans = track.map(event => {
    if (event.contact !== null) {
      const digit = fingers.indexOf(event.finger);
      const stroke = event.recorded ?? fit.strokes[digit][event.hand][event.strokeBin];
      const [prep, down, hold] = stroke.frames;
      const path = stroke.paths[digit], hit = prep+down;
      if (!stances[digit].length)
        stances[digit].push({time:-Infinity, height:path[0][2]-path[hit][2]});
      stances[digit].push({time:event.end, height:path.at(-1)[2]-path[hit+hold][2]});
    }
    return {event, end:(end=Math.max(end,event.end))};
  });
  return {spans, stances};
}

function restHeight(track, t, digit) {
  const stances = track.stances[digit];
  let lo = 0, hi = stances.length;
  while (lo < hi) {
    const mid = (lo+hi) >>> 1;
    if (stances[mid].time <= t) lo = mid+1;
    else hi = mid;
  }
  return lo ? stances[lo-1].height : fit.restHeight[digit];
}
function active(track, t) {
  let lo = 0,
    hi = track.length;
  while (lo < hi) {
    const mid = (lo + hi) >>> 1;
    if (track[mid].event.start <= t) lo = mid + 1;
    else hi = mid;
  }
  const found = [];
  for (let i = lo - 1; i >= 0 && track[i].end >= t; i--)
    if (track[i].event.end >= t) found.push(track[i].event);
  return found;
}
function influence(event, t) {
  if (t < event.contact) return smooth((t - event.start) / (event.contact - event.start));
  if (t <= event.release) return 1;
  return 1 - smooth((t - event.release) / (event.end - event.release));
}

// Solve the sagittal two-link triangle after combining the last two links at
// a prescribed DIP flexion. This conserves each phalanx length at every pose.
function solve(base, tip, [l1, l2, l3], dip) {
  const [x, y, z] = sub(tip, base),
    yaw = Math.atan2(x, y);
  const r = Math.hypot(x, y),
    d = clamp(Math.hypot(r, z), 0.001, l1 + l2 + l3);
  const acos = (v) => Math.acos(clamp(v, -1, 1));
  // The nominal distal bend shortens the last two links. Extend or flex
  // it only as far as the two-link triangle needs to reach the target.
  const nominal = Math.hypot(l2 + l3*Math.cos(dip), l3*Math.sin(dip));
  const fore = clamp(nominal, Math.abs(d-l1), d+l1);
  if (fore !== nominal) dip = acos((fore**2-l2**2-l3**2)/(2*l2*l3));
  // At full extension the two angles are exactly zero. Evaluating acos
  // near one otherwise turns roundoff into a nanometre-scale false lift.
  const extended = d >= l1 && fore === d-l1;
  const q1 = Math.atan2(z, r) + (extended ? 0 : acos((d*d+l1*l1-fore*fore)/(2*d*l1)));
  const q2 =
    q1 -
    (extended ? 0 : acos((d*d-l1*l1-fore*fore)/(2*l1*fore))) +
    Math.atan2(l3 * Math.sin(dip), l2 + l3 * Math.cos(dip));
  const advance = (p, l, q) =>
    add(p, [l * Math.cos(q) * Math.sin(yaw), l * Math.cos(q) * Math.cos(yaw), l * Math.sin(q)]);
  const pip = advance(base, l1, q1),
    distal = advance(pip, l2, q2);
  return { joints: [base, pip, distal, advance(distal, l3, q2 - dip)], yaw, pitch: q1 };
}

// Columns are sensor axes expressed in world coordinates. Heading is clockwise
// from +Y, pitch raises +Y, and roll rotates about the longitudinal Y axis.
export function basis(yaw, pitch, roll) {
  const x = [Math.cos(yaw), -Math.sin(yaw), 0];
  const y = [Math.sin(yaw) * Math.cos(pitch), Math.cos(yaw) * Math.cos(pitch), Math.sin(pitch)];
  const z = cross(x, y),
    c = Math.cos(roll),
    s = Math.sin(roll);
  return [add(mul(x, c), mul(z, -s)), y, add(mul(x, s), mul(z, c))];
}
const transform = (axes, v) =>
  [0, 1, 2].map((i) => axes[0][i] * v[0] + axes[1][i] * v[1] + axes[2][i] * v[2]);

// Shape-preserving Hermite tangents keep the fitted height above the plane
// between samples. All six landmarks use the same continuous optical clock.
function trajectory(path, frame) {
  const last = path.length - 1, x = clamp(frame, 0, last);
  const i = Math.min(Math.floor(x), last - 1), u = x - i;
  return path[i].map((a, j) => {
    const b = path[i + 1][j], step = b - a;
    const tangent = other => other * step <= 0 ? 0 : 2 * other * step / (other + step);
    const ma = i ? tangent(a - path[i-1][j]) : 0;
    const mb = i+1 < last ? tangent(path[i+2][j] - b) : 0;
    return a + u*(ma + u*(3*step-2*ma-mb + u*(ma+mb-2*step)));
  });
}

export function pose(rig, track, t, index, surface) {
  const digit = rig.digits[index],
    wrist = rig.wrist;
  let shift = [0, 0, 0],
    rotation = 0,
    ordinaryShift = [0, 0, 0],
    ordinaryRotation = 0,
    reach = 0,
    wobble = 0,
    shock = 0;
  const neutralHeight = digit && restHeight(track, t, index)*rig.size;
  let target = digit && [digit.home[0],digit.home[1],neutralHeight];
  let ownOffset = [0, 0, 0],
    passiveOffset = [0, 0, 0],
    compression = 0, dip = null;
  // Distance from the unloaded skin contact point to the distal landmark.
  const padMm = (3 * rig.lengthMm) / 189.29;
  const gestures = active(track.spans, t);
  for (const e of gestures) {
    if (e.kind === 'quiet') continue;
    if (e.kind === 'ordinary-motion') {
      const u = (t - e.start) / (e.end - e.start);
      const wave = Math.sin(2 * Math.PI * u) * Math.sin(Math.PI * u) ** 2;
      const excursion = mul([14, 9, 8], wave);
      ordinaryShift = add(ordinaryShift, excursion);
      ordinaryRotation += 0.14 * wave;
      shift = add(shift, excursion);
      rotation += 0.14 * wave;
      continue;
    }
    const acting = fingers.indexOf(e.finger),
      amount = influence(e, t);
    const stroke = e.recorded ?? fit.strokes[acting][rig.hand][e.strokeBin];
    const [prep, down, hold, up, settle] = stroke.frames;
    const hit = prep + down, off = hit + hold, peak = off + up, last = peak + settle;
    const frame = t < e.contact ? hit * (t-e.start)/(e.contact-e.start)
      : t <= e.release ? hit + hold * (t-e.contact)/(e.release-e.contact)
      : off + (up+settle) * (t-e.release)/(e.end-e.release);
    const paths = stroke.paths;
    // Remove the endpoint displacement gradually: a typed sentence can end
    // this reach at a different rest location from the simulator's layout.
    const drift = smooth(frame / last);
    const relative = path => mul(sub(trajectory(path,frame), mul(path[last],drift)), rig.size);
    shift = add(shift, relative(paths[5]));
    const path = paths[acting];
    const drop = path[prep][2] - path[hit][2];
    const coupling = index === 5 ? 0.075 : (paths[index][prep][2]-paths[index][hit][2])/drop;
    const incoming = Math.max(0,path[hit-1][2]-path[hit][2])*rig.size*hit/(e.contact-e.start);
    const elapsed = t - e.contact;
    const forceRise = incoming / (padMm * Math.expm1(1));
    const elasticLoad = elapsed < 0 ? 0 : -Math.expm1(-elapsed * forceRise);
    if (digit && index === acting) {
      const point = trajectory(path, frame);
      if (e.recorded) dip = point[3];
      const delta = sub(e.target, digit.home);
      const anchor = frame <= hit ? hit : off;
      const rest = frame <= hit ? 0 : last;
      // Pin the optical contact plateau to the target. Retarget horizontal
      // travel, keeping the path's deviation from a rest-to-key reach.
      ownOffset = [0, 1].map(j => delta[j]*amount + (point[j] -
        ((1-amount)*path[rest][j] + amount*path[anchor][j])) * rig.size);
      let height = 0;
      if (frame > off) {
        height = (point[2]-path[off][2])*rig.size;
      } else if (frame < hit) {
        // Only the incoming rest anchor may differ: the preceding tap
        // leaves its measured terminal height on the track. Retarget the
        // two incoming amplitudes by least squared fractional change.
        const lift = (path[prep][2]-path[0][2])*rig.size;
        const clearance = drop*rig.size;
        const discrepancy = neutralHeight + lift - clearance;
        const apex = Math.max(neutralHeight, clearance + discrepancy*clearance**2/(lift**2+clearance**2));
        height = frame < prep ? neutralHeight + (apex-neutralHeight) *
          (lift > 0 ? (point[2]-path[0][2])*rig.size/lift : 0)
          : apex * (point[2]-path[hit][2])*rig.size/clearance;
      } else {
        ownOffset = delta.slice(0,2);
      }
      ownOffset.push(height - neutralHeight);
      reach = amount;
      if (frame >= hit && frame <= off) {
        const u = (frame-hit)/hold;
        const plane = (1-u)*path[hit][2] + u*path[off][2];
        compression = clamp((plane-point[2])*rig.size, 0, padMm);
      }
    } else if (digit) {
      passiveOffset = add(passiveOffset, relative(paths[index]));
    }
    if (elapsed >= 0) {
      const [hz, tau, gain] = surfaces[surface];
      const speed = incoming / 1000;
      // Convolution of an exponential loading rate with each relaxation
      // mode. Force scale and mode weights require indentation on this rig.
      let load = 0.25 * elasticLoad;
      for (const relaxation of [0.004, 0.070, 1.4]) {
        const difference = 1 / relaxation - forceRise;
        const memory = Math.abs(difference) < 1e-6
          ? elapsed * Math.exp(-elapsed * forceRise)
          : (Math.exp(-elapsed * forceRise) - Math.exp(-elapsed / relaxation)) / difference;
        load += 0.25 * forceRise * memory;
      }
      shock += coupling * gain * load * Math.exp(-elapsed / tau) * Math.cos(2 * Math.PI * hz * elapsed);
      wobble +=
        coupling *
        0.018 *
        speed *
        Math.exp(-elapsed / 0.032) *
        Math.sin(2 * Math.PI * 22 * elapsed);
    }
  }
  const wb = basis(rotation, 0.45 * rotation, 0);
  const moved = (p) => add(add(wrist, shift), transform(wb, sub(p, wrist)));
  // The keyboard layout can place a target beyond the recorded palm's
  // workspace, even with a fully extended digit. Translate the entire palm
  // by the minimum needed to reach the surface. Applying the same reach
  // envelope on approach and lift avoids a correction only at touchdown.
  for (const e of gestures) {
    if (e.contact === null) continue;
    const actor = rig.digits[fingers.indexOf(e.finger)];
    const toward = sub(e.target, moved(actor.base));
    const distance = Math.hypot(...toward);
    if (distance > actor.length)
      shift = add(shift, mul(toward,(1-actor.length/distance)*influence(e,t)));
  }
  let joints = [],
    origin = moved(rig.dorsal),
    axes = digit ? null : rig.palmAxes.map(v => transform(wb, v));
  if (digit) {
    const base = moved(digit.base);
    // A contacting tip stays on its world-space target as the wrist turns.
    target = add(target, ownOffset);
    // Marker paths are world displacements. Moving their targets with
    // the simulated tapping wrist would add its motion a second time.
    let freeTip = add(target, passiveOffset);
    if (ordinaryRotation !== 0) {
      const ordinaryAxes = basis(ordinaryRotation, 0.45 * ordinaryRotation, 0);
      freeTip = add(add(wrist, ordinaryShift), transform(ordinaryAxes, sub(freeTip, wrist)));
    }
    // Retarget airborne neighbors into the space available above the desk.
    // Within one pad thickness the clearance approaches zero smoothly.
    // Clipping instead puts an unlabelled finger flat on the contact plane
    // and introduces a velocity discontinuity at the clipping boundary.
    const clearance = Math.min(target[2], padMm);
    if (clearance > 0 && freeTip[2] < clearance) {
      const gap = 1 - freeTip[2]/clearance;
      freeTip[2] = clearance / (1 + gap + gap*gap);
    }
    target = mix(freeTip, target, reach);
    target[2] += padMm - compression;
    const solved = solve(base, target, digit.lengths, dip === null ? 0.38 + 0.17 * reach : 0.38*(1-reach) + dip*reach);
    joints = solved.joints;
    axes = basis(solved.yaw, solved.pitch, 0);
    origin = index === 0 ? mix(joints[1], joints[2], 0.48) : mix(joints[0], joints[1], 0.48);
    if (index === 0) {
      const segment = sub(joints[2], joints[1]);
      axes = basis(solved.yaw, Math.atan2(segment[2], Math.hypot(...segment.slice(0, 2))), 0);
    }
  }
  const skinTip = digit ? sub(joints[3], [0, 0, padMm - compression]) : null;
  return { joints, skinTip, wrist: moved(wrist), ...mountBoard(origin, axes, rig.mounts[index], t, wobble), shock };
}

// Apply the same carrier transform to simulated and optically reconstructed segments.
export function mountBoard(origin, axes, m, t, wobble = 0) {
  const loose = m.loose * (1 - Math.exp(-Math.max(0, t) / 300));
  const mounted = basis(m.yaw + loose, m.pitch + wobble, m.roll + loose * 0.5).map((v) =>
    transform(axes, v),
  );
  // Rotation of the carrier about its attachment also moves the offset IMU.
  // This lever arm contributes translational acceleration during strap wobble.
  const center = add(origin, transform(mounted, m.offset));
  // The fixture commissions carrier +X distal, +Z dorsal, X cross Y = Z.
  const carrier = [mounted[1], mul(mounted[0], -1), mounted[2]];
  return {origin: center, axes: carrier};
}
