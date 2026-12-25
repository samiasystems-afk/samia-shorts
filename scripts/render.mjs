// Chunked picture render for Remotion shorts. Run from the job folder (the one with src/ and node_modules/).
//   node ~/.claude/skills/samia-shorts/scripts/render.mjs Yousif all          every 5 s chunk
//   node ~/.claude/skills/samia-shorts/scripts/render.mjs Yousif 36.4 45-47   only the chunks holding those seconds
// Writes build/chunks/NNNN.mp4 and build/picture.mp4 (no sound; the mix is rendered separately).
// After a partial run it re-checks one frame of every chunk it did NOT render, and fails if any has changed.
import {createRequire} from 'module';import fs from 'fs';import path from 'path';import {execFileSync} from 'child_process';
const J=process.cwd(),req=createRequire(J+'/package.json'),N=150;
const {bundle}=req('@remotion/bundler'),{renderMedia,renderStill,selectComposition,openBrowser}=req('@remotion/renderer');
const [,,id,...want]=process.argv;if(!id||!want.length)throw Error('usage: render.mjs <composition> all | <seconds or a-b> ...');
const O=process.env.OUT||J+'/build',C=O+'/chunks';fs.mkdirSync(C,{recursive:true});
const ff=(...a)=>execFileSync('ffmpeg',['-v','error','-y',...a]);
const count=f=>+execFileSync('ffprobe',['-v','error','-select_streams','v','-count_packets','-show_entries','stream=nb_read_packets','-of','csv=p=0',f]).toString().replace(/\D/g,'');
const t0=Date.now(),serveUrl=await bundle({entryPoint:J+'/src/index.tsx',outDir:O+'/bundle'}),b=await openBrowser('chrome');
let bad=[];
try{
 const comp=await selectComposition({serveUrl,id,puppeteerInstance:b}),T=comp.durationInFrames,K=Math.ceil(T/N);
 const file=k=>`${C}/${String(k).padStart(4,'0')}.mp4`,len=k=>Math.min(N,T-k*N);
 const pick=new Set();
 if(want[0]==='all'){for(let k=0;k<K;k++)pick.add(k)}
 else for(const w of want){const [a,z=a]=w.split('-').map(Number);if(!(a>=0&&z>=a))throw Error('bad time '+w);for(let k=Math.floor(a*comp.fps/N);k<=Math.min(K-1,Math.floor(z*comp.fps/N));k++)pick.add(k)}
 for(let k=0;k<K;k++)if(!fs.existsSync(file(k))||count(file(k))!==len(k))pick.add(k);   // missing or wrong length (timing changed)
 for(const k of [...pick].sort((x,y)=>x-y)){
  await renderMedia({serveUrl,composition:comp,codec:'h264',crf:15,imageFormat:'jpeg',jpegQuality:95,muted:true,concurrency:5,frameRange:[k*N,k*N+len(k)-1],outputLocation:file(k),puppeteerInstance:b});
  if(count(file(k))!==len(k))throw Error(`chunk ${k}: ${count(file(k))} frames, wanted ${len(k)}`);
  console.log(`chunk ${k} (${k*N/comp.fps}s) ${((Date.now()-t0)/1000).toFixed(0)}s`);
 }
 for(let k=0;k<K;k++)if(!pick.has(k)){                                                  // stale check
  const m=Math.floor(len(k)/2),s=`${O}/stale-now.png`,o=`${O}/stale-old.png`;
  await renderStill({serveUrl,composition:comp,frame:k*N+m,output:s,imageFormat:'png',puppeteerInstance:b});
  ff('-i',file(k),'-vf',`select=eq(n\\,${m})`,'-frames:v','1',o);
  const r=execFileSync('sh',['-c',`ffmpeg -hide_banner -i "${s}" -i "${o}" -lavfi "[0]format=rgb24[a];[1]format=rgb24[b];[a][b]psnr" -f null - 2>&1 | grep -o 'min:[0-9.inf]*'`]).toString().trim().slice(4);
  if(r!=='inf'&&+r<30)bad.push(`${k} (${k*N/comp.fps}s, PSNR ${r})`);
 }
 fs.writeFileSync(O+'/chunks.txt',Array.from({length:K},(_,k)=>`file 'chunks/${path.basename(file(k))}'\n`).join(''));
 ff('-f','concat','-safe','0','-i',O+'/chunks.txt','-c','copy',O+'/picture.mp4');
 if(count(O+'/picture.mp4')!==T)throw Error(`picture has ${count(O+'/picture.mp4')} frames, wanted ${T}`);
 console.log(`picture.mp4 ${T} frames, ${pick.size}/${K} chunks rendered, ${((Date.now()-t0)/1000).toFixed(0)}s`);
}finally{await b.close({silent:true})}
if(bad.length){console.error('STALE: these chunks also changed, render them too: '+bad.join(', '));process.exit(1)}
