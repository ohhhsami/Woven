/* Frozen copies of prototype frames, kept across reloads.

   A frame at rest shows a script-free authoring copy of its pinned screen.
   Building that copy means loading the live page, replaying the pin's steps
   and waiting for the page to settle. This store keeps the built copy, with a
   stamp of every file the live page loaded, so the next mount shows the copy
   at once and the live page is loaded again only when one of those files has
   changed. Build-free; the host supplies project URLs. */
(function (root) {
  "use strict";
  const DB = "woven-frame-cache", VERSION = 1, SCHEMA = "v1";
  const MAX_ENTRIES = 120, MAX_BYTES = 8 * 1024 * 1024, MAX_DEPS = 240;
  let dbReady = null;
  function open() {
    if (dbReady) return dbReady;
    dbReady = new Promise((resolve) => {
      try {
        const req = root.indexedDB.open(DB, VERSION);
        req.onupgradeneeded = () => {
          const db = req.result;
          if (!db.objectStoreNames.contains("copies")) db.createObjectStore("copies");
          if (!db.objectStoreNames.contains("meta")) db.createObjectStore("meta");
        };
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => resolve(null);
        req.onblocked = () => resolve(null);
      } catch { resolve(null); }
    });
    return dbReady;
  }
  const done = (req) => new Promise((resolve) => {
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => resolve(undefined);
  });
  // One frame state: the project, the page address with the pin's steps and
  // scroll, and the viewport the page was laid out at.
  function key(project, pin, viewport) {
    return JSON.stringify([SCHEMA, project || "", pin || null, viewport || null]);
  }
  // Project files the live page loaded, as URL paths: the page itself and
  // every same-origin resource. Null when the list cannot be trusted (the
  // browser's resource buffer filled up), so the copy is not kept.
  function deps(win) {
    try {
      const origin = win.location.origin;
      const out = new Set();
      const add = (href) => {
        const url = new URL(href, win.location.href);
        if (url.origin !== origin || url.pathname.startsWith("/__")) return;
        out.add(decodeURIComponent(url.pathname));
      };
      out.add("@components");   // the project library the daemon writes into every page
      add(win.location.href);
      const entries = win.performance.getEntriesByType("resource");
      if (entries.length >= MAX_DEPS) return null;
      for (const e of entries) { try { add(e.name); } catch {} }
      return [...out];
    } catch { return null; }
  }
  // Stamps (modified time and size) of URL paths, from the daemon. Calls made
  // in the same moment share one request, so a canvas of frames asks once.
  // Null when the daemon cannot answer: nothing is then read or kept.
  let batch = null, off = false;
  const recent = new Map();   // path -> { at, stamp }
  function stamps(paths, apiUrl) {
    if (off) return Promise.resolve(null);
    const now = Date.now();
    const want = paths.filter(p => !(recent.has(p) && now - recent.get(p).at < 1500));
    const read = () => { const out = {}; for (const p of paths) out[p] = recent.has(p) ? recent.get(p).stamp : null; return out; };
    if (!want.length) return Promise.resolve(read());
    if (!batch) {
      const mine = batch = { paths: new Set(), promise: null };
      mine.promise = new Promise(resolve => setTimeout(resolve, 15)).then(() => {
        batch = null;
        return fetch(apiUrl("/__fs_stamps"), {
          method: "POST", headers: { "Content-Type": "application/json" }, cache: "no-store",
          body: JSON.stringify({ paths: [...mine.paths] }),
        }).then(r => r.ok ? r.json() : null).then(data => {
          if (!data || !data.stamps) { off = true; return false; }
          const at = Date.now();
          for (const p of mine.paths) recent.set(p, { at, stamp: data.stamps[p] == null ? null : String(data.stamps[p]) });
          return true;
        }, () => false);
      });
    }
    for (const p of want) batch.paths.add(p);
    return batch.promise.then(ok => ok ? read() : null);
  }
  // A changed file must be seen at once, not after the short memo runs out.
  function touched(paths) {
    for (const p of paths || []) recent.delete("/" + String(p).replace(/^\/+/, ""));
  }
  // The copy for `k` if every file it was built from is unchanged.
  async function get(k, apiUrl) {
    const db = await open();
    if (!db) return null;
    let meta;
    try { meta = await done(db.transaction("meta").objectStore("meta").get(k)); } catch { return null; }
    if (!meta || !meta.deps) return null;
    const paths = Object.keys(meta.deps);
    const now = await stamps(paths, apiUrl);
    if (!now) return null;
    if (paths.some(p => now[p] !== meta.deps[p])) { drop(k); return null; }
    let copy;
    try { copy = await done(db.transaction("copies").objectStore("copies").get(k)); } catch { return null; }
    if (!copy || typeof copy.html !== "string") return null;
    try { db.transaction("meta", "readwrite").objectStore("meta").put({ ...meta, at: Date.now() }, k); } catch {}
    return { html: copy.html, anims: copy.anims || [], deps: paths };
  }
  async function put(k, html, anims, paths, apiUrl) {
    if (!k || typeof html !== "string" || html.length > MAX_BYTES || !paths || !paths.length) return false;
    const db = await open();
    if (!db) return false;
    const now = await stamps(paths, apiUrl);
    if (!now) return false;
    const stamped = {};
    for (const p of paths) stamped[p] = now[p];
    try {
      const tx = db.transaction(["copies", "meta"], "readwrite");
      tx.objectStore("copies").put({ html, anims: anims || [] }, k);
      tx.objectStore("meta").put({ deps: stamped, at: Date.now(), bytes: html.length }, k);
      await new Promise(resolve => { tx.oncomplete = tx.onerror = tx.onabort = resolve; });
    } catch { return false; }
    prune(db);
    return true;
  }
  async function drop(k) {
    const db = await open();
    if (!db) return;
    try {
      const tx = db.transaction(["copies", "meta"], "readwrite");
      tx.objectStore("copies").delete(k); tx.objectStore("meta").delete(k);
    } catch {}
  }
  // Oldest copies go first once the store is over its size.
  async function prune(db) {
    try {
      const store = db.transaction("meta").objectStore("meta");
      const [keys, metas] = await Promise.all([done(store.getAllKeys()), done(store.getAll())]);
      if (!keys || keys.length <= MAX_ENTRIES) return;
      const old = keys.map((k, i) => ({ k, at: (metas[i] && metas[i].at) || 0 })).sort((a, b) => a.at - b.at).slice(0, keys.length - MAX_ENTRIES);
      const tx = db.transaction(["copies", "meta"], "readwrite");
      for (const { k } of old) { tx.objectStore("copies").delete(k); tx.objectStore("meta").delete(k); }
    } catch {}
  }
  // Registered at script load, so it runs before any frame reacts to the change.
  root.addEventListener?.("th:asset-refresh", (e) => touched(e && e.detail && e.detail.paths));
  root.WovenFrameCache = { key, deps, stamps, touched, get, put, drop, available: () => !!root.indexedDB && !off };
  if (typeof module !== "undefined") module.exports = root.WovenFrameCache;
})(typeof window !== "undefined" ? window : globalThis);
