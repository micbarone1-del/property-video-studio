// test_media_links.js - 2026-12-01: the shared page script (media_links.js) on a fake page, with a fake clock and a fake server. Run: node test_media_links.js
// The fake page follows the browser where it matters: a new src pauses the video and goes back to 0; events reach only listeners that really exist
// (the ones on document need capture, because these events do not bubble); the observer reports only what it was asked to watch.
const fs = require('fs'), vm = require('vm');
let fails = 0;
const check = (n, ok, info) => { console.log((ok ? 'PASS ' : 'FAIL ') + n + (ok ? '' : '  -- ' + JSON.stringify(info))); if (!ok) fails++; };
if (!fs.existsSync('media_links.js')) { check('MJ0 media_links.js exists', false); console.log('FAILURES: ' + fails); process.exit(1); }
const code = fs.readFileSync(process.env.MEDIA_LINKS_JS || 'media_links.js', 'utf8');
const tick = async () => { for (let i = 0; i < 60; i++) await Promise.resolve(); };
process.exitCode = 1;   // a test that stops halfway is a failure
let unhandled = 0; process.on('unhandledRejection', () => { unhandled++; });

function page(key = 'k') {
  const w = { now: 1e12, calls: [], els: [], doc: [], win: [], timers: [], timeouts: [], watch: null, mode: 'ok', n: 0, key, held: [], refusePlay: false, none: new Set() };
  class El {
    constructor(tag, path) { this.tagName = tag; this.dataset = path ? { media: path } : {}; this.style = {}; this.attrs = {}; this.paused = true; this.currentTime = 0; this.sets = 0; this.resets = 0; this.plays = 0; this.kids = []; this.isConnected = true; }
    set src(v) { this.attrs.src = v; this.sets++; this.paused = true; this.currentTime = 0; } get src() { return this.attrs.src || ''; }
    set href(v) { this.attrs.href = v; this.sets++; } get href() { return this.attrs.href || ''; }
    getAttribute(a) { return this.attrs[a] ?? null; }
    removeAttribute(a) { delete this.attrs[a]; }
    addEventListener() { w.ownListeners = (w.ownListeners || 0) + 1; }
    load() { this.resets++; this.loadedSrc = this.src; this.paused = true; this.currentTime = 0; }
    play() { this.plays++; if (w.refusePlay) return Promise.reject(new Error('NotAllowedError')); this.paused = false; return Promise.resolve(); }
    matches() { return !!this.dataset.media; }
    querySelectorAll() { return this.kids.filter(k => k.dataset.media); }
  }
  const document = { visibilityState: 'visible', documentElement: { root: true }, querySelectorAll: () => w.els.filter(e => e.dataset.media), addEventListener: (t, f, o) => w.doc.push({ t, f, capture: o === true || !!(o && o.capture) }) };
  const ctx = {
    document, console, Map, Set, WeakMap, Promise, JSON, Math, Array, Object, Error, RegExp, String, Number,
    Date: { now: () => w.now }, localStorage: { getItem: k => k === 'pvs_access' ? w.key : null },
    AbortController: class { constructor() { this.signal = { on: [] }; } abort() { this.signal.on.forEach(f => f()); } },
    MutationObserver: class { constructor(f) { this.f = f; } observe(target, opt) { w.watch = { f: this.f, target, opt }; } },
    setInterval: (f, ms) => { w.timers.push({ f, ms }); }, setTimeout: (f, ms) => { w.timeouts.push({ f, ms }); return w.timeouts.length; }, clearTimeout: i => { if (w.timeouts[i - 1]) w.timeouts[i - 1].cleared = true; },
    addEventListener: (t, f) => w.win.push({ t, f }),
    fetch: (url, o) => {
      const paths = JSON.parse(o.body).paths; w.calls.push({ url, method: o.method, key: o.headers['X-Access-Key'], paths });
      const answer = () => { w.n++; const n = w.n; return { ok: true, status: 200, json: async () => ({ expires_in: 3600, links: Object.fromEntries(paths.filter(p => !w.none.has(p)).map(p => [p, p + '?exp=1&sig=' + n])) }) }; };
      if (w.mode === 'down') return Promise.reject(new Error('network'));
      if (w.mode === '403') return Promise.resolve({ ok: false, status: 403, json: async () => ({}) });
      if (w.mode === 'hold') return new Promise((ok, no) => { w.held.push(() => ok(answer())); o.signal.on.push(() => no(new Error('aborted'))); });
      return Promise.resolve(answer());
    },
  };
  ctx.window = ctx; w.ctx = ctx; w.document = document;
  w.add = (tag, path) => { const e = new El(tag, path); w.els.push(e); return e; };
  w.start = async () => { vm.runInNewContext(code, ctx); await tick(); };
  w.event = async (t, target) => { w.doc.filter(l => l.t === t && l.capture).forEach(l => l.f({ target, type: t })); await tick(); };   // error, load, loadedmetadata
  w.show = async v => { document.visibilityState = v ? 'visible' : 'hidden'; w.doc.filter(l => l.t === 'visibilitychange').forEach(l => l.f({})); await tick(); };
  w.pageshow = async () => { w.win.filter(l => l.t === 'pageshow').forEach(l => l.f({})); await tick(); };
  w.added = async (...els) => { const o = w.watch.opt; if (o.childList && o.subtree && w.watch.target === document.documentElement) w.watch.f([{ type: 'childList', addedNodes: els, target: document }]); await tick(); };
  w.setPath = (el, p) => { el.dataset.media = p; const o = w.watch.opt; if (o.attributes && o.subtree && (!o.attributeFilter || o.attributeFilter.includes('data-media'))) w.watch.f([{ type: 'attributes', target: el, addedNodes: [] }]); };
  w.pass = async ms => { w.now += ms; w.timers.forEach(t => { if (t.ms <= ms) t.f(); }); await tick(); };
  return w;
}
const MIN = 60e3;

(async () => {
  let w = page(), v = w.add('VIDEO', '/jobs/a/preview'), a = w.add('A', '/jobs/a/download'), i = w.add('IMG', '/jobs/a/image/0');
  await w.start();
  check('MJ1 video, photo and download get their links in ONE request, with the key', w.calls.length === 1 && w.calls[0].url === '/media-links' && w.calls[0].method === 'POST' && w.calls[0].key === 'k' && w.calls[0].paths.length === 3
    && v.src === '/jobs/a/preview?exp=1&sig=1' && i.src.startsWith('/jobs/a/image/0?') && a.href.startsWith('/jobs/a/download?'), w.calls);
  const late = w.add('VIDEO', '/jobs/a/clip/1/preview'); await w.added(late);
  check('MJ2 an element added later gets its link too', late.src.startsWith('/jobs/a/clip/1/preview?') && w.calls.length === 2, w.calls.length);
  const box = w.add('DIV'), inner = w.add('IMG', '/jobs/a/image/7'); box.kids = [inner]; await w.added(box, { nodeType: 3 });
  check('MJ3 also one nested inside what was added; plain text is ignored', inner.src.startsWith('/jobs/a/image/7?'), inner.src);
  const n0 = w.calls.length, same = w.add('VIDEO', '/jobs/a/preview'); await w.added(same);
  check('MJ4 a link that is still valid is reused, no new request', same.src === v.src && w.calls.length === n0, w.calls.length);
  await w.pass(56 * MIN); const same2 = w.add('VIDEO', '/jobs/a/preview'); await w.added(same2);
  check('MJ5 in the last 5 minutes it is not reused', same2.src !== same.src && same2.src !== '', [same2.src, same.src]);

  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); a = w.add('A', '/jobs/a/download'); await w.start();
  let sets = v.sets, old = a.href; v.paused = false; v.currentTime = 7; await w.pass(MIN);
  check('MJ6 every minute (also after a restart of the server) the <a> link is renewed; a video that plays is never touched', a.href !== old && v.sets === sets && !v.paused && v.currentTime === 7, [a.href, v.sets]);
  old = a.href; let n = w.calls.length; await w.show(false); await w.pass(MIN);
  check('MJ7 nothing is asked while the page is hidden', w.calls.length === n && a.href === old, w.calls.length - n);
  await w.show(true); check('MJ8 when the page is shown again the <a> link is renewed', a.href !== old, a.href);
  old = a.href; await w.pageshow(); check('MJ9 also when the browser brings the page back (pageshow)', a.href !== old, a.href);
  old = a.href; w.mode = 'down'; await w.pass(MIN); check('MJ10 a failed renewal keeps the old <a> link', a.href === old, a.href);

  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start();
  v.paused = false; v.currentTime = 12.5; old = v.src; await w.event('error', v);
  check('MJ11 a video that fails gets a new link, and play() comes BEFORE its data (with preload=none nothing loads until then)', v.src !== old && v.plays === 1 && v.currentTime === 0, [v.src, v.plays, v.currentTime]);
  await w.event('loadedmetadata', v); check('MJ12 then it goes back to the same point', v.currentTime === 12.5, v.currentTime);
  v.currentTime = 20; await w.event('loadedmetadata', v); check('MJ13 the point is restored only once', v.currentTime === 20, v.currentTime);
  check('MJ14 no listeners are left on the elements', !w.ownListeners, w.ownListeners);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); v.currentTime = 3; await w.event('error', v); await w.event('loadedmetadata', v);
  check('MJ15 a paused video keeps its point and does not start by itself', v.plays === 0 && v.currentTime === 3, [v.plays, v.currentTime]);
  w = page(); w.refusePlay = true; v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); v.paused = false; await w.event('error', v); await new Promise(r => setImmediate(r));
  check('MJ16 the browser refuses to play by itself: no error on the page', v.plays === 1 && unhandled === 0, [v.plays, unhandled]);

  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); v.paused = false; v.currentTime = 9; w.mode = 'down'; await w.event('error', v);
  old = v.src; w.mode = 'ok'; await w.pass(MIN);
  check('MJ17 after a failed renewal the next check tries again and playing goes on', v.src !== old && v.plays === 1, [v.src, v.plays]);
  await w.event('loadedmetadata', v); check('MJ18 from the same point', v.currentTime === 9, v.currentTime);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); await w.event('error', v); sets = v.sets; for (let k = 0; k < 20; k++) await w.pass(MIN);
  check('MJ19 a paused video with its new link waits for the tap: it is not loaded again', v.sets === sets, v.sets - sets);
  w = page(); i = w.add('IMG', '/jobs/a/image/0'); await w.start(); await w.event('error', i); n = w.calls.length; await w.event('error', i); await w.event('error', i);
  check('MJ20 a file that keeps failing is not asked for again at once', w.calls.length === n, w.calls.length - n);
  await w.pass(MIN); check('MJ21 one more attempt after a minute', w.calls.length === n + 1, w.calls.length - n);
  n = w.calls.length; await w.event('error', i); for (let k = 0; k < 120; k++) { const c = w.calls.length; await w.pass(MIN); if (w.calls.length > c) await w.event('error', i); }
  check('MJ22 then less and less often, but it never stops (2 hours: between 10 and 20 attempts)', w.calls.length - n >= 10 && w.calls.length - n <= 20, w.calls.length - n);
  i.style.visibility = 'hidden'; await w.event('load', i); check('MJ23 a photo hidden by an error is shown again when it loads', i.style.visibility === '', i.style);

  w = page(); w.mode = 'down'; v = w.add('VIDEO', '/jobs/a/preview'); await w.start();
  check('MJ24 server not reachable: no address, no error', v.src === '' && unhandled === 0, v.src);
  w.mode = 'ok'; await w.pass(MIN); check('MJ25 the next check fixes it', v.src.startsWith('/jobs/a/preview?'), v.src);
  w = page(''); w.mode = '403'; v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); w.key = 'new'; w.mode = 'ok'; await w.pass(MIN);
  check('MJ26 no key yet: after the login the link is made with the new key', v.src.startsWith('/jobs/a/preview?') && w.calls[w.calls.length - 1].key === 'new', w.calls);
  w = page(); w.mode = 'hold'; v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); const t = w.timeouts[0];
  check('MJ27 a request without an answer has a limit shorter than the check', !!t && t.ms > 0 && t.ms < MIN && !t.cleared, t && t.ms);
  if (t) t.f(); await tick(); w.mode = 'ok'; await w.pass(MIN); check('MJ28 and the next check works', v.src.startsWith('/jobs/a/preview?'), v.src);

  // one element, several files: nothing of one may reach another
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); w.mode = 'hold'; await w.start(); w.setPath(v, '/jobs/b/preview'); await tick();
  w.held[1](); await tick(); const b1 = v.src; w.held[0](); await tick();
  check('MJ29 a late answer for the old job is never shown', b1.startsWith('/jobs/b/') && v.src === b1, [b1, v.src]);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); a = w.add('A', '/jobs/a/download'); await w.start(); w.mode = 'down'; const r0 = v.resets;
  w.setPath(v, '/jobs/b/preview'); w.setPath(a, '/jobs/b/download'); await tick();
  check('MJ30 another job without a link: the old video and download go away at once', v.src === '' && v.resets === r0 + 1 && a.href === '', [v.src, v.resets, a.href]);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); v.currentTime = 9; v.paused = false; w.mode = 'down'; await w.event('error', v);
  w.mode = 'ok'; w.setPath(v, '/jobs/b/preview'); await tick(); await w.event('loadedmetadata', v);
  check('MJ31 after a failed renewal the old point is not used for another job', v.currentTime === 0 && v.plays === 0 && v.src.startsWith('/jobs/b/'), [v.currentTime, v.plays]);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); v.currentTime = 9; v.paused = false; await w.event('error', v);   // renewed, its data never arrive
  const p0 = v.plays; w.setPath(v, '/jobs/b/preview'); await tick(); await w.event('loadedmetadata', v);
  check('MJ32 also when the renewal worked but its data never came', v.currentTime === 0 && v.plays === p0 && v.src.startsWith('/jobs/b/'), [v.currentTime, v.plays]);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); v.currentTime = 9; v.paused = false; w.mode = 'hold'; await w.event('error', v);
  w.setPath(v, '/jobs/b/preview'); await tick(); w.held.forEach(f => f()); await tick(); await w.event('loadedmetadata', v);
  check('MJ33 also when the job changes during the renewal', v.currentTime === 0 && v.plays === 0 && v.src.startsWith('/jobs/b/'), [v.currentTime, v.plays, v.src]);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); await w.event('error', v); n = w.calls.length; w.setPath(v, '/jobs/b/preview'); await tick(); n = w.calls.length; await w.event('error', v);
  check('MJ34 the attempts of one file do not delay those of another', w.calls.length === n + 1, w.calls.length - n);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); n = w.calls.length; v.attrs.src = '/something-else.mp4'; await w.event('error', v);
  check('MJ35 an error of an address this script did not give is ignored', w.calls.length === n, w.calls.length - n);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); v.currentTime = 9; v.paused = false; w.mode = 'down'; await w.event('error', v); w.mode = 'ok'; old = v.src;
  w.setPath(v, '/jobs/a/preview'); await tick(); await w.event('loadedmetadata', v);
  check('MJ36 the same job again (after a rework): a NEW address, not the browser copy, and from the start', v.src !== old && v.src !== '' && v.currentTime === 0 && v.plays === 0, [v.src, old, v.currentTime]);

  w = page(); await w.start(); let u = await w.ctx.mediaLink('/jobs/c/clip/0'); w.mode = '403'; let err = null;
  try { await w.ctx.mediaLink('/jobs/d/clip/0'); } catch (e) { err = e.message; }
  check('MJ37 mediaLink() for the other pages: a link, or an error when refused', u.startsWith('/jobs/c/clip/0?') && /403/.test(err || ''), [u, err]);
  w = page(); for (let k = 0; k < 250; k++) w.add('IMG', '/jobs/a/image/' + k); await w.start();
  check('MJ38 more than 200 files: several requests, none above the limit', w.calls.length === 2 && w.calls.every(c => c.paths.length <= 200) && w.els.every(e => e.src), w.calls.map(c => c.paths.length));
  w = page(); const bad = w.add('IMG', '/jobs/a/strange'), good = w.add('IMG', '/jobs/a/image/1'); w.none.add('/jobs/a/strange'); await w.start();
  check('MJ39 a path without a link does not block the others', bad.src === '' && good.src !== '' && unhandled === 0, [bad.src, good.src]);
  w = page(); const x = w.add('VIDEO'); await w.start(); await w.event('error', x); await w.event('error', null); await w.event('load', { tagName: 'IMG' });
  check('MJ40 other elements of the page are ignored', w.calls.length === 0 && x.src === '', w.calls);
  w = page(); w.mode = 'hold'; await w.start(); let no = null; w.ctx.mediaLink('/jobs/a/clip/0').catch(e => { no = e.message; }); await tick(); w.timeouts.forEach(t => t.f()); await tick();
  check('MJ41 the limit really stops the request', no === 'aborted', no);
  w = page(); w.mode = 'hold'; v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); await w.pass(MIN); w.held[1](); await tick(); old = v.src; sets = v.sets; w.held[0](); await tick();
  check('MJ42 a late answer to an older request for the same file does not reload it', old !== '' && v.src === old && v.sets === sets, [old, v.src]);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); v.currentTime = 9; v.paused = false; await w.event('error', v); v.paused = true; v.currentTime = 0; await w.event('error', v);
  await w.pass(MIN); await w.event('loadedmetadata', v);
  check('MJ43 two errors in a row: the first point is kept and playing goes on', v.currentTime === 9 && v.plays === 2, [v.currentTime, v.plays]);
  w = page(); w.none.add('/jobs/a/strange'); await w.start(); err = null; try { await w.ctx.mediaLink('/jobs/a/strange'); } catch (e) { err = e.message; }
  w.none.clear(); u = await w.ctx.mediaLink('/jobs/a/strange').catch(e => e.message);
  check('MJ44 a path without a link gives an error and is not stored: it can be asked for again', err === 'no link' && String(u).includes('sig='), [err, u]);

  // found by the second review
  for (const playing of [true, false]) {
    w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); n = w.calls.length;
    for (let k = 0; k < 50; k++) { v.paused = !playing; v.currentTime = 5; await w.event('error', v); await w.event('loadedmetadata', v); w.now += 1000; }
    check('MJ45 a file that loads and then breaks, again and again (' + (playing ? 'playing' : 'paused') + '): no loop', w.calls.length - n >= 1 && w.calls.length - n <= 3, w.calls.length - n);
  }
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); n = w.calls.length; let late1 = 0;
  for (let k = 0; k < 3; k++) { v.paused = false; v.currentTime = 5; await w.event('error', v); late1 += w.calls.length - n === k + 1 ? 1 : 0; await w.event('loadedmetadata', v); w.now += 3600e3; }
  check('MJ46 a file that worked for a long time gets its new link at once, every time', late1 === 3, [late1, w.calls.length - n]);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); a = w.add('A', '/jobs/a/download'); await w.start(); old = v.src; w.mode = 'down'; w.setPath(v, '/jobs/a/preview'); w.setPath(a, '/jobs/a/download'); await tick();
  check('MJ47 same job after a rework and no answer: the OLD video and download are not shown', v.src === '' && a.href === '', [v.src, a.href]);
  w.mode = 'ok'; await w.pass(MIN); check('MJ48 the next check shows the new one, with a new address', v.src !== '' && v.src !== old, [v.src, old]);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); old = v.src; w.mode = 'down'; await w.event('error', v); w.setPath(v, '/jobs/a/preview'); await tick(); w.mode = 'ok'; await w.pass(MIN);
  check('MJ49 the same when the old video had already failed', v.src !== '' && v.src !== old, v.src);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); old = v.src; w.now += 1000; w.mode = 'down'; await w.event('error', v); w.mode = 'ok'; w.now += 59e3; w.timers.forEach(t => t.f()); await tick();
  check('MJ50 short outage, check not in step (59 s later): fixed at that check', v.src !== old, v.src);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); old = v.src; w.mode = 'down'; await w.event('error', v); for (let k = 0; k < 32; k++) await w.pass(MIN);
  w.mode = 'ok'; await w.show(true); check('MJ51 long outage: fixed as soon as the page is shown again', v.src !== old, v.src);
  w = page(); i = w.add('IMG', '/jobs/a/image/0'); await w.start(); await w.event('error', i); w.now += 1000; await w.event('error', i); n = w.calls.length; w.now += 59e3 - 1000; w.timers.forEach(t => t.f()); await tick();
  check('MJ52 a bad file is tried again at the next check, also when it is not in step', w.calls.length === n + 1, w.calls.length - n);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); v.paused = false; v.currentTime = 9; w.mode = 'down'; await w.event('error', v); v.paused = true; await w.event('pause', v); w.mode = 'ok'; await w.pass(MIN); await w.event('loadedmetadata', v);
  check('MJ53 paused by the user while waiting: it does not start again, and keeps its point', v.plays === 0 && v.currentTime === 9, [v.plays, v.currentTime]);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); v.currentTime = 9; sets = v.sets; await w.added(v);
  check('MJ54 an element that is only moved keeps its file and its point', v.sets === sets && v.currentTime === 9, v.sets - sets);
  w = page(); w.mode = 'hold'; v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); v.isConnected = false; w.held[0](); await tick();
  check('MJ55 a video removed from the page is not loaded', v.src === '', v.src);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); old = v.src; v.paused = false; w.mode = 'hold'; await w.event('error', v); v.paused = true; await w.event('loadedmetadata', v); w.held[0](); await tick();
  check('MJ56 it recovers by itself during the renewal: the late answer changes nothing', v.src === old && v.plays === 0, [v.src, v.plays]);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); v.currentTime = 9; w.mode = 'down'; await w.event('error', v);
  v.isConnected = false; v.dataset.media = '/jobs/b/preview'; v.isConnected = true; w.mode = 'ok'; await w.added(v); await w.event('loadedmetadata', v);
  check('MJ57 file changed while out of the page: the old point is not used', v.src.startsWith('/jobs/b/') && v.currentTime === 0, [v.src, v.currentTime]);
  w = page(); w.none.add('/jobs/a/strange'); const s1 = w.add('IMG', '/jobs/a/strange'), s2 = w.add('A', '/jobs/a/strange'); await w.start(); n = w.calls.length; for (let k = 0; k < 60; k++) await w.pass(MIN);
  check('MJ58 a path that never gets a link is asked for less and less often', w.calls.length - n >= 3 && w.calls.length - n <= 12, w.calls.length - n);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); v.currentTime = 5; w.mode = 'down'; await w.event('error', v); v.currentTime = 8; w.mode = 'ok'; await w.event('error', v); await w.event('loadedmetadata', v);
  check('MJ59 the latest point is the one restored', v.currentTime === 8, v.currentTime);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); a = w.add('A', '/jobs/a/download'); await w.start(); check('MJ60 the first address needs no reset', v.resets === 0 && v.sets === 1, [v.resets, v.sets]);
  w = page(); w.ctx.localStorage.getItem = () => { throw new Error('blocked'); }; v = w.add('VIDEO', '/jobs/a/preview'); await w.start();
  check('MJ61 browser storage blocked: the request still goes out, without a key', w.calls.length === 1 && w.calls[0].key === '', w.calls);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); await w.event('loadedmetadata', v); w.now += 3600e3; n = w.calls.length; for (let k = 0; k < 10; k++) { await w.event('error', v); w.now += 1000; }
  check('MJ62 it worked for an hour, then the file is really broken: one attempt at once, no loop', w.calls.length === n + 1, w.calls.length - n);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); let last = w.now, gap = 0;
  await w.event('error', v); for (let k = 0; k < 600; k++) { const c = w.calls.length; await w.pass(MIN); if (w.calls.length > c) { gap = w.now - last; last = w.now; } await w.event('error', v); if (w.calls.length > c && last !== w.now) { gap = w.now - last; last = w.now; } }
  check('MJ63 after 10 hours of errors it still tries every 9-11 minutes', gap >= 9 * MIN && gap <= 11 * MIN, gap / MIN);
  await w.event('loadedmetadata', v); w.now += 2 * MIN; n = w.calls.length; await w.event('error', v);
  check('MJ64 then it works for 2 minutes: the long wait is forgotten', w.calls.length === n + 1, w.calls.length - n);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); w.mode = 'down'; await w.event('error', v); w.mode = 'ok'; w.setPath(v, '/jobs/b/preview'); await tick(); n = w.calls.length; await w.event('error', v);
  check('MJ65 a failure of the old file does not delay the first attempt of the new one', w.calls.length === n + 1, w.calls.length - n);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); v.paused = false; w.mode = 'down'; await w.event('error', v); await w.event('pause', v); w.mode = 'ok'; await w.pass(MIN);
  check('MJ66 a late pause event of a video that is not paused changes nothing', v.plays === 1, v.plays);

  // found by the third review
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); old = v.src; w.setPath(v, '/jobs/b/preview'); await tick(); w.setPath(v, '/jobs/a/preview'); await tick();
  check('MJ67 job A, then B, then A again (reworked meanwhile): a new address, never the stored one', v.src.startsWith('/jobs/a/') && v.src !== old, [v.src, old]);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); w.setPath(v, '/jobs/b/preview'); await tick(); const other = w.add('VIDEO', '/jobs/a/preview'); await w.added(other); old = other.src; w.setPath(v, '/jobs/a/preview'); await tick();
  check('MJ71 the same when another element opened A meanwhile, and that one is not touched', v.src.startsWith('/jobs/a/') && v.src !== old && other.src === old && other.sets === 1, [v.src, old, other.src]);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); v.preload = 'auto'; const v2 = w.add('VIDEO', '/jobs/b/preview'); v2.preload = 'none'; await w.start();
  check('MJ68 preload=auto: an explicit load() after the address (iPhone and iPad need it); not for the others', v.resets === 1 && v.src !== '' && v.loadedSrc === v.src && v2.resets === 0, [v.resets, v.loadedSrc, v2.resets]);
  v.paused = false; v.currentTime = 9; await w.event('error', v); check('MJ69 and before play(), which would stop otherwise', v.resets === 2 && v.plays === 1 && !v.paused, [v.resets, v.plays, v.paused]);
  w = page(); v = w.add('VIDEO', '/jobs/a/preview'); await w.start(); await w.pass(50 * MIN); n = w.calls.length; const again = w.add('VIDEO', '/jobs/a/preview'); await w.added(again);
  check('MJ70 a link is still reused after 50 minutes', again.src === v.src && w.calls.length === n, w.calls.length - n);

  // clip_review.html: its REAL loop on the fake page, together with the real shared script
  const html = fs.readFileSync('clip_review.html', 'utf8'), from = html.indexOf('(async function(){'), loop = html.slice(from, html.indexOf('</script>', from));
  async function review(count, mode) {
    const w = page(); w.mode = mode || 'ok'; await w.start();
    const items = [], vids = [], msg = {};
    for (let k = 1; k <= count; k++) {
      const it = 'j' + k + ':1', v = w.add('VIDEO'); items.push(it); v.id = 'v-' + it; v.preload = 'none'; v.L = []; v.addEventListener = (t, f, o) => v.L.push({ t, f, once: !!(o && o.once) });
      v.dataset = new Proxy({ src: '/jobs/j' + k + '/clip/0/preview', orig: '/jobs/j' + k + '/clip/0' }, { set(o, p, val) { o[p] = val; if (p === 'media') Promise.resolve().then(() => w.watch.f([{ type: 'attributes', target: v, addedNodes: [] }])); return true; } });
      vids.push(v); msg['m-' + it] = { textContent: '' };
    }
    w.ctx.items = items; w.document.getElementById = id => vids.find(v => v.id === id) || msg[id];
    w.send = async (t, v) => { await w.event(t, v); const l = v.L.filter(x => x.t === t); v.L = v.L.filter(x => !(x.t === t && x.once)); l.forEach(x => x.f()); await tick(); };
    w.load = async v => { await w.send('loadedmetadata', v); await w.send('loadeddata', v); };
    w.later = async ms => { const t = w.timeouts.filter(x => x.ms === ms && !x.cleared && !x.done); t.forEach(x => { x.done = true; x.f(); }); await tick(); return t.length; };
    vm.runInNewContext(loop, w.ctx); await tick();
    return { w, vids, msg: k => msg['m-' + items[k]].textContent };
  }
  let q = await review(3);
  check('CR1 one clip at a time, with one request for each', q.vids.map(x => x.sets).join() === '1,0,0' && q.w.calls.length === 1 && q.vids[0].preload === 'auto', [q.vids.map(x => x.sets), q.w.calls.length]);
  await q.w.load(q.vids[0]); check('CR2 the next one starts when the first is ready', q.vids[1].sets === 1 && q.vids[2].sets === 0 && q.msg(0) === '', [q.vids.map(x => x.sets), q.msg(0)]);
  v = q.vids[1]; old = v.src; await q.w.send('error', v); check('CR3 first error: a new link for the SAME light copy', v.src !== old && v.src.startsWith('/jobs/j2/clip/0/preview?'), v.src);
  await q.w.send('error', v); check('CR4 second error: the original', v.src.startsWith('/jobs/j2/clip/0?'), v.src);
  await q.w.send('error', v); const still = v.src.startsWith('/jobs/j2/clip/0?') && q.msg(1) === 'caricamento...'; await q.w.send('error', v);
  check('CR5 the original fails twice: message, and the next clip starts', still && q.msg(1) === 'clip non disponibile' && q.vids[2].sets === 1, [still, q.msg(1), q.vids[2].sets]);
  q = await review(10, 'down'); const m0 = q.msg(0); q.w.mode = 'ok'; await q.w.pass(MIN); const none = q.vids.every(x => !x.src); await q.w.later(10000);
  check('CR6 no server when the page opens: the queue waits, then starts with ONE clip', /riprovo/.test(m0) && none && q.vids.filter(x => x.src).length === 1 && q.msg(0) === 'caricamento...', [m0, none, q.vids.filter(x => x.src).length, q.msg(0)]);
  q = await review(2, '403'); const m1 = q.msg(0); q.w.mode = 'ok'; q.w.key = 'new'; await q.w.later(10000);
  check('CR7 no key: it says what to do, then starts by itself', /chiave/.test(m1) && q.vids[0].src !== '' && q.vids[1].src === '', [m1, q.vids[0].src]);
  q = await review(1); v = q.vids[0]; n = q.w.calls.length; for (let k = 0; k < 30; k++) { await q.w.load(v); await q.w.send('error', v); q.w.now += 1000; }
  check('CR8 a light copy that breaks after its first frame: the original is used, no loop', v.src.startsWith('/jobs/j1/clip/0?') && q.w.calls.length - n <= 6, [v.src, q.w.calls.length - n]);
  q = await review(1); v = q.vids[0]; for (let k = 0; k < 3; k++) { await q.w.load(v); q.w.now += 3600e3; await q.w.send('error', v); }
  check('CR9 links that expire after an hour never switch to the original', v.src.startsWith('/jobs/j1/clip/0/preview?'), v.src);
  q = await review(2); await q.w.later(90000); check('CR10 a slow clip does not block the queue', /lento/.test(q.msg(0)) && q.vids[1].sets === 1, [q.msg(0), q.vids[1].sets]);
  q = await review(2, 'hold'); q.w.none.add('/jobs/j1/clip/0/preview'); q.w.mode = 'ok'; q.w.held[0](); await tick(); await tick();
  check('CR11 a clip that can never have a link: message, and the next clip starts', q.msg(0) === 'clip non disponibile' && q.vids[1].sets === 1, [q.msg(0), q.vids[1].sets]);
  q = await review(1); v = q.vids[0]; await q.w.load(v); q.w.now += 2 * MIN; for (let k = 0; k < 4; k++) { await q.w.send('error', v); q.w.now += 1000; }
  check('CR12 it worked for 2 minutes, then broke for good: original, then the message', v.src.startsWith('/jobs/j1/clip/0?') && q.msg(0) === 'clip non disponibile', [v.src, q.msg(0)]);
  q = await review(1); await q.w.load(q.vids[0]); await q.w.later(90000); check('CR13 the slow message never covers a good clip', q.msg(0) === '', q.msg(0));
  q = await review(1); await q.w.later(90000); await q.w.load(q.vids[0]); check('CR14 the slow message goes away when the clip loads', q.msg(0) === '', q.msg(0));
  q = await review(1); v = q.vids[0]; const l1 = v.resets; await q.w.send('error', v); await q.w.send('error', v);
  check('CR15 every clip address, also the original, is followed by load()', l1 === 1 && v.resets >= 3 && v.src.startsWith('/jobs/j1/clip/0?'), [l1, v.resets]);

  // the three pages: their own script must live together with the shared one, with the same saved key
  for (const f of ['ui.html', 'operator_page.html', 'clip_review.html']) {
    const t = fs.readFileSync(f, 'utf8'), own = [...t.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]).join('\n'); let ok = true;
    try { new vm.Script(own); } catch (e) { ok = e.message; }
    check('PG1 ' + f + ': its script is valid and does not redefine mediaLink', ok === true && !/(?:const|let|var|function|class)\s+mediaLink\b/.test(own) && !/\bmediaLink\s*=[^=]/.test(own), ok);
    if (f !== 'clip_review.html') check('PG2 ' + f + ': the key is saved as pvs_access, the name the shared script reads', /(?:KEY_NAME|SESSION_KEY)\s*=\s*'pvs_access'/.test(own));
  }
  const ui = fs.readFileSync('ui.html', 'utf8'), sr = ui.slice(ui.indexOf('function showResult('), ui.indexOf("showVideoInfo(jobId, 'video-preview-info')", ui.indexOf('function showResult(')));
  check('PG3 showResult only writes data-media, once for each element', (sr.match(/dataset\.media\s*=/g) || []).length === 2 && !/\b(?:pv|dl)\.(?:src|href)\s*=|delete |removeAttribute/.test(sr), sr.slice(-400));
  check('PG4 the photos of the operator page stay lazy', /<img loading="lazy" data-media=/.test(fs.readFileSync('operator_page.html', 'utf8')));
  console.log('FAILURES: ' + fails); process.exit(fails ? 1 : 0);
})().catch(e => { console.log('FAIL the test stopped: ' + e.stack); process.exit(1); });
