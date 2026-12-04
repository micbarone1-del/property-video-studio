// test_scene_cards.js - 2026-12-02 (register blocks 141-142): the scene cards of ui.html keep each scene's id and settings when the cards are drawn again,
// when a scene is removed or moved, and after a generation; a photo with a watermark whose removal is off shows a warning. Runs the REAL page functions
// on a tiny fake DOM (no browser, no network). Run: node test_scene_cards.js
const fs = require('fs'), vm = require('vm');
let fails = 0;
const check = (n, ok, info) => { console.log((ok ? 'PASS ' : 'FAIL ') + n + (ok ? '' : '  -- ' + JSON.stringify(info))); if (!ok) fails++; };
const html = fs.readFileSync(process.env.UI_PAGE || 'ui.html', 'utf8');
const grab = n => { let i = html.indexOf('async function ' + n + '('); if (i < 0) i = html.indexOf('function ' + n + '('); if (i < 0) return ''; let d = 0, j = html.indexOf('{', i); for (; j < html.length; j++) { if (html[j] === '{') d++; else if (html[j] === '}' && --d === 0) break; } return html.slice(i, j + 1); };
function el(tag) {
  return { tagName: tag, children: [], dataset: {}, style: {}, attrs: {}, classList: { contains: () => false, add() {}, remove() {} },
    setAttribute(k, v) { this.attrs[k] = v; }, appendChild(c) { this.children.push(c); return c; }, addEventListener() {},
    get innerHTML() { return this._h || ''; }, set innerHTML(v) { this._h = v; this._q = {}; if (v === '') this.children = []; },
    querySelector(sel) {
      this._q = this._q || {};
      if (sel in this._q) return this._q[sel];       // the same element every time: a value typed in a test stays (as in a real page)
      const r = this._parse(sel); this._q[sel] = r; return r;
    },
    _parse(sel) {
      const cls = sel.replace('.', ''), h = this._h || '';
      const ta = new RegExp('<textarea[^>]*class="[^"]*\\b' + cls + '\\b[^"]*"[^>]*>([\\s\\S]*?)</textarea>').exec(h);
      if (ta) return { value: ta[1], style: {} };
      const any = new RegExp('<(input|select|div|span)[^>]*class="[^"]*\\b' + cls + '\\b[^"]*"[^>]*>').exec(h);
      if (!any) return null;
      const v = /value="([^"]*)"/.exec(any[0]);
      const wm = /data-wm="([^"]*)"/.exec(any[0]); const oc = /onchange="([^"]*)"/.exec(any[0]);
      return { value: v ? v[1] : '', checked: /\schecked\b/.test(any[0]), hidden: /\shidden\b/.test(any[0]), tag: any[1], style: {}, classList: { add() {}, remove() {} },
               dataset: { wm: wm ? wm[1] : undefined }, onchangeSrc: oc ? oc[1].replace(/&quot;/g, '"') : null };
    },
    querySelectorAll(sel) { return sel === '.scene-card' ? this.children.filter(c => String(c.className).startsWith('scene-card')) : []; } };
}
function stub() { const f = function () { return ''; }; f.style = {}; f.dataset = {}; f.classList = { add() {}, remove() {} }; f.textContent = ''; f.innerHTML = ''; f.scrollIntoView = f.setAttribute = f.removeAttribute = f.appendChild = f.addEventListener = () => {}; f.querySelector = () => null; f.querySelectorAll = () => []; return f; }   // a page element or helper this test does not need
const names = ['saveSceneData', 'renderScenes', 'removeScene', 'moveScene', 'getScenesConfig', 'showResult', 'adoptSceneIds', 'replaceScenePhoto',
  'sceneEditLocked', 'sceneRemoveLocked', 'anchoredGenerated', 'scenesWithoutId', 'onDrop', 'submitRework', 'addMoreScenes', 'replacedRoom'];
const src = names.map(grab);
check('SC0 the page functions are found', src.every(Boolean), src.map(s => s.length));
const ctx = { console, URL: { createObjectURL: () => 'blob:x' }, getDurationRangeForTier: () => ({ min: 5, max: 10, step: 1, def: 5, minLabel: '5', maxLabel: '10' }),
  spaceLabel: x => x, updateCostEstimate() {}, esc: x => String(x) };
const PANEL = {};
ctx.document = { getElementById: (id) => { const e = el("x"); e.classList = { contains: c => c === 'open' && !!PANEL[id], add() {}, remove() {} }; return e; }, createElement: el };
vm.createContext(ctx);
vm.runInContext('var ANCHORED_MIN_SCENES = 5, ANCHORED_MAX_SCENES = 7; var currentJobStatus = null, currentJobAnchored = false, currentJobFormat = "landscape", confirmPhotoFeedback = () => true, lumaRateFor = () => 0.22, chosenResolution = () => "1080p", currentNarrationStale = false, dragSrcIndex = null, API_BASE = "", activeJobId = null, sceneListChanged = false, _filesSentForIds = null, scenesCont, files = [], sceneUserData = {}, sceneAnalysis = {}, completedScenes = [], reworkOpen = {}, currentJobId = null, genBtn = {};' +
  'var newlyAddedSceneIndices = new Set(), durationChangedSceneIndices = new Set(), contentChangedSceneIndices = new Set();', ctx);
let code = src.join('\n') + '\nthis.T = {' + names.join(',') + '};';
for (let k = 0; k < 60; k++) {          // anything else the page functions call is a no-op here
  try { vm.runInContext(code, ctx); break; } catch (e) { const m = /(\w+) is not defined/.exec(e.message); if (!m) throw e; ctx[m[1]] = stub(); }
}
const tryRun = (f) => { for (let k = 0; k < 60; k++) { try { return f(); } catch (e) { const m = /(\w+) is not defined/.exec(e.message); if (!m) throw e; ctx[m[1]] = stub(); } } };
const run = (setup) => {
  vm.runInContext('scenesCont = document.createElement("div"); files = [{}, {}, {}]; currentJobId = null;' +
    'sceneUserData = {0: {caption: "A", scene_id: "sc_a", duration: "5"}, 1: {caption: "B", scene_id: "sc_b", duration: "6"}, 2: {caption: "C", scene_id: "sc_c", duration: "7"}};', ctx);
  if (setup) vm.runInContext(setup, ctx);
  tryRun(() => ctx.T.renderScenes());
};
const cfg = () => ctx.T.getScenesConfig().map(s => s.caption + ':' + s.scene_id + ':' + s.duration).join(' ');

run(); tryRun(() => ctx.T.renderScenes());
check('SC1 drawing the cards again keeps every scene id and setting', cfg() === 'A:sc_a:5 B:sc_b:6 C:sc_c:7', cfg());
run(); tryRun(() => ctx.T.removeScene(0));
check('SC2 removing scene 1 leaves B and C with THEIR ids and settings (before: settings slid by one, ids lost)', cfg() === 'B:sc_b:6 C:sc_c:7', cfg());
run(); tryRun(() => ctx.T.moveScene(0, 1));
check('SC3 moving scene 1 down moves its settings with the photo', cfg() === 'B:sc_b:6 A:sc_a:5 C:sc_c:7', cfg());
run('sceneUserData[1].rework_open = true;'); tryRun(() => ctx.T.showResult('j', 'p', [{ index: 0 }, { index: 1 }, { index: 2 }], 3, []));
check('SC4 after a generation the cards keep their ids and every rework panel is closed (a stale open panel redid scenes)',
  cfg() === 'A:sc_a:5 B:sc_b:6 C:sc_c:7' && Object.values(ctx.sceneUserData || vm.runInContext('sceneUserData', ctx)).every(d => !d.rework_open), [cfg(), vm.runInContext('JSON.stringify(sceneUserData)', ctx)]);
run('sceneUserData[0].overlay_detected = true; sceneUserData[0].remove_watermark = false; sceneUserData[1].overlay_detected = true; sceneUserData[1].remove_watermark = true;');
const cards = vm.runInContext('scenesCont.querySelectorAll(".scene-card")', ctx);
const warn = i => cards[i].querySelector('.sc-wm-warn');
check('SC5 a photo with a watermark and removal OFF shows the warning', warn(0) && !warn(0).hidden, warn(0));
check('SC6 with removal ON, or no watermark found, the warning is hidden', warn(1) && warn(1).hidden && warn(2) && warn(2).hidden, [warn(1), warn(2)]);
check('SC7 the checkbox switches the warning when it is changed', /class="sc-remove-watermark"[^>]*onchange="[^"]*sc-wm-warn/.test(html));
tryRun(() => ctx.T.renderScenes());
check('SC8 the watermark finding survives a new drawing of the cards', vm.runInContext('sceneUserData[0].overlay_detected === true', ctx));

// SC9-SC12 (review of 2026-12-02: the fake page now keeps typed text and open panels)
run(); vm.runInContext('scenesCont.querySelectorAll(".scene-card")[1].querySelector(".sc-caption").value = "B typed"', ctx); tryRun(() => ctx.T.removeScene(0));
check('SC9 a caption typed (not yet saved) on scene 2 stays with scene 2 when scene 1 is removed', cfg() === 'B typed:sc_b:6 C:sc_c:7', cfg());
run(); PANEL['rw-panel-1'] = true; tryRun(() => ctx.T.showResult('j', 'p', [{ index: 0 }, { index: 1 }, { index: 2 }], 3, [])); PANEL['rw-panel-1'] = false;
check('SC10 after a generation a rework panel that was open on the page is closed in the data (it redid scenes)', vm.runInContext('Object.values(sceneUserData).every(d => !d.rework_open)', ctx), vm.runInContext('JSON.stringify(sceneUserData)', ctx));
run('sceneUserData[2].remove_watermark = true;');
const c2 = vm.runInContext('scenesCont.querySelectorAll(".scene-card")[2]', ctx), box = c2.querySelector('.sc-remove-watermark'), w2 = c2.querySelector('.sc-wm-warn');
const fake = { checked: false, closest: () => c2 }; new Function(box.onchangeSrc).call(fake);
check('SC11 a CLEAN photo: unticking the removal does NOT show the warning (review finding)', w2 && w2.hidden === true, w2);
c2.querySelector('.sc-wm-warn').dataset.wm = '1'; new Function(box.onchangeSrc).call(fake);
check('SC11b a photo WITH a watermark: unticking shows it, ticking hides it', w2.hidden === false && (new Function(box.onchangeSrc).call({ checked: true, closest: () => c2 }), w2.hidden === true));
run('completedScenes = [{index: 0, video: "ok"}, {index: 1, video: "fail"}, {index: 2, video: "ok"}];'); tryRun(() => ctx.T.removeScene(0));
check('SC12 removing scene 1 of a finished job moves the scene statuses with their photos', vm.runInContext('JSON.stringify(completedScenes.map(s => [s.index, s.video]))', ctx) === '[[0,"fail"],[1,"ok"]]', vm.runInContext('JSON.stringify(completedScenes)', ctx));
run('sceneUserData = {0: {caption: "A"}, 1: {caption: "B"}, 2: {caption: "C"}}; _filesSentForIds = files.slice();');   // a FIRST generation: the page has no ids yet
tryRun(() => ctx.T.adoptSceneIds([{ scene_id: 'sc_1' }, { scene_id: 'sc_2' }, { scene_id: 'sc_3' }]));
check('SC13 after a first generation the page takes the ids from the server (data AND cards on the page), so "Rifai" sends them (Opus review)', cfg() === 'A:sc_1:5 B:sc_2:5 C:sc_3:5', cfg());
tryRun(() => ctx.T.adoptSceneIds([{ scene_id: 'x' }, { scene_id: 'y' }]));
check('SC14 a server list of another length is ignored; an id already known is never replaced', cfg() === 'A:sc_1:5 B:sc_2:5 C:sc_3:5', cfg());
run('sceneUserData = {0: {caption: "A"}, 1: {caption: "B"}, 2: {caption: "C"}}; _filesSentForIds = files.slice(); files = [files[1], files[0], files[2]];');
tryRun(() => ctx.T.adoptSceneIds([{ scene_id: 'sc_1' }, { scene_id: 'sc_2' }, { scene_id: 'sc_3' }]));
check('SC14b photos moved while the job ran: NO id is adopted (never the wrong scene redone and paid; Opus note 6)', cfg() === 'A:null:5 B:null:5 C:null:5', cfg());
check('SC14c every request that sends the scene list remembers its photos', (html.match(/_filesSentForIds = files\.slice\(\);/g) || []).length === 4);   // 2026-12-03: redo-batch sends it too
check('SC15 the polling takes the ids when the job is done or waits for review', /if \(job\.status === 'done' \|\| job\.status === 'awaiting_approval'\) adoptSceneIds\(job\.scenes_config\)/.test(html));

// SC16-SC22 (2026-12-02, block 144): scenes of a video ALREADY generated: arrows, list changes sent to the server, "Sostituisci foto", cost confirmation
const st = () => vm.runInContext('JSON.stringify(completedScenes.map(s => [s.index, s.video]))', ctx);
run('currentJobId = "j1"; sceneListChanged = false; completedScenes = [{index: 0, video: "ok"}, {index: 1, video: "fail"}, {index: 2, video: "ok"}];');
const html1 = vm.runInContext('scenesCont.querySelectorAll(".scene-card")[1].innerHTML', ctx);
check('SC16 the up/down arrows are on the cards of a generated video too', /class="sc-move"[^>]*moveScene\(1,-1\)/.test(html1) && /moveScene\(1,1\)/.test(html1));
tryRun(() => ctx.T.moveScene(0, 1));
check('SC17 moving a scene of a generated video moves its settings, id and status, and marks the list as changed',
      cfg() === 'B:sc_b:6 A:sc_a:5 C:sc_c:7' && st() === '[[1,"ok"],[0,"fail"],[2,"ok"]]' && vm.runInContext('sceneListChanged', ctx) === true, [cfg(), st()]);
run('currentJobId = "j1"; sceneListChanged = false;'); tryRun(() => ctx.T.removeScene(2));
check('SC18 removing a scene of a generated video marks the list as changed', vm.runInContext('sceneListChanged', ctx) === true);
run('currentJobId = null; sceneListChanged = false;'); tryRun(() => ctx.T.removeScene(2));
check('SC18b ... but not before the job exists', vm.runInContext('sceneListChanged', ctx) === false);
run('currentJobId = "j1"; sceneListChanged = false; completedScenes = [{index: 0, video: "ok"}, {index: 1, video: "ok"}, {index: 2, video: "ok"}]; newlyAddedSceneIndices = new Set();');
const newPhoto = { type: 'image/jpeg', name: 'nuova.jpg' };
tryRun(() => ctx.T.replaceScenePhoto(1, newPhoto));
check('SC19 "Sostituisci foto": the scene becomes NEW (no id, among the new ones, status gone), its caption stays, the others keep their ids',
      vm.runInContext('files[1]', ctx) === newPhoto && cfg() === 'A:sc_a:5 B:null:6 C:sc_c:7' && vm.runInContext('newlyAddedSceneIndices.has(1)', ctx) && st() === '[[0,"ok"],[2,"ok"]]', [cfg(), st()]);
const html1b = vm.runInContext('scenesCont.querySelectorAll(".scene-card")[0].innerHTML', ctx);
check('SC20 the "Sostituisci foto" button is on the cards of a generated video', /Sostituisci foto/.test(html1b) && /replaceScenePhoto\(0, this\.files\[0\]\)/.test(html1b));
const gen = html.slice(html.indexOf("genBtn.addEventListener('click'"), html.indexOf("async function submitRework("));
check('SC21 "Genera video" with nothing to redo but a changed list sends the list (reassembly only, no cost)',
      /reworkScenes\.length === 0 && currentJobId && currentJobStatus !== 'draft' && sceneListChanged\) \{\s*await submitRework\(\[\]\);/.test(gen));
const sr = grab('submitRework');
check('SC22 the main page asks to confirm the cost before generating scenes (2026-12-03, block 156: a 5 s clip at the job\'s resolution rate)',
      /if \(_eur > 0 && !confirm\(/.test(sr) && /reworkScenes\.length \* 5 \* \(lumaRateFor\(chosenResolution\(\)\)/.test(sr) && /sceneListChanged = false/.test(sr));

// SC23-SC31 (2026-12-03, block 146 + reviews of PR 24)
const head = i => vm.runInContext(`scenesCont.querySelectorAll(".scene-card")[${i}].innerHTML`, ctx);
run('currentJobId = "j1"; currentJobStatus = "done"; currentJobAnchored = true;');
check('SC23 generated video with an aligned narration and 5 scenes or fewer (here 3): no ✕, arrows and "Sostituisci foto" are there',
      !/removeScene\(/.test(head(1)) && /moveScene\(1,1\)/.test(head(1)) && /replaceScenePhoto\(1/.test(head(1)), head(1));
tryRun(() => ctx.T.removeScene(0));
check('SC23b removeScene does nothing there either', cfg() === 'A:sc_a:5 B:sc_b:6 C:sc_c:7', cfg());
// 2026-12-04 (register blocks 164-167): with 6 scenes one can be removed (down to 5): the narration is rewritten by the server
run('currentJobId = "j1"; currentJobStatus = "done"; currentJobAnchored = true; files = [{}, {}, {}, {}, {}, {}]; sceneUserData[3] = {caption: "D", scene_id: "sc_d", duration: "5"}; sceneUserData[4] = {caption: "E", scene_id: "sc_e", duration: "5"}; sceneUserData[5] = {caption: "F", scene_id: "sc_f", duration: "5"};');
check('SC23c aligned narration with 6 scenes: the ✕ is there (one may go, down to 5)', /removeScene\(1\)/.test(head(1)), head(1));
tryRun(() => ctx.T.removeScene(0));
check('SC23d removing one of 6 works, then with 5 left the ✕ is gone', cfg() === 'B:sc_b:6 C:sc_c:7 D:sc_d:5 E:sc_e:5 F:sc_f:5' && !/removeScene\(/.test(head(1)), cfg());
run('currentJobId = "j1"; currentJobStatus = "done"; currentJobAnchored = false;');
check('SC24 manual generated video (no aligned narration): ✕ is there (Michele: no block without listing text)', /removeScene\(1\)/.test(head(1)), head(1));
run('currentJobId = "j1"; currentJobStatus = "running"; currentJobAnchored = false; sceneListChanged = false;');
check('SC25 job running: no arrows, no drag handle, no "Sostituisci foto", no ✕', !/moveScene|onDragStart|replaceScenePhoto|removeScene/.test(head(1)), head(1));
tryRun(() => ctx.T.moveScene(0, 1)); tryRun(() => ctx.T.removeScene(0)); tryRun(() => ctx.T.replaceScenePhoto(0, { type: 'image/jpeg' }));
check('SC25b and the functions refuse while it runs (nothing moved, removed or replaced, list not marked)', cfg() === 'A:sc_a:5 B:sc_b:6 C:sc_c:7' && vm.runInContext('sceneListChanged', ctx) === false, cfg());
run('currentJobId = "j1"; currentJobStatus = "done"; currentJobAnchored = true;');
tryRun(() => ctx.T.replaceScenePhoto(1, { type: 'image/jpeg', name: 'new.jpg' }));
const sent = ctx.T.getScenesConfig();
check('SC26 a replaced photo is sent without id and with "replaces" = the old scene (the server gives it the same room); the others send no "replaces"',
      sent[1].scene_id === null && sent[1].replaces === 'sc_b' && !('replaces' in sent[0]) && !('replaces' in sent[2]), sent);
run('currentJobId = "j1"; currentJobStatus = "done"; newlyAddedSceneIndices = new Set([2]); contentChangedSceneIndices = new Set([0]); reworkOpen = {0: true}; dragSrcIndex = 0;');
tryRun(() => ctx.T.onDrop({ preventDefault() {}, clientY: 10 }, 2));
check('SC27 dragging scene 1 to the end: the "new", "changed" and open-panel marks follow their photos',
      cfg() === 'B:sc_b:6 C:sc_c:7 A:sc_a:5' && vm.runInContext('[...newlyAddedSceneIndices].join() === "1" && [...contentChangedSceneIndices].join() === "2" && reworkOpen[2] === true && !reworkOpen[0]', ctx),
      [cfg(), vm.runInContext('JSON.stringify([[...newlyAddedSceneIndices], [...contentChangedSceneIndices], reworkOpen])', ctx)]);
vm.runInContext('newlyAddedSceneIndices = new Set();', ctx);
check('SC28 scenesWithoutId: an old card without id is reported, a new one is not',
      JSON.stringify(ctx.T.scenesWithoutId([{ scene_id: 'a' }, { scene_id: null }, { scene_id: 'c' }])) === '[1]' && vm.runInContext('newlyAddedSceneIndices = new Set([1]); true', ctx)
      && JSON.stringify(ctx.T.scenesWithoutId([{ scene_id: 'a' }, { scene_id: null }])) === '[]');
// submitRework with the real function: network and dialogs are recorded
const CALLS = []; let ERR = null, ASKED = null;
ctx.authFetch = async (url, o) => { CALLS.push(url); return { ok: true, json: async () => ({ job_id: 'j1' }) }; };
ctx.showError = m => { ERR = m; }; ctx.confirm = m => { ASKED = m; return true; }; ctx.startPolling = () => {}; ctx.FormData = function () { this.append = () => {}; };
ctx.progSec = { style: {} }; ctx.hideJobOutputs = () => {}; ctx.updateProgress = () => {}; vm.runInContext('genBtn = {};', ctx);
run('currentJobId = "j1"; currentJobStatus = "done"; currentJobAnchored = false; newlyAddedSceneIndices = new Set(); sceneUserData[1].scene_id = null;');
(async () => {
  await ctx.T.submitRework([]);
  check('SC29 an old card without its id: NOTHING is sent, the operator is told to reopen the video (Opus finding 1)', CALLS.length === 0 && /riapri il video dalla libreria/.test(ERR || ''), [CALLS, ERR]);
  run('currentJobId = "j1"; currentJobStatus = "done"; currentJobAnchored = true; sceneListChanged = true; newlyAddedSceneIndices = new Set();'); ERR = null; ASKED = null;
  await ctx.T.submitRework([]);
  check('SC30 reorder on an aligned-narration video: the cost of the new narration is confirmed first, then the list is sent, the cards lock',
        /riscrivere la narrazione/.test(ASKED || '') && /più eventuali riprove/.test(ASKED || '') && CALLS.length === 1 && vm.runInContext('currentJobStatus', ctx) === 'running', [ASKED, CALLS]);
  run('currentJobId = "j1"; currentJobStatus = "done"; currentJobAnchored = false; sceneListChanged = true;'); ASKED = null; CALLS.length = 0;
  await ctx.T.submitRework([]);
  check('SC31 reorder on a manual video (no narration): no cost question, the list is sent (free reassembly)', ASKED === null && CALLS.length === 1, [ASKED, CALLS]);
  run('currentJobId = "j1"; currentJobStatus = "done"; currentJobAnchored = true; sceneListChanged = false; currentNarrationStale = true;'); ASKED = null; CALLS.length = 0;
  await ctx.T.submitRework([0]);
  check('SC32 a narration rewrite still pending on the server (an earlier one failed): its cost is in the question of the next send (review finding 2)',
        /riscrivere la narrazione/.test(ASKED || '') && /1,4 EUR/.test(ASKED || ''), ASKED);
  const gen = html.slice(html.indexOf("genBtn.addEventListener('click'"), html.indexOf('// ── Rework submission'));
  check('SC33 during the QC review a list change alone is not sent (the server refuses it too)', /reworkScenes\.length === 0 && currentJobStatus === 'awaiting_approval'/.test(gen));
  console.log('FAILURES: ' + fails); process.exit(fails ? 1 : 0);
})();
