// test_page_refresh.js - 2026-12-02 (register block 135): with "Dettagli" open the operator page still updates the status of each job,
// without rebuilding the rows or the open panels (a review keeps its choices). Run: node test_page_refresh.js
const fs = require('fs'), vm = require('vm');
let fails = 0;
const check = (n, ok, info) => { console.log((ok ? 'PASS ' : 'FAIL ') + n + (ok ? '' : '  -- ' + JSON.stringify(info))); if (!ok) fails++; };
const html = fs.readFileSync(process.env.OPERATOR_PAGE || 'operator_page.html', 'utf8');
const grab = name => { let i = html.indexOf('async function ' + name + '('); if (i < 0) i = html.indexOf('function ' + name + '('); if (i < 0) return ''; let d = 0, j = html.indexOf('{', i); for (; j < html.length; j++) { if (html[j] === '{') d++; else if (html[j] === '}' && --d === 0) break; } return html.slice(i, j + 1); };
const src = ['esc', 'statusCell', 'costCell', 'loadLight'].map(grab);
check('PR0 statusCell, costCell and loadLight exist in the page', src.every(Boolean), src.map(s => s.length));
const els = {}, el = id => (els[id] = els[id] || { id, innerHTML: 'OLD', textContent: '' });
['err', 'upd', 'rows', 'rev-a', 'stc-a', 'cst-a'].forEach(el);
let api_calls = 0, painted = 0;
const ctx = { document: { getElementById: id => els[id] || null }, Q: '', LAST: { jobs: [{ job_id: 'a', status: 'draft' }] }, OPEN: { a: true }, encodeURIComponent,
  paintRev: () => { painted++; }, Date, api: async () => { api_calls++; return { jobs: [{ job_id: 'a', status: 'running', progress: 48, message: 'Generating video clip 3 of 6 (scena 3, 5s)…', cost_eur: 2.5 }, { job_id: 'b', status: 'queued' }] }; } };
vm.createContext(ctx);
vm.runInContext(src.join('\n') + '\nthis.statusCell = statusCell; this.costCell = costCell; this.loadLight = loadLight;', ctx);
const sc = ctx.statusCell({ status: 'running', progress: 48, message: 'm<x>', missing_rooms: ['cucina'] });
check('PR1 statusCell shows the status, the bar, the escaped message and the missing rooms', sc.includes('st-running') && sc.includes('width:48%') && sc.includes('m&lt;x&gt;') && sc.includes('Mancano tra le scene: cucina'), sc);
check('PR2 costCell: the cost, or a dash', ctx.costCell({ cost_eur: 2.5 }) === '2.50 EUR' && ctx.costCell({}).includes('-'));
(async () => {
  const lastBefore = ctx.LAST;
  await ctx.loadLight();
  check('PR3 the status cell of an open job is updated', els['stc-a'].innerHTML.includes('st-running') && els['stc-a'].innerHTML.includes('clip 3 of 6'), els['stc-a'].innerHTML);
  check('PR4 the cost cell is updated', els['cst-a'].innerHTML === '2.50 EUR', els['cst-a'].innerHTML);
  check('PR5 the rows and the open panel are NOT rebuilt, no repaint of the panel', els['rows'].innerHTML === 'OLD' && els['rev-a'].innerHTML === 'OLD' && painted === 0);
  check('PR6 LAST is not replaced (the review confirms the scenes it shows)', ctx.LAST === lastBefore && ctx.LAST.jobs[0].status === 'draft');
  check('PR7 the time says only the status was updated', /aggiornato .*solo lo stato/.test(els['upd'].textContent), els['upd'].textContent);
  ctx.api = async () => { throw new Error('rete'); };
  await ctx.loadLight();
  check('PR8 an error is shown, nothing else changes', els['err'].textContent.includes('rete') && els['stc-a'].innerHTML.includes('st-running'));
  const ld = grab('load');
  check('PR9 load() builds the status and cost cells with the same functions and ids', ld.includes("'<td id=\"stc-' + j.job_id + '\">' + statusCell(j)") && ld.includes("<td id=\"cst-' + j.job_id + '\">' + costCell(j)"), ld.slice(0, 200));
  check('PR10 every 15 s: full load unless a panel is open AND still on the page (a panel hidden by a filter does not block the full refresh)', html.includes("setInterval(function () { if (Object.keys(OPEN).some(function (k) { return OPEN[k] && document.getElementById('rev-' + k); })) loadLight(); else load(); }, 15000)"));
  console.log('FAILURES: ' + fails); process.exit(fails ? 1 : 0);
})();
