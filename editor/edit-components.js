/* Component definitions stay separate from each instance's overrides. */
(function (root) {
  "use strict";
  const E = root.WovenEdit;
  const REF = "data-woven-component";
  const KEY = "data-woven-part";
  // A document design system's paste snippets (design-systems/<id>/paste/,
  // editor/tools/ds/ds_paste.py). An instance of one carries the same stamp an
  // agent's <ds-paste> expansion does, so `ds_paste.py check` and `update`
  // cover what a person inserts.
  const PASTE = "data-ds-paste";
  const FILL = "data-ds-fill";
  function walk(el) { return [el, ...el.querySelectorAll("*")]; }
  function definition(id, name, html, extra = {}) {
    const t = document.createElement("template"); t.innerHTML = html;
    if (t.content.children.length !== 1) throw new Error("A component needs one root element. Wrap the selection in a frame first.");
    const el = E.cleanClone(t.content.firstElementChild);
    const used = new Set();
    walk(el).forEach((n, i) => {
      let key = n.getAttribute(KEY) || "part-" + i;
      while (used.has(key)) key += '-part';
      used.add(key); n.setAttribute(KEY, key);
      for (const a of [E.ID, REF, "data-woven-instance", "data-woven-overrides", "data-woven-definition", "data-th-ins", "data-th-rep", "data-th-clone-of", PASTE, FILL]) n.removeAttribute(a);
    });
    return { ...extra, id, name, html: el.outerHTML };
  }
  // ds_paste.py resolves a snippet's relative URLs from the DS folder and
  // writes them relative to the page; same rule, same output.
  const FIXED_URL = /^(?:[a-z][a-z0-9+.\-]*:|\/|#|\?|\{|\$)/i;
  function pageRelative(doc, dsId) {
    let page;
    try { page = new URL(doc.baseURI); } catch { return u => u; }
    if (!/^(https?|file):$/.test(page.protocol)) return u => u;
    const segments = path => {
      const out = [];
      for (const s of path) { if (s === '..') out.pop(); else if (s && s !== '.') out.push(s); }
      return out;
    };
    const from = segments(page.pathname.split('/').slice(0, -1).map(s => { try { return decodeURIComponent(s); } catch { return s; } }));
    return u => {
      if (!u || FIXED_URL.test(u.trim())) return u;
      const to = segments(['design-systems', dsId, ...u.split('/')]);
      let i = 0;
      while (i < from.length && i < to.length && from[i] === to[i]) i++;
      return [...from.slice(i).map(() => '..'), ...to.slice(i)].join('/') || '.';
    };
  }
  function rewriteUrls(el, url) {
    for (const n of walk(el)) {
      for (const a of ['src', 'href', 'poster']) if (n.hasAttribute(a)) n.setAttribute(a, url(n.getAttribute(a)));
      const srcset = n.getAttribute('srcset');
      if (srcset) n.setAttribute('srcset', srcset.split(',').filter(p => p.trim()).map(p => { const [u, ...rest] = p.trim().split(/\s+/); return [url(u), ...rest].join(' '); }).join(', '));
      const style = n.getAttribute('style');
      if (style) n.setAttribute('style', style.replace(/url\(\s*(['"]?)([^'")]+)\1\s*\)/g, (m, q, u) => 'url(' + q + url(u) + q + ')'));
    }
  }
  function instance(def, doc = document) {
    const t = doc.createElement("template"); t.innerHTML = def.expanded || def.html;
    const el = E.cleanClone(t.content.firstElementChild, true);
    // A component-DS block is linked by its <ds-*> tag (blockSource), not by
    // instance stamps: the DS runtime re-renders it from the library on load.
    if (def.block) return el;
    el.setAttribute(REF, def.id);
    el.setAttribute("data-woven-instance", E.uid());
    el.setAttribute("data-woven-definition", JSON.stringify(def));
    el.setAttribute("data-woven-overrides", "{}");
    if (def.paste) { rewriteUrls(el, pageRelative(doc, def.dsId)); el.setAttribute(PASTE, def.paste); }
    return el;
  }
  function owner(el) { return el?.closest?.("[" + REF + "]"); }
  // Which library component a hand-written element copies. Most pages are
  // built from a document DS's classes and carry no instance stamp, so the
  // editor reads the DS's paste snippets (one small file) and matches the way
  // ds_paste.py's `closest` does: by the family's base classes, best overlap
  // of the root's classes. Kept per DS id; a page with no snippets matches
  // nothing and only stamped instances count as components.
  const families = new Map();   // dsId -> Map(base class -> [{ ref, name, family, title, classes }])
  const priming = new Map();    // dsId -> Promise
  const docDs = new WeakMap();
  const plain = el => [...(el.classList || [])].filter(c => !/^(th-|zoom-)/.test(c));
  function learn(dsId, data) {
    const roots = new Map();
    const t = document.createElement("template");
    for (const family of data?.families || []) {
      const vocab = new Set([...String(family.vocabulary || "").matchAll(/\.([a-zA-Z][\w-]*)(?!\*)\b(?![\w-])/g)].map(m => m[1]));
      for (const s of family.snippets || []) {
        t.innerHTML = s.html || "";
        const classes = t.content.children.length === 1 ? plain(t.content.firstElementChild) : [];
        for (const c of vocab.size ? classes.filter(k => vocab.has(k)) : classes.slice(0, 1)) {
          if (!roots.has(c)) roots.set(c, []);
          roots.get(c).push({ ref: s.id, name: s.name, family: family.id, title: family.title || family.id, classes: new Set(classes) });
        }
      }
    }
    families.set(dsId, roots);
    return roots;
  }
  function prime(doc, apiUrl = href => href) {
    let dsId;
    try { dsId = dsIdFor(doc); } catch {}
    if (!dsId) return Promise.resolve(null);
    docDs.set(doc, dsId);
    if (!priming.has(dsId)) {
      priming.set(dsId, fetch(apiUrl("/design-systems/" + encodeURIComponent(dsId) + "/paste/snippets.json"), { cache: "no-store" })
        .then(r => r.ok ? r.json() : null).then(data => learn(dsId, data))
        .catch(() => { priming.delete(dsId); return null; }));
    }
    return priming.get(dsId);
  }
  function match(el) {
    const roots = el?.classList?.length ? families.get(docDs.get(el.ownerDocument)) : null;
    if (!roots) return null;
    const cls = plain(el);
    let best = null;
    for (const c of cls) for (const row of roots.get(c) || []) {
      const shared = cls.filter(k => row.classes.has(k)).length, apart = row.classes.size + cls.length - 2 * shared;
      if (!best || shared > best.shared || (shared === best.shared && apart < best.apart)) best = { shared, apart, row };
    }
    return best ? best.row : null;
  }
  // A component for the editor's purposes: a linked instance, a pasted
  // snippet, a component-DS block (anywhere inside one), or a match above.
  function isComponent(el) { return !!(el?.closest?.("[" + REF + "],[" + PASTE + "],[data-ds]") || match(el)); }
  // The hover outline's colour, as editor chrome: a style element the engine
  // strips, never a class or attribute on the page's own elements.
  const TINT = "html .th-pick-hover:not(.th-pick-selected){outline-color:#9747ff!important}";
  function tint(doc, el) {
    const on = !!el && isComponent(el);
    let style = doc.querySelector('style[data-th-pick-style="tint"]');
    if (!style) {
      if (!on) return;
      style = doc.createElement("style"); style.setAttribute("data-th-pick-style", "tint"); doc.head.appendChild(style);
    }
    const text = on ? TINT : "";
    if (style.textContent !== text) style.textContent = text;
  }
  function overrides(el) { try { return JSON.parse(el.getAttribute("data-woven-overrides") || "{}"); } catch { return {}; } }
  function capture(el, type, value, prop) {
    const host = owner(el); if (!host) return;
    const key = el.getAttribute(KEY); if (!key) return;
    const changes = overrides(host);
    changes[key] = { ...(changes[key] || {}) };
    if (type === "styles") changes[key].styles = { ...changes[key].styles, ...value };
    else changes[key][type] = value;
    if (type === 'text' && prop) changes[key].textProp = prop;
    host.setAttribute("data-woven-overrides", JSON.stringify(changes));
  }
  function refresh(el, def, reset = false) {
    const changes = reset ? {} : overrides(el);
    const next = instance(def, el.ownerDocument);
    next.setAttribute(E.ID, E.identify(el));
    next.setAttribute("data-woven-instance", el.getAttribute("data-woven-instance") || E.uid());
    for (const a of ["data-th-ins", "data-th-rep", "data-th-clone-of", "data-zoom-id"]) {
      if (el.hasAttribute(a)) next.setAttribute(a, el.getAttribute(a));
    }
    const oldParts = new Map(walk(el).map(n => [n.getAttribute(KEY), n]));
    const newParts = new Map(walk(next).map(n => [n.getAttribute(KEY), n]));
    const missing = Object.keys(changes).filter(k => !newParts.has(k));
    if (missing.length) throw new Error("This update removes overridden content. Keep the instance or detach it before updating.");
    for (const [key, node] of newParts) {
      const old = oldParts.get(key);
      if (old?.getAttribute(E.ID)) node.setAttribute(E.ID, old.getAttribute(E.ID));
      const change = changes[key]; if (!change) continue;
      if (change.text != null) {
        const prop = change.textProp;
        if (prop === 'value') { node.value = change.text; node.setAttribute('value', change.text); if (node.tagName === 'TEXTAREA') node.textContent = change.text; }
        else if (prop === 'placeholder' || prop === 'alt') node.setAttribute(prop, change.text);
        else if (prop === 'option') { const option = node.options?.[node.selectedIndex >= 0 ? node.selectedIndex : 0]; if (option) option.textContent = change.text; }
        else node.textContent = change.text;
      }
      for (const [prop, value] of Object.entries(change.styles || {})) {
        if (value == null) node.style.removeProperty(prop); else node.style.setProperty(prop, value);
      }
    }
    next.setAttribute("data-woven-overrides", JSON.stringify(changes));
    el.replaceWith(next);
    return next;
  }
  function detach(el) {
    // A detached copy is no longer the snippet's code: drop its paste stamp
    // and fill markers too (nested instances inside a fill keep theirs).
    if (el.hasAttribute(PASTE)) walk(el).filter(n => n.hasAttribute(FILL) && n.closest('[' + PASTE + ']') === el).forEach(n => n.removeAttribute(FILL));
    el.removeAttribute(PASTE);
    walk(el).forEach(n => { for (const a of [REF, KEY, "data-woven-instance", "data-woven-overrides", "data-woven-definition"]) n.removeAttribute(a); });
    return el;
  }
  function catalog(data) {
    const ds = data?.meta?.dsRef;
    const result = [];
    for (const p of data?.primitives || []) {
      for (const variant of p.variants || []) {
        const markup = p.htmlByVariant?.[variant]; if (!markup) continue;
        try { result.push(definition((ds?.id || "prototype") + ":" + p.name + "." + variant,
          p.name + " / " + variant, markup, { dsId: ds?.id, dsVersion: ds?.version, family: p.name, variant, source: p.from?.[variant] })); } catch {}
      }
    }
    return result;
  }
  function dsIdFor(doc, fallback) {
    const seen = new Set();
    const find = sheet => {
      if (!sheet || seen.has(sheet)) return;
      seen.add(sheet);
      const match = sheet.href?.match(/\/design-systems\/([^/]+)\//);
      if (match) return decodeURIComponent(match[1]);
      try { for (const rule of sheet.cssRules || []) { const id = find(rule.styleSheet); if (id) return id; } } catch {}
    };
    for (const sheet of doc.styleSheets) { const id = find(sheet); if (id) return id; }
    for (const link of doc.querySelectorAll('link[rel="stylesheet"]')) {
      const match = link.href.match(/\/design-systems\/([^/]+)\//); if (match) return decodeURIComponent(match[1]);
    }
    return typeof fallback === 'string' ? fallback : fallback?.id;
  }
  function galleryBase(dsId) {
    return new URL('/design-systems/' + encodeURIComponent(dsId) + '/gallery.html', /^https?:/.test(root.location.href) ? root.location.href : 'http://woven.local');
  }
  function portableFrom(base) {
    return raw => {
      if (!raw || /^(data:|#)/.test(raw)) return raw;
      const url = new URL(raw, base); return url.origin === base.origin ? url.pathname + url.search + url.hash : url.href;
    };
  }
  function galleryStylesheets(doc, dsId, portable) {
    return [...doc.querySelectorAll('link[rel="stylesheet"]')].map(n => portable(n.getAttribute('href'))).filter(href => href?.startsWith('/design-systems/' + encodeURIComponent(dsId) + '/'));
  }
  // paste/snippets.json is ds_paste.py's own reading of the gallery: the editor
  // offers exactly the specimens agents paste, stamped the same way. Snippet
  // URLs stay relative to the DS folder until an instance lands on a page.
  function catalogFromSnippets(data, dsId, mirror = {}, gallery = null) {
    const base = galleryBase(dsId);
    const stylesheets = gallery ? galleryStylesheets(gallery, dsId, portableFrom(base)) : [];
    const rows = [];
    for (const family of data?.families || []) {
      for (const s of family.snippets || []) {
        try { rows.push(definition(dsId + ':' + s.id, s.name, s.html, { dsId, dsVersion: mirror.version, family: family.id,
          variant: s.id.slice(family.id.length + 1), paste: s.id + '@' + s.hash, stylesheets, gallery: base.pathname })); } catch {}
      }
    }
    return rows;
  }
  function catalogFromGallery(doc, dsId, mirror = {}) {
    const base = galleryBase(dsId);
    const portable = portableFrom(base);
    const stylesheets = galleryStylesheets(doc, dsId, portable);
    const rows = catalog({ ...mirror, meta: { dsRef: { id: dsId, version: mirror.version } } });
    for (const row of rows) {
      try {
        const found = row.source?.selector && doc.querySelector(row.source.selector);
        if (found) Object.assign(row, definition(row.id, row.name, found.outerHTML, row));
      } catch {}
    }
    for (const section of doc.querySelectorAll('section[id]')) {
      const samples = [...section.querySelectorAll('.ds-sample')];
      samples.forEach((sample, i) => {
        const children = [...sample.children].filter(n => !n.matches('script,style,.ds-label,.ds-caption'));
        if (!children.length) return;
        const variant = sample.getAttribute('data-variant') || sample.id || String(i + 1);
        const id = dsId + ':' + section.id + '.' + variant;
        if (rows.some(r => r.id === id || r.html === children[0].outerHTML)) return;
        const markup = children.length === 1 ? children[0].outerHTML : '<div>' + children.map(n => n.outerHTML).join('') + '</div>';
        const title = section.querySelector('h2,h3')?.textContent.trim() || section.id;
        const label = sample.getAttribute('aria-label') || sample.querySelector('.ds-label,.ds-caption')?.textContent.trim() || variant;
        try { rows.push(definition(id, title + ' / ' + label, markup, { dsId, dsVersion: mirror.version, family: section.id, variant })); } catch {}
      });
    }
    // The bundled DS uses .comp sections with a class vocabulary in its bar.
    // Extract only outermost component roots, never gallery frames/headings or
    // the cells of a real component table. Explicit .ds-sample stays supported.
    for (const section of doc.querySelectorAll('section.comp[id]')) {
      if (section.querySelector('.ds-sample')) continue;
      const title = section.querySelector('.comp__bar h2,.comp__bar h3')?.textContent.trim() || section.id;
      const vocabulary = section.querySelector('.comp__bar > code')?.textContent || '';
      const classes = [...new Set([...vocabulary.matchAll(/\.([a-zA-Z][\w-]*)(\*)?/g)].map(m => m[1]))];
      if (!classes.length) continue;
      const matches = n => classes.some(c => [...n.classList].some(k => c.endsWith('-') ? k.startsWith(c) : k === c));
      const candidates = [...section.querySelectorAll('[class]')].filter(n => !n.closest('.comp__bar') && matches(n));
      const roots = candidates.filter(n => !candidates.some(p => p !== n && p.contains(n)));
      const used = new Set();
      for (const node of roots) {
        if (/^(TR|TD|TH|OPTION|OPTGROUP)$/.test(node.tagName)) continue;
        const cell = node.closest('table.matrix td');
        const rowLabel = cell?.parentElement.querySelector('th')?.textContent.trim();
        const columnLabel = cell && cell.closest('table').querySelectorAll('thead th')[cell.cellIndex]?.textContent.trim();
        const group = node.closest('.vgroup')?.querySelector('h5')?.textContent.trim();
        const signature = [...node.classList].filter(c => !c.startsWith('th-')).sort().join(' ');
        const label = [group, rowLabel, columnLabel, node.getAttribute('data-variant') || signature].filter(Boolean).join(' / ');
        const slug = label.toLowerCase().replace(/[^a-z0-9_-]+/g, '-').replace(/^-|-$/g, '') || 'default';
        let variant = slug, i = 2;
        while (used.has(variant)) variant = slug + '-' + i++;
        used.add(variant);
        try { rows.push(definition(dsId + ':' + section.id + '.' + variant, title + ' / ' + label, node.outerHTML, { dsId, dsVersion: mirror.version, family: section.id, variant })); } catch {}
      }
    }
    for (const row of rows) {
      row.stylesheets = stylesheets;
      row.gallery = base.pathname;
      const t = doc.createElement('template'); t.innerHTML = row.html;
      t.content.querySelectorAll('script').forEach(n => n.remove());
      for (const n of t.content.querySelectorAll('*')) {
        for (const attr of [...n.attributes]) if (/^on/i.test(attr.name)) n.removeAttribute(attr.name);
        for (const attr of ['src', 'href', 'poster']) if (n.hasAttribute(attr)) n.setAttribute(attr, portable(n.getAttribute(attr)));
      }
      row.html = t.innerHTML;
    }
    return rows;
  }
  // A component design system (meta.kind "component", tools/ds/build_ds.py)
  // places blocks as <ds-*> tags its runtime expands. Each gallery example is
  // one row: `html` is its <ds-*> source, `expanded` the markup the runtime
  // renders, which the script-free authoring copy and thumbnails show. A
  // hidden page running the DS runtime renders the rows and turns an inserted
  // copy back into source (blockSource), so saves write tags, never markup.
  const BLOCK_LAYERS = ['layout', 'atom', 'molecule', 'organism', 'pattern'];
  const blockRuntimes = new Map();
  function blockRuntime(dsId, apiUrl, version) {
    const cached = blockRuntimes.get(dsId);
    if (cached && cached.version === version && cached.frame.isConnected) return cached.ready;
    cached?.frame.remove();
    const frame = document.createElement('iframe');
    frame.setAttribute('aria-hidden', 'true'); frame.tabIndex = -1;
    frame.style.cssText = 'position:fixed;left:-20000px;width:10px;height:10px;visibility:hidden;pointer-events:none';
    const src = new URL(apiUrl('/design-systems/' + encodeURIComponent(dsId) + '/build/ds-runtime.js'), root.location.href);
    src.searchParams.set('v', version || Date.now());
    frame.srcdoc = '<!doctype html><html><head><meta charset="utf-8"><script src="' + src.href.replace(/&/g, '&amp;').replace(/"/g, '&quot;') + '"></script></head><body></body></html>';
    const entry = { version, frame };
    entry.ready = new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error('The design-system runtime did not load.')), 15000);
      frame.onload = () => {
        clearTimeout(timer);
        const win = frame.contentWindow;
        if (win?.DS?.html && win.DS.serialize) { entry.win = win; resolve(win); } else reject(new Error('The design-system runtime did not load.'));
      };
      document.body.append(frame);
    });
    entry.ready.catch(() => { if (blockRuntimes.get(dsId) === entry) blockRuntimes.delete(dsId); frame.remove(); });
    blockRuntimes.set(dsId, entry);
    return entry.ready;
  }
  function catalogFromBlocks(manifest, win, dsId) {
    const dir = '/design-systems/' + encodeURIComponent(dsId) + '/';
    const shared = { dsId, dsVersion: manifest.version, stylesheets: [dir + 'build/ds.css'], scripts: [dir + 'build/ds-runtime.js'], gallery: dir + 'gallery.html' };
    // Shells are whole pages, not something to place inside one.
    const blocks = Object.values(manifest.blocks || {}).filter(b => BLOCK_LAYERS.includes(b.layer))
      .sort((a, b) => BLOCK_LAYERS.indexOf(a.layer) - BLOCK_LAYERS.indexOf(b.layer) || a.name.localeCompare(b.name));
    const rows = [];
    for (const block of blocks) {
      const examples = (block.examples || []).filter(ex => ex && typeof ex === 'object');
      if (!examples.length && !Object.values(block.props || {}).some(p => p?.required)) examples.push({ title: 'Default' });
      const used = new Set();
      examples.forEach((ex, i) => {
        const title = String(ex.title || 'Example ' + (i + 1)).trim();
        const slug = title.toLowerCase().replace(/[^a-z0-9_-]+/g, '-').replace(/^-|-$/g, '') || String(i + 1);
        let variant = slug, n = 2;
        while (used.has(variant)) variant = slug + '-' + n++;
        used.add(variant);
        try {
          // Same call the gallery makes for this example.
          const props = { ...(ex.props || {}), ...(ex.attrs || {}) };
          const host = win.document.createElement('div');
          host.innerHTML = win.DS.html(block.name, props, ex.slots || {});
          const el = host.firstElementChild;
          if (!el || host.children.length !== 1 || el.getAttribute('data-ds') !== block.name) return;
          // DS.html leaves props over 2000 characters out of data-ds-props
          // (page JS passes them again); a placed tag has to carry them.
          const kept = JSON.parse(el.getAttribute('data-ds-props') || '{}');
          if (kept.$omitted) {
            for (const k of kept.$omitted) if (props[k] !== undefined) kept[k] = props[k];
            delete kept.$omitted; el.setAttribute('data-ds-props', JSON.stringify(kept));
          }
          // `group` because a block title can itself hold " / " ("Key / value").
          const group = block.title || block.name;
          rows.push({ ...shared, id: dsId + ':' + block.name + '/' + variant, name: group + ' / ' + title, group,
            html: win.DS.serialize(el), expanded: el.outerHTML, block: block.name, family: block.name, variant, layer: block.layer });
        } catch {}
      });
    }
    return rows;
  }
  // The <ds-*> source of an inserted block copy, from the DS runtime's own
  // serializer: the tag keeps the copy's editor identity (data-woven-id,
  // data-th-ins) and its slot content. Without that runtime, the row's
  // source plus the root's identity.
  function blockSource(node, def) {
    const runtime = blockRuntimes.get(def.dsId);
    const win = runtime?.frame.isConnected && runtime.version === def.dsVersion && runtime.win;
    if (win) return win.DS.serialize(win.document.importNode(node, true));
    const t = node.ownerDocument.createElement('template'); t.innerHTML = def.html;
    const tag = t.content.firstElementChild;
    for (const a of [E.ID, 'data-th-ins', 'data-th-rep', 'id']) if (node.hasAttribute(a)) tag.setAttribute(a, node.getAttribute(a));
    return tag.outerHTML;
  }
  async function loadBlockCatalog(dsId, apiUrl) {
    const response = await fetch(apiUrl('/design-systems/' + encodeURIComponent(dsId) + '/build/manifest.json'), { cache: 'no-store' });
    if (!response.ok) throw new Error('Design system "' + dsId + '" has no built blocks yet. Build it, then retry.');
    const manifest = await response.json();
    const rows = catalogFromBlocks(manifest, await blockRuntime(dsId, apiUrl, manifest.version), dsId);
    if (!rows.length) throw new Error('No blocks were found in design system "' + dsId + '". Open its gallery to check the block examples.');
    return rows;
  }
  async function loadCatalog(dsId, apiUrl) {
    const mirror = { ...(root['EDITOR_DS_' + dsId] || {}) };
    let kind;
    try {
      const response = await fetch(apiUrl('/design-systems/' + encodeURIComponent(dsId) + '/meta.json'), { cache: 'no-store' });
      if (response.ok) { const meta = await response.json(); if (meta.version) mirror.version = meta.version; kind = meta.kind; }
    } catch {}
    if (kind === 'component') return loadBlockCatalog(dsId, apiUrl);
    try {
      const dir = '/design-systems/' + encodeURIComponent(dsId) + '/';
      const [snippets, gallery] = await Promise.all(['paste/snippets.json', 'gallery.html'].map(async name => {
        const response = await fetch(apiUrl(dir + name), { cache: 'no-store' });
        if (!response.ok) throw new Error(name + ' ' + response.status);
        return name.endsWith('.json') ? response.json() : response.text();
      }));
      const rows = catalogFromSnippets(snippets, dsId, mirror, new DOMParser().parseFromString(gallery, 'text/html'));
      if (rows.length) return rows;
    } catch {}
    // No paste/ yet (a component DS, or a document DS no agent has built
    // snippets for): read the gallery's specimens directly, unstamped.
    const frame = document.createElement('iframe');
    frame.setAttribute('aria-hidden', 'true'); frame.tabIndex = -1;
    frame.style.cssText = 'position:fixed;left:-20000px;width:1440px;height:900px;visibility:hidden;pointer-events:none';
    const url = new URL(apiUrl('/design-systems/' + encodeURIComponent(dsId) + '/gallery.html'), root.location.href);
    url.searchParams.set('woven-library-refresh', Date.now()); frame.src = url.href;
    try {
      await new Promise((resolve, reject) => {
        const timer = setTimeout(() => reject(new Error('The design-system gallery did not load.')), 8000);
        frame.onload = () => { clearTimeout(timer); resolve(); };
        frame.onerror = () => { clearTimeout(timer); reject(new Error('Cannot load the design-system gallery.')); };
        document.body.append(frame);
      });
      // Gallery React mounts and font layout can finish just after load.
      let result = [];
      for (let i = 0; i < 10; i++) {
        result = catalogFromGallery(frame.contentDocument, dsId, mirror);
        if (result.length) return result;
        await new Promise(resolve => setTimeout(resolve, 100));
      }
      throw new Error('No components were found in design system "' + dsId + '". Open its gallery to check the component samples.');
    } finally { frame.remove(); }
  }
  function ensureStyles(def, doc, apiUrl = href => href, apply = true) {
    const existing = dsIdFor(doc);
    if (def.dsId && existing && existing !== def.dsId) throw new Error('This page uses design system "' + existing + '". Insert a component from that system.');
    const ops = [];
    for (const path of def.stylesheets || []) {
      const href = apiUrl(path);
      const absolute = new URL(href, doc.baseURI).href;
      if ([...doc.querySelectorAll('link[rel="stylesheet"]')].some(n => n.href === absolute || new URL(n.href).pathname === new URL(absolute).pathname)) continue;
      if (apply) { const link = doc.createElement('link'); link.rel = 'stylesheet'; link.href = href; doc.head.append(link); }
      ops.push({ type: 'stylesheet', href });
    }
    // The authoring copy runs no scripts and keeps none, so a runtime counts
    // as loaded when the page source or an earlier edit in this session has it.
    const state = E.state?.(doc);
    const known = (state?.baseSource || '') + JSON.stringify(state?.history?.slice(0, state.cursor + 1).map(e => e.op) || []);
    for (const path of def.scripts || []) {
      const src = apiUrl(path);
      const pathname = new URL(src, doc.baseURI).pathname;
      if ([...doc.scripts].some(n => n.src && new URL(n.src).pathname === pathname) || known.includes(path.replace(/^\//, ''))) continue;
      ops.push({ type: 'script', src });
    }
    return ops;
  }
  // Standalone runtime embedded in saved pages. No editor or model dependency.
  function runtime(document) {
    const uid = () => 'w' + (globalThis.crypto?.randomUUID?.() || Date.now().toString(36) + Math.random().toString(36).slice(2));
    const library = document.querySelector('script[data-woven-library]');
    if (!library) return;
    let definitions; try { definitions = JSON.parse(library.textContent).definitions || []; } catch { return; }
    const byId = new Map(definitions.map(d => [d.id, d]));
    function apply() {
      for (const el of document.querySelectorAll('[data-woven-component]')) {
        const def = byId.get(el.getAttribute('data-woven-component'));
        if (!def || el.getAttribute('data-woven-definition') === JSON.stringify(def)) continue;
        let changes; try { changes = JSON.parse(el.getAttribute('data-woven-overrides') || '{}'); } catch { continue; }
        const t = document.createElement('template'); t.innerHTML = def.html;
        const next = t.content.firstElementChild; if (!next) continue;
        const nodes = [next, ...next.querySelectorAll('*')];
        const ids = new Map();
        for (const node of nodes) {
          if (node.id) { const id = uid(); ids.set(node.id, id); node.id = id; }
          node.setAttribute('data-woven-id', uid());
        }
        for (const node of nodes) {
          for (const attr of ['for', 'aria-labelledby', 'aria-describedby', 'aria-controls', 'aria-owns', 'headers', 'list', 'form']) {
            if (node.hasAttribute(attr)) node.setAttribute(attr, node.getAttribute(attr).split(/\s+/).map(id => ids.get(id) || id).join(' '));
          }
          for (const attr of ['href', 'xlink:href']) {
            const v = node.getAttribute(attr); if (v?.startsWith('#') && ids.has(v.slice(1))) node.setAttribute(attr, '#' + ids.get(v.slice(1)));
          }
          for (const attr of [...node.attributes]) if (attr.value.includes('url(#')) node.setAttribute(attr.name, attr.value.replace(/url\(#([^)]*)\)/g, (m, id) => 'url(#' + (ids.get(id) || id) + ')'));
        }
        const parts = new Map(nodes.map(n => [n.getAttribute('data-woven-part'), n]));
        if (Object.keys(changes).some(k => !parts.has(k))) { el.setAttribute('data-woven-component-conflict', 'Updated definition removes overridden content'); continue; }
        const old = new Map([el, ...el.querySelectorAll('*')].map(n => [n.getAttribute('data-woven-part'), n]));
        for (const [key, node] of parts) {
          const previous = old.get(key);
          if (previous?.hasAttribute('data-woven-id')) node.setAttribute('data-woven-id', previous.getAttribute('data-woven-id'));
          const change = changes[key]; if (!change) continue;
          if (change.text != null) {
            const prop = change.textProp;
            if (prop === 'value') { node.value = change.text; node.setAttribute('value', change.text); if (node.tagName === 'TEXTAREA') node.textContent = change.text; }
            else if (prop === 'placeholder' || prop === 'alt') node.setAttribute(prop, change.text);
            else if (prop === 'option') { const option = node.options?.[node.selectedIndex >= 0 ? node.selectedIndex : 0]; if (option) option.textContent = change.text; }
            else node.textContent = change.text;
          }
          for (const [prop, value] of Object.entries(change.styles || {})) {
            if (value == null) node.style.removeProperty(prop); else node.style.setProperty(prop, value);
          }
        }
        for (const a of ['data-woven-component', 'data-woven-id', 'data-woven-instance', 'data-woven-overrides', 'data-th-ins', 'data-th-rep', 'data-th-clone-of']) {
          if (el.hasAttribute(a)) next.setAttribute(a, el.getAttribute(a));
        }
        next.setAttribute('data-woven-definition', JSON.stringify(def)); el.replaceWith(next);
      }
    }
    let observer;
    const update = () => { apply(); observer?.takeRecords(); };
    observer = new MutationObserver(update);
    observer.observe(document.documentElement, { childList: true, subtree: true }); update();
  }
  root.WovenComponents = { REF, KEY, definition, instance, owner, prime, match, isComponent, tint, overrides, capture, refresh, detach, catalog, catalogFromSnippets, catalogFromGallery, catalogFromBlocks, blockSource, dsIdFor, loadCatalog, ensureStyles, runtime };
})(window);
