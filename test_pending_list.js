// 2026-12-01 (Michele): a job stopped by the user stays in the library's waiting list. Extracts isPendingApproval from ui.html.
const fs=require('fs'); const h=fs.readFileSync(process.argv[2]||'ui.html','utf8');
const m=h.match(/function isPendingApproval\(j\) \{.*\}/); let F=0;
function chk(n,c){console.log((c?'PASS ':'FAIL ')+n); if(!c)F++;}
chk('PL0 function found in ui.html',!!m);
const f=new Function(m[0]+'; return isPendingApproval;')();
chk('PL1 stopped waits for the operator',f({status:'stopped'})===true);
chk('PL2 awaiting_approval, interrupted and needs_operator still do',f({status:'awaiting_approval'})&&f({status:'interrupted'})&&f({status:'done',needs_operator:{reason:'x'}}));
chk('PL3 the other states do not',['queued','preparing','draft','running','done','failed'].every(s=>f({status:s})===false));
chk('PL4 one definition only',h.split('function isPendingApproval').length===2);
chk('PL5 the library still shows Riprendi and Fermato for a stopped job',/j\.status === 'interrupted' \|\| j\.status === 'stopped'\) \? `<button[^`]*resumeInterruptedJob/.test(h)&&/stopped:\s+\{[^}]*label: 'Fermato'/.test(h));
chk('PL6 counter, groups and banner all use the one rule (4 uses besides the definition)',
  /const pending = jobs\.filter\(isPendingApproval\)\.length/.test(h)&&/const pendingN = jobs\.filter\(j => isPendingApproval\(j\)\)\.length/.test(h)
  &&(h.match(/\.some\(j => isPendingApproval\(j\)\)/g)||[]).length===2&&(h.match(/isPendingApproval\b/g)||[]).length===5);
console.log('FAILURES:',F); process.exit(F?1:0);
