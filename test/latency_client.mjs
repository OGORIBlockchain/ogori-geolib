// Client-side re-assessment cost: haversine + point-in-polygon over the 25 stable-boundary
// field events, same algorithm as GeoLib.sol but in IEEE-754 double precision.
import fs from 'fs';
import os from 'os';
import { fileURLToPath } from 'url';
const D = fileURLToPath(new URL('../data', import.meta.url));
const polys = JSON.parse(fs.readFileSync(`${D}/polygons.json`,'utf8'));
const rows  = fs.readFileSync(`${D}/events_raw.csv`,'utf8').trim().split('\n').slice(1)
  .map(l=>l.split(',')).map(c=>({lot:c[0],lat:+c[5],lon:+c[6]}))
  .filter(e=>e.lot==='BaSao'||e.lot==='NutriGreen');

const R=6371008, rad=d=>d*Math.PI/180;
const hav=(a,b)=>{const dp=rad(b.lat-a.lat)/2, dl=rad(b.lon-a.lon)/2;
  const x=Math.sin(dp)**2+Math.cos(rad(a.lat))*Math.cos(rad(b.lat))*Math.sin(dl)**2;
  return 2*R*Math.asin(Math.sqrt(x));};
const ring=v=>{const p=v.slice(); const f=p[0],l=p[p.length-1];
  if(f[0]===l[0]&&f[1]===l[1])p.pop(); return p.map(([lon,lat])=>({lat,lon}));};
function contains(q,poly){let c=false;
  for(let i=0,n=poly.length;i<n;i++){const a=poly[i],b=poly[(i+1)%n];
    if((a.lon>q.lon)!==(b.lon>q.lon)){
      const cr=(b.lat-a.lat)*(q.lon-a.lon)-(b.lon-a.lon)*(q.lat-a.lat);
      if(b.lon>a.lon?cr>0:cr<0)c=!c;}}
  return c;}
function distToSeg(q,a,b){const mLat=Math.PI*R/180, mLon=mLat*Math.cos(rad(q.lat));
  const ax=(a.lon-q.lon)*mLon, ay=(a.lat-q.lat)*mLat;
  const dx=(b.lon-q.lon)*mLon-ax, dy=(b.lat-q.lat)*mLat-ay;
  const dd=dx*dx+dy*dy; let t=dd===0?0:((-ax*dx-ay*dy)/dd);
  t=Math.max(0,Math.min(1,t));
  return hav(q,{lat:a.lat+(b.lat-a.lat)*t, lon:a.lon+(b.lon-a.lon)*t});}
function locate(q,poly){if(contains(q,poly))return 0;
  let best=Infinity; for(let i=0,n=poly.length;i<n;i++)
    best=Math.min(best,distToSeg(q,poly[i],poly[(i+1)%n])); return best;}

const P={BaSao:ring(polys.BaSao.vertices), NutriGreen:ring(polys.NutriGreen.vertices)};
const LENS=[[50,100],[30,80],[20,50]];
const pass=()=>{let acc=0;
  for(const e of rows){const d=locate(e,P[e.lot]);
    for(const [g,y] of LENS) acc += d<=g?0:(d<=y?1:2);}
  return acc;};

// Design reported in the manuscript (Section 4.6): 400 warm-up passes, then 200 samples,
// each sample timing 200 consecutive passes and dividing, so that a sample spans
// several milliseconds and sits well clear of timer quantisation.
const WARM=400, SAMPLES=200, BATCH=200;
for(let i=0;i<WARM;i++) pass();
const t=[];
for(let k=0;k<SAMPLES;k++){const s=process.hrtime.bigint();
  for(let j=0;j<BATCH;j++) pass();
  t.push(Number(process.hrtime.bigint()-s)/1e6/BATCH);}
t.sort((a,b)=>a-b);
const q=(p)=>t[Math.min(t.length-1,Math.floor(p*t.length))];
const mean=t.reduce((a,b)=>a+b)/SAMPLES;
const sd=Math.sqrt(t.reduce((a,b)=>a+(b-mean)**2,0)/(SAMPLES-1));
console.log(`events=${rows.length}  lenses=${LENS.length}  samples=${SAMPLES} x ${BATCH} passes  warm-up=${WARM}`);
console.log(`per pass (25 events x 3 lenses): mean=${mean.toFixed(5)} ms  SD=${sd.toFixed(5)}  p50=${q(0.5).toFixed(5)}  p95=${q(0.95).toFixed(5)}`);
console.log(`per event per lens: ${(mean/(rows.length*LENS.length)*1000).toFixed(3)} us`);
console.log(`node ${process.version}`);
const result = { events: rows.length, lenses: LENS.length, warmUp: WARM, samples: SAMPLES, passesPerSample: BATCH,
  meanMsPerPass: mean, sdMs: sd, p50Ms: q(0.5), p95Ms: q(0.95),
  usPerEventPerLens: mean / (rows.length * LENS.length) * 1000,
  node: process.version, cpu: os.cpus()[0].model, platform: `${os.platform()} ${os.arch()}`,
  date: new Date().toISOString() };
fs.writeFileSync(`${D}/latency_results.json`, JSON.stringify(result, null, 2) + '\n');
console.log(`written ${D}/latency_results.json`);
