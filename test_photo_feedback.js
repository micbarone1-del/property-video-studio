// 2026-11-30: manual-workflow selection feedback in the UI: blocks (rotated, banner, mark), asks (resolution, quality, render), never blocks on a failed analysis.
const fs=require('fs'); const h=fs.readFileSync(process.argv[2]||'ui.html','utf8'); let F=0;
function chk(n,c){console.log((c?'PASS ':'FAIL ')+n); if(!c)F++;}
const a=h.match(/function photoFeedbackLines\(only\) \{[\s\S]*?\n\}/), b=h.match(/function confirmPhotoFeedback\(only\) \{[\s\S]*?\n\}/), c=h.match(/function feedbackHtml\(ai\) \{[\s\S]*?\n\}/);
chk('F0 the three functions are in ui.html',!!(a&&b&&c));
function run(files,analysis,answer,job,only){const log={alert:null,confirm:null}; job=job||{id:null,status:null,format:'landscape',added:new Set()};
  const f=new Function('files','sceneAnalysis','alert','confirm','currentJobId','currentJobStatus','currentJobFormat','newlyAddedSceneIndices','only',a[0]+';'+b[0]+'; return confirmPhotoFeedback(only);');
  return {res:f(files,analysis,t=>{log.alert=t},t=>{log.confirm=t;return answer},job.id,job.status,job.format,job.added,only),log};}
const files=[{name:'a.jpg'},{name:'b.jpg'},{name:'c.jpg'}];
const blk=(code,msg)=>({feedback:{issues:[{code,level:'block',message:msg}],block:true}});
const wrn=(code,msg)=>({feedback:{issues:[{code,level:'warn',message:msg}],block:false}});
let r=run(files,{0:{},1:{},2:{}},false); chk('F1 no feedback anywhere: goes on, no question',r.res===true&&!r.log.alert&&!r.log.confirm);
r=run(files,{0:{},1:blk('rotated','ruotata di lato'),2:{}},true); chk('F2 a rotated photo BLOCKS even if the confirm would say yes, and names scene 2',r.res===false&&/Scena 2 \(b.jpg\)/.test(r.log.alert)&&r.log.confirm===null);
r=run(files,{0:blk('banner','banner'),1:{},2:blk('marked','marchio')},true); chk('F3 banner and mark block, both scenes listed',r.res===false&&/Scena 1/.test(r.log.alert)&&/Scena 3/.test(r.log.alert));
r=run(files,{0:wrn('low_resolution','risoluzione bassa'),1:{},2:{}},false); chk('F4 low resolution only asks; operator says no -> stops',r.res===false&&/Scena 1/.test(r.log.confirm)&&!r.log.alert);
r=run(files,{0:wrn('render','render'),1:{},2:{}},true); chk('F5 a render only asks; operator says yes -> goes on',r.res===true);
r=run(files,{0:{error:true},1:{error:true},2:{error:true}},false); chk('F6 every analysis failed: never blocks, no question',r.res===true&&!r.log.alert&&!r.log.confirm);
r=run(files,{0:{analysing:true},1:{},2:{}},true); chk('F7 an analysis still running is a question, not a block',r.res===true&&/ancora in corso/.test(r.log.confirm)&&!r.log.alert);
r=run(files,{0:blk('rotated','x'),1:wrn('render','y'),2:{}},true); chk('F8 block wins over a warning',r.res===false&&!!r.log.alert&&r.log.confirm===null);
r=run([{name:'a.jpg'}],{0:blk('upside_down','capovolta'),5:blk('rotated','fantasma')},true); chk('F9 feedback of a scene that no longer exists (index beyond the files) is ignored',/Scena 1/.test(r.log.alert)&&!/fantasma/.test(r.log.alert));
const fh=new Function(c[0]+'; return feedbackHtml;')();
chk('F10 feedbackHtml: empty without issues, block = danger, warn = warn',fh({})===''&&fh({feedback:{issues:[]}})===''&&/danger/.test(fh(blk('rotated','m')))&&/--warn/.test(fh(wrn('render','m'))));
const tall={feedback:{issues:[],block:false,shape:'portrait'}};
r=run(files,{0:{},1:tall,2:{}},true,{id:'j',status:'done',format:'landscape',added:new Set([1])}); chk('F11 (block 152) a NEW portrait photo on a generated landscape video BLOCKS, scene 2 named',r.res===false&&/Scena 2 .*verticale/.test(r.log.alert));
r=run(files,{0:{},1:tall,2:{}},true,{id:'j',status:'done',format:'landscape',added:new Set()}); chk('F12 the same photo NOT newly added (old scene) does not block',r.res===true&&!r.log.alert);
r=run(files,{0:{},1:tall,2:{}},true,{id:'j',status:'draft',format:'landscape',added:new Set([1])}); chk('F13 a draft / new job: no shape block (the format is decided by the majority of photos)',r.res===true&&!r.log.alert);
r=run(files,{0:{},1:tall,2:{}},true,{id:'j',status:'done',format:'portrait',added:new Set([1])}); chk('F14 a portrait photo on a portrait video: accepted',r.res===true&&!r.log.alert);
r=run(files,{0:blk('rotated','OLDSCENE'),1:wrn('render','OLDSCENE'),2:{analysing:true}},true,{id:'j',status:'done',format:'landscape',added:new Set([2])},new Set([2]));
chk('F15 a rework checks only its NEW photos: old scenes\' blocks and warnings are not asked again',r.res===true&&!r.log.alert&&/scene 3/.test(r.log.confirm||'')&&!/OLDSCENE/.test(r.log.confirm||'')&&/stanza della scena vecchia/.test(r.log.confirm||''));
console.log('FAILURES:',F); process.exit(F?1:0);
