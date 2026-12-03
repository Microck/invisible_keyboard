import {
  random,
  subject,
  motionTrack,
  schedule,
  hands,
  surfaces,
} from './motion.mjs';

import { electronics, sample } from './sensor.mjs';
import { board } from './firmware.mjs';

// A saved options object identifies one reproducible boot. Interactive runs
// create a new token even when their movement and timing seeds are identical.
export function newBootInstance() {
  const words = crypto.getRandomValues(new Uint32Array(4));
  return Array.from(words, word => word.toString(16).padStart(8, '0')).join('');
}

export const defaults = {
  seed: 42,
  bootInstance: newBootInstance(),
  participant: null,
  subject: 7,
  mount: 1,
  size: 1,
  surface: 'wood',
  text: 'signal lab~',
  noise: 1,
  odrPpm: 180,
  clockPpm: [-19, 32],
  clockOffsetUs: [80000, 137000],
  serviceDelayUs: 25,
  statusRetries: 0,
  odrBiasPpm: 0,
  jitterUs: 25,
  dropRead: 0,
  stale: 0,
  dropPacket: 0,
  corrupt: 0,
  warmingC: 5,
};
function bounded(name, x, lo, hi) {
  if (!Number.isFinite(x) || x < lo || x > hi)
    throw Error(name + ' must be between ' + lo + ' and ' + hi);
}
export function check(options, p) {
  for (const k of Object.keys(options)) if (!(k in defaults)) throw Error('Unknown option ' + k);
  if (typeof options.bootInstance !== 'string' || !/^[a-zA-Z0-9-]{1,36}$/.test(options.bootInstance))
    throw Error('Invalid boot instance');
  for (const k of ['seed', 'subject', 'mount']) {
    bounded(k, options[k], 0, 4294967295);
    if (!Number.isInteger(options[k])) throw Error(k + ' must be an integer');
  }
  for (const k of ['dropRead', 'stale', 'dropPacket', 'corrupt']) bounded(k, options[k], 0, 1);
  for (const [k, l, h] of [
    ['size', 0.8, 1.25],
    ['noise', 0, 30],
    ['odrPpm', 0, 10000],
    ['serviceDelayUs', 0, 1000],
    ['statusRetries', 0, 20],
    ['odrBiasPpm', -50000, 50000],
    ['jitterUs', 0, 1000],
    ['warmingC', -30, 50],
  ])
    bounded(k, options[k], l, h);
  if (!Number.isInteger(options.statusRetries)) throw Error('statusRetries must be an integer');
  for (const [k, l, h] of [
    ['clockPpm', -5000, 5000],
    ['clockOffsetUs', 20000, 1e10],
  ]) {
    if (!Array.isArray(options[k]) || options[k].length !== 2) throw Error(k + ' needs two values');
    for (const value of options[k]) bounded(k, value, l, h);
  }
  if (!Object.hasOwn(surfaces, options.surface)) throw Error('Unknown surface');
  if (typeof options.text !== 'string') throw Error('Expected text');
  if (!p || typeof p.name !== 'string' || !p.name.trim()) throw Error('Expected named IMU profile');
  bounded('ODR', p.odrHz, 10, 4000);
  bounded('equivalent noise bandwidth', p.bandwidthHz, 0.1, p.odrHz / 2);
  for (const channel of [p.accel, p.gyro]) {
    bounded('range', channel?.range, 0.001, 1e5);
    bounded('lsb', channel.lsb, 1e-10, channel.range);
    for (const k of ['noiseDensity', 'offset', 'offsetPerC', 'gainPerC', 'biasInstability'])
      bounded(k, channel[k], 0, channel.range);
  }
}
const hex = Array.from({length: 256}, (_, b) => b.toString(16).padStart(2, '0'));

export function* controller(rig, options, p, duration, stats, inputAt, onConversion) {
  const h = hands.indexOf(rig.hand),
    timing = random(options.seed ^ ((h + 1) * 0x1f123bb5));
  const faults = random(options.seed ^ ((h + 1) * 0x453465));
  const device = random(options.subject ^ ((h + 1) * 0x662789));
  const rate = 1 + options.clockPpm[h] / 1e6;
  const epoch = Math.round(options.clockOffsetUs[h]);
  const sensors = Array.from({length: 6}, (_, i) => {
    const period = 1 / (p.odrHz * (1 + (options.odrBiasPpm + options.odrPpm * device.signed()) / 1e6));
    return { period, phase: device.unit(), adc: electronics(p,
      random(options.seed ^ ((i + 7 * h + 1) * 0x354833)), device) };
  });
  const fw = board({
    conversion(i, edge, dst) {
      const t = (edge - epoch) / (rate * 1e6);
      const sensor = sensors[i];
      const input = inputAt(t, i, sensor.period);
      const raw = sensor.adc(input, options.warmingC * (1 - Math.exp(-Math.max(0, t) / 90)), options.noise);
      new Int16Array(fw.memory.buffer, dst, 6).set(raw);
      onConversion?.(t, i, raw);
    },
    scheduling_delay: () => Math.max(0, options.serviceDelayUs + options.jitterUs * timing.signed()),
    missed_polls: () => faults.unit() < options.stale ? 20 : options.statusRetries,
    fail_transfer: () => +(faults.unit() < options.dropRead),
  });
  const controllerId = h === 0 ? 'twin-Left' : 'twin-Right';
  const bootMaterial = new TextEncoder().encode([controllerId, options.subject, options.mount, options.seed, options.bootInstance].join(':'));
  new Uint8Array(fw.memory.buffer, fw.identity_buffer(), bootMaterial.length).set(bootMaterial);
  fw.start(h, epoch, rate, controllerId.length, bootMaterial.length);
  const aggregatePeriod = fw.aggregate_period_us();
  sensors.forEach(({period, phase}, i) => fw.sensor_clock(i,
    epoch + (-0.015 + period * phase) * 1e6 * rate, period * 1e6 * rate));
  for (;;) {
    const ptr = fw.next_frame();
    const raw = new Uint8Array(fw.memory.buffer, ptr, 160);
    const frame = new DataView(raw.buffer, ptr, raw.length);
    const device_us = Number(frame.getBigUint64(16, true));
    const time = (device_us - epoch) / (1e6 * rate);
    if (time > duration) break;
    const mask = raw[7], flags = frame.getUint32(8, true);
    const readings = Array.from({length: 6}, (_, i) => {
      const row = Array.from({length: 7}, (_, j) => frame.getInt16(72 + 14*i + 2*j, true));
      if (!(mask & (1 << i))) stats.invalid++;
      if (flags & (0x100 << i)) {
        stats.repeats++;
        stats.maxRepeatAgeUs = Math.max(stats.maxRepeatAgeUs, -row[6]);
      }
      return row;
    });
    if (flags & 4) stats.overrunFrames++;
    yield { hand: rig.hand, sequence: frame.getUint32(12, true), device_us, time,
      receipt_ns: Math.round((1 + time + 0.0006 + 0.0001 * timing.unit()) * 1e9),
      mask, flags, sensors: readings,
      wire: Array.from(raw, b => hex[b]).join(''),
      transport: faults.unit() < options.dropPacket ? 'drop' : faults.unit() < options.corrupt ? 'corrupt' : 'ok' };
    if ((device_us + aggregatePeriod - epoch) / (1e6 * rate) > duration) break;
  }
  stats.conversions += fw.conversion_count();
  stats.decimated += fw.decimation_count();
  stats.readCollisions += fw.collision_count();
  stats.statusPolls += fw.status_poll_count();
}

export function acquisitionStats() {
  return { conversions: 0, repeats: 0, maxRepeatAgeUs: 0, statusPolls: 0, decimated: 0, invalid: 0, readCollisions: 0, overrunFrames: 0 };
}

export function session(layout, events, options, profile, duration) {
  check(options, profile);
  const rigs = subject(layout, options);
  const tracks = hands.map((h) => motionTrack(events.filter((e) => e.hand === h)));
  const stats = acquisitionStats();
  function* frames() {
    const streams = rigs.map((rig, h) =>
      controller(rig, options, profile, duration, stats,
        (t, i, period) => sample(rig, tracks[h], t, i, options.surface, period)),
    );
    const next = streams.map((s) => s.next());
    while (next.some((n) => !n.done)) {
      const h =
        next[0].done || (!next[1].done && next[1].value.receipt_ns < next[0].value.receipt_ns)
          ? 1
          : 0;
      yield next[h].value;
      next[h] = streams[h].next();
    }
  }
  return { rigs, tracks, frames, stats };
}

// Both entry points replay this exact schedule, duration and acquisition grid.
export function simulate(layout, options, profile, script, requestedDuration) {
  const events = schedule(layout, options, script);
  const duration = requestedDuration ?? events.reduce((end, e) => Math.max(end, e.end + 0.25), 0.5);
  return { ...session(layout, events, options, profile, duration), events, duration };
}
