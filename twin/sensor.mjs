import { pose, sub, mul, cross, dot } from './motion.mjs';

import { registerImage } from './firmware.mjs';
export { registerImage };
const revA = registerImage();

export function quantize(value, profile) {
  const limited = Math.max(-profile.range, Math.min(profile.range, value));
  return Math.max(-32768, Math.min(32767, Math.round(limited / profile.lsb)));
}

export function ideal(rig, track, t, sensor, surface) {
  // Central differences at the proximal board (including its lever arm).
  // dR/dt times transpose(R) gives world angular velocity. Sum basis-column
  // cross products to avoid Euler wraparound at large thumb opposition angles.
  const dt = 0.0005,
    a = pose(rig, track, t - dt, sensor, surface),
    b = pose(rig, track, t, sensor, surface),
    c = pose(rig, track, t + dt, sensor, surface);
  return specificForceAndRate(a, b, c, dt);
}

export function specificForceAndRate(a, b, c, dt) {
  const accel = b.origin.map((x, i) => (a.origin[i] - 2 * x + c.origin[i]) / (dt * dt * 9806.65));
  accel[2] += 1 + b.shock;
  const rotations = b.axes.map((v, i) => cross(v, mul(sub(c.axes[i], a.axes[i]), 1 / (2 * dt))));
  const gyro = rotations[0].map((_, i) => (rotations.reduce((n, r) => n + r[i], 0) * 90) / Math.PI);
  return [...b.axes.map((v) => dot(v, accel)), ...b.axes.map((v) => dot(v, gyro))];
}

// Integrate the filters before decimation. A sampler is evaluated on each
// internal tick; electrical tests can supply a constant six-axis input instead.
const subdivisions = 4;
export function sample(rig, track, time, sensor, surface, period) {
  return (phase) => ideal(rig, track, time - (1 - phase) * period, sensor, surface);
}

export function electronics(profile, rng, device) {
  const rate = profile.odrHz * subdivisions;
  const rev = profile.name === 'LSM6DS3TR-C';
  if (rev && (profile.odrHz !== 208 || profile.accel.range !== 4 || profile.gyro.range !== 1000))
    throw Error('Profile conflicts with Rev-A register image');
  const axes = Array.from({length: 6}, (_, i) => {
    const spec = i < 3 ? profile.accel : profile.gyro;
    // AN5130 tables 8, 9 and 11. LPF2_XL_EN and LPF1_SEL_G reset clear.
    // Alternate profiles specify equivalent noise bandwidth, not a register image.
    const corners = rev
      ? (i < 3 ? [400, profile.odrHz / ((revA[16] & 2) ? 4 : 2)] : [67])
      : [profile.bandwidthHz * 2 / Math.PI];
    return {
      spec, poles: corners.map(hz => {
        // Discrete one-pole coefficient with -3 dB at the specified frequency.
        const d = 1 - Math.cos(2 * Math.PI * hz / rate);
        return { alpha: Math.sqrt(d*d + 2*d) - d, value: null };
      }),
      bias: spec.offset * device.signed(), tempBias: spec.offsetPerC * device.signed(),
      scale: 1 + (spec.sensitivityTolerance ?? 0) * device.signed(),
      tempScale: spec.gainPerC * device.signed(), cross: (spec.crossAxis ?? 0) * device.signed(),
      quadratic: (spec.nonlinearity ?? 0) * rng.signed(), walk: 0, wander: 0,
    };
  });
  const retention = Math.exp(-1 / (40 * rate));
  return (input, temp, noise) => {
    let output;
    for (let n = 1; n <= subdivisions; n++) {
      const values = typeof input === 'function' ? input(n / subdivisions) : input;
      output = axes.map((axis, i) => {
        const {spec} = axis;
        const group = i - i % 3;
        const v = values[i] + axis.cross * values[group + (i+1)%3];
        if (spec.biasRandomWalk) axis.walk += spec.biasRandomWalk / Math.sqrt(rate) * rng.normal();
        if (spec.biasInstability)
          axis.wander = retention * axis.wander + Math.sqrt(1-retention**2)*spec.biasInstability*rng.normal();
        let voltage = v * (axis.scale + temp * axis.tempScale) +
          axis.quadratic * v*Math.abs(v)/spec.range + axis.bias + temp*axis.tempBias +
          noise * (axis.wander + axis.walk + rng.normal() * spec.noiseDensity * Math.sqrt(rate / 2));
        for (const pole of axis.poles) {
          pole.value = pole.value === null ? voltage : pole.value + pole.alpha * (voltage - pole.value);
          voltage = pole.value;
        }
        return voltage;
      });
    }
    return output.map((v, i) => quantize(v, axes[i].spec));
  };
}
