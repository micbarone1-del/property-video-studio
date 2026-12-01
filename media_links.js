// media_links.js - 2026-12-01 (Michele): videos, clips and photos need the operator key, but <video>, <img> and <a> cannot send it. The ONE shared script
// of ui.html, operator_page.html and clip_review.html: it asks the server (POST /media-links, with the key) for links that open one file for one hour.
// Use: write data-media="/jobs/ID/preview" instead of src/href (also later, the page is watched), or: await mediaLink('/jobs/ID/clip/0').
// Every minute and when the page is shown again (phones stop the timers): <a> links are renewed (a restart of the server cancels them all),
// and files without an address or that did not load are tried again. A file that is playing well is never touched.
(function () {
  const EARLY = 5 * 60e3, EVERY = 60e3, MAX = 200, WAIT = 20e3;   // a stored link is reused until 5 minutes before its end; at most 200 files per request; 20 s for an answer
  const links = new Map();                            // path -> { url, until }
  const state = new WeakMap();                        // element -> what is known about it (see of())
  let waiting = new Map(), planned = false;           // paths to ask for, all together in one request

  const fresh = p => { const l = links.get(p); return !!l && l.until - Date.now() > EARLY; };

  function flush() {
    const todo = waiting; waiting = new Map(); planned = false;
    const all = [...todo.keys()];
    for (let i = 0; i < all.length; i += MAX) ask(all.slice(i, i + MAX), todo);
  }

  async function ask(paths, todo) {
    const stop = new AbortController(), timer = setTimeout(() => stop.abort(), WAIT);
    try {
      let key = '';
      try { key = localStorage.getItem('pvs_access') || ''; } catch (e) {}
      const asked = Date.now();
      const r = await fetch('/media-links', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Access-Key': key }, body: JSON.stringify({ paths }), signal: stop.signal });
      if (!r.ok) throw new Error('HTTP ' + r.status);
      const d = await r.json();
      paths.forEach(p => {
        const url = d.links[p];
        if (url) links.set(p, { url, until: asked + d.expires_in * 1000 });
        todo.get(p).forEach(w => url ? w.ok(url) : w.no(new Error('no link')));
      });
    } catch (e) { paths.forEach(p => todo.get(p).forEach(w => w.no(e))); }
    clearTimeout(timer);
  }

  function mediaLink(path, renew) {
    if (!renew && fresh(path)) return Promise.resolve(links.get(path).url);
    return new Promise((ok, no) => {
      if (!waiting.has(path)) waiting.set(path, []);
      waiting.get(path).push({ ok, no });
      if (!planned) { planned = true; Promise.resolve().then(flush); }
    });
  }
  window.mediaLink = mediaLink;

  const attr = el => el.tagName === 'A' ? 'href' : 'src';
  // turn: the last request; path, url: what the element shows; failed: it needs a new address; resume: point and playing to restore;
  // tries, next: attempts on a bad file and time of the next one; okAt: when it last loaded
  const of = el => { if (!state.has(el)) state.set(el, { turn: 0, tries: 0, next: 0, okAt: 0 }); return state.get(el); };
  // true while the element still shows what this script gave it: nothing done for one file may reach another one
  const current = (el, s) => !!s.url && s.path === el.dataset.media && el.getAttribute(attr(el)) === s.url;
  const later = s => { s.tries++; s.next = Date.now() + EVERY * Math.min(s.tries, 10) - EVERY / 2; };   // less and less often, up to every 10 minutes (half a minute less: the check is not in step)

  function reset(el, s) {                             // the old file goes away at once, with its point and its attempts
    Object.assign(s, { path: el.dataset.media, url: '', failed: false, resume: null, tries: 0, next: 0, okAt: 0 });
    if (el.getAttribute(attr(el))) { el.removeAttribute(attr(el)); if (el.tagName === 'VIDEO') el.load(); }
  }

  async function apply(el, renew) {
    const path = el.dataset.media, s = of(el), turn = ++s.turn;
    if (!path) return;
    if (s.path !== path) reset(el, s);
    let url;
    try { url = await mediaLink(path, renew); }
    catch (e) { if (e.message === 'no link' && s.turn === turn) later(s); return; }   // no key yet, or no answer from the server: the next check tries again
    if (s.turn !== turn || el.dataset.media !== path || !el.isConnected) return;      // a newer request, another file, or no longer on the page
    s.url = url;
    el[attr(el)] = url;
    if (el.tagName === 'VIDEO' && el.preload === 'auto') el.load();                   // iPhone and iPad load little more than the size without it (clip_review.html)
    if (!s.failed) return;
    s.failed = false;                                 // new address given: wait for it to load or fail (with preload="none", for a tap)
    later(s);                                         // only a file that fails with a NEW address is tried less often
    if (s.resume && s.resume.playing && el.tagName === 'VIDEO') { const p = el.play(); if (p && p.catch) p.catch(() => {}); }   // now: with preload="none" nothing loads until play()
  }

  const ours = el => !!el && !!el.dataset && !!el.dataset.media && el.tagName !== 'A' && current(el, of(el));   // not a late event of an old address

  function failed(el) {
    if (!ours(el)) return;
    const s = of(el), r = s.resume || (s.resume = { at: 0, playing: false });
    if (s.okAt && Date.now() - s.okAt >= EVERY) { s.tries = 0; s.next = 0; }   // it worked for a while, so the link has expired: try at once. Loading alone is not enough
    s.okAt = 0;
    r.at = el.currentTime || r.at; r.playing = el.paused === false || r.playing;
    s.failed = true;
    if (Date.now() >= s.next) apply(el, true);
  }

  function loaded(el) {
    if (!ours(el)) return;
    const s = of(el), r = s.resume;
    if (el.tagName === 'IMG') el.style.visibility = '';   // the page hides a photo that did not load
    if (s.failed) { s.failed = false; s.turn++; }     // it recovered by itself: the answer on its way is not needed
    s.resume = null; s.okAt = Date.now();
    if (r && r.at) el.currentTime = r.at;
  }

  function paused(el) {                               // the user paused while waiting: it must not start again by itself
    if (ours(el) && of(el).resume && el.paused) of(el).resume.playing = false;
  }

  function check() {
    if (document.visibilityState === 'hidden') return;
    document.querySelectorAll('[data-media]').forEach(el => {
      const s = of(el);
      if (s.path === el.dataset.media && Date.now() < s.next) return;
      if (el.tagName === 'A') apply(el, true);
      else if (!el.getAttribute(attr(el))) apply(el);
      else if (s.failed && current(el, s)) apply(el, true);
    });
  }

  // an element that was only moved keeps its file
  const added = el => { if (!current(el, of(el))) apply(el); };

  function start() {
    new MutationObserver(list => list.forEach(m => {
      if (m.type === 'attributes') {                  // the page chose a file: one already shown (also with another in between) may have been reworked, so no old address, stored link or browser copy
        const s = of(m.target);
        if (s.path) links.delete(m.target.dataset.media);
        reset(m.target, s); apply(m.target);
        return;
      }
      m.addedNodes.forEach(n => {
        if (!n.querySelectorAll) return;
        if (n.matches('[data-media]')) added(n);
        n.querySelectorAll('[data-media]').forEach(added);
      });
    })).observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-media'] });
    // these events do not bubble: they are caught on the way down
    document.addEventListener('error', e => failed(e.target), true);
    document.addEventListener('loadedmetadata', e => loaded(e.target), true);
    document.addEventListener('load', e => loaded(e.target), true);
    document.addEventListener('pause', e => paused(e.target), true);
    document.addEventListener('visibilitychange', check);
    window.addEventListener('pageshow', check);
    setInterval(check, EVERY);
    check();
  }
  start();
})();
