#!/usr/bin/env node
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { execFileSync } from 'node:child_process';
import {
  random,
  subject,
  schedule,
  motionTrack,
  pose,
  keyPoint,
  fingers,
  hands,
  sub,
} from './motion.mjs';
import { frameAt, frameReading, participantReading } from './readout.mjs';
import { replaySession } from './mocap/session.mjs';
import { quantize, electronics } from './sensor.mjs';
import { defaults, newBootInstance, session, check } from './acquisition.mjs';

const profile = JSON.parse(readFileSync(new URL('./profiles/lsm6ds3tr-c.json', import.meta.url)));
const layout = JSON.parse(
  execFileSync(process.env.TWIN_BRIDGE ?? 'bazel-bin/twin-bridge', ['layout']),
);
const distance = (a, b) => Math.hypot(...sub(a, b));

test('the bridge places the ANSI rows on 19.05 mm centers with no gap between hands', () => {
  const pitch = 19.05;
  for (const [row, offset, labels] of [
    [0, 0, 'Q W E R T Y U I O P'],
    [1, 0.25, 'A S D F G H J K L semicolon'],
    [2, 0.75, 'Z X C V B N M comma period slash'],
  ]) {
    for (const [i, label] of labels.split(' ').entries()) {
      const expected = [(i + offset - 4.75) * pitch, (1 - row) * pitch, 0];
      assert.ok(distance(keyPoint(layout.find(s => s.label === label)), expected) < 1e-10, label);
    }
  }
});

test('recorded presses keep their physical symbol and observed finger', async () => {
  const root = await mkdtemp(join(tmpdir(), 'recorded-ansi-'));
  const original = process.env.TWIN_MOCAP_DIR;
  try {
    const participant = '000001';
    const cache = join(root, 'sessions-v1');
    const folder = join(cache, participant);
    await mkdir(folder, { recursive: true });
    const presses = [['Y', 'RI'], ['B', 'LI'], ['comma', 'RM'], ['B', 'RI'], ['Backspace', 'RL'], ['Space', 'RT']]
      .map(([symbol, actor], row) => ({ symbol, row, time: row / 240, actor: 'Hands_' + actor[0] + '_' + actor[1] + '4' }));
    for (const p of presses) {
      p.row += 70;
      p.time = p.row / 240;
    }
    const clocks = Float64Array.from({ length: 160 }, (_, i) => i / 240);
    const points = new Float32Array(clocks.length * 48);
    for (let row = 0; row < clocks.length; row++) {
      for (let digit = 0; digit < 5; digit++) {
        for (let link = 0; link < 3; link++) {
          const index = row * 48 + 3 * (1 + digit * 3 + link);
          points.set([(digit - 2) * 12, 35 + link * 14,
            20 + (digit + 1) * Math.sin(row * 0.045)], index);
        }
      }
    }
    const landmarks = Buffer.from(points.buffer);
    const files = { 'presses.json': JSON.stringify(presses), 'quiet.json': '{}',
      'time.bin': Buffer.from(clocks.buffer), 'L.bin': landmarks, 'R.bin': landmarks };
    const hashes = {};
    for (const [name, bytes] of Object.entries(files)) {
      await writeFile(join(folder, name), bytes);
      hashes[participant + '/' + name] = createHash('sha256').update(bytes).digest('hex');
    }
    await writeFile(join(cache, 'sha256.json'), JSON.stringify(hashes));
    process.env.TWIN_MOCAP_DIR = root;
    const run = await replaySession(process.cwd(), root, participant, layout, defaults, profile);
    assert.deepEqual(run.events.map(e => [e.recorded.symbol, e.key, e.label, e.slot]), [
      ['Y', 'Y', 'Y', 3], ['B', 'B', 'B', 5], ['comma', null, 'comma', 2],
      ['B', null, '_', null], ['Backspace', null, '_', null], ['Space', 'Space', 'Space', 1],
    ]);
    for (const event of run.events.filter(e => e.slot !== null)) {
      assert.deepEqual(event.target, keyPoint(layout.find(s => s.label === event.recorded.symbol)));
    }
    const before = [...run.frames()].map(frame => frame.wire);
    assert.ok(before.length > 100);
    const relabeled = JSON.stringify(presses.map(p => ({
      ...p, actor: 'Hands_L_R4', time: p.time + 0.035, symbol: 'S',
    })));
    await writeFile(join(folder, 'presses.json'), relabeled);
    hashes[participant + '/presses.json'] = createHash('sha256').update(relabeled).digest('hex');
    await writeFile(join(cache, 'sha256.json'), JSON.stringify(hashes));
    const after = await replaySession(process.cwd(), root, participant, layout, defaults, profile);
    assert.notDeepEqual(run.events, after.events);
    assert.deepEqual([...after.frames()].map(frame => frame.wire), before);
  } finally {
    if (original === undefined) delete process.env.TWIN_MOCAP_DIR;
    else process.env.TWIN_MOCAP_DIR = original;
    await rm(root, { recursive: true });
  }
});

test('all 34 targets contact the plane at their staggered positions and conserve digit length', () => {
  for (const size of [0.8, 1, 1.25]) {
    const opts = { ...defaults, size },
      rig = subject(layout, opts);
    for (const slot of layout) {
      const events = schedule(layout, opts, [{ label: slot.label }]);
      const i = fingers.indexOf(slot.finger),
        hand = rig[hands.indexOf(slot.hand)];
      const track = motionTrack(events),
        t = events[0].contact;
      const { joints: points, skinTip } = pose(hand, track, t, i, 'metal');
      assert.ok(
        distance(skinTip, keyPoint(slot)) < 0.01,
        slot.label + ' size ' + size + ' missed by ' + distance(skinTip, keyPoint(slot)) + ' mm',
      );
      assert.ok(pose(hand, track, t - 0.002, i, 'metal').skinTip[2] > 0);
      points
        .slice(1)
        .forEach((b, j) =>
          assert.ok(Math.abs(distance(b, points[j]) - hand.digits[i].lengths[j]) < 1e-8),
        );
    }
  }
});
test('an extended thumb stays on its key throughout the optical contact interval', () => {
  const options = {...defaults, seed:283, subject:283};
  const hand = subject(layout, options)[1];
  const [tap] = schedule(layout, options,[{label:'Space'}]);
  const track = motionTrack([tap]);
  const ticks = Math.round((tap.release-tap.contact)*960);
  for (let tick=0;tick<=ticks;tick++) {
    const skin = pose(hand,track,tap.contact+tick/960,0,'wood').skinTip;
    assert.ok(distance(skin,tap.target)<1e-8);
  }
});

test('each labelled tap has one surface-contact interval, including same-hand rollover', () => {
  const options = { ...defaults, seed: 42 };
  const hand = subject(layout,options)[0];
  const events = schedule(layout,options,[
    {label:'W', time:.5}, {label:'A', time:.54}, {label:'W', time:.68},
  ]);
  const track = motionTrack(events);
  for (let tick=0;tick<1000;tick++) {
    const t = tick/960;
    for (let d=0;d<5;d++) {
      const labelled = events.some(e => e.finger===fingers[d] && t>=e.contact && t<=e.release);
      const z = pose(hand,track,t,d,'wood').skinTip[2];
      assert.equal(z<=1e-8, labelled, fingers[d]+' at '+t+' s, height '+z);
    }
  }
});

test('datasheet counts, symmetric physical range limits and stationary white-noise RMS', () => {
  assert.equal(quantize(1, profile.accel), 8197);
  assert.equal(quantize(35, profile.gyro), 1000);
  assert.equal(quantize(-1e5, profile.accel), -32768);
  assert.equal(quantize(1e5, profile.accel), 32767);
  assert.equal(quantize(1e5, profile.gyro), 28571);
  const spec = structuredClone(profile);
  // Isolate white noise from fixed per-device offset and correlated bias.
  for (const channel of [spec.accel, spec.gyro]) {
    channel.offset = 0;
    channel.biasInstability = 0;
  }
  const adc = electronics(spec, random(15), random(8)),
    sum = [0, 0],
    squares = [0, 0],
    n = 30000;
  for (let j = 0; j < n; j++) {
    const s = adc([0, 0, 0, 0, 0, 0], 0, 1);
    for (const k of [0, 1]) {
      const v = s[k * 3];
      sum[k] += v;
      squares[k] += v * v;
    }
  }
  for (const [k, ch] of [spec.accel, spec.gyro].entries()) {
    const sigma = Math.sqrt(squares[k] / n - (sum[k] / n) ** 2) * ch.lsb;
    // Integrate the squared response of the independently specified AN5130
    // cascade over the internal Nyquist band (noise aliases on decimation).
    const rate = 4 * spec.odrHz;
    const corners = k ? [67] : [400, 104];
    let bandwidth = 0;
    for (let bin = 0; bin < 4096; bin++) {
      const omega = Math.PI * (bin + 0.5) / 4096;
      let power = 1;
      for (const fc of corners)
        power /= 1 + (1 - Math.cos(omega)) / (1 - Math.cos(2*Math.PI*fc/rate));
      bandwidth += power * rate / 8192;
    }
    const expected = Math.sqrt(ch.noiseDensity ** 2 * bandwidth + ch.lsb ** 2 / 12);
    assert.ok(
      Math.abs(sigma / expected - 1) < 0.04,
      'measured RMS ' + sigma + ' expected ' + expected,
    );
  }
});
test('nominal 208 Hz edges feed 200 Hz aggregates without reusing a sample', () => {
  const opts = { ...defaults, clockPpm: [0, 0], odrPpm: 0, jitterUs: 0 };
  const run = session(layout, [], opts, profile, 2);
  const rows = [...run.frames()];
  assert.equal(rows.length, 802);
  assert.equal(run.stats.conversions, 208 * 12 * 2);
  assert.ok(Math.abs(run.stats.decimated - 8 * 12 * 2) <= 12);
  assert.equal(run.stats.invalid, 0);
  for (const hand of hands) {
    const prev = Array(6).fill(0);
    for (const row of rows.filter((r) => r.hand === hand)) {
      assert.equal(row.mask, 63);
      assert.equal(row.flags, 0);
      row.sensors.forEach((s, i) => {
        const t = row.device_us + s[6];
        assert.ok(t > prev[i]);
        prev[i] = t;
        assert.ok(s[6] <= -527 && s[6] >= -(1e6 / 208 + 6 * (528 + opts.serviceDelayUs) + 1));
      });
    }
  }
});
test('same seed reproduces frames, remount changes readings without changing anatomy or contact truth', () => {
  const events = schedule(layout, defaults, [{ label: 'R' }]);
  const rows = (opts) => [...session(layout, events, opts, profile, 0.7).frames()];
  const base = rows(defaults);
  assert.deepEqual(base, rows(defaults));
  const bootId = rows => rows[0].wire.slice(112, 144);
  assert.notEqual(bootId(base), bootId(rows({ ...defaults, bootInstance: newBootInstance() })));
  assert.notEqual(bootId(base), bootId(rows({ ...defaults, seed: defaults.seed + 1 })));
  assert.notEqual(bootId(base), bootId(rows({ ...defaults, bootInstance: 'next-boot' })));
  const other = { ...defaults, mount: 12 };
  assert.notDeepEqual(base, rows(other));
  assert.deepEqual(subject(layout, defaults)[0].digits, subject(layout, other)[0].digits);
  assert.deepEqual(events, schedule(layout, other, [{ label: 'R' }]));
});
test('read, stale and transport faults are visible at their respective boundaries', () => {
  for (const key of ['dropRead', 'stale', 'dropPacket', 'corrupt']) {
    const run = session(layout, [], { ...defaults, [key]: 1 }, profile, 0.03);
    for (const r of run.frames()) {
      if (key === 'dropRead' || key === 'stale') {
        assert.equal(r.mask, 0);
        assert.equal(r.flags, 4);
        assert.deepEqual(r.sensors[0], Array(7).fill(0));
      } else assert.equal(r.transport, key === 'dropPacket' ? 'drop' : 'corrupt');
    }
  }
  assert.throws(() => check({ ...defaults, stale: -0.1 }, profile));
  assert.throws(() => check(defaults, { ...profile, odrHz: 0 }));
  assert.throws(() => schedule(layout, { ...defaults, text: '?' }));
});

test('contact transmits a damped material response; ordinary movement moves both the wrist and fingers', () => {
  const rig = subject(layout, defaults)[0];
  const [tap, negative] = schedule(layout, defaults, [
    { label: 'F' },
    { label: '~', hand: 'left', time: 1 },
  ]);
  const track = motionTrack([tap, negative]),
    at = (time, index, surface) => pose(rig, track, time, index, surface);
  assert.ok(at(tap.contact + 0.0005, 1, 'glass').shock > at(tap.contact + 0.0005, 1, 'lap').shock);
  assert.ok(Math.abs(at(tap.contact + 0.07, 1, 'glass').shock) < 0.01);
  assert.ok(distance(at(tap.contact, 2, 'wood').joints[3], at(0, 2, 'wood').joints[3]) > 0.5);
  assert.ok(distance(at(1.15, 5, 'wood').origin, at(0, 5, 'wood').origin) > 4);
  assert.equal(negative.contact, null);
});

test('neighbor reaches cannot pull a held fingertip through the surface', () => {
  const opts = {
    ...defaults,
    seed: 10,
    subject: 10,
    size: 0.8,
    text: 'qwerrrtyuioopasdfghjjklzxcvbnm⌫ ',
  };
  const events = schedule(layout, opts);
  const track = motionTrack(events.filter((e) => e.hand === 'left'));
  const rig = subject(layout, opts)[0];
  for (let time = 5.19; time <= 5.24; time += 0.001) {
    const tip = pose(rig, track, time, 1, 'wood').skinTip;
    assert.ok(tip[2] >= -1e-9);
  }
});

test('a conversion during D9 is admitted after sensor readiness is published', async () => {
  const { board } = await import('./firmware.mjs');
  const edges = [];
  const fw = board({
    conversion(sensor, edge) { edges.push([sensor, edge]); },
    scheduling_delay: () => 672.5, missed_polls: () => 0, fail_transfer: () => 0,
  });
  new Uint8Array(fw.memory.buffer, fw.identity_buffer(), 4).set([1, 2, 3, 4]);
  fw.start(0, 80000, 1, 2, 4);
  for (let sensor = 0; sensor < 6; sensor++) {
    fw.sensor_clock(sensor, sensor < 4 ? 81000 : 100000, 1e6 / 208);
  }
  for (let i = 0; i < 3; i++) fw.next_frame();
  assert.ok(edges.some(([sensor, t]) => sensor === 3 && t > 85806 && t < 85808));
  assert.equal(fw.collision_count(), 0);
});

test('slower conversion clocks flag bounded repeats with the original sample and edge', () => {
  const rig = session(layout, [], { ...defaults, odrBiasPpm: -50000 }, profile, 2);
  const previous = new Map();
  for (const row of rig.frames()) {
    row.sensors.forEach((sensor, i) => {
      const id = row.hand + i, edge = row.device_us + sensor[6];
      if (row.flags & (0x100 << i)) {
        assert.ok(row.mask & (1 << i));
        assert.equal(row.flags & 4, 0);
        assert.ok(sensor[6] >= -10000);
        assert.deepEqual([edge, ...sensor.slice(0, 6)], previous.get(id));
      }
      previous.set(id, [edge, ...sensor.slice(0, 6)]);
    });
  }
  assert.ok(rig.stats.repeats > 0);
});
test('twenty missed status polls time out the read', () => {
  for (const frame of session(layout, [], {...defaults, statusRetries:20}, profile, 0.04).frames()) {
    assert.equal(frame.mask, 0);
    assert.equal(frame.flags & 4, 4);
  }
});

test('free text permits rollover and labels mistakes, prompted schedules preserve exact keys', () => {
  const opts = { ...defaults, text: 'fjdkssll'.repeat(100) };
  const events = schedule(layout, opts);
  assert.deepEqual(events, schedule(layout, opts));
  assert.ok(events.some((e, i) => i && events[i - 1].release > e.contact));
  assert.ok(events.some((e) => e.intended && e.label === 'Backspace'));
  const last = new Map();
  for (const e of events) {
    const id = e.hand + e.finger;
    assert.ok((last.get(id) ?? 0) <= e.start);
    last.set(id, e.end);
  }
  const prompted = Array.from(opts.text, (c) => ({ label: c.toUpperCase() }));
  assert.deepEqual(
    schedule(layout, opts, prompted).map((e) => e.label),
    prompted.map((t) => t.label),
  );
});

test('a hovering neighbor has continuous velocity through the acting finger contact', () => {
  const rig = subject(layout, defaults)[1];
  const [tap] = schedule(layout, defaults, [{ label: 'J' }]);
  const track = motionTrack([tap]);
  // Skin motion excludes the explicitly modeled vibration at the IMU mount.
  const tip = (t) => pose(rig, track, t, 0, 'wood').skinTip;
  const dt = 0.00001;
  const before = sub(tip(tap.contact), tip(tap.contact - dt));
  const after = sub(tip(tap.contact + dt), tip(tap.contact));
  assert.ok(Math.hypot(...sub(after, before)) / dt < 1, 'velocity jump exceeds 1 mm/s');
});

test('subject hand length includes the palm and extended middle finger', () => {
  for (const size of [0.8, 1, 1.25]) {
    for (const hand of subject(layout, { ...defaults, size })) {
      const middle = hand.digits[2];
      const measured = distance(hand.wrist, middle.base) + middle.lengths.reduce((a, b) => a + b);
      assert.ok(Math.abs(hand.lengthMm - measured) < 1e-8);
    }
  }
});

test('stationary PSD and one-second Allan deviation at the Rev-A output rate', () => {
  const adc = electronics(profile, random(761), random(12));
  const blocks = 600, n = profile.odrHz, clean = Array(6).fill(0);
  // Evaluate the aliased one-sided PSD from AN5130 corners. White input
  // density is specified before filtering. Include ADC rounding variance.
  function expectedPsd(spec, corners, frequency) {
    let power = 0;
    for (let image = 0; image < 4; image++) {
      const omega = 2 * Math.PI * (frequency + image*n)/(4*n);
      let gain = 1;
      for (const corner of corners)
        gain /= 1 + (1-Math.cos(omega))/(1-Math.cos(2*Math.PI*corner/(4*n)));
      power += spec.noiseDensity**2 * gain;
    }
    return power + spec.lsb**2/(6*n);
  }
  const sums = [0, 0], allan = [0, 0], previous = [0, 0];
  const frequency = 10;
  for (let b = 0; b < blocks; b++) {
    const mean = [0, 0], re = [0, 0], im = [0, 0];
    for (let i = 0; i < n; i++) {
      const row = adc(clean, 0, 1);
      for (const k of [0, 1]) {
        const spec = k ? profile.gyro : profile.accel;
        const value = row[3*k] * spec.lsb, phase = 2*Math.PI*i*frequency/n;
        mean[k] += value/n;
        re[k] += value*Math.cos(phase);
        im[k] += value*Math.sin(phase);
      }
    }
    for (const k of [0, 1]) {
      sums[k] += 2*(re[k]**2+im[k]**2)/n**2;
      if (b) allan[k] += (mean[k]-previous[k])**2/2;
      previous[k] = mean[k];
    }
  }
  for (const k of [0, 1]) {
    const spec = k ? profile.gyro : profile.accel, corners = k ? [67] : [400,104];
    const psd = sums[k]/blocks, deviation = Math.sqrt(allan[k]/(blocks-1));
    console.log(spec.range, '10 Hz PSD', psd, '1 s Allan deviation', deviation);
    assert.ok(Math.abs(psd/expectedPsd(spec, corners, frequency)-1) < 0.15);
    assert.ok(Math.abs(deviation/Math.sqrt(expectedPsd(spec, corners, 0)/2)-1) < 0.12);
  }
});

test('a measured neighbor path stays in world coordinates as the wrist moves', () => {
  const hand = subject(layout, defaults)[0];
  const neighbor = fingers.indexOf('ring');
  const recorded = {
    frames: [1, 1, 1, 1, 1],
    paths: [...fingers.slice(0, 5).map((_, i) =>
      [0,1,2,2,1,0].map(n => [n, -n/2, (i === neighbor ? -0.5 : -3)*n, 0.4])),
      [0,1,2,2,1,0].map(n => [n,n,n/2])],
  };
  const [tap] = schedule(layout, defaults, [{ label: 'A', recorded }]);
  const track = motionTrack([tap]);
  const before = pose(hand, track, tap.start - 0.01, neighbor, 'wood');
  const end = pose(hand, track, tap.contact, neighbor, 'wood');
  assert.ok(distance(sub(end.wrist, before.wrist), [2, 2, 1]) < 1e-8);
  assert.ok(distance(sub(end.skinTip, before.skinTip), [2, -1, -1]) < 1e-8);
});

test('viewer reports only observed samples and identifies their source', () => {
  const sensor = [0, 0, 0, 0, 0, 0, -6000];
  const rows = [{ time: 0.2, mask: 1, sequence: 3, transport: 'ok', flags: 0x100, sensors: [sensor] }];
  assert.equal(frameReading(rows[frameAt(rows, 0)], 0), 'No sample yet');
  assert.equal(frameReading([][frameAt([], 1)], 0), 'No sample yet');
  assert.equal(frameReading(rows[frameAt(rows, 0.2)], 0), 'Seq 3 · -6000 µs · ok · repeat');
  assert.equal(frameReading({ ...rows[0], flags: 4 }, 0), 'Seq 3 · -6000 µs · ok · acquisition overrun');
  assert.equal(participantReading({ participant: 'observed' }, 'fitted'), 'mocap participant observed');
  assert.equal(participantReading(null, 'fitted'), 'anatomy participant fitted');
});
