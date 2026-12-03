import { subject } from './motion.mjs';

async function* records(path) {
  const response = await fetch(path);
  if (!response.ok) throw Error('Cannot read '+path);
  let tail = '';
  for await (const chunk of response.body.pipeThrough(new TextDecoderStream())) {
    const lines = (tail + chunk).split('\n');
    tail = lines.pop();
    for (const line of lines) yield JSON.parse(line);
  }
  if (tail) yield JSON.parse(tail);
}

onmessage = async ({ data: {layout, options, profile, script, duration, replay} }) => {
  try {
    const frames = [[], []];
    if (replay) {
      const events=[];
      for await (const e of records('/events.ndjson')) events.push(e);
      for await (const f of records('/frames.ndjson')) frames[Number(f.hand === 'right')].push(f);
      postMessage({events, duration, frames, rigs:subject(layout,options)});
      return;
    }
    const { defaults, simulate } = await import("./acquisition.mjs");
    const rig = simulate(layout, { ...options, bootInstance: defaults.bootInstance }, profile, script, duration);
    for (const f of rig.frames()) frames[Number(f.hand === 'right')].push(f);
    postMessage({events:rig.events, duration:rig.duration, frames, rigs:rig.rigs});
  } catch (e) {
    postMessage({error:e.message});
  }
};
