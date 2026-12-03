// Measure the articulated twin through the public schedule and pose functions.
import { execFileSync } from 'node:child_process';
import fit from './motion-fit.json' with { type:'json' };
import { defaults } from '../acquisition.mjs';
import { fingers, hands, motionTrack, pose, schedule, subject } from '../motion.mjs';

const layout = JSON.parse(execFileSync(process.env.TWIN_BRIDGE ?? 'bazel-bin/twin-bridge', ['layout']));
const markers = process.argv.includes('--markers');
const rms = xs => Math.sqrt(xs.reduce((a,x)=>a+x*x,0)/xs.length);
const diff = xs => xs.slice(2).map((x,i)=>(x-xs[i])*120);
function quantiles(xs) {
  xs.sort((a,b)=>a-b);
  return [.1,.5,.9].map(q=>{
    const x = q*(xs.length-1), i = Math.floor(x);
    return xs[i] + (x-i)*(xs[Math.ceil(x)]-xs[i]);
  });
}

for (const [k, finger] of fingers.slice(0,5).entries()) {
  for (const [h,hand] of hands.entries()) {
    const slots = layout.filter(s=>s.hand===hand && s.finger===finger);
    const rows = fit.phases.map(()=>[]);
    let contactErrors = 0, earlyContacts = 0, lateContacts = 0, missedContactSamples = 0, passiveContacts = 0;
    for (let seed=0;seed<500;seed++) {
      const options = {...defaults, seed, subject:seed};
      const rig = subject(layout,options)[h];
      const [tap] = schedule(layout,options,[{label:slots[seed%slots.length].label}]);
      const frames = fit.strokes[k][hand][tap.strokeBin].frames;
      const track = motionTrack([tap]);
      const at = (i, digit) => pose(rig,track,tap.contact + i/240,digit,'wood');
      if (markers) {
        const paths = {};
        for (let i=-24;i<=0;i++) for (let d=0;d<5;d++) {
          const pose = at(i,d);
          for (let j=0;j<4;j++) (paths['TIMRL'[d]+(j+1)]??=[]).push(pose.joints[j]);
          if (d===2) (paths.W??=[]).push(pose.wrist);
        }
        console.log(JSON.stringify({index:k,hand,paths}));
        continue;
      }
      const begin = -frames[0]-frames[1];
      let contacts = 0, touching = false;
      const end = frames[2]+frames[3]+frames[4];
      // Subframe plane intersections are independent of the event label.
      for (let tick=4*begin-1;tick<=4*end+1;tick++) {
        const onPlane = at(tick/4,k).skinTip[2] <= 1e-8;
        if (tick % 4 === 0 && fingers.slice(0,5).some((_,d)=>d!==k && at(tick/4,d).skinTip[2] <= 1e-8))
          passiveContacts++;
        if (onPlane && !touching) contacts++;
        if (!onPlane && tick >= 0 && tick <= 4*frames[2]) missedContactSamples++;
        if (onPlane && tick < 0) earlyContacts++;
        if (onPlane && tick > 4*frames[2]) lateContacts++;
        touching = onPlane;
      }
      if (contacts !== 1) contactErrors++;
      // Reconstruct optical landmarks from the solved joints, including
      // pad indentation in contact. Apply the recording analysis filter to
      // generated positions before taking the same lag-two differences.
      const origin = begin - 2;
      const landmarks = Array.from({length:end-origin+3}, (_,i) =>
        fingers.slice(0,5).map((_,d)=>at(origin+i,d).joints[3][2]));
      const filtered = landmarks.slice(2,-2).map((_,i) =>
        fingers.slice(0,5).map((_,d)=>(landmarks[i][d]+4*landmarks[i+1][d]+
          6*landmarks[i+2][d]+4*landmarks[i+3][d]+landmarks[i+4][d])/16));
      let offset = 0;
      for (const [phase,n] of frames.entries()) {
        const start = filtered[offset];
        const stop = filtered[offset+n];
        const segment = filtered.slice(offset,offset+n+1);
        const velocities = start.map((_,d)=>diff(segment.map(z=>z[d])));
        const speeds = velocities[k];
        const energy = speeds.reduce((sum,v)=>sum+v*v,0);
        const gains = velocities.map(v=>energy ? v.reduce((sum,x,i)=>sum+x*speeds[i],0)/energy : NaN);
        const duration = phase < 2 ? (tap.contact-tap.start)*n/(frames[0]+frames[1])
          : phase===2 ? tap.release-tap.contact : (tap.end-tap.release)*n/(frames[3]+frames[4]);
        const hit = frames[0]+frames[1], off = hit+frames[2];
        const height = phase < 2 ? start[k]-filtered[hit][k] : phase > 2 ? stop[k]-filtered[off][k]
          : Math.max(...segment.map((z,i)=>start[k]+i/n*(stop[k]-start[k])-z[k]));
        rows[phase].push([duration,rms(speeds),rms(diff(speeds)),...stop.map((z,d)=>z-start[d]),...gains,height]);
        offset += n;
      }
    }
    if (markers) continue;
    const {observed,bands,train,held,people} = fit.validation[k][hand];
    for (const [p,phase] of fit.phases.entries()) {
      const metrics = ['seconds','velocity','acceleration',...fingers.slice(0,5),...fingers.slice(0,5).map(d=>d+'Gain'),'height'].map((metric,m)=>{
        const predicted = quantiles(rows[p].map(r=>r[m]).filter(Number.isFinite)).map(x=>+x.toFixed(4));
        const recorded = observed.map(q=>q[p][m]);
        const inside = predicted.map((x,q)=>bands[0][q][p][m]<=x && x<=bands[1][q][p][m]);
        const observedInside = recorded.map((x,q)=>bands[0][q][p][m]<=x && x<=bands[1][q][p][m]);
        return {metric,predicted,recorded,inside,observedInside};
      });
      console.log(JSON.stringify({finger,hand,phase,train,held,people,metrics,contactErrors,earlyContacts,lateContacts,missedContactSamples,passiveContacts}));
    }
  }
}
