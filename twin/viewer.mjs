import { frameAt, frameReading, participantReading } from './readout.mjs';
import { pose, motionTrack, keyPoint, fingers, hands, surfaces } from './motion.mjs';
const $ = (id) => document.getElementById(id);
const setup = await fetch('/setup.json').then((r) => r.json());
let options = setup.saved?.options ?? setup.options,
  profile = setup.saved?.profile ?? setup.profile;
const layout = setup.layout,
  sideColors = ['#83deae', '#eab87d'],
  xyz = ['#86dfb7', '#f2b580', '#8abffd'];
const keyLegends = { Backspace: '⌫', Space: 'SP', semicolon: ';', comma: ',', period: '.', slash: '/' };
const choose = (select, items) => select.replaceChildren(...items.map((x) => new Option(x, x)));
choose($('surface'), Object.keys(surfaces));
choose($('finger'), fingers);
$('finger').value = 'index';
const rateFields = ['dropRead', 'stale', 'corrupt', 'dropPacket'];
for (const id of ['text', 'subject', 'mount', 'size', 'surface', 'noise', 'seed'])
  $(id).value = options[id];
for (const id of rateFields) $(id).value = options[id] * 100;
function sizeLabel() {
  $('sizeLabel').textContent = Math.round($('size').value * 100) + '%';
}
sizeLabel();
$('size').oninput = sizeLabel;
let selectedProfile = profile;
function profileOptions() {
  choose($('profile'), [
    ...new Set([selectedProfile.name, ...setup.profiles.map((p) => p.name)]),
    'Load JSON…',
  ]);
  $('profile').value = selectedProfile.name;
}
profileOptions();
$('profile').onchange = () => {
  if ($('profile').value === 'Load JSON…') {
    $('file').click();
    profileOptions();
  } else
    selectedProfile = setup.profiles.find((p) => p.name === $('profile').value) ?? selectedProfile;
};
$('file').onchange = async () => {
  try {
    const p = JSON.parse(await $('file').files[0].text());
    const { check } = await import('./acquisition.mjs');
    check(options, p);
    selectedProfile = p;
    profileOptions();
  } catch (e) {
    $('status').textContent = e.message;
  }
};
let run,
  tracks,
  worker,
  report,
  time = 0,
  playing = false,
  last = 0,
  angle = 0.55,
  tilt = 0.85,
  zoom = 1,
  raf;
function play(on) {
  playing = on;
  last = 0;
  $('play').textContent = on ? 'Pause' : 'Play';
  $('play').setAttribute('aria-label', on ? 'Pause simulation' : 'Play simulation');
  paint();
}
function build(script = null, duration, diagnostics = null, replay = false) {
  play(false);
  run = null;
  worker?.terminate();
  $('status').textContent = 'Sampling…';
  worker = new Worker('/worker.mjs', { type: 'module' });
  worker.onerror = (e) => {
    $('status').textContent = e.message;
  };
  worker.onmessage = ({ data }) => {
    worker.terminate();
    if (data.error) {
      $('status').textContent = data.error;
      return;
    }
    run = data;
    const savedPose = !replay || setup.saved.modelRevision === setup.modelRevision;
    tracks = savedPose && hands.map(hand => motionTrack(run.events.filter(e => e.hand === hand)));
    report = diagnostics;
    time = 0;
    $('status').textContent =
      (run.frames[0].length + run.frames[1].length).toLocaleString() +
      ' aggregates · ' + participantReading(replay ? setup.saved.motionSource : null, run.rigs[0].participant) +
      (replay && setup.saved.modelRevision !== setup.modelRevision
        ? ' · recorded signals only'
        : '');
    paint();
  };
  worker.postMessage({ options, layout, profile, script, duration, replay });
}
$('settings').onsubmit = (e) => {
  e.preventDefault();
  const next = { ...options, participant: null };
  for (const k of ['text', 'surface']) next[k] = $(k).value;
  for (const k of ['subject', 'mount', 'seed', 'size', 'noise']) next[k] = Number($(k).value);
  for (const k of rateFields) next[k] = Number($(k).value) / 100;
  profile = selectedProfile;
  options = next;
  build();
};
function context(id) {
  const canvas = $(id),
    r = canvas.getBoundingClientRect(),
    d = Math.min(2, devicePixelRatio);
  const w = Math.round(r.width * d),
    h = Math.round(r.height * d);
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
  }
  const ctx = canvas.getContext('2d');
  ctx.setTransform(d, 0, 0, d, 0, 0);
  ctx.clearRect(0, 0, r.width, r.height);
  return [ctx, r.width, r.height];
}
function scene() {
  const [ctx, w, h] = context('stage'),
    heelY = Math.min(...run.rigs.map((rig) => rig.wrist[1])) - 26,
    centerY = (heelY + 43) / 2,
    scale = zoom * Math.min((w - 22) / 256, (h - 30) / (43 - heelY));
  const project = ([x, y, z]) => {
    y -= centerY;
    const u = x * Math.cos(angle) + y * Math.sin(angle),
      v = y * Math.cos(angle) - x * Math.sin(angle);
    return [
      w / 2 + u * scale,
      h * 0.57 - (v * Math.sin(tilt) + z * Math.cos(tilt)) * scale,
      -v * Math.cos(tilt) + z * Math.sin(tilt),
    ];
  };
  function path(points, fill, stroke, width = 1) {
    ctx.beginPath();
    points.forEach((v, i) => {
      const [x, y] = project(v);
      i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
    });
    if (fill) {
      ctx.closePath();
      ctx.fillStyle = fill;
      ctx.fill();
    }
    if (stroke) {
      ctx.lineWidth = width;
      ctx.strokeStyle = stroke;
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';
      ctx.stroke();
    }
  }
  function disc(p, r, fill) {
    const [x, y] = project(p);
    ctx.beginPath();
    ctx.arc(x, y, r, 0, 2 * Math.PI);
    ctx.fillStyle = fill;
    ctx.fill();
  }
  const quad = (x, y, r) => [
    [x - r, y - r, 0],
    [x + r, y - r, 0],
    [x + r, y + r, 0],
    [x - r, y + r, 0],
  ];
  path(
    [
      [-124, heelY, 0],
      [124, heelY, 0],
      [124, 43, 0],
      [-124, 43, 0],
    ],
    '#22342b',
    '#486051',
  );
  const contacts = run.events.filter(
    (e) => e.contact !== null && time >= e.contact && time <= e.release,
  );
  for (const slot of layout) {
    const [x, y] = keyPoint(slot),
      pressed = contacts.some((c) => c.label === slot.label);
    if (pressed || $('guides').checked) {
      path(quad(x, y, 8.1), pressed ? sideColors[hands.indexOf(slot.hand)] : '#2a3c32', '#3b5142');
      ctx.textAlign = 'center';
      ctx.fillStyle = pressed ? '#15281d' : '#b5c9ba';
      ctx.font = Math.max(8, scale * 4.2) + 'px monospace';
      const [sx, sy] = project([x, y, 0]);
      ctx.fillText(keyLegends[slot.label] ?? slot.key ?? '×', sx, sy + 3);
    }
  }
  const shapes = [];
  for (let hand = 0; tracks && hand < 2; hand++) {
    const poses = fingers.map((_, i) =>
      pose(run.rigs[hand], tracks[hand], time, i, options.surface),
    );
    const color = sideColors[hand],
      wrist = poses[5].wrist;
    const bases = poses.slice(1, 5).map((p) => p.joints[0]);
    const shape = (pt, draw, lift = 0) => shapes.push([project(pt)[2] + lift, draw]);
    const center = (a, b) => a.map((x, j) => (x + b[j]) / 2);
    const tone = hand ? ['#855541', '#d6a384', '#f1c6a4'] : ['#704733', '#bf8c6b', '#e7b693'];
    const dorsal = poses[5].origin;
    const loom = center(wrist, dorsal);
    function capsule(a, b, r1, r2) {
      const [x, y] = project(a),
        [u, v] = project(b);
      const length = Math.hypot(u - x, v - y);
      const angle = Math.atan2(v - y, u - x);
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate(angle);
      const radius = r1 * scale,
        end = r2 * scale;
      const light = ctx.createLinearGradient(0, -radius, 0, radius);
      light.addColorStop(0, tone[0]);
      light.addColorStop(0.32, tone[2]);
      light.addColorStop(0.63, tone[1]);
      light.addColorStop(1, tone[0]);
      ctx.fillStyle = light;
      ctx.beginPath();
      ctx.moveTo(0, -radius);
      ctx.lineTo(length, -end);
      ctx.arc(length, 0, end, -Math.PI / 2, Math.PI / 2);
      ctx.lineTo(0, radius);
      ctx.arc(0, 0, radius, Math.PI / 2, (3 * Math.PI) / 2);
      ctx.fill();
      ctx.restore();
    }
    const sign = hand ? 1 : -1;
    const palmOutline = [
      ...bases,
      [wrist[0] + sign * 22, wrist[1] + 13, wrist[2] + 3],
      [wrist[0] + sign * 15, wrist[1] - 2, wrist[2]],
      [wrist[0] - sign * 15, wrist[1] - 2, wrist[2]],
      poses[0].joints[1],
      center(poses[0].joints[1], bases[0]),
    ];
    // Cast each shadow onto the desk, independent of camera tilt.
    const shadow = (pt) => [pt[0] + pt[2] * 0.12, pt[1] - pt[2] * 0.08, 0];
    ctx.save();
    ctx.globalAlpha = 0.28;
    path(palmOutline.map(shadow), '#0b110d', '#0b110d', 9 * scale);
    for (const p of poses.slice(0, 5)) path(p.joints.map(shadow), null, '#0b110d', 11 * scale);
    ctx.restore();
    const [px, py] = project(wrist),
      [qx, qy] = project(bases[0]);
    const light = ctx.createLinearGradient(px, py, qx, qy);
    light.addColorStop(0, tone[0]);
    light.addColorStop(0.54, tone[1]);
    light.addColorStop(1, tone[2]);
    // Continue the heel into the wrist. The thumb metacarpal sits inside
    // the thenar eminence; drawing it as an exposed digit gives a sixth tip.
    const heel = [-1, 1].map((s) => [wrist[0] + s * 16, wrist[1] - 20, wrist[2] - 2]);
    const wristEnd = [-1, 1].map((s) => [wrist[0] + s * 17, wrist[1] + 6, wrist[2] + 1]);
    shape(wrist, () => path([heel[0], heel[1], wristEnd[1], wristEnd[0]], light, light, 7 * scale));
    shape(center(wrist, bases[2]), () => {
      // Two rounded contours give the palm a visible sidewall at low angles.
      for (const [depth, fill] of [
        [-7, tone[0]],
        [0, light],
      ]) {
        const outline = palmOutline.map(([x, y, z]) => project([x, y, z + depth]));
        ctx.beginPath();
        ctx.moveTo(
          (outline.at(-1)[0] + outline[0][0]) / 2,
          (outline.at(-1)[1] + outline[0][1]) / 2,
        );
        outline.forEach(([x, y], i) => {
          const next = outline[(i + 1) % outline.length];
          ctx.quadraticCurveTo(x, y, (x + next[0]) / 2, (y + next[1]) / 2);
        });
        ctx.closePath();
        ctx.fillStyle = fill;
        ctx.fill();
        ctx.lineWidth = 10 * scale;
        ctx.strokeStyle = fill;
        ctx.stroke();
      }
    });
    const band = hand ? '#604536' : '#324e43';
    for (const [i, p] of poses.entries()) {
      const width = run.rigs[hand].digits[i]?.radius;
      p.joints.slice(1).forEach((v, j) => {
        if (i === 0 && j === 0) return;
        const u = p.joints[j];
        shape(center(u, v), () => capsule(u, v, width * (1 - j * 0.1), width * (0.92 - j * 0.13)));
      });
      const point = (x, y, z) =>
        p.origin.map((n, j) => n + x * p.axes[0][j] + y * p.axes[1][j] + z * p.axes[2][j]);
      const rectangle = (x, y, z) => [
        point(-x, -y, z),
        point(x, -y, z),
        point(x, y, z),
        point(-x, y, z),
      ];
      if (i < 5) {
        const root = p.joints[i === 0 ? 1 : 0].map((x, j) => x + (j === 2 ? 7 : 0));
        const junction = center(root, loom);
        junction[2] += 3;
        shape(
          junction,
          () => {
            path([loom, junction, root, point(-10, 0, 1)], null, '#302822', 1.5 * scale);
            path([loom, junction, root, point(-10, 0, 1)], null, '#bcaa82', 0.55 * scale);
          },
          12,
        );
        const tip = p.joints[3],
          dip = p.joints[2];
        const nail = dip.map((x, k) => x * 0.33 + tip[k] * 0.67 + (k === 2 ? 3 : 0));
        shape(
          nail,
          () => {
            const [x, y] = project(nail),
              [u, v] = project(dip),
              [a, b] = project(tip);
            ctx.beginPath();
            ctx.ellipse(
              x,
              y,
              width * 0.64 * scale,
              width * 0.42 * scale,
              Math.atan2(b - v, a - u),
              0,
              Math.PI * 2,
            );
            ctx.fillStyle = hand ? '#dcab99' : '#ce9c89';
            ctx.fill();
          },
          3,
        );
      }
      const selected =
        i === fingers.indexOf($('finger').value) && hand === hands.indexOf($('hand').value);
      // Rev-A BOM: every IMU uses the 25.3 x 17.8 mm breakout.
      const long = 25.3 / 2,
        wide = 17.8 / 2;
      if (i === 5)
        shape(loom, () => path([loom, point(-long, 0, 1)], null, '#bcaa82', 1.3 * scale), 12);
      shape(
        p.origin,
        () => {
          path(rectangle(long * 0.65, i === 5 ? 16 : width, 0), band, band, scale);
          path(rectangle(long, wide, 1), '#22594d', selected ? '#fff' : color, 1.1 * scale);
          path(rectangle(2.1, 1.6, 1.4), '#252b28', null);
          path(
            [
              point(-long, -3, 1.2),
              point(-long + 4, -3, 1.2),
              point(-long + 4, 3, 1.2),
              point(-long, 3, 1.2),
            ],
            '#e1d9c4',
            null,
          );
          for (let k = -2; k <= 2; k++)
            disc(point(long * 0.45 + k * 2, wide * 0.72, 1.5), 0.48 * scale, '#dbb784');
          for (const side of [-1, 1])
            disc(point(-long * 0.72, side * wide * 0.66, 1.5), 0.7 * scale, '#ebc987');
        },
        14,
      );
    }
  }
  shapes.sort((a, b) => a[0] - b[0]).forEach((s) => s[1]());
}
function traces() {
  const rows = run.frames[hands.indexOf($('hand').value)],
    i = fingers.indexOf($('finger').value);
  const end = frameAt(rows, time),
    begin = Math.max(0, frameAt(rows, Math.max(0, time - 1))),
    lastRow = rows[end];
  for (const [plot, spec, offset] of [
    ['accel', profile.accel, 0],
    ['gyro', profile.gyro, 3],
  ]) {
    const [ctx, w, h] = context(plot),
      x = (t) => w * (1 + t - time),
      y = (v) => h / 2 - (v / spec.range) * (h / 2 - 9);
    for (const v of [-spec.range, 0, spec.range]) {
      ctx.strokeStyle = '#304037';
      ctx.beginPath();
      ctx.moveTo(0, y(v));
      ctx.lineTo(w, y(v));
      ctx.stroke();
      ctx.font = '9px monospace';
      ctx.fillStyle = '#9aaea2';
      ctx.fillText(String(v), 2, y(v) - 1);
    }
    for (let k = 0; k < 3; k++) {
      ctx.beginPath();
      let move = true;
      for (let j = begin; j <= end; j++) {
        const r = rows[j];
        if (!(r.mask & (1 << i)) || r.transport !== 'ok') {
          move = true;
          continue;
        }
        const px = x(r.time + r.sensors[i][6] / 1e6),
          py = y(r.sensors[i][offset + k] * spec.lsb);
        move ? ctx.moveTo(px, py) : ctx.lineTo(px, py);
        move = false;
      }
      ctx.strokeStyle = xyz[k];
      ctx.lineWidth = 1.3;
      ctx.stroke();
    }
  }
  $('reading').textContent = frameReading(lastRow, i);
}
function paint(now = 0) {
  cancelAnimationFrame(raf);
  if (!run) return;
  if (playing && now) {
    if (last) time = Math.min(run.duration, time + (now - last) * 0.001 * Number($('speed').value));
    last = now;
    if (time >= run.duration) {
      play(false);
      return;
    }
  }
  scene();
  traces();
  $('clock').textContent = time.toFixed(2) + ' s';
  $('seek').value = (1000 * time) / run.duration;
  const recent = run.events
    .filter((e) => e.contact !== null && e.contact <= time)
    .slice(-3)
    .reverse();
  $('events').replaceChildren(
    ...recent.map((e) => {
      const row = document.createElement('div');
      row.className = 'event';
      for (const txt of [e.contact.toFixed(3), e.label, e.hand + ' ' + e.finger]) {
        const span = document.createElement('span');
        span.textContent = txt;
        row.append(span);
      }
      return row;
    }),
  );
  if (!recent.length) $('events').textContent = 'Waiting for first contact';
  const keys = report?.continuous_decisions
    .filter((d) => d.time <= time && d.key)
    .map((d) => d.key);
  $('decoder').textContent = report
    ? keys.join(' · ') ||
      report.label_aligned.find((h) => h.fit_error)?.fit_error ||
      'No committed keys'
    : 'Load a benchmark held-out dataset to inspect decoder decisions.';
  if (playing) raf = requestAnimationFrame(paint);
}
$('play').onclick = () => {
  if (!run) return;
  if (time === run.duration) time = 0;
  play(!playing);
};
$('seek').oninput = () => {
  if (run) {
    time = (run.duration * Number($('seek').value)) / 1000;
    play(false);
  }
};
for (const id of ['hand', 'finger', 'guides']) $(id).onchange = () => paint();
let drag = null;
$('stage').onpointerdown = (e) => {
  drag = [e.clientX, e.clientY, angle, tilt];
  $('stage').setPointerCapture(e.pointerId);
};
$('stage').onpointermove = (e) => {
  if (drag) {
    angle = drag[2] + (e.clientX - drag[0]) * 0.008;
    tilt = Math.max(0.15, Math.min(1.5, drag[3] + (e.clientY - drag[1]) * 0.006));
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(paint);
  }
};
$('stage').onlostpointercapture = () => {
  drag = null;
};
$('stage').addEventListener(
  'wheel',
  (e) => {
    e.preventDefault();
    zoom = Math.max(0.7, Math.min(2, zoom * Math.exp(-e.deltaY * 0.001)));
    paint();
  },
  { passive: false },
);
$('orbit').onclick = () => {
  angle += Math.PI / 8;
  paint();
};
$('reset').onclick = () => {
  angle = 0.55;
  tilt = 0.85;
  zoom = 1;
  paint();
};
new ResizeObserver(() => paint()).observe($('stage'));
build(setup.saved?.script, setup.saved?.duration, setup.diagnostics, Boolean(setup.saved));
