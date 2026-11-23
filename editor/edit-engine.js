/* Shared, build-free editing primitives. The host supplies UI and project URLs. */
(function (root) {
  "use strict";
  const ID = "data-woven-id";
  const docs = new WeakMap();
  const sessions = new Map();
  let clipboard = null;
  const draftKey = key => 'woven.edit.v1:' + encodeURIComponent(key);
  function remember(state) {
    if (state.retired) return;
    try {
      if (!state.dirty) { root.localStorage?.removeItem(draftKey(state.key)); return; }
      if (!state.source) return;
      const ops = state.history.slice(0, state.cursor + 1).map(e => e.op);
      root.localStorage?.setItem(draftKey(state.key), JSON.stringify({
        schemaVersion: 1, path: state.path, source: state.source, baseSource: state.baseSource,
        version: state.version, snapshot: state.snapshot, savedSnapshot: state.savedSnapshot,
        before: state.history[0]?.before || state.snapshot, ops,
      }));
      state.recoveryError = null;
    } catch { state.recoveryError = 'Browser draft storage is full. Save or download your edits before closing the app.'; }
  }
  const uid = () => "w" + (root.crypto?.randomUUID?.() || Date.now().toString(36) + Math.random().toString(36).slice(2));
  const selector = id => '[' + ID + '="' + String(id).replace(/["\\]/g, "\\$&") + '"]';
  function identify(el) {
    if (!el?.getAttribute) return null;
    if (!el.getAttribute(ID)) el.setAttribute(ID, uid());
    return el.getAttribute(ID);
  }
  function isTextInput(el) {
    return !!el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || !!el.closest?.('[contenteditable="true"]'));
  }
  function stripChrome(clone) {
    clone.querySelectorAll('[data-th-pick-style], [data-zoom-injected], .th-inspect-overlay').forEach(n => n.remove());
    [clone, ...clone.querySelectorAll('*')].forEach(n => {
      n.classList?.remove('th-pick-hover', 'th-pick-selected', 'th-pick-mode');
      n.removeAttribute('contenteditable'); n.removeAttribute('spellcheck');
    });
    return clone;
  }
  function serialize(doc) {
    return '<!doctype html>\n' + stripChrome(doc.documentElement.cloneNode(true)).outerHTML;
  }
  // The markup does not carry everything a running page shows: typed values,
  // ticked boxes, scroll offsets, modal dialogs, shadow trees, rules added
  // through the CSSOM, and how far each animation has run. capture() writes
  // all of that into the copy, so the script-free authoring page is the screen
  // the user reached and not the page as it first loaded.
  const STATE_ATTRS = ['data-woven-scroll', 'data-woven-modal', 'data-woven-popover'];
  function sheetText(sheet) {
    try { return Array.from(sheet.cssRules).map(r => r.cssText).join('\n'); } catch { return ''; }
  }
  function bakePair(doc, live, copy, animated) {
    const tag = live.tagName;
    if (tag === 'INPUT') {
      const type = (live.getAttribute('type') || 'text').toLowerCase();
      if (type === 'checkbox' || type === 'radio') copy.toggleAttribute('checked', live.checked);
      else if (type !== 'file' && type !== 'password' && live.value !== (live.getAttribute('value') || '')) copy.setAttribute('value', live.value);
    } else if (tag === 'TEXTAREA') copy.textContent = live.value;
    else if (tag === 'OPTION') copy.toggleAttribute('selected', live.selected);
    else if (tag === 'DIALOG') { try { if (live.open && live.matches(':modal')) copy.setAttribute('data-woven-modal', ''); } catch {} }
    else if (tag === 'STYLE') { if (live.sheet && !live.textContent.trim()) { const text = sheetText(live.sheet); if (text) copy.textContent = text; } }
    else if (tag === 'CANVAS') {
      try {
        const img = doc.createElement('img'); img.src = live.toDataURL(); img.width = live.width; img.height = live.height; img.alt = 'Canvas preview'; img.setAttribute('data-woven-canvas', '');
        for (const a of ['class', 'style', 'id']) if (live.hasAttribute(a)) img.setAttribute(a, live.getAttribute(a));
        copy.replaceWith(img); return;
      } catch {}
    }
    try { if (live.hasAttribute('popover') && live.matches(':popover-open')) copy.setAttribute('data-woven-popover', ''); } catch {}
    if (live.scrollTop || live.scrollLeft) copy.setAttribute('data-woven-scroll', live.scrollLeft + ',' + live.scrollTop);
    if (animated?.has(live)) copy.setAttribute('data-woven-anim', animated.get(live));
    const shadow = live.shadowRoot;
    if (shadow) {
      const holder = doc.createElement('div');
      for (const sheet of shadow.adoptedStyleSheets || []) { const st = doc.createElement('style'); st.textContent = sheetText(sheet); holder.append(st); }
      const first = holder.childNodes.length;
      for (const child of shadow.childNodes) holder.append(child.cloneNode(true));
      const liveAll = [...shadow.querySelectorAll('*')];
      const copyAll = [...holder.querySelectorAll('*')].slice(first);
      liveAll.forEach((n, i) => { if (copyAll[i]) bakePair(doc, n, copyAll[i], null); });
      const tpl = doc.createElement('template'); tpl.setAttribute('shadowrootmode', 'open'); tpl.innerHTML = holder.innerHTML;
      copy.prepend(tpl);
    }
  }
  function capture(doc) {
    const anims = [], animated = new Map();
    try {
      for (const a of doc.getAnimations()) {
        const target = a.effect?.target;
        if (!a.animationName || !target || target.getRootNode() !== doc) continue;
        if (!animated.has(target)) animated.set(target, animated.size);
        anims.push({ i: String(animated.get(target)), name: a.animationName, pseudo: a.effect.pseudoElement || '', time: a.currentTime });
      }
    } catch {}
    const copy = doc.documentElement.cloneNode(true);
    const liveAll = [doc.documentElement, ...doc.documentElement.querySelectorAll('*')];
    const copyAll = [copy, ...copy.querySelectorAll('*')];
    liveAll.forEach((n, i) => { if (copyAll[i]) bakePair(doc, n, copyAll[i], animated); });
    for (const sheet of doc.adoptedStyleSheets || []) {
      const st = doc.createElement('style'); st.setAttribute('data-woven-adopted', ''); st.textContent = sheetText(sheet);
      copy.querySelector('head')?.append(st);
    }
    return { html: '<!doctype html>\n' + stripChrome(copy).outerHTML, anims };
  }
  // Second half of capture(), run on the loaded authoring page. `anims` is
  // null for a page that was not captured live (a recovered draft, a seed from
  // another view): its finite animations go to their end state, because a
  // paused entrance animation would hold its first frame (often invisible).
  function hydrate(doc, anims, first) {
    doc.querySelectorAll('[data-woven-modal]').forEach(el => { try { el.removeAttribute('open'); el.showModal(); } catch {} });
    doc.querySelectorAll('[data-woven-popover]').forEach(el => { try { el.showPopover(); } catch {} });
    doc.querySelectorAll('[data-woven-scroll]').forEach(el => {
      const isRoot = el === doc.documentElement || el === doc.body;
      if (isRoot && !first) return;
      const [x, y] = el.getAttribute('data-woven-scroll').split(',').map(Number);
      el.scrollLeft = x || 0; el.scrollTop = y || 0;
      if (isRoot) el.removeAttribute('data-woven-scroll');
    });
    // A repaint (undo, another view's edit) makes new elements, and their
    // animations start again, paused on the first frame. With no recorded
    // clocks they all go to their end state.
    const times = new Map((first && anims || []).map(a => [a.i + '|' + a.name + '|' + a.pseudo, a.time]));
    const index = new Map();
    doc.querySelectorAll('[data-woven-anim]').forEach(el => { index.set(el, el.getAttribute('data-woven-anim')); el.removeAttribute('data-woven-anim'); });
    try {
      for (const a of doc.getAnimations()) {
        if (!a.animationName) continue;
        const key = index.get(a.effect?.target) + '|' + a.animationName + '|' + (a.effect?.pseudoElement || '');
        try { if (times.has(key)) a.currentTime = times.get(key); else a.finish(); } catch {}
      }
    } catch {}
  }
  // Where the page really is. An authoring copy reports about:srcdoc, so the
  // address it was taken from rides on a marker.
  function liveUrl(frame) {
    try {
      const doc = frame.contentDocument;
      const marked = doc?.querySelector('meta[name="woven-authoring-url"]')?.content;
      const url = marked ? new URL(marked, root.location.href) : (doc && doc.location.href !== 'about:blank' && doc.location.protocol !== 'about:' ? new URL(doc.location.href) : null);
      return url ? { pathname: url.pathname, search: url.search, hash: url.hash } : null;
    } catch { return null; }
  }
  function restore(doc, html) {
    const parsed = new doc.defaultView.DOMParser().parseFromString(html, 'text/html');
    const chrome = [...doc.querySelectorAll('[data-th-pick-style], [data-zoom-injected]')];
    const picking = doc.body?.classList.contains('th-pick-mode');
    for (const attr of Array.from(doc.documentElement.attributes)) doc.documentElement.removeAttribute(attr.name);
    for (const attr of Array.from(parsed.documentElement.attributes)) doc.documentElement.setAttribute(attr.name, attr.value);
    doc.head.replaceWith(doc.importNode(parsed.head, true));
    doc.body.replaceWith(doc.importNode(parsed.body, true));
    chrome.forEach(node => doc.head.append(node));
    if (picking) doc.body.classList.add('th-pick-mode');
    if (doc.querySelector('meta[name="woven-authoring"]')) hydrate(doc, null, false);
  }
  function sourcePath(frame) {
    try {
      const marked = frame.contentDocument?.querySelector('meta[name="woven-authoring"]')?.content;
      if (marked) return marked;
      const path = new URL(frame.contentWindow.location.href).pathname.replace(/^\//, '');
      if (path.startsWith('source/')) return path.endsWith('/') ? path + 'index.html' : path;
      const fallback = new URL(frame.getAttribute('src'), root.location.href).pathname.replace(/^\//, '');
      return fallback.startsWith('source/') ? fallback : null;
    } catch { return null; }
  }
  // Makes a parsed page a still picture of itself: no scripts, no handlers,
  // no refresh, animations and transitions held.
  function inert(parsed, baseURI) {
    parsed.querySelectorAll('script:not([type="application/json"]), meta[http-equiv="refresh"]').forEach(n => n.remove());
    parsed.querySelectorAll('*').forEach(n => {
      for (const a of Array.from(n.attributes)) if (/^on/i.test(a.name)) n.removeAttribute(a.name);
    });
    if (!parsed.querySelector('base')) {
      const base = parsed.createElement('base'); base.href = baseURI; parsed.head.prepend(base);
    }
    const policy = parsed.createElement('meta'); policy.httpEquiv = 'Content-Security-Policy'; policy.content = "script-src 'none'";
    parsed.head.prepend(policy);
    const freeze = parsed.createElement('style'); freeze.setAttribute('data-woven-authoring-style', '');
    freeze.textContent = '*{animation-play-state:paused!important;transition:none!important}'; parsed.head.append(freeze);
  }
  // A still picture of what the frame shows now, as a second iframe the caller
  // lays over the frame while the frame loads something else. It is not an
  // authoring copy (no marker, no edit session). `ready` resolves true once
  // the picture has drawn, false if it did not load in time.
  function ghost(frame) {
    let doc = null;
    try { doc = frame.contentDocument; } catch {}
    if (!doc?.body || doc.location.href === 'about:blank') return null;
    const taken = capture(doc);
    const parsed = new doc.defaultView.DOMParser().parseFromString(taken.html, 'text/html');
    inert(parsed, doc.baseURI);
    parsed.querySelectorAll('meta[name="woven-authoring"], meta[name="woven-authoring-url"]').forEach(n => n.remove());
    const el = root.document.createElement('iframe');
    el.setAttribute('aria-hidden', 'true'); el.tabIndex = -1;
    const ready = new Promise(resolve => {
      const timer = setTimeout(() => resolve(false), 3000);   // a heavy page on a busy canvas draws slowly
      el.addEventListener('load', () => {
        clearTimeout(timer);
        try { hydrate(el.contentDocument, taken.anims, true); } catch {}
        resolve(true);
      }, { once: true });
    });
    el.setAttribute('srcdoc', '<!doctype html>' + parsed.documentElement.outerHTML);
    return { el, ready };
  }
  // `seed` (optional): serialized HTML of another live view of the same page,
  // so the authoring copy starts from the state the user was looking at.
  function isolate(frame, path, apiUrl, seed) {
    const doc = frame.contentDocument;
    if (!doc?.body || !path || doc.location.href === 'about:blank') return false;
    if (doc.querySelector('meta[name="woven-authoring"]')) { bind(doc, path, apiUrl); return false; }
    const state = bind(doc, path, apiUrl);
    if (!state.dirty) state.matchWarnings = doc.defaultView.__wovenEditConflicts || [];
    const taken = state.dirty || seed ? null : capture(doc);
    const parsed = new doc.defaultView.DOMParser().parseFromString(state.dirty ? state.snapshot : (seed || taken.html), 'text/html');
    inert(parsed, doc.baseURI);
    const marker = parsed.createElement('meta'); marker.name = 'woven-authoring'; marker.content = path;
    const address = parsed.createElement('meta'); address.name = 'woven-authoring-url';
    address.content = doc.location.pathname + doc.location.search + doc.location.hash;
    parsed.head.prepend(marker, address);
    const originalCanvases = [...doc.querySelectorAll('canvas')];
    [...parsed.querySelectorAll('canvas')].forEach((canvas, i) => {
      try { const img = parsed.createElement('img'); img.src = originalCanvases[i].toDataURL(); img.width = originalCanvases[i].width; img.height = originalCanvases[i].height; img.alt = 'Canvas preview'; canvas.replaceWith(img); } catch {}
    });
    frame.addEventListener('load', () => {
      const loaded = frame.contentDocument;
      if (loaded?.querySelector('meta[name="woven-authoring"]')) hydrate(loaded, taken && taken.anims, true);
    }, { once: true });
    // For the frame cache: a copy taken from the live page (not a draft, not
    // a seed) can be kept and shown again without loading the page.
    frame.__wovenCopy = taken ? { anims: taken.anims } : null;
    frame.setAttribute('srcdoc', '<!doctype html>' + parsed.documentElement.outerHTML);
    return true;
  }
  // An authoring copy put into a frame from the frame cache: finish it the
  // way isolate() finishes a fresh one.
  function revive(frame, anims) {
    try {
      const doc = frame.contentDocument;
      if (doc?.querySelector('meta[name="woven-authoring"]')) hydrate(doc, anims || null, true);
    } catch {}
  }
  // Unsaved edits of this page and view wait in browser storage.
  function hasDraft(path, apiUrl, view) {
    try { return !!root.localStorage?.getItem(draftKey(apiUrl('/' + path) + (view ? '#view=' + view : ''))); } catch { return false; }
  }
  function release(frame) {
    if (!frame.hasAttribute('srcdoc') || !frame.contentDocument?.querySelector('meta[name="woven-authoring"]')) return;
    const state = docs.get(frame.contentDocument);
    if (!state?.dirty) frame.removeAttribute('srcdoc');
  }
  function notify(state, doc) {
    if (state.retired) return;
    remember(state);
    for (const ref of state.documents) {
      const other = ref.deref();
      if (!other) { state.documents.delete(ref); continue; }
      if (other !== doc && other.defaultView?.frameElement?.isConnected && other.querySelector('meta[name="woven-authoring"]')) restore(other, state.snapshot);
    }
    root.dispatchEvent?.(new CustomEvent('woven:edit-session', { detail: { state, doc } }));
  }
  function cleanClone(el, fresh = false) {
    const clone = el.cloneNode(true);
    const nodes = [clone, ...clone.querySelectorAll("*")];
    // HTML IDs must be unique after paste. Preserve authored declarations
    // targeting those IDs before remapping them, including var() bindings.
    if (el.isConnected) {
      const originals = [el, ...el.querySelectorAll('*')];
      const ids = originals.filter(n => n.id).map(n => '#' + CSS.escape(n.id));
      const inline = nodes.map(n => n.getAttribute('style') || '');
      const visit = rules => {
        for (const rule of rules || []) {
          if (rule.media && !el.ownerDocument.defaultView.matchMedia(rule.conditionText).matches) continue;
          if (rule.selectorText && ids.some(id => rule.selectorText.includes(id))) {
            originals.forEach((original, i) => {
              try {
                if (original.matches(rule.selectorText)) nodes[i].style.cssText += ';' + rule.style.cssText;
              } catch {}
            });
          }
          try { if (rule.cssRules) visit(rule.cssRules); } catch {}
        }
      };
      for (const sheet of el.ownerDocument.styleSheets) { try { visit(sheet.cssRules); } catch {} }
      nodes.forEach((n, i) => { if (inline[i]) n.style.cssText += ';' + inline[i]; });
    }
    const htmlIds = new Map();
    for (const n of nodes) {
      n.classList?.remove("th-pick-hover", "th-pick-selected", "th-pick-mode");
      for (const a of ["data-zoom-id", "contenteditable", "spellcheck", ...STATE_ATTRS]) n.removeAttribute(a);
      if (n.tagName === 'IFRAME' && n.getAttribute('srcdoc')?.includes('woven-authoring')) n.removeAttribute('srcdoc');
      if (!fresh) continue;
      n.setAttribute(ID, uid());
      for (const a of ["data-th-ins", "data-th-rep", "data-th-clone-of", "data-th-rkey-el", "data-th-rkey-sib"]) n.removeAttribute(a);
      if (n.hasAttribute("data-woven-instance")) n.setAttribute("data-woven-instance", uid());
      if (n.id) { const next = uid(); htmlIds.set(n.id, next); n.id = next; }
    }
    for (const n of nodes) {
      for (const a of ["for", "aria-labelledby", "aria-describedby", "aria-controls", "aria-owns", "headers", "list", "form"]) {
        if (n.hasAttribute(a)) n.setAttribute(a, n.getAttribute(a).split(/\s+/).map(v => htmlIds.get(v) || v).join(" "));
      }
      for (const a of ["href", "xlink:href"]) {
        const v = n.getAttribute(a);
        if (v?.startsWith("#") && htmlIds.has(v.slice(1))) n.setAttribute(a, "#" + htmlIds.get(v.slice(1)));
      }
      for (const a of Array.from(n.attributes || [])) {
        if (a.value.includes("url(#")) n.setAttribute(a.name, a.value.replace(/url\(#([^)]*)\)/g, (m, id) => "url(#" + (htmlIds.get(id) || id) + ")"));
      }
    }
    return clone;
  }
  function copy(el, extras = {}) {
    const clone = cleanClone(el);
    const base = el.ownerDocument.baseURI;
    const portable = raw => {
      if (!raw || /^(?:[a-z]+:|\/\/|#)/i.test(raw)) return raw;
      try {
        const url = new URL(raw, base), source = new URL(base);
        if (url.origin !== source.origin) return url.href;
        const project = source.searchParams.get('project');
        if (project && !url.searchParams.has('project')) url.searchParams.set('project', project);
        return url.pathname + url.search + url.hash;
      } catch { return raw; }
    };
    for (const node of [clone, ...clone.querySelectorAll('*')]) {
      for (const name of ['src', 'href', 'poster', 'data']) {
        const value = node.getAttribute(name); if (value) node.setAttribute(name, portable(value));
      }
      const srcset = node.getAttribute('srcset');
      if (srcset && !srcset.includes('data:')) node.setAttribute('srcset', srcset.split(',').map(part => {
        const bits = part.trim().split(/\s+/); bits[0] = portable(bits[0]); return bits.join(' ');
      }).join(', '));
    }
    clipboard = Object.freeze({ sourcePath: docs.get(el.ownerDocument)?.path, tagName: el.tagName.toLowerCase(), ...extras, type: "html-element", outerHTML: clone.outerHTML });
    return clipboard;
  }
  function setClipboard(value) { clipboard = value ? Object.freeze({ ...value }) : null; return clipboard; }
  function paste(target, value = clipboard, position = "after", selectorFor) {
    if (!target?.parentElement || !value?.outerHTML) throw new Error("Select a destination before pasting.");
    const doc = target.ownerDocument;
    const template = doc.createElement("template");
    template.innerHTML = value.outerHTML;
    const interactive = template.content.querySelector('button,a,input,select,textarea');
    const block = template.content.querySelector('div,section,article,main,p,h1,h2,form');
    const invalidParent = n => !!n && ((interactive && n.closest('button,a')) || (block && n.closest('p')));
    if (position === 'inside' && invalidParent(target)) throw new Error('This insertion would nest incompatible HTML elements. Choose before or after.');
    if (position !== 'inside') while (target.parentElement && invalidParent(target.parentElement)) target = target.parentElement;
    const anchor = selectorFor ? selectorFor(target) : null;
    const fragment = doc.createDocumentFragment();
    const key = uid();
    const nodes = Array.from(template.content.children).map(n => cleanClone(n, true));
    if (!nodes.length) throw new Error("The clipboard has no editable elements.");
    for (const node of nodes) { node.setAttribute("data-th-ins", key); fragment.append(node); }
    const html = nodes.map(n => n.outerHTML).join("");
    if (position === "inside") target.append(fragment);
    else if (position === "before") target.before(fragment);
    else target.after(fragment);
    return { nodes, key, html, target, anchor };
  }
  const cssName = name => name.replace(/[A-Z]/g, c => "-" + c.toLowerCase());
  const CSS_KEYS = new Set(("width height minWidth minHeight maxWidth maxHeight display position left top translate flexGrow flexShrink flexBasis flexDirection flexWrap gridTemplateColumns gridTemplateRows gap rowGap columnGap justifyContent alignItems justifySelf alignSelf background backgroundColor backgroundImage borderColor borderWidth borderStyle borderRadius padding paddingTop paddingRight paddingBottom paddingLeft margin marginLeft marginRight marginTop marginBottom color fontFamily fontSize fontWeight lineHeight letterSpacing textAlign boxShadow filter backdropFilter opacity overflow").split(" "));
  const COLOR_KEYS = /^(color|background|backgroundColor|borderColor)$/;
  const LENGTH_KEYS = /^(width|height|minWidth|minHeight|maxWidth|maxHeight|gap|rowGap|columnGap|borderWidth|borderRadius|padding\w*|margin\w*|fontSize|letterSpacing|left|top)$/;
  // Why a value the browser would silently drop is wrong, in the field's terms.
  function styleError(name, value) {
    const hint = COLOR_KEYS.test(name) ? "Use a hex like #1A73E8, rgb(), a color name or a variable."
      : LENGTH_KEYS.test(name) && /^-?\d*\.?\d+(\s+-?\d*\.?\d+)*$/.test(value.trim()) ? "Add a unit, such as px, rem or %."
      : LENGTH_KEYS.test(name) && /(^|\s)-\d/.test(value) && !/^margin|^left$|^top$|^letterSpacing$/.test(name) ? "This size cannot be negative."
      : /;|!important/.test(value) ? "Enter one value, without ; or !important."
      : "";
    return '"' + value.trim() + '" is not a valid ' + cssName(name) + " value." + (hint ? " " + hint : "");
  }
  // { key: reason } for every non-empty value the page would drop, or null.
  // A dropped value must never be staged: Save would write a dead op.
  function styleErrors(el, patch) {
    const win = el?.ownerDocument?.defaultView, out = {};
    if (!win?.CSS?.supports) return null;
    for (const [name, raw] of Object.entries(patch || {})) {
      if (!CSS_KEYS.has(name) || raw == null || String(raw).trim() === "") continue;
      if (!win.CSS.supports(cssName(name), String(raw))) out[name] = styleError(name, String(raw));
    }
    return Object.keys(out).length ? out : null;
  }
  function applyStyles(el, patch) {
    const applied = {};
    const invalid = styleErrors(el, patch) || {};
    for (const [name, raw] of Object.entries(patch)) {
      if (!CSS_KEYS.has(name) && !name.startsWith("--")) continue;
      if (name in invalid) continue;
      const key = cssName(name);
      const value = raw == null ? "" : String(raw);
      if (value === "") el.style.removeProperty(key);
      else el.style.setProperty(key, value);
      applied[key] = value === "" ? null : value;
    }
    for (const axis of ["width", "height"]) {
      if (patch[axis + "Mode"]) el.setAttribute("data-woven-" + axis, patch[axis + "Mode"]);
      else if (axis in patch) el.removeAttribute("data-woven-" + axis);
    }
    return applied;
  }
  function sizing(axis, mode, fixed, parent = {}, self = {}) {
    parent = parent || {}; self = self || {};
    const width = axis === "w" || axis === "width";
    const k = width ? "width" : "height";
    const flex = /^(inline-)?flex$/.test(parent.display || "");
    const grid = /^(inline-)?grid$/.test(parent.display || "");
    const main = flex && (width !== (parent.flexDirection || "row").startsWith("column"));
    const out = { [k + "Mode"]: mode };
    if (mode === 'auto') {
      out[k] = null;
      if (main) Object.assign(out, { flexGrow: null, flexShrink: null, flexBasis: null });
      if (flex && !main) out.alignSelf = null;
      if (grid) out[width ? 'justifySelf' : 'alignSelf'] = null;
      return out;
    }
    if (self.display === "inline") out.display = "inline-block";
    if (main) Object.assign(out, { flexGrow: "0", flexShrink: "0", flexBasis: "auto" });
    if (mode === "fixed") {
      out[k] = Math.max(0, Number(fixed) || 0) + "px";
      out[k + "Fixed"] = Math.max(0, Number(fixed) || 0);
      if (flex && !main) out.alignSelf = "start";
      if (grid) out[width ? "justifySelf" : "alignSelf"] = "start";
    } else if (mode === "hug") {
      out[k] = "fit-content";
      if (flex && !main) out.alignSelf = "start";
      if (grid) out[width ? "justifySelf" : "alignSelf"] = "start";
    } else if (mode === "fill") {
      if (main) Object.assign(out, { [k]: "auto", flexGrow: "1", flexShrink: "1", flexBasis: "0px", [width ? "minWidth" : "minHeight"]: "0px" });
      else if (flex) Object.assign(out, { [k]: "auto", alignSelf: "stretch" });
      else if (grid) Object.assign(out, { [k]: "auto", [width ? "justifySelf" : "alignSelf"]: "stretch" });
      else out[k] = "100%";
    } else out[k] = null;
    return out;
  }
  function sizeMode(el, axis) {
    const explicit = el.getAttribute("data-woven-" + axis);
    if (explicit) return explicit;
    const v = el.style[axis];
    if (v === "fit-content" || v === "max-content") return "hug";
    if (v === "100%") return "fill";
    if (/px$/.test(v)) return "fixed";
    const p = el.parentElement && el.ownerDocument.defaultView.getComputedStyle(el.parentElement);
    if (p && /flex/.test(p.display)) {
      const main = (axis === "width") !== p.flexDirection.startsWith("column");
      if (main && Number(el.style.flexGrow) > 0 || !main && el.style.alignSelf === "stretch") return "fill";
    }
    if (p && /grid/.test(p.display) && el.style[axis === 'width' ? 'justifySelf' : 'alignSelf'] === 'stretch') return 'fill';
    return "auto";
  }
  function dimension(el, axis) {
    const cs = el.ownerDocument.defaultView.getComputedStyle(el);
    // Inline text has computed width/height "auto", despite a real layout box.
    // CSS pixel dimensions must not inherit the host canvas's zoom transform.
    const resolved = parseFloat(cs[axis]);
    if (Number.isFinite(resolved)) return resolved;
    if (cs.display === 'contents' || cs.display === 'none') return 0;
    const offset = axis === 'width' ? el.offsetWidth : el.offsetHeight;
    return Number.isFinite(offset) ? offset : el.getBoundingClientRect()[axis];
  }
  function sizingNote(el) {
    const win = el.ownerDocument.defaultView, cs = win.getComputedStyle(el);
    if (cs.display === 'contents') return 'This layer has no box (display: contents). Select its text child or choose a layout to give it a box.';
    if (cs.display === 'none') return 'This layer is hidden by its stylesheet.';
    if (el.textContent.trim() && (!dimension(el, 'width') || !dimension(el, 'height'))) {
      if ([...el.children].some(n => /^(absolute|fixed)$/.test(win.getComputedStyle(n).position))) return 'Positioned children do not contribute to Hug size. Give the parent a fixed size or put its children in normal flow.';
      return 'The measured box is zero. Check size limits, hidden ancestors, font size, and line height. Hug still respects CSS constraints.';
    }
    return '';
  }
  // What a box does with content past its edges. One `overflow` write carries
  // both axes (x then y), so a choice also replaces per-axis stylesheet rules.
  const OVERFLOW = { visible: 'visible', crop: 'hidden', y: 'hidden auto', x: 'auto hidden', both: 'auto' };
  function overflowMode(el) {
    const cs = el.ownerDocument.defaultView.getComputedStyle(el);
    const scrolls = v => /^(auto|scroll|overlay)$/.test(v);
    const x = scrolls(cs.overflowX), y = scrolls(cs.overflowY);
    if (x && y) return 'both';
    if (y) return 'y';
    if (x) return 'x';
    return cs.overflowX === 'visible' && cs.overflowY === 'visible' ? 'visible' : 'crop';
  }
  // Why a chosen overflow shows no change yet: a box that grows with its
  // content has nothing past its edge, and an inline box has no edge at all.
  function overflowNote(el) {
    const mode = overflowMode(el);
    if (mode === 'visible') return '';
    const doc = el.ownerDocument;
    if (doc.defaultView.getComputedStyle(el).display === 'inline') return 'Inline text has no box to crop or scroll. Choose a layout above.';
    // The page root's overflow applies to the viewport, so measure that.
    const box = el === doc.body || el === doc.documentElement ? doc.scrollingElement || el : el;
    const overX = box.scrollWidth > box.clientWidth + 1, overY = box.scrollHeight > box.clientHeight + 1;
    if (mode === 'y' ? overY : mode === 'x' ? overX : overX || overY) return '';
    return 'Nothing overflows yet. Set a fixed or maximum ' + (mode === 'y' ? 'height' : mode === 'x' ? 'width' : 'width or height') + ' so content can pass the edge.';
  }
  function move(el, direction, step = 1, selectorFor = n => selector(identify(n)), metaFor = () => ({})) {
    if (!el?.isConnected || !el.parentElement) throw new Error('Select a visible layer before moving it.');
    const win = el.ownerDocument.defaultView, cs = win.getComputedStyle(el), parent = el.parentElement;
    const ps = win.getComputedStyle(parent), before = el.getBoundingClientRect();
    if (el === el.ownerDocument.body || el === el.ownerDocument.documentElement) throw new Error('The page root cannot move. Select a layer inside it.');
    if (cs.display === 'contents') throw new Error('This layer has no box (display: contents). Move one of its children.');
    if (!el.getClientRects().length || cs.visibility === 'hidden') throw new Error('This layer is hidden. Show it before moving it.');
    if (el.ownerSVGElement) throw new Error('Select the whole SVG to move it. Its internal shapes use SVG coordinates.');
    const flex = /^(inline-)?flex$/.test(ps.display), grid = /^(inline-)?grid$/.test(ps.display);
    const inLayout = (flex || grid) && !/^(absolute|fixed)$/.test(cs.position);
    const horizontal = direction === 'left' || direction === 'right';
    const sign = direction === 'left' || direction === 'up' ? -1 : 1;
    const sel = selectorFor(el), meta = metaFor(el);
    if (inLayout) {
      const siblings = [...parent.children].filter(n => n !== el && n.getClientRects().length && !/^(absolute|fixed)$/.test(win.getComputedStyle(n).position) && win.getComputedStyle(n).display !== 'none');
      let anchor;
      if (direction === 'prev' || direction === 'next') {
        const ordered = [...parent.children].filter(n => n === el || siblings.includes(n));
        anchor = ordered[ordered.indexOf(el) + (direction === 'prev' ? -1 : 1)];
      } else {
        const mainHorizontal = !ps.flexDirection.startsWith('column');
        if (flex && ps.flexWrap === 'nowrap' && mainHorizontal !== horizontal) throw new Error('This auto layout runs ' + (mainHorizontal ? 'horizontally. Use Left or Right.' : 'vertically. Use Up or Down.'));
        const x = before.x + before.width / 2, y = before.y + before.height / 2;
        anchor = siblings.map(n => {
          const r = n.getBoundingClientRect(), dx = r.x + r.width / 2 - x, dy = r.y + r.height / 2 - y;
          const along = (horizontal ? dx : dy) * sign, across = Math.abs(horizontal ? dy : dx);
          return { n, along, score: along + across * 4 };
        }).filter(n => n.along > 0.5).sort((a, b) => a.score - b.score)[0]?.n;
      }
      if (!anchor) throw new Error('No layer ' + (direction === 'prev' ? 'earlier' : direction === 'next' ? 'later' : 'to move past ' + direction) + ' in this ' + (grid ? 'grid.' : 'auto layout.'));
      const children = [...parent.children];
      const position = children.indexOf(anchor) < children.indexOf(el) ? 'before' : 'after';
      const anchorSelector = selectorFor(anchor), anchorMeta = metaFor(anchor), next = el.nextSibling;
      if (position === 'before') anchor.before(el); else anchor.after(el);
      const after = el.getBoundingClientRect();
      const directional = horizontal ? after.x - before.x : after.y - before.y;
      if ((Math.abs(after.x - before.x) < 0.05 && Math.abs(after.y - before.y) < 0.05) || (!['prev', 'next'].includes(direction) && directional * sign <= 0)) {
        parent.insertBefore(el, next);
        throw new Error('CSS order or explicit grid placement keeps this layer in place. Change that placement before reordering.');
      }
      return { element: el, message: 'Moved in ' + (grid ? 'grid' : 'auto layout'), op: { type: 'reorder', selector: sel, ...meta, anchor: anchorSelector, anchorMeta, position, key: uid() } };
    }
    if (!['left', 'right', 'up', 'down'].includes(direction)) throw new Error('Use arrow keys to nudge a layer outside auto layout.');
    const delta = sign * step, oldStyle = el.getAttribute('style');
    let patch;
    // Non-replaced inline boxes cannot be transformed. Relative offsets move
    // their painted text while retaining their place in normal document flow.
    if (cs.display === 'inline' && !/^(IMG|INPUT|TEXTAREA|SELECT|IFRAME|VIDEO|CANVAS)$/.test(el.tagName)) {
      const key = horizontal ? 'left' : 'top', inverse = horizontal ? 'right' : 'bottom';
      const initial = cs[key] === 'auto' ? -(parseFloat(cs[inverse]) || 0) : parseFloat(cs[key]) || 0;
      patch = { [key]: (initial + delta) + 'px', ...(cs.position === 'static' ? { position: 'relative' } : {}) };
    } else {
      // Independent translation preserves author transforms and right/bottom
      // anchors, including percentage-based positioning and responsive widths.
      const values = []; let depth = 0, token = '';
      for (const c of cs.translate === 'none' ? '0px 0px' : cs.translate) {
        if (c === '(') depth++; if (c === ')') depth--;
        if (c === ' ' && !depth) { if (token) values.push(token); token = ''; } else token += c;
      }
      if (token) values.push(token);
      if (values.length === 1) values.push('0px');
      const at = horizontal ? 0 : 1;
      values[at] = 'calc(' + values[at] + ' + ' + delta + 'px)';
      patch = { translate: values.join(' ') };
    }
    const styles = applyStyles(el, patch), after = el.getBoundingClientRect();
    if (Math.abs(after.x - before.x) < 0.05 && Math.abs(after.y - before.y) < 0.05) {
      if (oldStyle == null) el.removeAttribute('style'); else el.setAttribute('style', oldStyle);
      throw new Error('The stylesheet prevents this movement. Check !important positioning or transforms, or move the containing frame.');
    }
    return { element: el, message: 'Nudged ' + step + ' px ' + direction, op: { type: 'style', selector: sel, ...meta, styles } };
  }
  function variables(doc) {
    const declared = new Map();
    const win = doc.defaultView;
    function visit(rules) {
      for (const rule of rules || []) {
        if (rule.media && !win.matchMedia(rule.conditionText).matches) continue;
        if (rule.selectorText && rule.style) {
          let matches = false;
          try { matches = doc.documentElement.matches(rule.selectorText) || doc.body.matches(rule.selectorText); } catch {}
          if (matches) for (const key of rule.style) if (key.startsWith("--")) declared.set(key, rule.style.getPropertyValue(key).trim());
        }
        try { if (rule.cssRules) visit(rule.cssRules); } catch {}
      }
    }
    for (const sheet of doc.styleSheets) { try { visit(sheet.cssRules); } catch {} }
    const computed = win.getComputedStyle(doc.documentElement);
    for (const key of computed) if (key.startsWith("--") && !declared.has(key)) declared.set(key, computed.getPropertyValue(key).trim());
    return Object.fromEntries([...declared].map(([key, raw]) => [key, { raw, value: computed.getPropertyValue(key).trim() || raw }]));
  }
  function modes(doc) {
    const result = new Map();
    const visit = rules => {
      for (const rule of rules || []) {
        for (const match of (rule.selectorText || '').matchAll(/\[(data-(?:theme|mode))\s*=\s*["']?([\w-]+)["']?\]/g)) {
          const key = match[1] + '=' + match[2]; result.set(key, { key, attribute: match[1], value: match[2], target: /body\s*\[/.test(rule.selectorText) ? 'body' : 'html' });
        }
        try { if (rule.cssRules) visit(rule.cssRules); } catch {}
      }
    };
    for (const sheet of doc.styleSheets) { try { visit(sheet.cssRules); } catch {} }
    return [...result.values()];
  }
  async function digest(text) {
    const bytes = await root.crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
    return [...new Uint8Array(bytes)].map(b => b.toString(16).padStart(2, "0")).join("").slice(0, 16);
  }
  function bind(doc, path, apiUrl) {
    let state = docs.get(doc);
    if (state && state.path === path) return state;
    // Two frames can show one file in two states (a list, and the same list
    // with its dialog open). Each state is its own session, so an edit in one
    // never repaints the other with the wrong screen; frames in the same state
    // still share one.
    let view = '';
    try { view = doc.defaultView?.frameElement?.getAttribute('data-woven-view') || ''; } catch {}
    const key = apiUrl('/' + path) + (view ? '#view=' + view : '');
    if (sessions.has(key)) {
      state = sessions.get(key); docs.set(doc, state);
      const loaded = doc.querySelector('meta[name="woven-source-revision"]')?.content;
      const authoring = doc.querySelector('meta[name="woven-authoring"]');
      if (state.dirty || authoring || !loaded || !state.version || loaded === state.version) {
        state.documents.add(new WeakRef(doc));
        if (!state.dirty && !state.history.length && authoring) state.snapshot = serialize(doc);
        if (state.dirty && authoring) setTimeout(() => notify(state, doc), 0);
        return state;
      }
      // A clean session can adopt a newer source. Pending work keeps its old
      // revision so saving produces a conflict rather than losing either edit.
      sessions.delete(key);
    }
    state = { key, path, source: null, baseSource: null, version: null, pending: [], saving: false, revision: 0, history: [], cursor: -1,
      snapshot: serialize(doc), dirty: false, savedCursor: -1, documents: new Set([new WeakRef(doc)]) };
    try {
      const draft = JSON.parse(root.localStorage?.getItem(draftKey(key)) || 'null');
      if (draft?.schemaVersion === 1 && draft.path === path && Array.isArray(draft.ops) && typeof draft.source === 'string') {
        Object.assign(state, { source: draft.source, baseSource: draft.baseSource, version: draft.version,
          snapshot: draft.snapshot, savedSnapshot: draft.savedSnapshot, dirty: true, recovered: true,
          history: [{ before: draft.before, after: draft.snapshot, op: { type: 'batch', ops: draft.ops } }], cursor: 0 });
      }
    } catch {}
    docs.set(doc, state);
    sessions.set(key, state);
    const url = apiUrl("/__edit_source") + "&path=" + encodeURIComponent(path);
    state.retry = () => {
      state.error = null;
      state.baselineReady = false;
      state.ready = fetch(url.replace("/__edit_source&", "/__edit_source?"), { cache: "no-store" })
        .then(r => readResponse(r, "Read page for editing"))
        .then(data => {
          if (typeof data.html !== 'string' || typeof data.version !== 'string') throw new Error('The editing service returned an invalid page. Restart Woven and retry.');
          if (state.recovered) {
            if (data.version !== state.version) state.error = 'The source changed while these edits were closed. Download the recovered edits before reloading the latest source.';
            state.baselineReady = true;
            return state;
          }
          const loaded = doc.querySelector('meta[name="woven-source-revision"]')?.content;
          if (loaded && loaded !== data.version) throw new Error("This frame is older than the source file. Reload it before editing.");
          state.source = data.html; state.baseSource = data.html; state.version = data.version;
          state.baselineReady = true;
          remember(state); return state;
        });
      // Preserve rejection for Save and expose recovery without discarding edits.
      state.ready.then(() => notify(state, doc), error => { state.error = error.message; notify(state, doc); });
      return state.ready;
    };
    state.retry();
    return state;
  }
  function stage(doc, op) {
    const state = docs.get(doc);
    if (state && op) {
      const capture = item => {
        if (item.type === 'batch') return item.ops.forEach(capture);
        const target = item.id ? doc.querySelector(selector(item.id)) : null;
        if (target && root.WovenComponents) {
          if (item.type === 'text') root.WovenComponents.capture(target, 'text', item.text, item.prop);
          if (item.type === 'style') root.WovenComponents.capture(target, 'styles', item.styles);
        }
      };
      capture(op);
      const before = state.snapshot;
      state.pending.push(op); state.revision++;
      state.history = state.history.slice(0, state.cursor + 1);
      if (state.savedCursor > state.cursor) state.savedCursor = -2;
      state.history.push({ before, after: serialize(doc), op }); state.cursor++;
      state.snapshot = serialize(doc); state.dirty = true;
      notify(state, doc);
    }
  }
  function history(doc, direction) {
    const state = docs.get(doc); if (!state) return false;
    const entry = direction < 0 ? state.history[state.cursor] : state.history[state.cursor + 1];
    if (!entry) return false;
    restore(doc, direction < 0 ? entry.before : entry.after);
    state.cursor += direction; state.revision++;
    state.snapshot = serialize(doc);
    state.dirty = state.cursor !== state.savedCursor;
    state.pending = state.history.slice(0, state.cursor + 1).map(e => e.op);
    notify(state, doc); return true;
  }
  function discard(doc) {
    const state = docs.get(doc); if (!state) return;
    const snapshot = state.savedSnapshot || state.history[0]?.before || state.snapshot;
    restore(doc, snapshot); state.snapshot = snapshot; state.dirty = false;
    state.baseSource = state.source; state.pending = []; state.history = []; state.cursor = -1; state.savedCursor = -1;
    state.revision++; notify(state, doc);
  }
  function forget(path, apiUrl) {
    const base = apiUrl('/' + path);
    const keys = [base, ...[...sessions.keys()].filter(k => k.startsWith(base + '#view='))];
    if (keys.some(k => sessions.get(k)?.saving)) throw new Error('This draft is still saving. Wait for Save to finish, then try again.');
    for (const key of keys) forgetKey(key);
  }
  function forgetKey(key) {
    const state = sessions.get(key);
    sessions.delete(key);
    try { root.localStorage?.removeItem(draftKey(key)); } catch {}
    if (!state) return;
    const doc = [...state.documents].map(ref => ref.deref()).find(n => n?.defaultView?.frameElement?.isConnected);
    for (const ref of state.documents) { const other = ref.deref(); if (other) docs.delete(other); }
    state.retired = true; state.dirty = false; state.documents.clear();
    root.dispatchEvent?.(new CustomEvent('woven:edit-session', { detail: { state, doc } }));
  }
  async function readSource(path, apiUrl) {
    const url = new URL(apiUrl('/__edit_source'), root.location.href);
    url.searchParams.set('path', path);
    const data = await fetch(url.href, { cache: 'no-store' }).then(r => readResponse(r, 'Read source'));
    if (typeof data.html !== 'string' || typeof data.version !== 'string') throw new Error('The editing service returned an invalid source file.');
    return data;
  }
  async function save(doc, path, apiUrl, ops, inject, serialized, wholeSession = false) {
    const state = bind(doc, path, apiUrl);
    try { await state.ready; } catch (error) { state.error = error.message; notify(state, doc); throw error; }
    if (state.retired) throw new Error("This draft was closed before saving finished.");
    if (state.saving) throw new Error("A save is already in progress.");
    state.saving = true; state.error = null;
    const revision = state.revision;
    try {
      // Source remains source. Rendered application markup is never baked over
      // a React mount when a replayable edit is available.
      const commands = state.history.length ? state.history.slice(0, state.cursor + 1).map(e => e.op) : ops;
      const html = Array.isArray(commands) ? inject(state.history.length || wholeSession ? state.baseSource : state.source, commands) : serialized;
      const savedCursor = state.cursor;
      const savedSnapshot = serialize(doc);
      const response = await fetch(apiUrl("/__html_save"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path, html, expectedVersion: state.version }),
      });
      const result = await readResponse(response, "Save changes");
      state.source = html; state.version = result.version;
      for (const ref of state.documents) {
        const marker = ref.deref()?.querySelector('meta[name="woven-source-revision"]');
        if (marker) marker.content = result.version;
      }
      state.savedCursor = savedCursor; state.savedSnapshot = savedSnapshot;
      if (state.revision === revision) { state.pending = []; state.dirty = false; }
      notify(state, doc);
      return { ...result, revision, newerEdits: state.revision !== revision };
    } catch (error) { state.error = error.message; notify(state, doc); throw error; }
    finally { state.saving = false; }
  }
  function download(doc) {
    const state = docs.get(doc); if (!state) return;
    const value = { schemaVersion: 1, path: state.path, expectedVersion: state.version,
      ops: state.history.slice(0, state.cursor + 1).map(e => e.op), source: state.baseSource, renderedSnapshot: state.snapshot };
    const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: 'application/json' }));
    const link = document.createElement('a'); link.href = url; link.download = 'woven-pending-edits.json'; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  function reload(doc) {
    const state = docs.get(doc), frame = doc.defaultView?.frameElement;
    if (!state || !frame) return;
    sessions.delete(state.key);
    const frames = [];
    for (const ref of state.documents) {
      const other = ref.deref(); if (!other) continue;
      docs.delete(other);
      const host = other.defaultView?.frameElement;
      if (host?.isConnected && host.contentDocument === other) frames.push(host);
    }
    state.documents.clear();
    try { root.localStorage.removeItem(draftKey(state.key)); } catch {}
    state.dirty = false; state.pending = []; state.history = []; state.cursor = -1;
    notify(state, doc);
    for (const host of frames) {
      host.removeAttribute('srcdoc');
      const url = new URL(host.getAttribute('src'), root.location.href); url.searchParams.set('_editReload', Date.now()); host.src = url.href;
    }
  }
  root.addEventListener?.('beforeunload', event => {
    if ([...sessions.values()].some(state => state.dirty)) { event.preventDefault(); event.returnValue = ''; }
  });
  async function readResponse(response, action = "Load editor data") {
    const text = await response.text();
    let data;
    try { data = JSON.parse(text); }
    catch {
      if (/^\s*</.test(text)) throw new Error("Editing services are unavailable. Restart Woven's daemon, then retry. Keep this editor open while restarting.");
      throw new Error(action + " failed: the server returned an unreadable response. Please retry.");
    }
    if (!response.ok || data?.error) throw new Error(data?.error || action + " failed (" + response.status + "). Please retry.");
    if (!data || typeof data !== "object" || Array.isArray(data)) throw new Error(action + " failed: the server returned an invalid response.");
    return data;
  }
  root.WovenEdit = { ID, uid, identify, selector, cleanClone, isTextInput, copy, setClipboard, readResponse,
    retry: doc => !docs.get(doc)?.baselineReady ? docs.get(doc)?.retry?.() : Promise.resolve(),
    getClipboard: () => clipboard, paste, applyStyles, styleErrors, sizing, sizeMode, dimension, sizingNote, OVERFLOW, overflowMode, overflowNote, move, variables, modes, bind, stage, save, digest,
    state: doc => docs.get(doc), serialize, capture, liveUrl, restore, sourcePath, isolate, revive, hasDraft, ghost, release, history, discard, forget, readSource, download, reload };
  if (typeof module !== "undefined") module.exports = root.WovenEdit;
})(typeof window !== "undefined" ? window : globalThis);
