// Run from the checkout after building //:twin-bridge. The browser uses the
// same modules. Only filesystem access and the native replay bridge are here.
import { execFileSync } from 'node:child_process';
import { createReadStream, createWriteStream, existsSync } from 'node:fs';
import { readdir, readFile, writeFile, mkdir, mkdtemp, rename, rm, open } from 'node:fs/promises';
import { createServer } from 'node:http';
import { dirname, resolve, join, basename } from 'node:path';
import { fileURLToPath } from 'node:url';
import { pipeline } from 'node:stream/promises';
import { isDeepStrictEqual, parseArgs } from 'node:util';
import { defaults, simulate, session, check } from './acquisition.mjs';

const modelRevision = 'wearable-mocap-fit-7';
const datasetSchema = 'invisible-keyboard-twin-v3';
const root = dirname(fileURLToPath(import.meta.url));
const bridge = process.env.TWIN_BRIDGE ?? resolve(root, '../bazel-bin/twin-bridge');
const jsonFile = async (file) => JSON.parse(await readFile(file, 'utf8'));
const native = (...args) =>
  JSON.parse(execFileSync(bridge, args, { encoding: 'utf8', maxBuffer: 16 << 20 }));
const { values, positionals } = parseArgs({
  allowPositionals: true,
  options: Object.fromEntries(
    ['out', 'config', 'profile', 'text', 'seed', 'port', 'dataset', 'recording', 'participant', 'mount', 'surface', 'boot-instance'].map((k) => [
      k,
      { type: 'string' },
    ]),
  ),
});
if (
  positionals.length !== 1 ||
  !['replay-session', 'generate', 'study', 'benchmark', 'stress', 'serve'].includes(positionals[0])
) {
  throw Error(
    'Usage: node twin/cli.mjs generate|study|benchmark|stress --out NEW_DIR [--text TEXT] [--seed N] [--config JSON_PATH] [--profile JSON_PATH], or replay-session --participant ID --out PRIVATE_DIR [--mount N] [--surface NAME], or serve [--dataset DIR] [--port 8080]',
  );
}
const layout = native('layout'),
  profile = await jsonFile(values.profile ?? join(root, 'profiles/lsm6ds3tr-c.json'));
const options = { ...defaults, ...(values.config ? await jsonFile(values.config) : {}) };
if (values.text !== undefined) options.text = values.text;
if (values.seed !== undefined) options.seed = Number(values.seed);
if (values.mount !== undefined) options.mount = Number(values.mount);
if (values.surface !== undefined) options.surface = values.surface;
if (values['boot-instance'] !== undefined) options.bootInstance = values['boot-instance'];
check(options, profile);

async function generate(dir, opts, script, durationOverride, replay) {
  const rig = replay ?? simulate(layout, opts, profile, script, durationOverride);
  const { events, duration } = rig;
  await mkdir(dir);
  await writeFile(join(dir, 'events.ndjson'), events.map((e) => JSON.stringify(e) + '\n').join(''));
  // The recorder reads exactly the published NDJSON. Batch serialization to
  // bound memory without paying for one stream write per 5 ms aggregate.
  function* batches() {
    let chunk = '';
    for (const row of rig.frames()) {
      chunk += JSON.stringify(row) + '\n';
      if (chunk.length >= 65536) {
        yield chunk;
        chunk = '';
      }
    }
    if (chunk) yield chunk;
  }
  const framePath = join(dir, 'frames.ndjson');
  await pipeline(batches(), createWriteStream(framePath));
  await writeFile(
    join(dir, 'session.json'),
    JSON.stringify(
      {
        schema: datasetSchema,
        modelRevision: rig.modelRevision ?? modelRevision,
        motionSource: rig.motionSource ?? { model: opts.participant ? "How We Type recorded reaches" : "How We Type pooled stroke fit", anatomyParticipant: rig.rigs[0].participant },
        options: opts,
        profile,
        layout,
        duration,
        acquisition: rig.stats,
        script: script ?? null,
      },
      null,
      2,
    ),
  );
  const input = await open(framePath);
  try {
    execFileSync(bridge, ['pack', dir], { stdio: [input.fd, 'inherit', 'inherit'] });
  } finally {
    await input.close();
  }
  console.log(basename(dir), JSON.stringify(rig.stats));
}

function balanced(reps) {
  const tokens = [];
  for (let i = 0; i < reps; i++) {
    for (let j = 0; j < layout.length; j++)
      tokens.push({
        label: layout[(j * 13 + i * 7) % layout.length].label,
        time: 0.5 + tokens.length * 0.32,
      });
    for (const hand of ['left', 'right']) {
      for (let j = 0; j < 3; j++)
        tokens.push({ label: '_', hand, time: 0.5 + tokens.length * 0.32, duration: 0.16 });
    }
  }
  return tokens;
}
async function run(dir) {
  switch (positionals[0]) {
    case 'replay-session': {
      const { replaySession } = await import('./mocap/session.mjs');
      const opts = { ...options, subject: Number(values.participant), text: '' };
      const replay = await replaySession(resolve(root, '..'), dir, values.participant, layout, opts, profile);
      return generate(join(dir, 'data'), opts, null, null, replay);
    }
    case 'generate':
      if (values.recording) {
        const script = await jsonFile(values.recording);
        const participant = script[0]?.recorded?.participant;
        if (!participant || !script.every(t => t.recorded?.participant === participant))
          throw Error('Expected one participant per recording');
        return generate(join(dir, 'data'), { ...options, participant }, script);
      }
      return generate(join(dir, 'data'), options);
    case 'stress': {
      const results = [];
      const duration = 2;
      const { window_frames, max_skew_us } = native('timing-contract');
      for (let percent = -5; percent <= 5; ++percent) {
        for (const [jitterUs, statusRetries] of [[0, 0], [100, 1], ...(percent === 0 ? [[100, 20]] : [])]) {
          const opts = { ...options, odrBiasPpm: percent * 10000, odrPpm: 0,
            clockPpm: [0, 0], jitterUs, statusRetries };
          const run = session(layout, [], opts, profile, duration);
          const lastSkew = [-Infinity, -Infinity];
          let windows = 0, skewRejected = 0, frames = 0;
          for (const row of run.frames()) {
            frames++;
            const h = Number(row.hand === 'right');
            const offsets = row.sensors.map(s => s[6]);
            if (row.mask === 63 && Math.max(...offsets) - Math.min(...offsets) > max_skew_us)
              lastSkew[h] = row.sequence;
            if (row.sequence + 1 >= window_frames) {
              windows++;
              if (row.sequence - lastSkew[h] < window_frames) skewRejected++;
            }
          }
          results.push({ percent, jitterUs, statusRetries, frames, windows, skewRejected,
            repeatRatePerSensorSecond: run.stats.repeats / (12 * duration),
            faultFrameFraction: run.stats.overrunFrames / frames, ...run.stats });
        }
      }
      await writeFile(join(dir, 'stress.json'), JSON.stringify({ duration, results }, null, 2));
      console.log(JSON.stringify(results));
      break;
    }
    case 'study': {
      const fit = join(dir, 'fit'),
        held = join(dir, 'held-out');
      const seed = String(options.seed);
      const plan = native('plan', seed);
      await generate(fit, options, plan.script, plan.duration);
      const training = native('score', fit, seed);
      let report = { training };
      if (training.error) {
        report.stage = 'fitting';
        report.passed = false;
      } else {
        const unseen = native('plan', seed, fit);
        await generate(
          held,
          { ...options, seed: (options.seed + 1) >>> 0 },
          unseen.script,
          unseen.duration,
        );
        report.validation = native('score', held, seed, fit);
        report.passed = report.validation.passed;
      }
      await writeFile(join(dir, 'report.json'), JSON.stringify(report, null, 2));
      console.log(JSON.stringify(report));
      break;
    }
    case 'benchmark': {
      const folders = ['fit', 'threshold', 'held-out'].map((s) => join(dir, s));
      for (let i = 0; i < 3; i++) {
        const script = balanced(i === 0 ? 5 : i === 1 ? 1 : 2);
        if (i === 2)
          script.push(
            ...['left', 'right'].map((hand) => ({
              label: '~',
              hand,
              time: script.at(-1).time + 1,
            })),
          );
        await generate(folders[i], { ...options, seed: (options.seed + i) >>> 0 }, script);
      }
      const report = native('diagnose', ...folders);
      await writeFile(join(folders[2], 'decoder.json'), JSON.stringify(report, null, 2));
      console.log(JSON.stringify(report.label_aligned));
    }
  }
}

async function serve() {
  const port = Number(values.port ?? 8080);
  const dataset = values.dataset ? resolve(values.dataset) : null;
  const saved = dataset ? await jsonFile(join(dataset, 'session.json')) : null;
  if (dataset && (saved?.schema !== datasetSchema || !isDeepStrictEqual(saved.layout, layout))) {
    throw Error('Dataset layout differs from the staggered Core-28 layout. Regenerate the dataset.');
  }
  const diagnostics =
    dataset && existsSync(join(dataset, 'decoder.json'))
      ? await jsonFile(join(dataset, 'decoder.json'))
      : null;
  const profiles = await Promise.all(
    (await readdir(join(root, 'profiles')))
      .filter((x) => x.endsWith('.json'))
      .sort()
      .map((x) => jsonFile(join(root, 'profiles', x))),
  );
  const assets = new Map([
    ['/firmware.mjs', 'firmware.mjs'],
    ['/sensor.mjs', 'sensor.mjs'],
    ['/mocap/motion-fit.json', 'mocap/motion-fit.json'],
    ['/timing-priors.json', 'timing-priors.json'],
    ['/', 'index.html'],
    ...['viewer.mjs', 'readout.mjs', 'worker.mjs', 'motion.mjs', 'acquisition.mjs', 'style.css'].map((x) => [
      '/' + x,
      x,
    ]),
  ]);
  createServer(async (req, res) => {
    try {
      if (req.method !== 'GET') {
        res.writeHead(405).end();
        return;
      }
      if (req.url === '/setup.json') {
        res
          .writeHead(200, { 'Content-Type': 'application/json' })
          .end(
            JSON.stringify({
              layout,
              profile,
              profiles,
              modelRevision,
              options,
              saved,
              diagnostics,
            }),
          );
        return;
      }
      if (dataset && ['/frames.ndjson', '/events.ndjson'].includes(req.url)) {
        res.setHeader('Content-Type', 'application/x-ndjson');
        await pipeline(createReadStream(join(dataset, req.url.slice(1))), res);
        return;
      }
      if (req.url === '/firmware.wasm') {
        const { firmwarePath } = await import('./firmware.mjs');
        res.writeHead(200, {'Content-Type': 'application/wasm'}).end(await readFile(firmwarePath));
        return;
      }
      const asset = assets.get(req.url);
      if (!asset) {
        res.writeHead(404).end();
        return;
      }
      const body = await readFile(join(root, asset));
      res
        .writeHead(200, {
          'Content-Type': asset.endsWith('mjs')
            ? 'text/javascript'
            : asset.endsWith('json')
              ? 'application/json'
              : asset.endsWith('css')
                ? 'text/css'
                : 'text/html; charset=utf-8',
        })
        .end(body);
    } catch (e) {
      if (!res.headersSent && !res.destroyed) res.writeHead(500).end(e.message);
    }
  }).listen(port, '0.0.0.0', () => console.log('Digital twin listening on 0.0.0.0:' + port));
}

if (positionals[0] === 'serve') await serve();
else {
  if (!values.out) throw Error('--out must name a new directory');
  const output = resolve(values.out);
  if (existsSync(output)) throw Error('Output already exists: ' + output);
  const temp = await mkdtemp(join(dirname(output), '.twin-'));
  try {
    await run(temp);
    await rename(['generate', 'replay-session'].includes(positionals[0]) ? join(temp, 'data') : temp, output);
  } finally {
    if (existsSync(temp)) await rm(temp, { recursive: true });
  }
}
