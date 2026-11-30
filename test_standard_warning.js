// 2026-11-30: warn (never block) before a generation below the standard video. Extracts confirmBelowStandard from ui.html.
const fs=require('fs'); const h=fs.readFileSync(process.argv[2]||'ui.html','utf8');
const m=h.match(/function confirmBelowStandard\(\) \{[\s\S]*?\n\}/); let F=0;
function chk(n,c){console.log((c?'PASS ':'FAIL ')+n); if(!c)F++;}
chk('W0 function found in ui.html',!!m);
function run(std,cfg,answer){let asked=null; const getScenesConfig=()=>cfg; const confirm=(t)=>{asked=t;return answer};
  const f=new Function('standardVideo','getScenesConfig','confirm',m[0]+'; return confirmBelowStandard();'); return {res:f(std,getScenesConfig,confirm),asked};}
const std={min_scenes:5,max_scenes:7,scene_secs:5,min_secs:25,max_secs:35}; const six=Array(6).fill({duration:5});
let r=run(std,six,false);
r0=run(std,Array(5).fill({duration:5}),false); chk('W1b 5 scenes x 5s = 25 s (the minimum itself): no question',r0.res===true&&r0.asked===null);
r0=run(std,Array(4).fill({duration:5}),false); chk('W1c 4 scenes (below 5): asks',r0.res===false&&/4 scene e 20 secondi/.test(r0.asked)); chk('W1 6 scenes x 5s (inside the range): no question, goes on',r.res===true&&r.asked===null);
r=run(std,Array(1).fill({duration:5}),false); chk('W2 1 scene: asks, operator says no -> stops',r.res===false&&/1 scene e 5 secondi/.test(r.asked));
r=run(std,Array(1).fill({duration:5}),true); chk('W3 1 scene, operator says yes -> goes on (warning, not a block)',r.res===true);
r=run(std,Array(6).fill({duration:4}),true); chk('W4 6 scenes but 24 s (below 25): asks',/24 secondi/.test(r.asked));
r=run(std,Array(8).fill({duration:5}),false); chk('W5 8 scenes 40 s (above the range): no question, only BELOW warns',r.res===true&&r.asked===null);
r=run(null,[{duration:5}],false); chk('W6 standard not loaded: never blocks, no question',r.res===true&&r.asked===null);
r=run(std,[{duration:NaN},{}],true); chk('W7 missing durations do not crash',typeof r.res==='boolean');
console.log('FAILURES:',F); process.exit(F?1:0);
