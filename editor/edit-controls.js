/* Shared selection tools mounted by workflow and preview inspectors. */
function WovenInspectorIcon({ name }) {
  const paths = {
    plus: 'M8 3v10M3 8h10', close: 'm4 4 8 8M12 4l-8 8',
    copy: 'M5 5h8v8H5zM3 10H2V2h8v1', cut: 'M6 12a2 2 0 1 1-4 0 2 2 0 0 1 4 0Zm8 0a2 2 0 1 1-4 0 2 2 0 0 1 4 0ZM5.4 10.6 12 2M10.6 10.6 4 2', paste: 'M5 3H3v11h10V3h-2M6 2h4v3H6zM5 8h6M5 11h4',
    duplicate: 'M6 6h8v8H6zM3 10H2V2h8v1M10 8v4M8 10h4',
    instance: 'M8 1 7 7-7 7-7-7 7-7Z',
    component: 'm8 1 3 3-3 3-3-3 3-3Zm-4 4 3 3-3 3-3-3 3-3Zm8 0 3 3-3 3-3-3 3-3Zm-4 4 3 3-3 3-3-3 3-3Z',
    variables: 'm8 2 6 6-6 6-6-6 6-6ZM5 8h6M8 5v6',
    frame: 'M5 1v14M11 1v14M1 5h14M1 11h14', text: 'M3 3h10M8 3v10M5 13h6',
    row: 'M2 8h12m-4-4 4 4-4 4', column: 'M8 2v12m-4-4 4 4 4-4',
    grid: 'M2 2h5v5H2zM9 2h5v5H9zM2 9h5v5H2zM9 9h5v5H9z',
    flow: 'M2 3h12M2 8h8M2 13h12', wrap: 'M2 4h9a3 3 0 0 1 0 6H5m3-3-3 3 3 3',
    left: 'M3 2v12M6 4h7v3H6zM6 10h4v3H6z', center: 'M8 1v14M3 4h10v3H3zM5 10h6v3H5z',
    right: 'M13 2v12M3 4h7v3H3zM6 10h4v3H6z',
    top: 'M2 3h12M4 6h3v7H4zM10 6h3v4h-3z', middle: 'M1 8h14M4 3h3v10H4zM10 5h3v6h-3z',
    bottom: 'M2 13h12M4 3h3v7H4zM10 6h3v4h-3z',
    up: 'M8 13V3m-4 4 4-4 4 4', down: 'M8 3v10m-4-4 4 4 4-4',
    radius: 'M3 13V8a5 5 0 0 1 5-5h5', opacity: 'M8 2a6 6 0 1 0 0 12V2Zm0 0a6 6 0 0 1 0 12',
    replace: 'M3 5.5h9M9.5 3l2.5 2.5L9.5 8M13 10.5H4M6.5 8 4 10.5 6.5 13',
    reset: 'M3.5 8a4.5 4.5 0 1 0 1.3-3.2M3.5 2.5v2.8h2.8',
    data: 'M3 4c0-1 2.2-1.8 5-1.8s5 .8 5 1.8-2.2 1.8-5 1.8S3 5 3 4Zm0 0v8c0 1 2.2 1.8 5 1.8s5-.8 5-1.8V4M3 8c0 1 2.2 1.8 5 1.8s5-.8 5-1.8',
  };
  return html`<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d=${paths[name] || paths.frame}/></svg>`;
}

function WovenIconButton({ icon, label, onClick, active, disabled }) {
  return html`<button type="button" className="woven-icon-button" aria-label=${label} title=${label} aria-pressed=${active} disabled=${disabled} onClick=${onClick}><${WovenInspectorIcon} name=${icon}/></button>`;
}

function WovenVariableButton({ element, property, label, onStyle }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const ref = React.useRef(null);
  useEffect(() => {
    if (!open) return;
    const close = e => { if (!ref.current?.contains(e.target)) setOpen(false); };
    document.addEventListener('pointerdown', close);
    return () => document.removeEventListener('pointerdown', close);
  }, [open]);
  useEffect(() => { setOpen(false); setQuery(''); }, [element]);
  const tokens = open ? WovenEdit.variables(element.ownerDocument) : {};
  const css = property.replace(/[A-Z]/g, c => '-' + c.toLowerCase());
  const value = element.style[property] || '';
  const binding = /^var\((--[^,)]+)/.exec(value)?.[1];
  const matches = Object.entries(tokens).filter(([name, token]) => name.toLowerCase().includes(query.toLowerCase()) && element.ownerDocument.defaultView.CSS.supports(css, token.value));
  return html`<div ref=${ref} className="woven-variable-control" onKeyDown=${e => { if (e.key === 'Escape') { setOpen(false); ref.current?.querySelector('button')?.focus(); } }}>
    <${WovenIconButton} icon="variables" label=${'Bind variable to ' + label} active=${!!binding} onClick=${() => setOpen(v => !v)}/>
    ${open && html`<div className="woven-variable-popover" role="dialog" aria-label=${label + ' variables'}>
      <strong>${label} variable</strong>
      <input autoFocus aria-label="Search variables" placeholder="Search variables..." value=${query} onChange=${e => setQuery(e.target.value)}/>
      <div className="woven-variable-options">
        ${matches.map(([name, token]) => html`<button key=${name} title=${token.raw + ' = ' + token.value} onClick=${() => { onStyle({ [property]: 'var(' + name + ')' }); setOpen(false); }}><span>${name}</span><small>${token.value}</small></button>`)}
        ${!matches.length && html`<small>No matching variables.</small>`}
      </div>
      ${binding && html`<button onClick=${() => { onStyle({ [property]: tokens[binding]?.value || null }); setOpen(false); }}>Detach variable</button>`}
      <button onClick=${() => { onStyle({ [property]: null }); setOpen(false); }}>Reset to stylesheet</button>
    </div>`}
  </div>`;
}

function WovenProperty({ label, property, element, onStyle, children }) {
  return html`<div className="woven-property"><div className="woven-property-label"><span>${label}</span>
    <${WovenVariableButton} element=${element} property=${property} label=${label} onStyle=${onStyle}/></div>${children}</div>`;
}

function WovenDimension({ axis, mode, size, disabledFill, onChange }) {
  const label = axis === 'w' ? 'Width' : 'Height';
  const rounded = Math.round(size * 100) / 100;
  const [draft, setDraft] = useState(String(rounded));
  useEffect(() => { setDraft(String(rounded)); }, [rounded, mode]);
  const commit = () => {
    const n = Number(draft);
    if (draft.trim() && Number.isFinite(n) && n >= 0) {
      if (n !== rounded) onChange('fixed', n);
    } else setDraft(String(rounded));
  };
  return html`<div className="woven-dimension">
    <label className="woven-dimension-value"><span>${axis.toUpperCase()}</span><input aria-label=${label} inputMode="decimal" value=${draft} onChange=${e => setDraft(e.target.value)} onBlur=${commit} onKeyDown=${e => { if (e.key === 'Enter') e.target.blur(); }}/><span className="woven-unit">px</span></label>
    <select aria-label=${label + ' resizing'} value=${mode} title="From stylesheet: use the page's sizing rule. Fixed: use pixels. Hug: fit content. Fill: use available parent space." onChange=${e => onChange(e.target.value, size)}>
      <option value="auto">From stylesheet</option><option value="fixed">Fixed</option><option value="hug">Hug contents</option><option value="fill" disabled=${disabledFill}>Fill container</option>
    </select>
  </div>`;
}

/* Component library for one page: the prototype's primitives (data.js, plus
   a DS mirror's when it carries markup), the bound design system's paste snippets / gallery specimens,
   and the project's own components. `load.ds` / `load.project` gate the two
   network reads so a closed inspector costs nothing. */
function useWovenComponentLibrary(element, load = {}) {
  const [library, setLibrary] = useState({ definitions: [], version: null });
  const [libraryError, setLibraryError] = useState('');
  const [libraryAttempt, setLibraryAttempt] = useState(0);
  const [dsDefinitions, setDsDefinitions] = useState([]);
  const [loadingDs, setLoadingDs] = useState(false);
  const [dsError, setDsError] = useState('');
  const [dsAttempt, setDsAttempt] = useState(0);
  const dsId = element && WovenComponents.dsIdFor(element.ownerDocument, typeof D !== 'undefined' ? D.meta?.dsRef : null);
  useEffect(() => {
    setDsDefinitions([]); setDsError('');
    if (!dsId || !load.ds) { setLoadingDs(false); return; }
    let live = true; setLoadingDs(true);
    WovenComponents.loadCatalog(dsId, apiUrl).then(rows => { if (live) { setDsDefinitions(rows); setDsError(''); } })
      .catch(e => { if (live) setDsError(e.message); }).finally(() => { if (live) setLoadingDs(false); });
    return () => { live = false; };
  }, [dsId, !!load.ds, dsAttempt]);
  useEffect(() => {
    if (!load.project) return;
    let live = true;
    fetch(apiUrl('/__edit_components'), { cache: 'no-store' }).then(r => WovenEdit.readResponse(r, 'Load components')).then(value => {
      if (!Array.isArray(value.definitions)) throw new Error('The component library could not be loaded. Please retry.');
      if (live) { setLibrary(value); setLibraryError(''); }
    }).catch(e => { if (live) setLibraryError(e.message); });
    return () => { live = false; };
  }, [!!load.project, libraryAttempt]);
  // The prototype's own primitives (data.js) always count; a DS mirror that
  // carries primitive markup adds (or refreshes, same id) its rows.
  const mirror = dsId && window['EDITOR_DS_' + dsId];
  const primitives = useMemo(() => element && typeof D !== 'undefined' ? WovenComponents.catalog(D) : [], [!!element]);
  const mirrored = useMemo(() => element && mirror ? WovenComponents.catalog({ ...mirror, meta: { dsRef: { id: dsId, version: mirror.version } } }) : [], [!!element, dsId, mirror]);
  const definitions = [...new Map([...primitives, ...mirrored, ...dsDefinitions, ...library.definitions].map(d => [d.id, d])).values()];
  return { dsId, primitives, definitions, library, setLibrary, setDsDefinitions, loadingDs, dsError, libraryError,
    retryDs: () => setDsAttempt(n => n + 1), retryLibrary: () => setLibraryAttempt(n => n + 1) };
}

/* A preview page for one definition: the page's (or the DS's) stylesheets
   around the component markup, on the page's own background. A component-DS
   block shows its expanded markup, since the frame runs no DS runtime. */
function wovenComponentSrcdoc(def, doc, background) {
  const css = def.dsId && def.stylesheets?.length
    ? def.stylesheets.map(href => '<link rel="stylesheet" href="' + apiUrl(href).replace(/"/g, '&quot;') + '">').join('')
    : Array.from(doc.querySelectorAll('link[rel="stylesheet"],style')).filter(n => !n.hasAttribute('data-th-pick-style')).map(n => n.outerHTML).join('');
  // A paste snippet's URLs are relative to its design-system folder.
  const base = def.paste ? new URL(apiUrl('/design-systems/' + encodeURIComponent(def.dsId) + '/'), doc.baseURI).href : doc.baseURI;
  return '<!doctype html><html><head><base href="' + base.replace(/"/g, '&quot;') + '">' + css
    + '<style>html{height:100%}html>body{margin:0;padding:6px;min-width:0;min-height:100%;box-sizing:border-box;background:' + (background || 'transparent')
    + ';display:flex;align-items:center;justify-content:center;overflow:hidden}html>body>*{max-width:100%;box-sizing:border-box;flex:0 0 auto}*{animation:none!important;transition:none!important}</style></head><body>'
    + (def.expanded || def.html) + '</body></html>';
}

/* Thumbnail of one component. The frame mounts only once the card scrolls
   into view, renders at a working width, then scales so the whole
   component fits the card (never above 1:1, so a button stays legible).
   allow-same-origin without allow-scripts: nothing runs, but the editor
   can measure the rendered component. */
function WovenComponentPreview({ def, doc, background }) {
  const box = React.useRef(null);
  const frame = React.useRef(null);
  const [shown, setShown] = useState(false);
  const [fit, setFit] = useState(null);
  useEffect(() => {
    const el = box.current;
    if (!el || typeof IntersectionObserver === 'undefined') { setShown(true); return; }
    const io = new IntersectionObserver(entries => { if (entries.some(e => e.isIntersecting)) { setShown(true); io.disconnect(); } },
      { root: el.closest('.woven-edit-component-list'), rootMargin: '160px 0px' });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  const srcDoc = useMemo(() => shown ? wovenComponentSrcdoc(def, doc, background) : '', [shown, def, doc, background]);
  const measure = () => {
    const f = frame.current, b = box.current;
    let node = null;
    try { node = f?.contentDocument?.body?.firstElementChild; } catch {}
    if (!node || !b) { setFit({ scale: 1, w: b?.clientWidth || 0, h: b?.clientHeight || 0 }); return; }
    const r = node.getBoundingClientRect();
    const bw = b.clientWidth, bh = b.clientHeight;
    const scale = Math.min(1, (bw - 12) / Math.max(1, r.width + 12), (bh - 12) / Math.max(1, r.height + 12));
    setFit({ scale, w: bw / scale, h: bh / scale });
  };
  return html`<div ref=${box} className="woven-edit-component-preview" aria-hidden="true">
    ${shown && html`<iframe ref=${frame} title=${def.name + ' preview'} tabIndex="-1" sandbox="allow-same-origin" srcDoc=${srcDoc} onLoad=${measure}
      style=${fit ? { width: fit.w + 'px', height: fit.h + 'px', transform: 'scale(' + fit.scale + ')', opacity: 1 } : { width: '480px', height: '360px', opacity: 0 }}/>`}
  </div>`;
}

const wovenComponentGroup = def => def.group || (def.name.includes(' / ') ? def.name.split(' / ')[0] : def.dsId ? (def.family || 'Components') : 'Project components');
const wovenComponentLabel = def => def.group && def.name.startsWith(def.group + ' / ') ? def.name.slice(def.group.length + 3)
  : def.name.includes(' / ') ? def.name.split(' / ').slice(1).join(' / ') : def.name;

/* Searchable, grouped grid of component thumbnails. Shared by the inspector's
   Add drawer and edit mode's side `+` popover. */
function WovenComponentPicker({ doc, lib, definitions, scopes, autoFocus, onPick, empty, initialQuery }) {
  const [query, setQuery] = useState(initialQuery || '');
  const [scope, setScope] = useState('all');
  const background = useMemo(() => {
    try { const v = doc.defaultView.getComputedStyle(doc.body).backgroundColor; return v && v !== 'rgba(0, 0, 0, 0)' ? v : '#fff'; } catch { return '#fff'; }
  }, [doc]);
  const q = query.trim().toLowerCase();
  const rows = (definitions || lib.definitions).filter(d => (!scopes || scope === 'all' || (scope === 'ds' ? !!d.dsId : !d.dsId))
    && (!q || (d.name + ' ' + (d.family || '') + ' ' + (d.variant || '')).toLowerCase().includes(q)));
  const groups = new Map();
  for (const d of rows) { const g = wovenComponentGroup(d); if (!groups.has(g)) groups.set(g, []); groups.get(g).push(d); }
  return html`<div className="woven-component-picker">
    <input aria-label="Search components" placeholder=${'Search ' + (definitions || lib.definitions).length + ' components...'} autoFocus=${autoFocus} value=${query} onChange=${e => setQuery(e.target.value)}/>
    ${scopes && html`<label className="woven-labeled-row">Library<select aria-label="Component library" value=${scope} onChange=${e => setScope(e.target.value)}>
      <option value="all">All components</option><option value="ds">Design system${lib.dsId ? ': ' + lib.dsId : ''}</option><option value="project">Project components</option>
    </select></label>`}
    ${lib.loadingDs && html`<small>Loading design-system components...</small>`}
    <div className="woven-edit-component-list" data-scroll-internally="true">
      ${[...groups].map(([group, defs]) => html`<${React.Fragment} key=${group}>
        <div className="woven-component-group"><span>${group}</span><small>${defs.length}</small></div>
        ${defs.map(def => html`<button key=${def.id} type="button" aria-label=${def.name} onClick=${() => onPick(def)}>
          <${WovenComponentPreview} def=${def} doc=${doc} background=${background}/>
          <span>${wovenComponentLabel(def)}</span>
        </button>`)}
      <//>`)}
      ${!rows.length && html`<small className="woven-component-empty">${q ? 'No components match "' + query.trim() + '".' : empty || 'No components yet. Create one from the selection.'}</small>`}
    </div>
  </div>`;
}

/* A popup beside the panel its trigger sits in, for a pick that should not
   take a panel over (Add, Switch component). Portaled to the body so no
   panel column clips it; React events still bubble to the panel, whose own
   guards keep the canvas from reading them. Escape or a press outside closes. */
function WovenPopup({ anchor, title, closeLabel, onClose, className, children }) {
  const ref = React.useRef(null);
  const [pos, setPos] = useState(null);
  React.useLayoutEffect(() => {
    const el = ref.current;
    if (!el || !anchor?.isConnected) return;
    const place = () => {
      const a = anchor.getBoundingClientRect(), m = 8, w = el.offsetWidth, h = el.offsetHeight;
      const host = (anchor.closest('.workflow-inspector-panel,.zoom-inspector-panel,.woven-layers-panel,.zoom-toolbar') || anchor).getBoundingClientRect();
      // Beside the panel, on the side with room (the page side first).
      const sides = host.left + host.width / 2 > window.innerWidth / 2 ? [host.left - w - m, host.right + m] : [host.right + m, host.left - w - m];
      let left = sides.find(x => x >= m && x + w <= window.innerWidth - m);
      if (left == null) left = Math.max(m, Math.min(a.left, window.innerWidth - w - m));
      const top = Math.max(m, Math.min(a.top - 6, window.innerHeight - h - m));
      setPos(prev => prev && Math.abs(prev.left - left) < 1 && Math.abs(prev.top - top) < 1 ? prev : { left, top });
    };
    place();
    const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(place) : null;
    ro?.observe(el);
    window.addEventListener('resize', place);
    return () => { ro?.disconnect(); window.removeEventListener('resize', place); };
  }, [anchor]);
  useEffect(() => {
    const key = e => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); onClose(); } };
    const down = e => { if (!ref.current?.contains(e.target) && !anchor?.contains?.(e.target)) onClose(); };
    window.addEventListener('keydown', key, true); window.addEventListener('mousedown', down, true);
    return () => { window.removeEventListener('keydown', key, true); window.removeEventListener('mousedown', down, true); };
  }, [anchor, onClose]);
  return ReactDOM.createPortal(html`<div ref=${ref} role="dialog" aria-label=${title} data-scroll-internally="true"
    className=${'zoom-popover is-picker woven-popup woven-inspector' + (className ? ' ' + className : '')}
    style=${{ left: (pos ? pos.left : 0) + 'px', top: (pos ? pos.top : 0) + 'px', visibility: pos ? 'visible' : 'hidden' }}
    onMouseDown=${e => e.stopPropagation()} onClick=${e => e.stopPropagation()} onWheel=${e => e.stopPropagation()}>
    <div className="woven-popup-title"><strong>${title}</strong><${WovenIconButton} icon="close" label=${closeLabel || 'Close'} onClick=${onClose}/></div>
    ${children}
  </div>`, document.body);
}
// Add (insert text, a frame or a component) lives in the Layers panel, which
// both surfaces always mount; any Add button opens it there, beside itself.
function wovenOpenAdd(anchor) { window.dispatchEvent(new CustomEvent('woven:add-open', { detail: { anchor } })); }

function WovenSelectionTools({ element, picked, onCommand, onStyle }) {
  const [position, setPosition] = useState("after");
  const [error, setError] = useState("");
  const [property, setProperty] = useState("color");
  const [variablesOpen, setVariablesOpen] = useState(false);
  const [swapAnchor, setSwapAnchor] = useState(null);
  const swapOpen = !!swapAnchor, setSwapOpen = () => setSwapAnchor(null);
  const closeSwap = React.useCallback(() => setSwapAnchor(null), []);
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [, setSessionTick] = useState(0);
  // Which library component a plain element copies (WovenComponents.match).
  const ownerDoc = element?.ownerDocument;
  useEffect(() => {
    if (!ownerDoc) return;
    let live = true;
    WovenComponents.prime(ownerDoc, apiUrl).then(() => { if (live) setRevision(n => n + 1); });
    return () => { live = false; };
  }, [ownerDoc]);
  useEffect(() => {
    const listener = event => { if (WovenEdit.state(element?.ownerDocument) === event.detail.state) setSessionTick(n => n + 1); };
    window.addEventListener('woven:edit-session', listener);
    return () => window.removeEventListener('woven:edit-session', listener);
  }, [element]);
  const instanceId = element && WovenComponents.owner(element)?.getAttribute(WovenComponents.REF);
  const lib = useWovenComponentLibrary(element, { ds: swapOpen || (instanceId && !instanceId.startsWith('local:')), project: swapOpen || !!instanceId });
  const { dsId, definitions, library, setLibrary, setDsDefinitions, loadingDs, libraryError, dsError } = lib;
  if (!element || !onCommand) return null;
  const C = WovenComponents;
  const session = WovenEdit.state(element.ownerDocument);
  const host = C.owner(element);
  const current = host && (() => { try { return JSON.parse(host.getAttribute("data-woven-definition")); } catch { return null; } })();
  const tokens = WovenEdit.variables(element.ownerDocument);
  const modes = WovenEdit.modes(element.ownerDocument);
  const cssProperty = property.replace(/[A-Z]/g, c => "-" + c.toLowerCase());
  const matching = Object.entries(tokens).filter(([, token]) => element.ownerDocument.defaultView.CSS.supports(cssProperty, token.value));
  const currentValue = element.style[property] || "";
  const currentBinding = /^var\((--[^,)]+)/.exec(currentValue)?.[1] || "";
  const perform = async (action, value) => {
    setError("");
    try { await onCommand(action, value); setRevision(n => n + 1); }
    catch (e) { setError(e.message); }
  };
  const publish = async (update) => {
    setError(""); setBusy(true);
    try {
      const source = update ? host : element;
      const name = update ? current.name : await uiPrompt("Component name", "New component");
      if (!name?.trim()) return;
      const def = C.definition(update ? current.id : "local:" + WovenEdit.uid(), name.trim(), WovenEdit.cleanClone(source).outerHTML);
      const response = await fetch(apiUrl("/__edit_components"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ definition: def, expectedVersion: library.version }),
      });
      const result = await WovenEdit.readResponse(response, "Publish component");
      setLibrary(result);
      await perform(update ? "publish-component" : "make-component", def);
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  };
  const updateInstance = async (reset = false) => {
    setBusy(true); setError('');
    try {
      let fresh;
      if (current.dsId) {
        const rows = await C.loadCatalog(current.dsId, apiUrl); setDsDefinitions(rows);
        fresh = rows.find(d => d.id === current.id);
      } else {
        const value = await fetch(apiUrl('/__edit_components'), { cache: 'no-store' }).then(r => WovenEdit.readResponse(r, 'Load components'));
        setLibrary(value); fresh = value.definitions?.find(d => d.id === current.id);
      }
      if (!fresh) throw new Error('This component is missing from its source library. Keep the current instance, swap it, or detach it.');
      await perform(reset ? 'reset-component' : 'refresh-component', fresh);
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  };
  const createVariable = async () => {
    const name = await uiPrompt("Variable name (page scope)", "--space-custom");
    if (!name) return;
    if (!/^--[a-zA-Z][\w-]*$/.test(name)) { setError("Use a CSS variable name, for example --space-small."); return; }
    const value = await uiPrompt("Value or alias", "8px");
    if (value == null || !value.trim()) return;
    const raw = Object.fromEntries(Object.entries(tokens).map(([key, token]) => [key, token.raw]));
    raw[name] = value;
    const visited = new Set(); const stack = new Set();
    const check = key => {
      if (stack.has(key)) throw new Error("Variable aliases cannot contain a cycle.");
      if (visited.has(key)) return;
      stack.add(key);
      for (const m of (raw[key] || "").matchAll(/var\(\s*(--[\w-]+)/g)) check(m[1]);
      stack.delete(key); visited.add(key);
    };
    try { check(name); await perform("variable", { name, value }); }
    catch (e) { setError(e.message); }
  };
  // Switch component: an instance swaps and keeps its overrides; any other
  // element (most pages are plain design-system markup) is replaced by a new
  // instance of the picked component.
  const matched = !current && WovenComponents.match(element);
  const isRoot = /^(HTML|BODY)$/.test(element.tagName);
  const swap = async definition => {
    setError("");
    try {
      if (current && !definition.block) await onCommand("refresh-component", definition);
      else await onCommand("replace-component", { definition });
      setSwapOpen(false); setRevision(n => n + 1);
    } catch (e) { setError(e.message); }
  };
  const selectionName = element.getAttribute('data-name') || element.getAttribute('aria-label') ||
    element.id || Array.from(element.classList).find(c => !c.startsWith('th-pick-')) || ({ DIV: "Frame", P: "Text", SPAN: "Text", A: "Link", BUTTON: "Button", IMG: "Image" }[element.tagName] || element.tagName.toLowerCase());
  return html`<div className="woven-edit-tools">
    <div className="woven-inspector-header"><strong>Design</strong>
      <span className="woven-inspector-status">${session?.saving ? "Saving..." : session?.dirty ? "Unsaved" : ""}</span>
      <${WovenIconButton} icon="variables" label="Variables" active=${variablesOpen} onClick=${() => setVariablesOpen(v => !v)}/>
      <button className="woven-insert-trigger" type="button" onClick=${e => wovenOpenAdd(e.currentTarget)}><${WovenInspectorIcon} name="plus"/>Add</button>
    </div>
    <div className="woven-selection-heading"><${WovenInspectorIcon} name=${current ? "instance" : "frame"}/>
      <strong title=${picked?.label || selectionName}>${selectionName}</strong>
      <${WovenIconButton} icon="component" label="Create project component from selection" disabled=${busy} onClick=${() => publish(false)}/>
    </div>
    <div className="woven-selection-actions" role="toolbar" aria-label="Selection actions">
      <${WovenIconButton} icon="copy" label="Copy" onClick=${() => perform("copy")}/>
      <${WovenIconButton} icon="cut" label="Cut" disabled=${isRoot} onClick=${() => perform("cut")}/>
      <${WovenIconButton} icon="paste" label="Paste" onClick=${() => perform("paste", { position })}/>
      <${WovenIconButton} icon="duplicate" label="Duplicate" disabled=${isRoot} onClick=${() => perform("duplicate")}/>
      <${WovenIconButton} icon="replace" label="Switch component" active=${swapOpen} disabled=${isRoot} onClick=${e => { const at = e.currentTarget; setSwapAnchor(a => a ? null : at); }}/>
      <span className="woven-selection-kind" title=${matched ? "Design-system component: " + matched.name : undefined}>${current ? "Component instance" : matched ? matched.title : element.tagName.toLowerCase()}</span>
    </div>
    ${swapOpen && !isRoot && html`<${WovenPopup} anchor=${swapAnchor} title="Switch component" closeLabel="Close component list" onClose=${closeSwap} className="woven-edit-swap">
      <small className="woven-edit-note">${current ? "Swaps this instance. Its text and style overrides stay." : "Replaces " + selectionName + " with the component you pick."}</small>
      <${WovenComponentPicker} key=${WovenEdit.identify(element)} doc=${element.ownerDocument} lib=${lib} scopes=${true} autoFocus=${true} onPick=${swap}
        initialQuery=${current ? (current.name || "").split(" / ")[0] : matched ? matched.title : ""}/>
    <//>`}
    ${session?.error && html`<div role="alert" className="woven-edit-error">${session.error}
      <div className="woven-edit-actions">
        ${!session.baselineReady && html`<button onClick=${() => WovenEdit.retry(element.ownerDocument).catch(() => {})}>Retry editing services</button>`}
        <button onClick=${() => WovenEdit.download(element.ownerDocument)}>Download edits</button>
        <button onClick=${async () => { if (await uiConfirm('Reload the latest source and discard these pending edits? Download them first if you want to keep a copy.')) WovenEdit.reload(element.ownerDocument); }}>Reload source</button>
      </div>
    </div>`}
    ${session?.recoveryError && html`<div role="alert" className="woven-edit-error">${session.recoveryError}</div>`}
    ${session?.recovered && html`<small className="woven-edit-note">Recovered pending edits.</small>`}
    ${session?.matchWarnings?.length > 0 && html`<small className="woven-edit-note" role="alert">${session.matchWarnings.length} saved change(s) could not match this page state.</small>`}
    ${current && html`<details open className="woven-edit-component woven-inspector-section wn-component-identity">
      <summary><${WovenInspectorIcon} name="component"/><strong>${current.name}</strong><span>Instance</span></summary>
      <div className="woven-section-content">
        <small className="woven-edit-note">${current.dsId ? html`Design system: <a href=${apiUrl('/design-systems/' + encodeURIComponent(current.dsId) + '/gallery.html') + '#' + encodeURIComponent(current.family || '')} target="_blank" rel="noopener">${current.dsId}</a>${current.dsVersion ? ' / ' + current.dsVersion : ''}` : 'Project component'}${loadingDs ? ' / Loading library...' : ''}</small>
        ${host.hasAttribute('data-woven-component-conflict') && html`<small role="alert">${host.getAttribute('data-woven-component-conflict')}</small>`}
        ${[host, ...host.querySelectorAll('[data-woven-part]')].filter(n => !n.children.length && n.textContent.trim()).slice(0, 12).map((n, i) => html`
          <label key=${WovenEdit.identify(n)} className="woven-labeled-row">Text ${i + 1}
            <input aria-label=${"Component text " + n.getAttribute('data-woven-part')} defaultValue=${n.textContent}
              key=${n.textContent} onBlur=${e => { if (e.target.value !== n.textContent) perform('component-text', { id: WovenEdit.identify(n), text: e.target.value }); }}/>
          </label>`)}
        <label className="woven-labeled-row">Swap <select aria-label="Swap component" value=${current.id} onChange=${e => perform("refresh-component", definitions.find(d => d.id === e.target.value))}>
          ${!definitions.some(d => d.id === current.id) && html`<option value=${current.id}>${current.name}</option>`}
          ${definitions.filter(def => !def.block).map(def => html`<option key=${def.id} value=${def.id}>${def.name}</option>`)}
        </select></label>
        <${WovenNodeMenu} label="Component actions" items=${[
          {label:'Update from source',disabled:busy,run:()=>updateInstance()},
          {label:'Reset overrides',disabled:busy,run:()=>updateInstance(true)},
          {label:'Detach component',danger:true,run:()=>perform('detach-component')}
        ]}/>
        ${current.id.startsWith("local:") && html`<button disabled=${busy} onClick=${() => publish(true)}>Publish selection as main</button>`}
      </div>
    </details>`}
    ${variablesOpen && html`<div className="woven-edit-variables woven-edit-drawer">
      <div className="woven-section-heading"><strong>Variables</strong><${WovenIconButton} icon="close" label="Close variables" onClick=${() => setVariablesOpen(false)}/></div>
      ${modes.length > 0 && html`<label className="woven-labeled-row">Mode<select aria-label="Variable mode" value=${modes.find(m => element.ownerDocument.querySelector(m.target || 'html').getAttribute(m.attribute) === m.value)?.key || ''}
        onChange=${e => perform('mode', { mode: modes.find(m => m.key === e.target.value), attributes: [...new Set(modes.map(m => m.attribute))] })}>
        <option value="">Default</option>${modes.map(m => html`<option key=${m.key} value=${m.key}>${m.value}</option>`)}
      </select></label>`}
      <select aria-label="Variable property" value=${property} onChange=${e => setProperty(e.target.value)}>
        ${["color", "backgroundColor", "padding", "gap", "borderRadius", "width", "height", "fontSize", "lineHeight"].map(k => html`<option key=${k} value=${k}>${k.replace(/[A-Z]/g, c => " " + c.toLowerCase())}</option>`)}
      </select>
      <select aria-label="Bind variable" value=${currentBinding} onChange=${e => { onStyle({ [property]: e.target.value ? "var(" + e.target.value + ")" : null }); setRevision(n => n + 1); }}>
        <option value="">${currentValue ? "Local override" : "From stylesheet"}</option>
        ${matching.map(([name, token]) => html`<option key=${name} value=${name}>${name} = ${token.value}</option>`)}
      </select>
      <small>${currentBinding ? currentBinding + " = " + (tokens[currentBinding]?.value || "Unresolved") : currentValue || "Using the stylesheet value"}</small>
      <div className="woven-edit-actions">
        <button onClick=${() => { onStyle({ [property]: null }); setRevision(n => n + 1); }}>Reset</button>
        ${currentBinding && html`<button onClick=${() => { onStyle({ [property]: tokens[currentBinding]?.value || null }); setRevision(n => n + 1); }}>Unbind</button>`}
        <button onClick=${createVariable}>New variable</button>
      </div>
    </div>`}
    ${libraryError && current && html`<div role="alert" className="woven-edit-error">${libraryError}<button onClick=${lib.retryLibrary}>Retry component library</button></div>`}
    ${dsError && current && html`<div role="alert" className="woven-edit-error">${dsError}<button onClick=${lib.retryDs}>Retry design system</button></div>`}
    ${error && html`<div role="alert" className="woven-edit-error">${error}<button onClick=${() => setError("")}>Dismiss</button></div>`}
  </div>`;
}

function useWovenMovement(element, onCommand) {
  const [feedback, setFeedback] = useState(null);
  const panel = React.useRef(null);
  const move = (direction, step = 1) => {
    try {
      const result = onCommand('move', { direction, step });
      setFeedback({ message: result?.message || 'Moved layer' });
    } catch (error) { setFeedback({ error: true, message: error.message }); }
  };
  useEffect(() => { setFeedback(null); }, [element]);
  useEffect(() => {
    if (!element || !onCommand) return;
    const doc = element.ownerDocument;
    const onKey = e => {
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey || !/^Arrow(Left|Right|Up|Down)$/.test(e.key)) return;
      if (WovenEdit.isTextInput(e.target) || e.target.closest?.('[role="tree"],[role="dialog"],[role="slider"],[role="listbox"],[role="menu"]')) return;
      const overlay = document.querySelector('.zoom-overlay');
      if (overlay && !overlay.contains(panel.current)) return;
      // A focused control outside this editing surface keeps its own arrows.
      if (e.target.ownerDocument === document && e.target !== document.body && !panel.current?.contains(e.target) && !e.target.closest?.('.zoom-overlay,.workflow-node')) return;
      e.preventDefault(); e.stopImmediatePropagation();
      move(e.key.slice(5).toLowerCase(), e.shiftKey ? 10 : 1);
    };
    window.addEventListener('keydown', onKey, true);
    if (doc !== document) doc.addEventListener('keydown', onKey, true);
    return () => { window.removeEventListener('keydown', onKey, true); if (doc !== document) doc.removeEventListener('keydown', onKey, true); };
  }, [element, onCommand]);
  return { move, feedback, panel };
}

/* Effects = box-shadow layers + filter functions + backdrop blur, edited as
   one Canvas list. What the parser cannot take apart (calc(), url(), a
   var() it cannot place) becomes a Custom CSS row, so no value is lost. */
const WOVEN_EFFECT_PROPS = ['boxShadow', 'filter', 'backdropFilter'];
const WOVEN_LENGTH = /^-?(\d+\.?\d*|\.\d+)(px|rem|em|%|vw|vh|vmin|vmax|ch|ex|pt)?$/i;
// Canvas pick mode's selection halo is editor chrome, never the element's own shadow.
const WOVEN_PICK_HALO = /^rgba\(239,\s*68,\s*68,\s*0?\.18\)\s+0(px)?\s+0(px)?\s+0(px)?\s+4px$/i;
const WOVEN_FILTER_AMOUNTS = {
  brightness: { unit: '%', max: 300, start: 120 }, contrast: { unit: '%', max: 300, start: 120 }, saturate: { unit: '%', max: 300, start: 150 },
  grayscale: { unit: '%', max: 100, start: 100 }, invert: { unit: '%', max: 100, start: 100 }, sepia: { unit: '%', max: 100, start: 100 },
  'hue-rotate': { unit: 'deg', max: 360, start: 90 },
};
const WOVEN_EFFECT_TYPES = [['drop', 'Drop shadow'], ['inner', 'Inner shadow'], ['blur', 'Layer blur'], ['backdrop', 'Background blur'],
  ['brightness', 'Brightness'], ['contrast', 'Contrast'], ['saturate', 'Saturation'], ['grayscale', 'Grayscale'], ['hue-rotate', 'Hue rotate'],
  ['invert', 'Invert'], ['sepia', 'Sepia'], ['shape', 'Shape shadow'], ['custom', 'Custom CSS']];
const WOVEN_EFFECT_HELP = { shape: 'Follows the visible shape (transparent PNGs, icons), not the box.', backdrop: 'Blurs what is behind the layer. Needs a see-through fill.' };

function wovenSplitTop(value, comma) {
  const out = []; let depth = 0, cur = '';
  for (const ch of value) {
    if (ch === '(') depth++;
    else if (ch === ')') depth = Math.max(0, depth - 1);
    if (!depth && (comma ? ch === ',' : /\s/.test(ch))) { if (cur.trim()) out.push(cur.trim()); cur = ''; continue; }
    cur += ch;
  }
  if (cur.trim()) out.push(cur.trim());
  return out;
}
function wovenParseShadow(layer) {
  let inset = false, color = '';
  const lengths = [];
  for (const t of wovenSplitTop(layer)) {
    if (/^inset$/i.test(t)) inset = true;
    else if (WOVEN_LENGTH.test(t) && lengths.length < 4) lengths.push(t);
    else if (!color && !/^(calc|min|max|clamp)\(/i.test(t)) color = t;
    else return null;
  }
  if (lengths.length < 2) return null;
  const [x, y, blur = '0px', spread = '0px'] = lengths;
  return { kind: inset ? 'inner' : 'drop', x, y, blur, spread, color };
}
function wovenParseEffects(prop, value) {
  const v = (value || '').trim();
  if (!v || v === 'none') return [];
  const custom = text => ({ kind: 'custom', prop, text });
  if (prop === 'boxShadow') return wovenSplitTop(v, true).filter(l => !WOVEN_PICK_HALO.test(l)).map(l => wovenParseShadow(l) || custom(l));
  return wovenSplitTop(v).map(fn => {
    const m = /^([a-z-]+)\(([\s\S]*)\)$/i.exec(fn);
    if (!m) return custom(fn);
    const name = m[1].toLowerCase(), arg = m[2].trim();
    if (name === 'blur') return WOVEN_LENGTH.test(arg || '0px') ? { kind: prop === 'backdropFilter' ? 'backdrop' : 'blur', amount: arg || '0px' } : custom(fn);
    if (prop === 'filter' && WOVEN_FILTER_AMOUNTS[name]) {
      const n = parseFloat(arg);
      if (!Number.isFinite(n)) return custom(fn);
      if (name === 'hue-rotate') {
        const unit = (/[a-z]+$/i.exec(arg) || ['deg'])[0].toLowerCase();
        const deg = { deg: n, turn: n * 360, rad: n * 180 / Math.PI, grad: n * 0.9 }[unit];
        return deg == null ? custom(fn) : { kind: name, amount: Math.round(deg * 10) / 10 };
      }
      return { kind: name, amount: Math.round((arg.endsWith('%') ? n : n * 100) * 10) / 10 };
    }
    if (prop === 'filter' && name === 'drop-shadow') {
      const s = wovenParseShadow(arg);
      return s && s.kind === 'drop' && s.spread === '0px' ? { kind: 'shape', x: s.x, y: s.y, blur: s.blur, color: s.color } : custom(fn);
    }
    return custom(fn);
  });
}
function wovenEffectsCss(items) {
  const parts = { boxShadow: [], filter: [], backdropFilter: [] };
  for (const it of items) {
    if (it.kind === 'drop' || it.kind === 'inner') parts.boxShadow.push([it.kind === 'inner' && 'inset', it.x, it.y, it.blur, it.spread, it.color].filter(Boolean).join(' '));
    else if (it.kind === 'blur') parts.filter.push('blur(' + it.amount + ')');
    else if (it.kind === 'backdrop') parts.backdropFilter.push('blur(' + it.amount + ')');
    else if (it.kind === 'shape') parts.filter.push('drop-shadow(' + [it.x, it.y, it.blur, it.color].filter(Boolean).join(' ') + ')');
    else if (WOVEN_FILTER_AMOUNTS[it.kind]) parts.filter.push(it.kind + '(' + it.amount + WOVEN_FILTER_AMOUNTS[it.kind].unit + ')');
    else if (it.kind === 'custom' && it.text.trim()) parts[it.prop].push(it.text.trim());
  }
  return { boxShadow: parts.boxShadow.join(', '), filter: parts.filter.join(' '), backdropFilter: parts.backdropFilter.join(' ') };
}
// Retype an effect, keeping the numbers the two types share.
function wovenRetypeEffect(it, kind) {
  const shadow = it.x != null ? it : null;
  if (kind === 'drop' || kind === 'inner') return { kind, x: shadow?.x || '0px', y: shadow?.y || (kind === 'drop' ? '4px' : '2px'), blur: shadow?.blur || (kind === 'drop' ? '12px' : '4px'), spread: shadow?.spread || '0px', color: shadow?.color || 'rgba(0, 0, 0, ' + (kind === 'drop' ? '0.15' : '0.12') + ')' };
  if (kind === 'shape') return { kind, x: shadow?.x || '0px', y: shadow?.y || '4px', blur: shadow?.blur || '8px', color: shadow?.color || 'rgba(0, 0, 0, 0.25)' };
  if (kind === 'blur' || kind === 'backdrop') return { kind, amount: /px$/.test(it.amount || '') ? it.amount : kind === 'blur' ? '4px' : '12px' };
  return { kind, amount: WOVEN_FILTER_AMOUNTS[kind].start };
}

/* Number field whose label scrubs: drag it sideways to change the value
   (Shift = x10), arrows step, Enter / blur commits, Escape reverts. While
   scrubbing or stepping, onPreview paints without recording an edit; one
   onCommit records the result. Non-numeric values (rem, var()) stay text. */
function WovenScrubNumber({ label, title, value, unit = 'px', min = -Infinity, max = Infinity, step = 1, onPreview, onCommit }) {
  const shown = v => { const s = String(v ?? ''); return unit && s.endsWith(unit) && WOVEN_LENGTH.test(s) ? s.slice(0, -unit.length) : s; };
  const [draft, setDraft] = useState(shown(value));
  const pending = React.useRef(false), gesture = React.useRef(null), reverted = React.useRef(false);
  useEffect(() => () => gesture.current?.cancel(), []);
  useEffect(() => { setDraft(shown(value)); pending.current = false; }, [value]);
  const numeric = /^-?(\d+\.?\d*|\.\d+)$/.test(draft.trim());
  const normalize = text => {
    const t = String(text).trim();
    if (/^-?(\d+\.?\d*|\.\d+)$/.test(t)) { const n = Math.min(max, Math.max(min, +t)); return unit === 'px' ? n + 'px' : n; }
    return t;
  };
  const nudge = (base, delta) => {
    const m = /^(-?(?:\d+\.?\d*|\.\d+))([a-z%]*)$/i.exec(String(base).trim());
    const n = Math.round((Math.min(max, Math.max(min, (m ? +m[1] : 0) + delta))) * 100) / 100;
    return m && m[2] && m[2] !== unit ? n + m[2] : String(n);
  };
  const preview = text => { pending.current = true; setDraft(text); onPreview?.(normalize(text)); };
  const commit = () => {
    if (reverted.current) { reverted.current = false; return; }
    const next = normalize(draft);
    pending.current = false;
    if (String(next) !== String(value)) onCommit(next); else onPreview?.(value);
  };
  const scrub = e => {
    if (e.button !== 0) return;
    e.preventDefault();
    const startX = e.clientX, start = draft;
    let moved = false, latest = start;
    gesture.current = WovenInteraction.gesture(e, {
      move: ev => {
        const dx = ev.clientX - startX;
        if (!moved && Math.abs(dx) < 3) return;
        moved = true;
        latest = nudge(start, Math.round(dx / 2) * step * (ev.shiftKey ? 10 : 1)); preview(latest);
      },
      commit: () => { pending.current = false; if (moved && String(normalize(latest)) !== String(value)) onCommit(normalize(latest)); },
      cancel: () => { pending.current = false; setDraft(shown(value)); onPreview?.(value); },
    });
  };
  return html`<label className="woven-scrub" title=${title || label}>
    ${label && html`<span className="woven-scrub-label" onPointerDown=${scrub} aria-hidden="true">${label}</span>`}
    <input aria-label=${title || label} inputMode="decimal" value=${draft}
      onChange=${e => { reverted.current = false; setDraft(e.target.value); }} onBlur=${commit}
      onKeyDown=${e => {
        if (e.key === 'Enter') { e.preventDefault(); e.target.blur(); }
        else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); reverted.current = true; setDraft(shown(value)); if (pending.current) { pending.current = false; onPreview?.(value); } }
        else if (e.key === 'ArrowUp' || e.key === 'ArrowDown') { e.preventDefault(); preview(nudge(draft, (e.key === 'ArrowUp' ? step : -step) * (e.shiftKey ? 10 : 1))); }
      }}/>
    ${(numeric || !draft) && unit && html`<span className="woven-unit">${unit}</span>`}
  </label>`;
}

/* Slider + number for one-value effects (blur radius, filter amounts). The
   slider paints while it moves and records one edit when released. */
function WovenEffectAmount({ effect, onPreview, onCommit }) {
  const blur = effect.kind === 'blur' || effect.kind === 'backdrop';
  const spec = blur ? { unit: 'px', max: 64 } : WOVEN_FILTER_AMOUNTS[effect.kind];
  const value = blur ? parseFloat(effect.amount) || 0 : +effect.amount || 0;
  const [slider, setSlider] = useState(value);
  useEffect(() => { setSlider(value); }, [value]);
  const out = n => blur ? n + 'px' : n;
  const name = WOVEN_EFFECT_TYPES.find(t => t[0] === effect.kind)[1];
  const release = e => { const n = +e.target.value; if (n !== value) onCommit(out(n)); };
  return html`<div className="woven-effect-amount">
    <input type="range" aria-label=${name + ' amount'} min="0" max=${spec.max} step="1" value=${Math.min(slider, spec.max)}
      onChange=${e => { const n = +e.target.value; setSlider(n); onPreview(out(n)); }} onPointerUp=${release} onKeyUp=${release}/>
    <${WovenScrubNumber} title=${name} value=${blur ? effect.amount : value} unit=${spec.unit} min=${0} max=${blur ? Infinity : spec.max}
      onPreview=${v => { setSlider(parseFloat(v) || 0); onPreview(out(parseFloat(v) || 0)); }} onCommit=${v => onCommit(out(parseFloat(v) || 0))}/>
  </div>`;
}

const wovenEffectProp = it => it.kind === 'custom' ? it.prop : it.kind === 'drop' || it.kind === 'inner' ? 'boxShadow' : it.kind === 'backdrop' ? 'backdropFilter' : 'filter';

function WovenEffectsSection({ element, raw, effective, cssVars, onStyle }) {
  // Rows the user switched to "Custom CSS": a view of the same value, so
  // picking it changes nothing until the CSS is edited.
  const [cssRows, setCssRows] = useState(() => new Set());
  useEffect(() => { setCssRows(new Set()); }, [element]);
  const inline = Object.fromEntries(WOVEN_EFFECT_PROPS.map(p => [p, raw(p)]));
  const from = Object.fromEntries(WOVEN_EFFECT_PROPS.map(p => [p, inline[p] || effective(p)]));
  const items = WOVEN_EFFECT_PROPS.flatMap(p => wovenParseEffects(p, from[p]));
  const fromStylesheet = items.length > 0 && WOVEN_EFFECT_PROPS.every(p => !inline[p]);
  const current = wovenEffectsCss(items);
  // Only the properties whose list changed are written; emptying a list
  // writes `none` so a stylesheet effect does not reappear underneath.
  const changes = next => {
    const css = wovenEffectsCss(next), out = {};
    for (const p of WOVEN_EFFECT_PROPS) if (css[p] !== current[p]) out[p] = css[p] || 'none';
    return out;
  };
  const paint = patch => {
    for (const [p, v] of Object.entries(patch)) {
      const name = p.replace(/[A-Z]/g, c => '-' + c.toLowerCase());
      if (v == null || v === '') element.style.removeProperty(name); else element.style.setProperty(name, v);
    }
  };
  const restore = () => paint(Object.fromEntries(WOVEN_EFFECT_PROPS.map(p => [p, inline[p] || null])));
  const commit = next => { setCssRows(new Set()); restore(); const patch = changes(next); if (Object.keys(patch).length) onStyle(patch); };
  // Editing a row as CSS replaces it with whatever that CSS parses into.
  const commitCss = (i, text) => commit(items.flatMap((it, j) => j === i ? wovenParseEffects(wovenEffectProp(it), text) : [it]));
  const preview = next => { restore(); paint(changes(next)); };
  const update = (i, patch) => items.map((it, j) => j === i ? { ...it, ...patch } : it);
  const add = () => commit([...items, wovenRetypeEffect({}, items.some(it => it.kind === 'drop') ? 'inner' : 'drop')]);
  const length = (i, key, label, title, minimum) => html`<${WovenScrubNumber} key=${key} label=${label} title=${title} value=${items[i][key]} min=${minimum}
    onPreview=${v => preview(update(i, { [key]: v }))} onCommit=${v => commit(update(i, { [key]: v }))}/>`;
  const amount = (i, it) => html`<${WovenEffectAmount} effect=${it}
    onPreview=${v => preview(update(i, { amount: v }))} onCommit=${v => commit(update(i, { amount: v }))}/>`;
  return html`<section className="woven-inspector-section woven-effects">
    <div className="woven-section-heading"><strong>Effects</strong>
      ${fromStylesheet && html`<span className="woven-section-meta">From stylesheet</span>`}
      <span className="woven-effects-actions">
        <${WovenVariableButton} element=${element} property="boxShadow" label="Shadow" onStyle=${onStyle}/>
        ${WOVEN_EFFECT_PROPS.some(p => inline[p]) && html`<${WovenIconButton} icon="reset" label="Reset effects to stylesheet" onClick=${() => onStyle({ boxShadow: null, filter: null, backdropFilter: null })}/>`}
        <${WovenIconButton} icon="plus" label="Add effect" onClick=${add}/>
      </span>
    </div>
    ${items.map((it, i) => { const asCss = it.kind === 'custom' || cssRows.has(i); const prop = wovenEffectProp(it); return html`<div key=${i + it.kind} className="woven-effect" role="group" aria-label=${'Effect ' + (i + 1)}>
      <div className="woven-effect-head">
        <select aria-label=${'Effect ' + (i + 1) + ' type'} value=${asCss ? 'custom' : it.kind}
          onChange=${e => e.target.value === 'custom' ? setCssRows(s => new Set(s).add(i)) : commit(items.map((x, j) => j === i ? wovenRetypeEffect(x, e.target.value) : x))}>
          ${WOVEN_EFFECT_TYPES.map(([k, l]) => html`<option key=${k} value=${k}>${l}</option>`)}
        </select>
        <${WovenIconButton} icon="close" label=${'Remove effect ' + (i + 1)} onClick=${() => commit(items.filter((_, j) => j !== i))}/>
      </div>
      ${!asCss && (it.kind === 'drop' || it.kind === 'inner' || it.kind === 'shape') && html`
        <div className="woven-effect-grid">
          ${length(i, 'x', 'X', 'Horizontal offset')}${length(i, 'y', 'Y', 'Vertical offset')}
          ${length(i, 'blur', 'Blur', 'Blur radius', 0)}${it.kind !== 'shape' && length(i, 'spread', 'Spread', 'Spread')}
        </div>
        <${PickedColorField} label=${'Effect ' + (i + 1) + ' color'} value=${it.color} inherited="currentColor" cssVars=${cssVars} onChange=${v => commit(update(i, { color: v }))}/>`}
      ${!asCss && (it.kind === 'blur' || it.kind === 'backdrop' || WOVEN_FILTER_AMOUNTS[it.kind]) && amount(i, it)}
      ${asCss && html`<${PickedTextField} label=${'Effect ' + (i + 1) + ' CSS'} value=${it.kind === 'custom' ? it.text : wovenEffectsCss([it])[prop]}
        placeholder=${prop === 'boxShadow' ? '0 4px 12px rgba(0, 0, 0, .15)' : 'blur(4px)'} onChange=${v => commitCss(i, v)}/>
        <small className="woven-edit-note">${{ boxShadow: 'box-shadow', filter: 'filter', backdropFilter: 'backdrop-filter' }[prop]} value</small>`}
      ${!asCss && WOVEN_EFFECT_HELP[it.kind] && html`<small className="woven-edit-note">${WOVEN_EFFECT_HELP[it.kind]}</small>`}
    </div>`; })}
  </section>`;
}

/* Opacity as a 0-100% slider plus a typed value. A typed decimal up to 1
   ("0.5", ".25") is a fraction; whole numbers and "%" values are percent.
   The slider paints while it moves and records one edit when released. */
function WovenOpacityField({ element, value, onCommit }) {
  const toPct = v => { const t = String(v || '').trim(), n = parseFloat(t); return !t || !Number.isFinite(n) ? null : t.endsWith('%') ? n : n * 100; };
  const current = toPct(value) ?? Math.round(+element.ownerDocument.defaultView.getComputedStyle(element).opacity * 100);
  // The slider shows the element's value except while it is being moved.
  const [drag, setDrag] = useState(null);
  const [draft, setDraft] = useState(String(Math.round(current)));
  const [error, setError] = useState('');
  useEffect(() => { setDraft(String(Math.round(current))); setError(''); }, [current, element]);
  const original = React.useRef(null);
  const paint = n => { if (original.current == null) original.current = element.style.opacity; element.style.opacity = String(n / 100); };
  const unpaint = () => { if (original.current != null) { element.style.opacity = original.current; original.current = null; } };
  const commit = n => {
    unpaint();
    const pct = Math.round(Math.max(0, Math.min(100, n)) * 10) / 10;
    if (pct === Math.round(current * 10) / 10) { setDraft(String(Math.round(current))); return; }
    Promise.resolve(onCommit(String(pct / 100))).then(r => { const msg = r && r.errors && Object.values(r.errors)[0]; if (msg) setError(msg); });
  };
  const typed = () => {
    const t = draft.trim();
    if (!t) return setDraft(String(Math.round(current)));
    const n = parseFloat(t);
    if (!/^(\d+\.?\d*|\.\d+)%?$/.test(t) || !Number.isFinite(n)) { setError('Opacity is a number from 0 to 100%, or a fraction such as 0.5.'); return; }
    commit(!t.endsWith('%') && t.includes('.') && n <= 1 ? n * 100 : n);
  };
  const release = e => { setDrag(null); commit(+e.target.value); };
  return html`<div className=${'woven-effect-amount woven-opacity' + (error ? ' is-invalid' : '')}>
    <input type="range" aria-label="Opacity amount" min="0" max="100" step="1" value=${Math.round(drag ?? current)}
      onChange=${e => { const n = +e.target.value; setDrag(n); setDraft(String(n)); paint(n); }} onPointerUp=${release} onKeyUp=${release}/>
    <label className="woven-scrub" title="Opacity: 0 to 100%, or a fraction such as 0.5">
      <input aria-label="Opacity" aria-invalid=${!!error} inputMode="decimal" value=${draft}
        onChange=${e => { setDraft(e.target.value); setError(''); }} onBlur=${typed}
        onKeyDown=${e => { if (e.key === 'Enter') { e.preventDefault(); e.target.blur(); } }}/>
      <span className="woven-unit">%</span>
    </label>
    ${error && html`<small className="woven-field-error" role="alert">${error}</small>`}
  </div>`;
}

const WOVEN_FONT_WEIGHTS = [[100, 'Thin'], [200, 'Extra light'], [300, 'Light'], [400, 'Regular'], [500, 'Medium'], [600, 'Semibold'], [700, 'Bold'], [800, 'Extra bold'], [900, 'Black']];
function WovenFontWeight({ value, inherited, onCommit }) {
  const num = v => ({ normal: '400', bold: '700' })[v] || v;
  const current = num(value || '');
  const extra = current && !WOVEN_FONT_WEIGHTS.some(([w]) => String(w) === current) ? current : null;
  const shown = num(inherited || '');
  const label = w => (WOVEN_FONT_WEIGHTS.find(([n]) => String(n) === String(w)) || [0, ''])[1];
  return html`<select aria-label="Font weight" value=${current} onChange=${e => onCommit(e.target.value)}>
    <option value="">${shown ? 'Stylesheet (' + shown + ')' : 'From stylesheet'}</option>
    ${WOVEN_FONT_WEIGHTS.map(([w, name]) => html`<option key=${w} value=${String(w)}>${w} ${name}</option>`)}
    ${extra && html`<option value=${extra}>${extra}</option>`}
  </select>`;
}

const wovenFontQuote = family => /^[\w-]+$/.test(family) && !/^\d/.test(family) ? family : '"' + family.replace(/["\\]/g, '') + '"';
const wovenFontGeneric = cat => cat === 'mono' ? 'monospace' : /^serif/.test(cat || '') ? 'serif' : cat === 'script' ? 'cursive' : 'sans-serif';
let wovenFontLibrary = null;
function wovenLoadFontLibrary() {
  if (!wovenFontLibrary) {
    wovenFontLibrary = Promise.all(['/__fonts?scope=global', '/__fonts'].map(url => fetch(apiUrl(url)).then(r => r.ok ? r.json() : null).catch(() => null)))
      .then(lists => {
        const seen = new Set(), out = [];
        for (const item of lists.flatMap(l => (l && Array.isArray(l.items) ? l.items : []))) {
          if (!item.family || seen.has(item.family.toLowerCase())) continue;
          seen.add(item.family.toLowerCase()); out.push(item);
        }
        return out;
      });
    wovenFontLibrary.catch(() => { wovenFontLibrary = null; });
  }
  return wovenFontLibrary;
}

/* Font family combobox: type any CSS font-family, or pick from the design
   system's font variables, the faces this page already loads, and the font
   library. A library face the page does not load yet is added with its
   stylesheet (one edit), so it renders and survives Save. */
function WovenFontField({ element, value, inherited, cssVars, onCommit, onCommand }) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(value || '');
  const [error, setError] = useState('');
  const [library, setLibrary] = useState([]);
  const ref = React.useRef(null);
  useEffect(() => { setDraft(value || ''); setError(''); }, [value, element]);
  useEffect(() => {
    if (!open) return;
    let live = true;
    wovenLoadFontLibrary().then(items => {
      if (!live) return;
      setLibrary(items);
      // Samples render in the real faces (same links the Fonts panel adds).
      for (const base of new Set(items.map(f => apiUrl(f.cssUrl)))) {
        if (document.head.querySelector('link[data-th-font-base="' + base + '"]')) continue;
        const link = document.createElement('link'); link.rel = 'stylesheet'; link.href = base; link.setAttribute('data-th-font-base', base); document.head.appendChild(link);
      }
    });
    const close = e => { if (!ref.current?.contains(e.target)) setOpen(false); };
    document.addEventListener('pointerdown', close);
    requestAnimationFrame(() => ref.current?.querySelector('.woven-font-list')?.scrollIntoView({ block: 'nearest' }));
    return () => { live = false; document.removeEventListener('pointerdown', close); };
  }, [open]);
  const report = r => { const msg = r && r.errors && Object.values(r.errors)[0]; if (msg) setError(msg); };
  const commit = next => { setError(''); try { Promise.resolve(onCommit(next)).then(report); } catch (e) { setError(e.message); } };
  const doc = element.ownerDocument;
  const pageFamilies = [...new Set([...(doc.fonts || [])].map(f => f.family.replace(/^["']|["']$/g, '')))].sort((a, b) => a.localeCompare(b));
  const q = draft.trim().toLowerCase().replace(/["']/g, '');
  const match = s => !q || q === (value || '').toLowerCase().replace(/["']/g, '') || s.toLowerCase().includes(q);
  const groups = [
    ['Design system', Object.entries(cssVars || {}).filter(([k, v]) => /font/i.test(k) && !/size|weight|leading|height|spacing|track/i.test(k) && classifyVarKind(v) === 'font')
      .map(([k, v]) => ({ key: k, label: k, sample: v, value: 'var(' + k + ')' }))],
    ['On this page', pageFamilies.map(f => ({ key: 'page:' + f, label: f, sample: wovenFontQuote(f) + ', system-ui, sans-serif', value: wovenFontQuote(f) }))],
    ['Font library', library.filter(f => !pageFamilies.includes(f.family)).map(f => ({ key: 'lib:' + f.family, label: f.family, sample: wovenFontQuote(f.family), value: wovenFontQuote(f.family) + ', ' + wovenFontGeneric(f.cat), href: f.cssUrl }))],
  ].map(([name, rows]) => [name, rows.filter(r => match(r.label) || match(r.value))]).filter(([, rows]) => rows.length);
  const pick = row => {
    setOpen(false); setDraft(row.value); setError('');
    if (row.href) { try { onCommand('font', { fontFamily: row.value, href: apiUrl(row.href) }); } catch (e) { setError(e.message); } }
    else commit(row.value);
  };
  return html`<div ref=${ref} className=${'woven-font-field' + (error ? ' is-invalid' : '')}>
    <div className="woven-font-input">
      <input className="zoom-inspector-input" role="combobox" aria-expanded=${open} aria-label="Font family" aria-invalid=${!!error}
        value=${draft} placeholder=${inherited || 'Font family'} style=${{ fontFamily: !value || value.startsWith('var(') ? undefined : value + ', system-ui, sans-serif' }}
        onFocus=${() => setOpen(true)} onClick=${() => setOpen(true)}
        onChange=${e => { setDraft(e.target.value); setError(''); setOpen(true); }}
        onBlur=${e => { if (ref.current?.contains(e.relatedTarget)) return; const next = draft.trim(); if (next !== (value || '')) commit(next); }}
        onKeyDown=${e => { if (e.key === 'Enter') { e.preventDefault(); setOpen(false); e.target.blur(); } else if (e.key === 'Escape' && open) { e.stopPropagation(); setOpen(false); } }}/>
      <button type="button" className="woven-font-toggle" tabIndex="-1" aria-label="Show fonts" onClick=${() => setOpen(o => !o)}>⌄</button>
    </div>
    ${open && groups.length > 0 && html`<div className="woven-font-list" role="listbox" aria-label="Fonts">
      ${groups.map(([name, rows]) => html`<${React.Fragment} key=${name}>
        <div className="woven-font-group">${name}</div>
        ${rows.map(row => html`<button key=${row.key} type="button" role="option" aria-selected=${row.value === value} title=${row.value}
          onMouseDown=${e => e.preventDefault()} onClick=${() => pick(row)}>
          <span style=${{ fontFamily: row.sample }}>${row.label}</span>${row.href && html`<small>Adds font</small>`}
        </button>`)}
      <//>`)}
    </div>`}
    ${error && html`<small className="woven-field-error" role="alert">${error}</small>`}
  </div>`;
}

/* Grid tracks as "N x size" (repeat(N, size)); anything else (named lines,
   mixed sizes) stays raw CSS. */
const WOVEN_TRACK_SIZES = [['1fr', 'Equal'], ['minmax(0, 1fr)', 'Equal, can shrink'], ['auto', 'Auto'], ['max-content', 'Fit content']];
function wovenParseTracks(value) {
  const v = (value || '').trim().replace(/minmax\(0px,/g, 'minmax(0,');
  if (!v || v === 'none') return { count: 0, size: '1fr' };
  const m = /^repeat\(\s*(\d+)\s*,\s*(.+)\)$/.exec(v);
  if (m && !/repeat\(|\[/.test(m[2])) return { count: +m[1], size: m[2].trim().replace(/minmax\(0,\s*/, 'minmax(0, ') };
  const parts = wovenSplitTop(v);
  if (parts.length && parts.every(p => p === parts[0]) && !/\[|repeat\(/.test(v)) return { count: parts.length, size: parts[0].replace(/minmax\(0,\s*/, 'minmax(0, ') };
  return null;
}
function WovenTrackField({ label, axis, value, inherited, onCommit }) {
  const parsed = wovenParseTracks(value);
  const [raw, setRaw] = useState(!parsed);
  const [error, setError] = useState('');
  useEffect(() => { setRaw(!parsed); setError(''); }, [value]);
  // Nothing set inline: start from the tracks the stylesheet renders.
  const rendered = wovenSplitTop((inherited || '').trim()).filter(t => t !== 'none').length;
  const fallback = parsed && parsed.count ? parsed : { count: rendered, size: '1fr' };
  const shown = () => String(parsed && parsed.count ? parsed.count : '');
  const [count, setCount] = useState(shown);
  useEffect(() => { setCount(shown()); }, [value, inherited]);
  const report = r => { const msg = r && r.errors && Object.values(r.errors)[0]; if (msg) setError(msg); };
  const write = (n, size) => {
    setError('');
    if (!(n > 0)) { if (value) Promise.resolve(onCommit('')).then(report); return; }
    const next = 'repeat(' + Math.min(48, Math.round(n)) + ', ' + size + ')';
    if (next !== (value || '').replace(/minmax\(0px,/g, 'minmax(0,')) Promise.resolve(onCommit(next)).then(report);
  };
  const sizes = WOVEN_TRACK_SIZES.some(([v]) => v === fallback.size) ? WOVEN_TRACK_SIZES : [...WOVEN_TRACK_SIZES, [fallback.size, fallback.size]];
  const toggle = html`<${WovenIconButton} icon=${raw ? 'grid' : 'text'} label=${raw ? 'Use the ' + axis + ' builder' : 'Edit ' + label + ' as CSS'} onClick=${() => setRaw(r => !r)}/>`;
  if (raw) return html`<div className="woven-track-field is-raw"><div className="woven-track-row">
      <${PickedTextField} label=${label} value=${value} inherited=${inherited} placeholder="repeat(3, 1fr)" onChange=${onCommit}/>${toggle}</div>
      ${!parsed && value && html`<small className="woven-edit-note">The builder makes N equal ${axis}s; this value has other tracks.</small>`}
    </div>`;
  return html`<div className=${'woven-track-field' + (error ? ' is-invalid' : '')}><div className="woven-track-row">
    <label className="woven-scrub" title=${'Number of ' + axis + 's'}>
      <input aria-label=${label + ' count'} inputMode="numeric" value=${count} placeholder=${String(fallback.count || 0)}
        onChange=${e => setCount(e.target.value.replace(/[^\d]/g, ''))} onBlur=${() => write(+count, fallback.size)}
        onKeyDown=${e => {
          if (e.key === 'Enter') { e.preventDefault(); e.target.blur(); }
          else if (e.key === 'ArrowUp' || e.key === 'ArrowDown') { e.preventDefault(); const n = Math.max(0, (+count || 0) + (e.key === 'ArrowUp' ? 1 : -1)); setCount(String(n)); write(n, fallback.size); }
        }}/>
      <span className="woven-unit">×</span>
    </label>
    <select aria-label=${label + ' size'} value=${fallback.size} onChange=${e => write(+count || fallback.count || 1, e.target.value)}>
      ${sizes.map(([v, l]) => html`<option key=${v} value=${v}>${l}</option>`)}
    </select>
    ${toggle}
  </div>${error && html`<small className="woven-field-error" role="alert">${error}</small>`}</div>`;
}

function WovenPropertiesPanel({ picked, styles, computedStyles, onStyle, onNavigate, cssVars, tree, element, onCommand }) {
  const { move, feedback, panel } = useWovenMovement(element, onCommand);
  const previewed = React.useRef({});
  const win = element?.ownerDocument?.defaultView;
  if (!picked || !win || !element.isConnected) return null;
  const cs = win.getComputedStyle(element);
  const parent = picked.parent?.layout;
  const self = picked.self?.layout;
  const display = styles.display || cs.display;
  const flex = display === 'flex' || display === 'inline-flex';
  const grid = display === 'grid' || display === 'inline-grid';
  const parentFlex = /^(inline-)?flex$/.test(parent?.display || '');
  const parentGrid = /^(inline-)?grid$/.test(parent?.display || '');
  const direction = styles.flexDirection || cs.flexDirection;
  const column = direction.startsWith('column');
  const raw = key => styles[key] || element.style[key] || '';
  const effective = key => computedStyles?.[key] || cs[key] || '';
  // Returns onStyle's result: { errors } when the page would drop the value.
  const set = (key, value, extra) => {
    const lengths = /^(gap|rowGap|columnGap|padding|borderWidth|borderRadius|minWidth|maxWidth|minHeight|maxHeight|fontSize|lineHeight|letterSpacing)$/;
    if (lengths.test(key) && value && !/[()]/.test(value)) value = value.trim().split(/\s+/).map(v => /^-?[\d.]+$/.test(v) && key !== 'lineHeight' ? v + 'px' : v).join(' ');
    return onStyle({ [key]: value, ...extra });
  };
  // Paint a picker's color without recording; null puts the inline value back.
  const preview = prop => v => {
    const name = prop.replace(/[A-Z]/g, c => '-' + c.toLowerCase()), saved = previewed.current;
    if (v == null) { if (name in saved) { if (saved[name]) element.style.setProperty(name, saved[name]); else element.style.removeProperty(name); delete saved[name]; } return; }
    if (!(name in saved)) saved[name] = element.style.getPropertyValue(name);
    element.style.setProperty(name, v);
  };
  // A border with no style draws nothing, so a stroke color or weight on one
  // also makes it solid (and 1px rather than the 3px "medium" default).
  const strokeless = ['Top', 'Right', 'Bottom', 'Left'].every(side => /^(none|hidden)$/.test(cs['border' + side + 'Style']));
  const stroke = (key, value) => {
    if (!value || !strokeless) return set(key, value);
    const extra = { borderStyle: 'solid' };
    if (key === 'borderColor' && !raw('borderWidth')) {
      element.style.borderStyle = 'solid';
      if (cs.borderTopWidth === '3px') extra.borderWidth = '1px';
      element.style.borderStyle = styles.borderStyle || '';
    }
    return set(key, value, extra);
  };
  // Fill writes the longhands: a color goes to background-color, so a
  // stylesheet gradient or image stays; a gradient or url() goes to
  // background-image. The shorthand would wipe both.
  const bgImage = v => v && v !== 'none' && v !== 'initial' ? v : '';
  const fillValue = bgImage(element.style.backgroundImage) || (element.style.backgroundColor !== 'initial' && element.style.backgroundColor) || '';
  const fillInherited = bgImage(cs.backgroundImage) || cs.backgroundColor;
  const setFill = v => {
    const value = (v || '').trim();
    if (!value) return onStyle({ background: null, backgroundColor: null, backgroundImage: null });
    const resolved = value.replace(/var\((--[^,)]+)(?:,[^)]*)?\)/g, (m, n) => cssVars?.[n] || m);
    if (/gradient\(|url\(/i.test(resolved)) return onStyle({ backgroundImage: value });
    return onStyle({ backgroundColor: value, ...(bgImage(element.style.backgroundImage) ? { backgroundImage: null } : {}) });
  };
  const size = (axis, mode, value) => onStyle(WovenEdit.sizing(axis, mode, value, parent, self));
  const parentHugs = axis => element.parentElement && WovenEdit.sizeMode(element.parentElement, axis) === 'hug';
  const field = (key, label, placeholder) => html`<${PickedTextField} label=${label} value=${raw(key)} inherited=${effective(key)} placeholder=${placeholder} onChange=${v => set(key, v)}/>`;
  const property = (key, label, child) => html`<${WovenProperty} key=${key} label=${label} property=${key} element=${element} onStyle=${onStyle}>${child || field(key, label)}<//>`;
  const align = (axis, value) => {
    if (parentFlex) {
      const row = !(parent.flexDirection || 'row').startsWith('column');
      if (axis === 'h' ? row : !row) {
        const first = axis === 'h' ? 'marginLeft' : 'marginTop';
        const last = axis === 'h' ? 'marginRight' : 'marginBottom';
        onStyle({ [first]: value === 'start' ? '0px' : 'auto', [last]: value === 'end' ? '0px' : 'auto' });
      } else set('alignSelf', value);
    } else set(axis === 'h' ? 'justifySelf' : 'alignSelf', value);
  };
  const justify = styles.justifyContent || cs.justifyContent;
  const items = styles.alignItems || cs.alignItems;
  const alignValue = n => ['flex-start', 'center', 'flex-end'][n];
  const positionName = (r, c) => ['Top', 'Center', 'Bottom'][r] + ' ' + ['left', 'center', 'right'][c];
  const layoutName = flex ? 'Auto layout' : grid ? 'Grid layout' : 'Layout';
  const hasText = !!element.textContent.trim() || /^(INPUT|TEXTAREA|SELECT)$/.test(element.tagName);
  const directText = !element.children.length || Array.from(element.childNodes).some(n => n.nodeType === 3 && n.textContent.trim());
  const TypographySection = directText ? 'section' : 'details';
  const summary = name => html`<summary><strong>${name}</strong><span className="woven-disclosure-mark">⌄</span></summary>`;
  const sizeNote = WovenEdit.sizingNote(element);
  // Replaced elements and SVG shapes draw their own box, so overflow does
  // nothing on them. The live DOM decides the state, so Undo shows correctly.
  const overflowable = !element.ownerSVGElement && !/^(IMG|VIDEO|AUDIO|CANVAS|IFRAME|EMBED|OBJECT|INPUT|SELECT|TEXTAREA|BR|HR)$/.test(element.tagName);
  const overflowLabels = { visible: 'Visible', crop: 'Crop', y: 'Scroll vertically', x: 'Scroll horizontally', both: 'Scroll both ways' };
  const overflowChosen = element.style.overflow;
  const overflowNow = WovenEdit.overflowMode(element);
  const overflowNote = overflowChosen && WovenEdit.overflowNote(element);
  // Browsers keep a box's scroll offset across overflow changes, and a wheel
  // cannot bring a cropped axis back, so it would stay hiding the content.
  const chooseOverflow = mode => {
    const result = set('overflow', WovenEdit.OVERFLOW[mode] || '');
    const now = WovenEdit.overflowMode(element);
    if (now !== 'y' && now !== 'both') element.scrollTop = 0;
    if (now !== 'x' && now !== 'both') element.scrollLeft = 0;
    return result;
  };
  return html`<div ref=${panel} className="woven-inspector" onKeyDown=${e => { if (e.target.matches('input,textarea,select')) e.stopPropagation(); }}>
    <${WovenSelectionTools} element=${element} picked=${picked} onCommand=${onCommand} onStyle=${onStyle}/>
    ${feedback && html`<div className=${feedback.error ? 'woven-edit-error' : 'woven-edit-note'} role=${feedback.error ? 'alert' : 'status'}>${feedback.message}</div>`}
    ${(parentFlex || parentGrid) && html`<section className="woven-inspector-section">
      <div className="woven-section-heading"><strong>Position</strong><span className="woven-section-meta">In ${parentGrid ? 'grid' : 'auto layout'}</span></div>
      <div className="woven-alignment-toolbar">
        ${[['left','h','start'],['center','h','center'],['right','h','end'],['top','v','start'],['middle','v','center'],['bottom','v','end']].map(([icon,axis,value]) => html`<${WovenIconButton} key=${icon} icon=${icon} label=${'Align ' + icon} onClick=${() => align(axis, value)}/>`)}
        <span className="woven-toolbar-separator"/>
        <${WovenIconButton} icon="up" label="Move earlier" onClick=${() => move('prev')}/>
        <${WovenIconButton} icon="down" label="Move later" onClick=${() => move('next')}/>
      </div>
    </section>`}
    <section className="woven-inspector-section">
      <div className="woven-section-heading"><strong>${layoutName}</strong>
        <span className="woven-section-help" tabIndex="0" title="Hug fits content. Fill uses available parent space. Fixed uses CSS pixels. Size limits still apply." aria-label="Sizing help">?</span>
      </div>
      <div className="woven-layout-flow" role="group" aria-label="Layout flow">
        ${[['flow','Flow','block',false],['row','Horizontal','flex',false],['column','Vertical','flex',true],['grid','Grid','grid',false]].map(([icon,label,value,vertical]) => html`
          <${WovenIconButton} key=${icon} icon=${icon} label=${label + ' layout'} active=${value === 'flex' ? flex && column === vertical : value === 'grid' ? grid : !flex && !grid}
            onClick=${() => onStyle(value === 'flex' ? { display: 'flex', flexDirection: vertical ? 'column' : 'row' } : { display: value })}/>`)}
        ${flex && html`<span className="woven-toolbar-separator"/><${WovenIconButton} icon="wrap" label="Wrap children" active=${(styles.flexWrap || cs.flexWrap) !== 'nowrap'} onClick=${() => set('flexWrap', cs.flexWrap === 'nowrap' ? 'wrap' : 'nowrap')}/>`}
      </div>
      <div className="woven-property-grid woven-dimensions">
        <${WovenDimension} axis="w" mode=${styles.widthMode || WovenEdit.sizeMode(element, 'width')} size=${WovenEdit.dimension(element, 'width')} disabledFill=${parentHugs('width')} onChange=${(mode,value) => size('w',mode,value)}/>
        <${WovenDimension} axis="h" mode=${styles.heightMode || WovenEdit.sizeMode(element, 'height')} size=${WovenEdit.dimension(element, 'height')} disabledFill=${parentHugs('height')} onChange=${(mode,value) => size('h',mode,value)}/>
      </div>
      ${sizeNote && html`<small className="woven-edit-note" role="status">${sizeNote}</small>`}
      <small className="woven-edit-note">Arrows reorder in auto layout and grid. Elsewhere they nudge 1 px, or 10 px with Shift.</small>
      ${flex && html`<div className="woven-auto-layout">
        <div className="woven-alignment-matrix" role="group" aria-label="Align children">
          ${Array.from({length:9},(_,i) => {
            const r = Math.floor(i / 3), c = i % 3;
            const main = column ? r : c, cross = column ? c : r;
            const mainValue = direction.endsWith('reverse') ? alignValue(2 - main) : alignValue(main);
            const active = justify === mainValue && items === alignValue(cross);
            return html`<button key=${i} type="button" aria-label=${positionName(r,c)} title=${positionName(r,c)} aria-pressed=${active} onClick=${() => onStyle({justifyContent:mainValue,alignItems:alignValue(cross)})}><span/><span/><span/></button>`;
          })}
        </div>
        <div className="woven-layout-spacing">
          ${property('gap','Gap')}
          <select aria-label="Distribution" value=${justify} onChange=${e => set('justifyContent',e.target.value)}>
            <option value="normal">Packed</option><option value="flex-start">Packed at start</option><option value="center">Packed at center</option><option value="flex-end">Packed at end</option><option value="space-between">Space between</option><option value="space-around">Space around</option><option value="space-evenly">Space evenly</option>
          </select>
        </div>
      </div>`}
      ${grid && html`<div className="woven-property-grid">${property('columnGap','Column gap')}${property('rowGap','Row gap')}</div>`}
      ${property('padding','Padding',html`<${PickedBoxField} label="Padding" value=${raw('padding')} inherited=${effective('padding')} onChange=${v => set('padding',v)}/>`)}
      ${overflowable && html`<label className="woven-property woven-overflow"><span className="woven-property-label">Overflow</span><select aria-label="Overflow" value=${overflowChosen ? overflowNow : ''} onChange=${e => chooseOverflow(e.target.value)}>
        <option value="">${overflowChosen ? 'From stylesheet' : 'From stylesheet: ' + overflowLabels[overflowNow]}</option>
        ${Object.entries(overflowLabels).map(([value, label]) => html`<option key=${value} value=${value}>${label}</option>`)}
      </select></label>`}
      ${overflowNote && html`<small className="woven-edit-note" role="status">${overflowNote}</small>`}
      <details className="woven-inspector-more">
        ${summary('Layout settings')}
        <div className="woven-section-content">
          <div className="woven-property-grid">${['minWidth','maxWidth','minHeight','maxHeight'].map(key => property(key,({minWidth:'Min width',maxWidth:'Max width',minHeight:'Min height',maxHeight:'Max height'})[key]))}</div>
          ${flex && html`<label className="woven-labeled-row">Cross-axis<select aria-label="Cross-axis alignment" value=${items} onChange=${e => set('alignItems',e.target.value)}>
            <option value="normal">Automatic</option><option value="stretch">Stretch</option><option value="flex-start">Start</option><option value="center">Center</option><option value="flex-end">End</option><option value="baseline">Text baseline</option>
          </select></label><label className="woven-labeled-row">Order<select aria-label="Child order" value=${direction.endsWith('reverse') ? 'reverse' : 'normal'} onChange=${e => set('flexDirection',(column ? 'column' : 'row') + (e.target.value === 'reverse' ? '-reverse' : ''))}><option value="normal">Normal</option><option value="reverse">Reversed</option></select></label>`}
          ${grid && html`${property('gridTemplateColumns','Columns',html`<${WovenTrackField} label="Columns" axis="column" value=${raw('gridTemplateColumns')} inherited=${effective('gridTemplateColumns')} onCommit=${v => set('gridTemplateColumns',v)}/>`)}
            ${property('gridTemplateRows','Rows',html`<${WovenTrackField} label="Rows" axis="row" value=${raw('gridTemplateRows')} inherited=${effective('gridTemplateRows')} onCommit=${v => set('gridTemplateRows',v)}/>`)}`}
          <p className="woven-edit-note">Fill needs available space in the parent. Hug follows the content. Size limits still apply.</p>
          ${(parentHugs('width') || parentHugs('height')) && html`<p className="woven-edit-note">Fill is unavailable where the parent hugs its content.</p>`}
        </div>
      </details>
    </section>
    <section className="woven-inspector-section">
      <div className="woven-section-heading"><strong>Appearance</strong></div>
      <div className="woven-property-grid">
        ${property('opacity','Opacity',html`<${WovenOpacityField} element=${element} value=${raw('opacity')} onCommit=${v => set('opacity', v)}/>`)}
        ${property('borderRadius','Corner radius',html`<${PickedBoxField} label="Corner radius" corners=${true} value=${raw('borderRadius')} inherited=${effective('borderRadius')} onChange=${v => set('borderRadius',v)}/>`)}
      </div>
    </section>
    ${hasText && html`<${TypographySection} className="woven-inspector-section">
      ${directText ? html`<div className="woven-section-heading"><strong>Typography</strong></div>` : summary('Typography')}
      <div className=${directText ? '' : 'woven-section-content'}>
      ${property('fontFamily','Font family',html`<${WovenFontField} element=${element} value=${raw('fontFamily')} inherited=${effective('fontFamily')} cssVars=${cssVars} onCommit=${v => set('fontFamily', v)} onCommand=${onCommand}/>`)}
      <div className="woven-property-grid">${property('fontSize','Size')}${property('fontWeight','Weight',html`<${WovenFontWeight} value=${raw('fontWeight')} inherited=${effective('fontWeight')} onCommit=${v => set('fontWeight', v)}/>`)}</div>
      <div className="woven-property-grid">${property('lineHeight','Line height')}${property('letterSpacing','Letter spacing')}</div>
      <div className="woven-property-color"><${PickedColorField} label="Text color" value=${raw('color')} inherited=${effective('color')} cssVars=${cssVars} onChange=${v => set('color',v)} onPreview=${preview('color')}/><${WovenVariableButton} element=${element} property="color" label="Text color" onStyle=${onStyle}/></div>
      </div>
    <//>`}
    <section className="woven-inspector-section">
      <div className="woven-section-heading"><strong>Fill</strong><${WovenVariableButton} element=${element} property="backgroundColor" label="Fill" onStyle=${onStyle}/></div>
      <${PickedColorField} label="Fill" value=${fillValue} inherited=${fillInherited} cssVars=${cssVars} onChange=${setFill} onPreview=${preview('backgroundColor')}/>
      ${bgImage(cs.backgroundImage) && !bgImage(element.style.backgroundImage) && html`<small className="woven-edit-note">The stylesheet's ${/gradient\(/.test(cs.backgroundImage) ? 'gradient' : 'image'} paints over this color. Enter a gradient to replace it.</small>`}
    </section>
    <section className="woven-inspector-section">
      <div className="woven-section-heading"><strong>Stroke</strong><${WovenVariableButton} element=${element} property="borderColor" label="Stroke" onStyle=${onStyle}/></div>
      <${PickedColorField} label="Stroke" value=${raw('borderColor')} inherited=${effective('borderColor')} cssVars=${cssVars} onChange=${v => stroke('borderColor',v)} onPreview=${preview('borderColor')}/>
      <div className="woven-property-grid">
        ${property('borderWidth','Weight',html`<${PickedBoxField} label="Stroke weight" value=${raw('borderWidth')} inherited=${effective('borderWidth')} onChange=${v => stroke('borderWidth',v)}/>`)}
        <label className="woven-property"><span className="woven-property-label">Style</span><select aria-label="Stroke style" value=${raw('borderStyle') || effective('borderStyle')} onChange=${e => set('borderStyle',e.target.value)}><option value="none">None</option><option value="solid">Solid</option><option value="dashed">Dashed</option><option value="dotted">Dotted</option><option value="double">Double</option></select></label>
      </div>
    </section>
    <${WovenEffectsSection} element=${element} raw=${raw} effective=${effective} cssVars=${cssVars} onStyle=${onStyle}/>
  </div>`;
}

// Elements a layer cannot be dropped into.
const WOVEN_NO_CHILDREN = /^(INPUT|IMG|BR|HR|AREA|BASE|LINK|META|SOURCE|TRACK|WBR|EMBED|PARAM|COL|TEXTAREA|SELECT|SVG|CANVAS|IFRAME|VIDEO|AUDIO|PICTURE|OBJECT)$/i;
function WovenLayersPanel({ element, onNavigate, find, onCommand }) {
  const [addAnchor,setAddAnchor]=useState(null);
  const closeAdd=React.useCallback(()=>setAddAnchor(null),[]);
  const library=useWovenComponentLibrary(element,{ds:!!addAnchor,project:!!addAnchor});
  const [libraryPosition,setLibraryPosition]=useState('after');
  const [libraryError,setLibraryError]=useState('');
  const [query, setQuery] = useState('');
  const [hoverId, setHoverId] = useState(null);
  const highlighted = React.useRef(null);
  const [expanded, setExpanded] = useState(new Set());
  const [collapsed, setCollapsed] = useState(new Set());
  const [, refresh] = useState(0);
  const ref = React.useRef(null);
  const doc = element?.ownerDocument;
  useEffect(() => {
    if (!doc?.body) return;
    const observer = new MutationObserver(() => refresh(n => n + 1));
    observer.observe(doc.body, { subtree:true, childList:true, characterData:true, attributes:true, attributeFilter:['data-name','id','hidden','data-woven-component'] });
    return () => observer.disconnect();
  }, [doc]);
  useEffect(() => {
    if (!element) return;
    const parents = [];
    for (let n = element.parentElement; n && n !== doc.body; n = n.parentElement) parents.push(WovenEdit.identify(n));
    setExpanded(prev => new Set([...prev, ...parents]));
    setCollapsed(prev => new Set([...prev].filter(id => !parents.includes(id))));
  }, [element, doc]);
  const hover = target => {
    highlighted.current?.classList.remove('th-pick-hover');
    highlighted.current = target;
    target?.classList.add('th-pick-hover');
    if (target) WovenComponents.tint(target.ownerDocument, target);
    setHoverId(target ? WovenEdit.identify(target) : null);
  };
  useEffect(() => {
    if (!doc) return;
    let live = true;
    WovenComponents.prime(doc, apiUrl).then(() => { if (live) refresh(n => n + 1); });
    return () => { live = false; };
  }, [doc]);
  // An Add button anywhere opens the popup here. With the preview overlay
  // open over the canvas, only the overlay's own panel answers.
  useEffect(() => {
    const open = e => {
      const overlay = document.querySelector('.zoom-overlay');
      if (overlay && !overlay.contains(ref.current)) return;
      const anchor = e.detail?.anchor;
      setLibraryError(''); setAddAnchor(prev => prev === anchor ? null : anchor);
    };
    window.addEventListener('woven:add-open', open);
    return () => window.removeEventListener('woven:add-open', open);
  }, []);
  // Drag a layer onto another row: before it, after it, or inside it. The
  // same drop serves a drag that starts on the page (the canvas picker reads
  // `__wovenLayers` off the tree element under the pointer).
  const [drop, setDrop] = useState(null);
  const [moveError, setMoveError] = useState('');
  const rowsRef = React.useRef([]);
  const treeRef = React.useRef(null);
  const draggedAt = React.useRef(0);
  const dropApi = useMemo(() => ({
    doc,
    at(x, y, dragged) {
      const hit = document.elementFromPoint(x, y)?.closest?.('.woven-layer-row');
      const row = hit && treeRef.current?.contains(hit) && rowsRef.current.find(r => r.id === hit.getAttribute('data-layer-id'));
      if (!row || !dragged || row.el === dragged || dragged.contains(row.el)) return null;
      const r = hit.getBoundingClientRect(), f = (y - r.top) / Math.max(1, r.height);
      const holds = !WOVEN_NO_CHILDREN.test(row.el.tagName) && (row.el.children.length > 0 || !row.el.textContent.trim());
      return { anchor: row.el, id: row.id, position: holds ? (f < 0.25 ? 'before' : f > 0.75 ? 'after' : 'inside') : f < 0.5 ? 'before' : 'after' };
    },
    mark(next) { setDrop(prev => (prev?.id === next?.id && prev?.position === next?.position) ? prev : next ? { id: next.id, position: next.position } : null); },
  }), [doc]);
  useEffect(() => {
    const tree = treeRef.current;
    if (!tree) return;
    tree.__wovenLayers = dropApi;
    return () => { if (tree.__wovenLayers === dropApi) delete tree.__wovenLayers; };
  });
  const startRowDrag = (e, row) => {
    if (e.button !== 0 || !onCommand) return;
    const sx = e.clientX, sy = e.clientY;
    let active = false, target = null;
    // The click that ends a drag is not a pick. The moves and the release
    // still reach the canvas, which has to see its own gesture finish.
    const move = ev => {
      if (!active) { if (Math.abs(ev.clientX - sx) + Math.abs(ev.clientY - sy) < 5) return; active = true; setMoveError(''); }
      target = dropApi.at(ev.clientX, ev.clientY, row.el); dropApi.mark(target);
    };
    const up = ev => {
      window.removeEventListener('mousemove', move, true); window.removeEventListener('mouseup', up, true);
      dropApi.mark(null);
      if (!active) return;
      const swallow = click => { click.stopPropagation(); click.preventDefault(); };
      window.addEventListener('click', swallow, true);
      setTimeout(() => window.removeEventListener('click', swallow, true), 0);
      draggedAt.current = Date.now();
      if (!target) return;
      try { onCommand('relocate', { element: row.el, anchor: target.anchor, position: target.position }); }
      catch (error) { setMoveError(error.message); }
    };
    window.addEventListener('mousemove', move, true); window.addEventListener('mouseup', up, true);
  };
  useEffect(() => {
    if (!doc) return;
    const style = doc.createElement('style');
    style.setAttribute('data-th-pick-style', 'layers');
    style.textContent = '.th-pick-hover:not(.th-pick-selected){outline:1px dashed #3b82f6!important;outline-offset:2px!important}';
    doc.head.appendChild(style);
    const move = e => setHoverId(e.target?.nodeType === 1 ? WovenEdit.identify(e.target) : null);
    const leave = () => setHoverId(null);
    doc.addEventListener('pointermove', move); doc.addEventListener('pointerleave', leave);
    return () => { style.remove(); highlighted.current?.classList.remove('th-pick-hover');
      doc.removeEventListener('pointermove', move); doc.removeEventListener('pointerleave', leave); };
  }, [doc]);
  useEffect(() => {
    const frame = requestAnimationFrame(() => {
      const row = ref.current?.querySelector('[role="treeitem"][aria-selected="true"]');
      const tree = ref.current?.querySelector('.woven-layer-tree');
      if (!row || !tree) return;
      const r = row.getBoundingClientRect(), t = tree.getBoundingClientRect();
      if (r.top < t.top) tree.scrollTop -= t.top - r.top;
      else if (r.bottom > t.bottom) tree.scrollTop += r.bottom - t.bottom;
    });
    return () => cancelAnimationFrame(frame);
  }, [element, expanded]);
  // Find tab state lives in wovenFindMemo; the Find search bar follows the
  // selected element's own text and any text highlighted in the page, so it
  // is filled in by the time the tab is opened. A pick the Find tab made
  // itself (stepping through on-screen hits) must not rewrite the query.
  const [, rerenderFind] = useState(0);
  wovenFindMemo.rerender = () => rerenderFind(n => n + 1);
  const setFind = wovenFindSet;
  const findPick = React.useRef(null);
  useEffect(() => {
    if (!element || element === findPick.current) return;
    const text = wovenFindOwnText(element);
    if (text && text.length <= 200) setFind({ query: text });
  }, [element]);
  useEffect(() => {
    if (!doc) return;
    const onSelect = () => {
      const sel = doc.getSelection && doc.getSelection();
      const text = sel && !sel.isCollapsed ? String(sel).replace(/\s+/g, ' ').trim() : '';
      if (text && text.length <= 200 && text !== wovenFindMemo.query) setFind({ query: text });
    };
    doc.addEventListener('selectionchange', onSelect);
    return () => doc.removeEventListener('selectionchange', onSelect);
  }, [doc]);
  const findNavigate = el => { findPick.current = el; onNavigate(el); };
  // A match click that opened another page left its target in the memo: show
  // it once that page is the one on screen (this panel may be a fresh mount).
  useEffect(() => {
    const target = wovenFindMemo.reveal;
    if (!target || !doc?.body) return;
    const page = (find && find.path) || doc.querySelector('meta[name="woven-authoring"]')?.content || '';
    if (!wovenFindSamePath(page, target.path)) { if (Date.now() - target.at > 30000) wovenFindMemo.reveal = null; return; }
    wovenFindMemo.reveal = null;
    wovenFindShow(doc, target, findNavigate, setFind, (pages, t) => wovenFindProbeReveal(pages, t, { find, pending: find && find.pendingCount }));
  }, [doc]);
  if (!doc?.body) return null;
  const names = {DIV:'Frame',MAIN:'Main',SECTION:'Section',NAV:'Navigation',HEADER:'Header',FOOTER:'Footer',BUTTON:'Button',A:'Link',P:'Text',SPAN:'Text',IMG:'Image',SVG:'Vector',IFRAME:'Embedded page',INPUT:'Input'};
  const label = n => n.getAttribute('data-name') || n.getAttribute('aria-label') || n.id ||
    (!n.children.length && n.textContent.trim().slice(0,70)) || Array.from(n.classList).find(c => !c.startsWith('th-pick-')) || names[n.tagName] || n.tagName.toLowerCase();
  const children = n => /^(svg|canvas|iframe)$/i.test(n.tagName) ? [] : Array.from(n.children).filter(c => !/^(SCRIPT|STYLE|LINK|META|TEMPLATE|NOSCRIPT)$/.test(c.tagName) && !c.hasAttribute('data-th-pick-style'));
  const needle = query.trim().toLowerCase();
  const tree = n => {
    const name = label(n), descendants = children(n).map(tree);
    return {el:n,id:WovenEdit.identify(n),name,children:descendants,match:name.toLowerCase().includes(needle) || descendants.some(c => c.match)};
  };
  const nodes = children(doc.body).map(tree);
  const rows = [];
  const walk = (nodes, depth, parentId) => nodes.forEach(n => {
    if (needle && !n.match) return;
    const open = needle || !collapsed.has(n.id) && (expanded.has(n.id) || depth < 1);
    rows.push({...n,depth,parentId,open});
    if (open) walk(n.children,depth+1,n.id);
  });
  walk(nodes,0,null);
  rowsRef.current = rows;
  const selectedVisible = rows.some(n => n.el === element);
  const toggle = row => {
    if (row.open) { setCollapsed(s => new Set([...s,row.id])); setExpanded(s => new Set([...s].filter(id => id !== row.id))); }
    else { setExpanded(s => new Set([...s,row.id])); setCollapsed(s => new Set([...s].filter(id => id !== row.id))); }
  };
  const focus = index => ref.current?.querySelectorAll('[role="treeitem"]')[index]?.focus();
  const keyboard = (e,row,index) => {
    if (!['ArrowDown','ArrowUp','ArrowLeft','ArrowRight','Home','End','Enter',' '].includes(e.key)) return;
    e.preventDefault(); e.stopPropagation();
    if (e.key === 'ArrowDown') focus(Math.min(index+1,rows.length-1));
    else if (e.key === 'ArrowUp') focus(Math.max(index-1,0));
    else if (e.key === 'Home') focus(0);
    else if (e.key === 'End') focus(rows.length-1);
    else if (e.key === 'ArrowRight') { if (row.children.length && !row.open) toggle(row); else if (row.children.length) focus(index+1); }
    else if (e.key === 'ArrowLeft') { if (row.children.length && row.open) toggle(row); else focus(rows.findIndex(n => n.id === row.parentId)); }
    else onNavigate(row.el);
  };
  const tab = wovenFindMemo.tab === 'find' ? 'find' : 'layers';
  const tabs = html`<div className="woven-layers-header" role="tablist" aria-label="Layers panel">
    ${[['layers', 'Layers'], ['find', 'Find']].map(([id, label]) => html`<button key=${id} type="button" role="tab" className="woven-layers-tab"
      aria-selected=${tab === id} onClick=${() => setFind({ tab: id })}>${label}</button>`)}
  </div>`;
  // Add: a popup beside the button that opened it; the panel keeps its tab.
  const adding = addAnchor && html`<${WovenPopup} anchor=${addAnchor} title="Add" closeLabel="Close insert" onClose=${closeAdd} className="woven-edit-library">
      <label className="woven-labeled-row">Insert <select aria-label="Insert position" value=${libraryPosition} onChange=${e=>setLibraryPosition(e.target.value)}><option value="before">Before selection</option><option value="after">After selection</option><option value="inside">Inside selection</option></select></label>
      <small className="woven-edit-note">Inserts ${libraryPosition} ${element?.tagName?.toLowerCase() || 'selection'} using its CSS layout.</small>
      <div className="woven-edit-actions">${[['Text','<p>Text</p>'],['Frame','<div style="display:flex;gap:8px;padding:16px;min-width:80px;min-height:48px"></div>']].map(([label,markup])=>html`<button key=${label} onClick=${async()=>{try{await onCommand('insert',{html:markup,position:libraryPosition});}catch(e){setLibraryError(e.message);}}}>${label}</button>`)}</div>
      <${WovenComponentPicker} doc=${doc} lib=${library} scopes=${true} autoFocus=${true} onPick=${async definition=>{try{await onCommand('insert-component',{definition,position:libraryPosition});}catch(e){setLibraryError(e.message);}}}/>
      ${library.libraryError && html`<div role="alert" className="woven-edit-error">${library.libraryError}<button onClick=${library.retryLibrary}>Retry component library</button></div>`}
      ${library.dsError && html`<div role="alert" className="woven-edit-error">${library.dsError}<button onClick=${library.retryDs}>Retry design system</button></div>`}
      ${libraryError && html`<div role="alert" className="woven-edit-error">${libraryError}</div>`}
    <//>`;
  if (tab === 'find') return html`<div className="woven-layers" ref=${ref}>${tabs}
    <${WovenFindPanel} doc=${doc} find=${find} memo=${wovenFindMemo} setFind=${setFind} onNavigate=${findNavigate}/>
    ${adding}
  </div>`;
  return html`<div className="woven-layers" ref=${ref}>
    ${tabs}
    <div className="woven-layer-search"><input type="search" aria-label="Find layer" placeholder="Find a layer..." value=${query} onChange=${e => setQuery(e.target.value)}/></div>
    <div className="woven-layer-tree" role="tree" aria-label="Page layers" ref=${treeRef}>
      ${rows.map((row,i) => html`<div key=${row.id} data-layer-id=${row.id} className=${"woven-layer-row" + (hoverId === row.id ? " is-hover" : "") + (drop?.id === row.id ? " is-drop-" + drop.position : "")} onMouseDown=${e => startRowDrag(e,row)} onPointerEnter=${() => hover(row.el)} onPointerLeave=${() => hover(null)} role="treeitem" aria-level=${row.depth+1} aria-label=${row.name} aria-selected=${row.el===element} aria-expanded=${row.children.length ? !!row.open : undefined} tabIndex=${row.el===element || !selectedVisible && i===0 ? 0 : -1} title=${row.el.tagName.toLowerCase() + ' · ' + row.name} style=${{paddingLeft:8+Math.min(row.depth,12)*12+'px'}} onClick=${() => { if (Date.now() - draggedAt.current > 400) onNavigate(row.el); }} onKeyDown=${e => keyboard(e,row,i)}>
        <button tabIndex="-1" className="woven-layer-chevron" aria-label=${(row.open ? 'Collapse ' : 'Expand ') + row.name} disabled=${!row.children.length} onClick=${e => {e.stopPropagation();toggle(row);}}>${row.children.length ? row.open ? '⌄' : '›' : ''}</button>
        <${WovenInspectorIcon} name=${row.el.matches('[data-woven-component],[data-ds-paste],[data-ds]') || WovenComponents.match(row.el) ? 'component' : /^(P|SPAN|H[1-6]|LABEL|A)$/.test(row.el.tagName) ? 'text' : 'frame'}/>
        <span>${row.name}</span>
      </div>`)}
      ${!rows.length && html`<small>No matching layers.</small>`}
    </div>
    ${moveError && html`<div role="alert" className="woven-edit-error">${moveError}<button onClick=${() => setMoveError('')}>Dismiss</button></div>`}
    ${adding}
  </div>`;
}

/* ── Find & replace across one prototype ──────────────────────────────────────
   The Layers panel's Find tab. Text on a screen is either typed into a page
   (markup, a template string) or read from data (a record in data.js, or any
   object literal). Search reads every text file under source/<prototype>/; a
   hit inside an object literal is shown as its RECORD, so editing that one
   literal updates every screen that renders it. Pure functions first (tests in
   tests/test-edit-find.cjs), the panel after. Nothing here asks an agent:
   replacements are literal writes, conflict-checked against the bytes read. */
const WOVEN_FIND_EXTS = ['html', 'htm', 'svg', 'js', 'mjs', 'cjs', 'jsx', 'ts', 'tsx', 'json'];
const WOVEN_FIND_SKIP = /(^|\/)(QUALITY_REPORT|FIX_PROPOSALS|test-cases)\.json$|\.min\.js$|(^|\/)(node_modules|vendor)\//i;
const WOVEN_FIND_DATA_FILE = /(^|[-_.])(data|seed|seeds|mock|mocks|fixtures?|db|database|records?|demo)([-_.]|$)/i;
const WOVEN_FIND_ENTITIES = {
  '&': ['&amp;'], '<': ['&lt;'], '>': ['&gt;'], '"': ['&quot;'], "'": ['&apos;'], '\u00a0': ['&nbsp;'],
  '\u2013': ['&ndash;'], '\u2014': ['&mdash;'], '\u2018': ['&lsquo;'], '\u2019': ['&rsquo;'], '\u201c': ['&ldquo;'],
  '\u201d': ['&rdquo;'], '\u2026': ['&hellip;'], '\u00a9': ['&copy;'], '\u00ae': ['&reg;'], '\u2122': ['&trade;'],
  '\u00d7': ['&times;'], '\u00b7': ['&middot;'], '\u2022': ['&bull;'], '\u2192': ['&rarr;'], '\u2190': ['&larr;'],
};
// Attributes whose values are text a person reads. Everything else in a tag
// (class, href, path data) is code, and a word query must not rewrite it.
const WOVEN_FIND_TEXT_ATTR = /^(alt|title|placeholder|aria-label|aria-description|aria-placeholder|value|label|content|summary|data-(?!th-|woven|zoom)[\w-]+)$/i;

/* A whitespace-tolerant regex for `query`. Rendered text collapses runs of
   whitespace that the source may wrap across lines. `markup` also accepts each
   character's HTML entity spellings, since the DOM shows "&" where the file
   says "&amp;". */
function wovenFindPattern(query, matchCase, markup) {
  const text = String(query || '').replace(/\s+/g, ' ').trim();
  if (!text) return null;
  const esc = s => s.replace(/[.*+?^${}()|[\]\\/]/g, '\\$&');
  let source = '';
  for (const ch of text) {
    if (ch === ' ') { source += markup ? '(?:\\s|&nbsp;|&#160;)+' : '\\s+'; continue; }
    const alts = [esc(ch)];
    if (markup) {
      const cp = ch.codePointAt(0);
      for (const e of WOVEN_FIND_ENTITIES[ch] || []) alts.push(esc(e));
      if (cp > 127 || WOVEN_FIND_ENTITIES[ch]) alts.push('&#0*' + cp + ';', '&#[xX]0*' + cp.toString(16) + ';', '&#[xX]0*' + cp.toString(16).toUpperCase() + ';');
    }
    source += alts.length > 1 ? '(?:' + alts.join('|') + ')' : alts[0];
  }
  return new RegExp(source, 'gu' + (matchCase ? '' : 'i'));
}

/* Decodes a JS string literal body. `map[i]` is the raw offset where decoded
   unit i starts (null when there is no escape, so raw IS the value): a hit in
   the decoded text maps back to exactly the bytes that spell it, and a replace
   leaves every other escape in the string as the author wrote it. */
function wovenFindDecode(raw) {
  if (!raw.includes('\\')) return { value: raw, map: null };
  const breaks = ['\r\n', '\n', '\r', String.fromCharCode(0x2028), String.fromCharCode(0x2029)];
  const named = { n: '\n', t: '\t', r: '\r', b: '\b', f: '\f', v: '\v', 0: '\0' };
  let value = '';
  const map = [];
  for (let i = 0; i < raw.length;) {
    let out = raw[i], len = 1;
    if (raw[i] === '\\' && i + 1 < raw.length) {
      const e = /^(u\{[0-9a-fA-F]+\}|u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2}|\r\n|[\s\S])/.exec(raw.slice(i + 1, i + 12))[0];
      len = 1 + e.length;
      if (e[0] === 'u' && e.length > 1) { try { out = String.fromCodePoint(parseInt(e[1] === '{' ? e.slice(2, -1) : e.slice(1), 16)); } catch { out = e; } }
      else if (e[0] === 'x' && e.length > 1) out = String.fromCharCode(parseInt(e.slice(1), 16));
      else out = breaks.includes(e) ? '' : named[e] ?? e;
    }
    for (let k = 0; k < out.length; k++) map.push(i);
    value += out; i += len;
  }
  map.push(raw.length);
  return { value, map };
}
function wovenFindEncode(value, quote) {
  const s = String(value).replace(/\\/g, '\\\\');
  if (quote === '`') return s.replace(/`/g, '\\`').replace(/\$\{/g, '\\${');
  return s.replace(quote === '"' ? /"/g : /'/g, '\\' + quote).replace(/\n/g, '\\n').replace(/\r/g, '\\r')
    .replace(/\t/g, '\\t').replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');
}
function wovenFindEscapeMarkup(value, quote) {
  const s = String(value).replace(/&/g, '&amp;');
  if (quote === '"') return s.replace(/"/g, '&quot;');
  if (quote === "'") return s.replace(/'/g, '&#39;');
  return s.replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(quote === '' ? /["'\s]/g : /$^/g, c => '&#' + c.charCodeAt(0) + ';');
}
function wovenFindUnescapeMarkup(s) {
  const named = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ', ndash: '\u2013', mdash: '\u2014', lsquo: '\u2018', rsquo: '\u2019', ldquo: '\u201c', rdquo: '\u201d', hellip: '\u2026', copy: '\u00a9', reg: '\u00ae', trade: '\u2122', times: '\u00d7', middot: '\u00b7', bull: '\u2022', rarr: '\u2192', larr: '\u2190' };
  return String(s).replace(/&(#[xX][0-9a-fA-F]+|#\d+|[a-zA-Z]+);/g, (m, e) => {
    try {
      if (e[0] === '#') return String.fromCodePoint(e[1] === 'x' || e[1] === 'X' ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10));
    } catch { return m; }
    return named[e] ?? m;
  });
}

/* Tokenizes JavaScript (or JSON) between `from` and `to`. Returns every string
   segment (quoted strings, and each static part of a template literal) and the
   top-level token stream the record pass reads. Tokens inside a template's
   `${...}` are not structure, so they stay out of `tokens`; their strings are
   still searchable. */
function wovenScanJs(src, from = 0, to = src.length) {
  const strings = [], tokens = [];
  let prev = null;
  const regexAllowed = () => !prev || (prev.t === 'p' && !/^[)\]}]$/.test(prev.v)) ||
    (prev.t === 'id' && /^(return|typeof|instanceof|in|of|new|delete|void|throw|case|do|else|yield|await)$/.test(prev.v));
  const emit = (tok, nested) => { if (!nested) tokens.push(tok); prev = tok; };
  function template(i, nested) {
    const parts = [];
    let j = i + 1, part = j;
    while (j < to && src[j] !== '`') {
      if (src[j] === '\\') { j += 2; continue; }
      if (src[j] === '$' && src[j + 1] === '{') { parts.push([part, j]); j = code(j + 2, true); part = j; continue; }
      j++;
    }
    parts.push([part, Math.min(j, to)]);
    const simple = parts.length === 1;
    const tok = { t: simple ? 'str' : 'tpl', q: '`', start: i, end: Math.min(j + 1, to), si: simple ? strings.length : -1 };
    for (const [a, b] of parts) { const raw = src.slice(a, b); strings.push({ start: a, end: b, q: '`', raw, ...wovenFindDecode(raw) }); }
    emit(tok, nested);
    return tok.end;
  }
  function code(i, nested) {
    let depth = 0;
    while (i < to) {
      const c = src[i];
      if (c === ' ' || c === '\n' || c === '\t' || c === '\r') { i++; continue; }
      if (c === '/' && src[i + 1] === '/') { const e = src.indexOf('\n', i); i = e < 0 || e > to ? to : e; continue; }
      if (c === '/' && src[i + 1] === '*') { const e = src.indexOf('*/', i + 2); i = e < 0 || e > to ? to : e + 2; continue; }
      if (c === '"' || c === "'") {
        let j = i + 1;
        while (j < to && src[j] !== c && src[j] !== '\n') j += src[j] === '\\' ? 2 : 1;
        const raw = src.slice(i + 1, Math.min(j, to));
        emit({ t: 'str', q: c, start: i, end: Math.min(j + 1, to), si: strings.length }, nested);
        strings.push({ start: i + 1, end: i + 1 + raw.length, q: c, raw, ...wovenFindDecode(raw) });
        i = Math.min(j + 1, to); continue;
      }
      if (c === '`') { i = template(i, nested); continue; }
      if (c === '/' && regexAllowed()) {
        let j = i + 1, cls = false;
        while (j < to && src[j] !== '\n') {
          if (src[j] === '\\') { j += 2; continue; }
          if (src[j] === '[') cls = true; else if (src[j] === ']') cls = false; else if (src[j] === '/' && !cls) break;
          j++;
        }
        j++; while (j < to && /[a-z]/i.test(src[j])) j++;
        prev = { t: 're' }; i = j; continue;
      }
      if (/[0-9]/.test(c) || (c === '.' && /[0-9]/.test(src[i + 1] || ''))) {
        const m = /^(?:0[xXbBoO][0-9a-fA-F_]+|(?:\d[\d_]*\.?[\d_]*|\.\d[\d_]*)(?:[eE][+-]?\d+)?)n?/.exec(src.slice(i, i + 64));
        const len = m ? m[0].length : 1;
        emit({ t: 'num', v: src.slice(i, i + len), start: i, end: i + len }, nested);
        i += len; continue;
      }
      if (/[A-Za-z_$]/.test(c) || c.charCodeAt(0) > 127) {
        let j = i + 1;
        while (j < to && (/[\w$]/.test(src[j]) || src.charCodeAt(j) > 127)) j++;
        emit({ t: 'id', v: src.slice(i, j), start: i, end: j }, nested);
        i = j; continue;
      }
      if (nested && c === '{') depth++;
      if (nested && c === '}') { if (depth === 0) return i + 1; depth--; }
      const v = src.startsWith('...', i) ? '...' : c;
      emit({ t: 'p', v, start: i, end: i + v.length }, nested);
      i += v.length;
    }
    return i;
  }
  code(from, false);
  return { strings, tokens };
}

/* Object and array literals in a token stream, each with its primitive
   members: `key: "literal"` for objects, bare literals for arrays. A string
   that is one of those members is DATA - the record it sits in is what a
   screen reads. Function bodies parse as memberless objects and fall away. */
function wovenJsRecords(tokens, strings) {
  const containers = [], stack = [], fieldOf = new Map();
  const isKey = t => t && (t.t === 'id' || t.t === 'num' || (t.t === 'str' && t.q !== '`'));
  const keyName = t => t.t === 'str' ? strings[t.si].value : t.v;
  const opens = t => t && t.t === 'p' && (t.v === '{' || t.v === ',');
  const literal = t => t && (t.t === 'str' || t.t === 'num' || (t.t === 'id' && /^(true|false|null)$/.test(t.v)));
  for (let k = 0; k < tokens.length; k++) {
    const t = tokens[k], prev = tokens[k - 1], prev2 = tokens[k - 2], top = stack[stack.length - 1];
    const keyed = top && top.kind === 'object' && prev && prev.t === 'p' && prev.v === ':' && isKey(prev2) && opens(tokens[k - 3]);
    const listed = top && top.kind === 'array' && prev && prev.t === 'p' && (prev.v === '[' || prev.v === ',');
    if (t.t === 'p' && (t.v === '{' || t.v === '[')) {
      const c = { id: containers.length, kind: t.v === '[' ? 'array' : 'object', start: t.start, end: -1,
        parent: top ? top.id : -1, key: null, name: null, fields: [], children: [], commas: 0 };
      if (keyed) c.key = keyName(prev2);
      else if (listed) c.key = top.commas;
      else if (prev && prev.t === 'p' && prev.v === '=' && prev2 && prev2.t === 'id') c.name = prev2.v;
      if (top) top.children.push(c.id);
      containers.push(c); stack.push(c); continue;
    }
    if (t.t === 'p' && (t.v === '}' || t.v === ']')) { if (top) { top.end = t.end; stack.pop(); } continue; }
    if (t.t === 'p' && t.v === ',') { if (top) top.commas++; continue; }
    if (!literal(t)) continue;
    const next = tokens[k + 1];
    if (!next || next.t !== 'p' || (next.v !== ',' && next.v !== (top && top.kind === 'array' ? ']' : '}'))) continue;
    if (!keyed && !listed) continue;
    const field = { key: keyed ? keyName(prev2) : top.commas, tok: t };
    top.fields.push(field);
    if (t.t === 'str') fieldOf.set(t.si, { cid: top.id, field });
  }
  return { containers, fieldOf };
}

/* The record a data string belongs to, flattened for the editor: an object's
   own literals plus any short list of literals it holds (`schedule[0]`). */
function wovenFindRecord(text, structure, strings, si) {
  const at = structure.fieldOf.get(si);
  if (!at) return null;
  const { containers } = structure;
  let owner = containers[at.cid];
  if (owner.kind === 'array' && owner.parent >= 0 && owner.key != null && containers[owner.parent].kind === 'object') owner = containers[owner.parent];
  const fieldRow = (key, f) => {
    const t = f.tok, raw = text.slice(t.start, t.end);
    const type = t.t === 'str' ? 'string' : t.t === 'num' ? 'number' : t.v === 'null' ? 'null' : 'boolean';
    return { id: t.start, key: String(key), start: t.start, end: t.end, raw, type, q: t.q || null,
      value: t.t === 'str' ? strings[t.si].value : t.v, hit: t.si === si };
  };
  const label = c => c.name != null ? c.name : typeof c.key === 'number' ? '[' + c.key + ']' : c.key;
  const fields = owner.fields.map(f => fieldRow(owner.kind === 'array' ? '[' + f.key + ']' : f.key, f));
  for (const cid of owner.children) {
    const list = containers[cid];
    if (list.kind !== 'array' || list.children.length || !list.fields.length || list.fields.length > 20) continue;
    for (const f of list.fields) fields.push(fieldRow(label(list) + '[' + f.key + ']', f));
  }
  const chain = [];
  for (let c = owner; c; c = c.parent >= 0 ? containers[c.parent] : null) {
    const seg = label(c);
    if (seg == null) continue;
    chain.unshift(typeof c.key === 'number' && c.name == null ? seg : (chain.length || c.parent >= 0 ? '.' : '') + seg);
  }
  const named = fields.find(f => f.type === 'string' && /^(name|title|label|fullName|displayName|heading|subject)$/i.test(f.key));
  return { key: owner.start, where: chain.join('').replace(/^\./, ''), title: (named || fields.find(f => f.hit) || {}).value || '',
    fields: fields.slice(0, 40), more: Math.max(0, fields.length - 40) };
}

/* The searchable parts of an HTML/SVG file: text between tags, the values of
   text attributes, and the bodies of JavaScript script blocks (searched as
   code). Styles and comments are skipped. */
function wovenScanMarkup(src, from = 0, to = src.length) {
  const ranges = [], scripts = [], lower = src.toLowerCase();
  let i = from, textStart = from;
  const text = (a, b) => { if (b > a) ranges.push({ start: a, end: b, quote: null }); };
  while (i < to) {
    const lt = src.indexOf('<', i);
    if (lt < 0 || lt >= to) break;
    if (src.startsWith('<!--', lt)) { text(textStart, lt); const e = src.indexOf('-->', lt + 4); i = textStart = e < 0 || e >= to ? to : e + 3; continue; }
    const m = /^<\/?([A-Za-z][\w:-]*)|^<[!?]/.exec(src.slice(lt, lt + 64));
    if (!m) { i = lt + 1; continue; }
    text(textStart, lt);
    let j = lt + 1, q = null;
    while (j < to) { const c = src[j]; if (q) { if (c === q) q = null; } else if (c === '"' || c === "'") q = c; else if (c === '>') break; j++; }
    const tagEnd = Math.min(j + 1, to), tag = src.slice(lt, tagEnd), name = (m[1] || '').toLowerCase();
    if (name && tag[1] !== '/') {
      const attr = /\s([^\s"'=<>\/`]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+))/g;
      let a;
      while ((a = attr.exec(tag))) {
        if (!WOVEN_FIND_TEXT_ATTR.test(a[1])) continue;
        const value = a[2] ?? a[3] ?? a[4], quote = a[2] != null ? '"' : a[3] != null ? "'" : '';
        const start = lt + a.index + a[0].length - value.length - (quote ? 1 : 0);
        ranges.push({ start, end: start + value.length, quote });
      }
      if (name === 'script' || name === 'style') {
        const close = lower.indexOf('</' + name, tagEnd), end = close < 0 || close > to ? to : close;
        const type = ((/\stype\s*=\s*["']?([^"'\s>]+)/i.exec(tag) || [])[1] || '').toLowerCase();
        if (name === 'script' && (!type || /javascript|ecmascript|module|babel|jsx|json/.test(type))) scripts.push([tagEnd, end]);
        else if (name === 'script' && /html|template/.test(type)) { const inner = wovenScanMarkup(src, tagEnd, end); ranges.push(...inner.ranges); scripts.push(...inner.scripts); }
        i = textStart = end; continue;
      }
    }
    i = textStart = tagEnd;
  }
  text(textStart, to);
  return { ranges, scripts };
}

/* Every hit of `query` in one file. String hits carry their segment so a
   replace can re-encode it; hits inside an object literal also carry their
   record. */
function wovenFindInSource(path, text, query, matchCase) {
  const plain = wovenFindPattern(query, matchCase, false), markup = wovenFindPattern(query, matchCase, true);
  const out = { hits: [], records: [] };
  if (!plain || typeof text !== 'string') return out;
  const ext = (path.split('.').pop() || '').toLowerCase();
  const base = path.split('/').pop().replace(/\.[^.]+$/, '');
  const dataFile = ext === 'json' || WOVEN_FIND_DATA_FILE.test(base);
  const newlines = [];
  for (let i = text.indexOf('\n'); i >= 0; i = text.indexOf('\n', i + 1)) newlines.push(i);
  const lineAt = pos => { let lo = 0, hi = newlines.length; while (lo < hi) { const mid = (lo + hi) >> 1; if (newlines[mid] < pos) lo = mid + 1; else hi = mid; } return lo + 1; };
  const clip = (s, tail) => { const v = s.replace(/\s+/g, ' '); return tail ? (v.length > 32 ? v.slice(0, 32) + '...' : v) : (v.length > 32 ? '...' + v.slice(-32) : v); };
  const records = new Map();
  const searchJs = (from, to) => {
    const scan = wovenScanJs(text, from, to);
    const structure = wovenJsRecords(scan.tokens, scan.strings);
    scan.strings.forEach((seg, si) => {
      plain.lastIndex = 0;
      for (let m; (m = plain.exec(seg.value));) {
        if (!m[0]) { plain.lastIndex++; continue; }
        const at = k => seg.start + (seg.map ? seg.map[k] : k), start = at(m.index);
        const hit = { id: path + ':' + start, kind: 'string', path, seg: { start: seg.start, end: seg.end, q: seg.q, raw: seg.raw },
          start, end: at(m.index + m[0].length), line: lineAt(start),
          before: clip(seg.value.slice(Math.max(0, m.index - 40), m.index), false), match: m[0], after: clip(seg.value.slice(m.index + m[0].length, m.index + m[0].length + 40), true) };
        const record = structure.fieldOf.has(si) && wovenFindRecord(text, structure, scan.strings, si);
        if (record) {
          hit.record = record.key;
          const known = records.get(record.key);
          if (!known) records.set(record.key, { ...record, path, data: dataFile });
          else known.fields.forEach(f => { if (f.id === record.fields.find(r => r.hit)?.id) f.hit = true; });
        }
        out.hits.push(hit);
      }
    });
  };
  if (/^(html?|svg)$/.test(ext)) {
    const { ranges, scripts } = wovenScanMarkup(text);
    for (const r of ranges) {
      const slice = text.slice(r.start, r.end);
      markup.lastIndex = 0;
      for (let m; (m = markup.exec(slice));) {
        if (!m[0]) { markup.lastIndex++; continue; }
        const start = r.start + m.index;
        out.hits.push({ id: path + ':' + start, kind: 'markup', path, quote: r.quote, start, end: start + m[0].length, raw: m[0], line: lineAt(start),
          before: clip(wovenFindUnescapeMarkup(slice.slice(Math.max(0, m.index - 40), m.index)), false), match: wovenFindUnescapeMarkup(m[0]),
          after: clip(wovenFindUnescapeMarkup(slice.slice(m.index + m[0].length, m.index + m[0].length + 40)), true) });
      }
    }
    for (const [a, b] of scripts) searchJs(a, b);
  } else searchJs(0, text.length);
  out.hits.sort((a, b) => a.start - b.start);
  out.records = [...records.values()];
  return out;
}

/* Applies the chosen hits of ONE file. Throws when the bytes under a hit moved
   since the search, so a stale result can never write over newer work. */
function wovenFindApply(text, hits, replacement) {
  const edits = hits.map(h => {
    const stale = h.kind === 'markup' ? text.slice(h.start, h.end) !== h.raw : text.slice(h.seg.start, h.seg.end) !== h.seg.raw;
    if (stale) throw new Error('The file changed since the search. Search again.');
    return { start: h.start, end: h.end, text: h.kind === 'markup' ? wovenFindEscapeMarkup(replacement, h.quote) : wovenFindEncode(replacement, h.seg.q) };
  });
  return wovenFindSplice(text, edits);
}
function wovenFindSplice(text, edits) {
  edits.sort((a, b) => b.start - a.start);
  for (let i = 1; i < edits.length; i++) if (edits[i].end > edits[i - 1].start) throw new Error('Two replacements overlap. Search again.');
  let out = text;
  for (const e of edits) out = out.slice(0, e.start) + e.text + out.slice(e.end);
  return out;
}
/* A record field's new source literal, in the field's own type and quotes. */
function wovenFindLiteral(field, value) {
  if (field.type === 'string') return field.q + wovenFindEncode(value, field.q) + field.q;
  const v = String(value).trim();
  if (field.type === 'number') {
    if (!/^-?(\d[\d_]*\.?\d*|\.\d+)([eE][+-]?\d+)?$/.test(v)) throw new Error('"' + field.key + '" must be a number.');
    return v;
  }
  if (field.type === 'boolean') {
    if (v !== 'true' && v !== 'false') throw new Error('"' + field.key + '" must be true or false.');
    return v;
  }
  if (field.type === 'null') {
    if (!v || v === 'null') return 'null';
    if (v === 'true' || v === 'false' || /^-?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/.test(v)) return v;
    return '"' + wovenFindEncode(String(value), '"') + '"';
  }
  return field.raw;
}
function wovenRecordApply(text, record, values) {
  const edits = [];
  for (const f of record.fields) {
    if (!(f.id in values) || values[f.id] === f.value) continue;
    if (text.slice(f.start, f.end) !== f.raw) throw new Error('The data file changed since the search. Search again.');
    edits.push({ start: f.start, end: f.end, text: wovenFindLiteral(f, values[f.id]) });
  }
  return wovenFindSplice(text, edits);
}

/* ── Find tab: which screen shows a hit ────────────────────────────────────── */
// A quoted file name in a page or script: script src, import, fetch.
const WOVEN_FIND_REF = /["'`]([^"'`\s<>]+?\.(?:m?js|cjs|jsx|tsx?|json))(?:[?#][^"'`\s<>]*)?["'`]/g;
function wovenFindResolve(from, ref) {
  let target = ref;
  try { target = decodeURIComponent(ref); } catch {}
  const parts = target.startsWith('/') ? [] : from.split('/').slice(0, -1);
  for (const p of target.split('/')) { if (p === '..') parts.pop(); else if (p && p !== '.') parts.push(p); }
  return parts.join('/');
}
/* The scanned files `path` names. `known` is the Set of scanned paths. */
function wovenFindRefs(path, text, known) {
  const out = new Set();
  WOVEN_FIND_REF.lastIndex = 0;
  for (let m; (m = WOVEN_FIND_REF.exec(text));) {
    if (/^[a-z][\w+.-]*:|^\/\//i.test(m[1])) continue;
    const target = wovenFindResolve(path, m[1]);
    if (target !== path && known.has(target)) out.add(target);
  }
  return [...out];
}
/* The pages that show a script or data file: the ones that load it first,
   then the ones that load a script that loads it. `refs`: path -> paths. */
function wovenFindPagesFor(path, refs) {
  const users = new Map();
  for (const [from, list] of Object.entries(refs || {})) for (const to of list) {
    if (!users.has(to)) users.set(to, []);
    users.get(to).push(from);
  }
  const pages = [], seen = new Set([path]);
  for (let level = [path]; level.length;) {
    const next = [], found = [];
    for (const p of level) for (const u of users.get(p) || []) {
      if (seen.has(u)) continue;
      seen.add(u);
      (/\.html?$/i.test(u) ? found : next).push(u);
    }
    pages.push(...found.sort());
    level = next;
  }
  return pages;
}
/* A markup hit before <body> sits in the head: the title or metadata. */
function wovenFindInHead(text, hit) {
  if (hit.kind !== 'markup') return false;
  const body = text.search(/<body[\s>]/i);
  return body > hit.start;
}
/* The element a markup hit sits in, read from the source: tag, classes, id.
   A text hit belongs to the nearest unclosed tag before it, an attribute hit
   to the tag it is written in. */
const WOVEN_FIND_VOID = /^(area|base|br|col|embed|hr|img|input|link|meta|param|source|track|wbr)$/i;
const WOVEN_FIND_TAG = /<(\/?)([a-zA-Z][\w:-]*)((?:[^>"']|"[^"]*"|'[^']*')*)>/g;
function wovenFindTagAt(text, hit) {
  if (hit.kind !== 'markup') return null;
  const read = m => {
    const attr = name => { const a = new RegExp('\\s' + name + '\\s*=\\s*(?:"([^"]*)"|\'([^\']*)\'|([^\\s>]+))', 'i').exec(m[3]); return a ? a[1] ?? a[2] ?? a[3] : ''; };
    return { tag: m[2].toLowerCase(), classes: attr('class').split(/\s+/).filter(Boolean), id: attr('id') };
  };
  if (hit.quote != null) {
    const lt = text.lastIndexOf('<', hit.start), gt = text.indexOf('>', hit.end);
    const m = lt < 0 || gt < 0 ? null : new RegExp(WOVEN_FIND_TAG.source).exec(text.slice(lt, gt + 1));
    return m && !m[1] ? read(m) : null;
  }
  const tags = [...text.slice(Math.max(0, hit.start - 20000), hit.start).matchAll(WOVEN_FIND_TAG)];
  let depth = 0;
  for (let i = tags.length - 1; i >= 0; i--) {
    const m = tags[i];
    if (m[1]) depth++;
    else if (WOVEN_FIND_VOID.test(m[2]) || /\/\s*$/.test(m[3])) continue;
    else if (depth) depth--;
    else return read(m);
  }
  return null;
}
// Identical hit text (repeated table rows) is told apart by source order.
const wovenFindContext = h => (h.before.replace(/^\.\.\./, '') + h.match + h.after.replace(/\.\.\.$/, '')).replace(/\s+/g, ' ').trim().toLowerCase();

/* ── Find tab: IO + panel ──────────────────────────────────────────────────── */
// One Find state for the editor: it outlives the panel, which unmounts when a
// write reloads the page under it (and on every tool switch in edit mode).
// `reveal` is a match waiting for the page a click opened; `revealed` the
// last match shown, which a repeat click steps past when it was not found.
const wovenFindMemo = { tab: 'layers', query: '', replacement: '', replaceOpen: false, matchCase: false,
  root: '', results: null, excluded: new Set(), collapsed: new Set(), busy: false, notice: null, reveal: null, revealed: null,
  probe: null, rerender: null };
// The probe outlives the panel that started it: it writes through the panel
// mounted now.
const wovenFindSet = patch => { Object.assign(wovenFindMemo, patch); if (wovenFindMemo.rerender) wovenFindMemo.rerender(); };
const wovenFindSamePath = (a, b) => { try { return decodeURI(a || '') === decodeURI(b || ''); } catch { return a === b; } };

function wovenFindOwnText(el) {
  if (!el || !el.tagName) return '';
  if (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') return (el.value || el.getAttribute('placeholder') || '').trim();
  if (el.tagName === 'IMG') return (el.getAttribute('alt') || '').trim();
  let own = '';
  for (const n of el.childNodes) if (n.nodeType === 3) own += n.nodeValue;
  return own.replace(/\s+/g, ' ').trim();
}
function wovenFindOnScreen(doc, query, matchCase) {
  const re = wovenFindPattern(query, matchCase, false);
  if (!re || !doc || !doc.body) return [];
  const found = [], walk = doc.createTreeWalker(doc.body, 1);
  for (let el = walk.nextNode(); el; el = walk.nextNode()) {
    if (/^(SCRIPT|STYLE|TEMPLATE|NOSCRIPT)$/.test(el.tagName)) continue;
    const own = wovenFindOwnText(el);
    re.lastIndex = 0;
    if (own && re.test(own)) found.push(el);
  }
  return found;
}
/* The element on this screen that shows `hit`: one whose own text (or
   readable attribute) matches the query, ranked by the source element it sits
   in (`tag`, from wovenFindTagAt), how much of the hit's surrounding source
   text it also shows, then the source's letter case. Ties go to visible
   elements, then to the `nth` in page order. */
function wovenFindLocate(doc, hit, query, matchCase, nth = 0, tag = null) {
  const re = wovenFindPattern(query, matchCase, false);
  if (!re || !doc || !doc.body) return null;
  const flat = s => String(s || '').replace(/\s+/g, ' ').trim().toLowerCase();
  const b = hit.before.replace(/^\.\.\./, ''), a = hit.after.replace(/\.\.\.$/, '');
  const match = flat(hit.match), lead = flat(b + hit.match), tail = flat(hit.match + a), whole = flat(b + hit.match + a);
  const exact = String(hit.match).replace(/\s+/g, ' ').trim();
  const wantText = hit.quote == null;
  const scored = [];
  const walk = doc.createTreeWalker(doc.body, 1);
  for (let el = walk.nextNode(); el; el = walk.nextNode()) {
    if (/^(SCRIPT|STYLE|TEMPLATE|NOSCRIPT)$/.test(el.tagName) || el.closest('.th-inspect-overlay, [data-zoom-injected]')) continue;
    const texts = [[wovenFindOwnText(el), true]];
    for (const attr of Array.from(el.attributes)) if (WOVEN_FIND_TEXT_ATTR.test(attr.name)) texts.push([attr.value, false]);
    let best = 0;
    for (const [raw, isText] of texts) {
      re.lastIndex = 0;
      if (!raw || !re.test(raw)) continue;
      const t = flat(raw);
      let s = 1;
      if (lead !== match && t.includes(lead)) s += 2;
      if (tail !== match && t.includes(tail)) s += 2;
      if (t === whole) s += 1;
      if (raw.replace(/\s+/g, ' ').includes(exact)) s += 0.5;
      if (isText === wantText) s += 0.25;
      best = Math.max(best, s);
    }
    if (best && tag && el.tagName.toLowerCase() === tag.tag) {
      best += tag.classes.every(c => el.classList.contains(c)) && (!tag.id || el.id === tag.id) ? 3 : 0.5;
    }
    if (best) scored.push({ el, s: best });
  }
  if (!scored.length) return null;
  const top = Math.max(...scored.map(c => c.s));
  const group = scored.filter(c => c.s === top).map(c => c.el);
  const shown = group.filter(el => !wovenFindHider(el));
  const pool = shown.length ? shown : group;
  return pool[Math.min(nth, pool.length - 1)];
}
/* What keeps `el` off its screen: the outermost element (itself or an
   ancestor) that draws no box, is clipped to nothing, or set invisible or
   fully transparent. Null when `el` shows. A closed pane, tab panel, menu or
   modal is the usual one. */
function wovenFindHider(el) {
  const doc = el.ownerDocument, win = doc && doc.defaultView;
  if (!win) return null;
  const invisible = win.getComputedStyle(el).visibility === 'hidden';
  let hider = null;
  for (let n = el; n && n !== doc.body && n !== doc.documentElement; n = n.parentElement) {
    const r = n.getBoundingClientRect(), flat = r.width < 1 || r.height < 1;
    const cs = win.getComputedStyle(n);
    if (!n.getClientRects().length || (n === el && flat)
      || (flat && /hidden|clip/.test(cs.overflowX + ' ' + cs.overflowY))
      || (invisible && cs.visibility === 'hidden') || cs.opacity === '0') hider = n;
  }
  return hider;
}
const WOVEN_FIND_STATE_VALUE = /^(true|false|on|off|yes|no|open|closed?|hidden|visible|show|hide|active|inactive|\d*)$/i;
/* The control that opens `hider`: one that names its id (href="#id",
   aria-controls, data-target, data-open-modal...) or carries one of its data-*
   values (a list item and the pane it opens both say data-pane="x"), else a
   button beside it (a dropdown's trigger). A closed <details> opens from its
   summary, an option from its select. One on screen wins; else it may be
   hidden itself (a modal's button inside a closed pane). */
function wovenFindOpener(hider) {
  const doc = hider.ownerDocument, parent = hider.parentElement;
  const select = /^(OPTION|OPTGROUP)$/.test(hider.tagName) && hider.closest('select');
  if (select) return select;
  if (parent && parent.tagName === 'DETAILS' && !parent.open) {
    const summary = parent.querySelector(':scope > summary');
    if (summary) return summary;
  }
  const id = hider.id;
  const pairs = Array.from(hider.attributes).filter(a => /^data-/.test(a.name) && a.value.length <= 80 && !WOVEN_FIND_STATE_VALUE.test(a.value.trim()));
  let best = null, top = 0;
  if (id || pairs.length) for (const el of doc.body.querySelectorAll('*')) {
    if (hider.contains(el) || el.contains(hider) || el.closest('.th-inspect-overlay, [data-zoom-injected]')) continue;
    let s = 0;
    for (const a of el.attributes) {
      const v = a.value.trim();
      if (id && a.name !== 'id' && (v === id || v === '#' + id || (a.name === 'aria-controls' && v.split(/\s+/).includes(id)))) s = Math.max(s, 3);
      else if (pairs.some(p => p.name === a.name && p.value === a.value)) s = Math.max(s, 2);
    }
    if (!s) continue;
    if (/^(BUTTON|A|SUMMARY|LABEL)$/.test(el.tagName) || /^(button|tab|menuitem|link)$/.test(el.getAttribute('role') || '')) s += 1;
    if (!wovenFindHider(el)) s += 10;
    if (s > top) { best = el; top = s; }
  }
  if (best) return best;
  const control = n => n.matches('button, summary, [role="button"], [role="combobox"], [aria-haspopup], [aria-expanded]') && !wovenFindHider(n);
  for (let n = hider.previousElementSibling; n; n = n.previousElementSibling) if (control(n)) return n;
  for (let n = hider.nextElementSibling; n; n = n.nextElementSibling) if (control(n)) return n;
  return null;
}
/* A short name for a control or a hidden part: its title or label, else its
   heading (a part) or first words (a control). */
function wovenFindName(el, part) {
  const t = s => String(s || '').replace(/\s+/g, ' ').trim();
  let s = t(el.getAttribute('aria-label') || el.getAttribute('data-title') || el.getAttribute('title') || (el.labels && el.labels[0] && el.labels[0].textContent));
  if (!s && part) { const head = el.querySelector('h1, h2, h3, h4, h5, h6, legend, [class*="title"]'); s = t(head && head.textContent); }
  if (!s) {
    const walk = el.ownerDocument.createTreeWalker(el, 4);
    for (let n = walk.nextNode(); n && !s; n = walk.nextNode()) s = t(n.nodeValue);
  }
  if (!s && part) s = el.id;
  return s.length > 40 ? s.slice(0, 39).trim() + '...' : s;
}
/* The controls that lead to what `hider` holds, the one on screen first: the
   pane's button, then the one in that pane that opens the modal, at most
   three. Empty when no way is found. */
function wovenFindWay(hider) {
  const steps = [];
  let hidden = hider;
  while (hidden && steps.length < 3) {
    const opener = wovenFindOpener(hidden);
    if (!opener || steps.includes(opener)) break;
    steps.unshift(opener);
    hidden = wovenFindHider(opener);
  }
  return hidden ? [] : steps;
}
/* Selects `el`, or, when its screen hides it, the control on screen that
   starts the way to it. Returns the notice that names the steps, null when
   `el` shows. */
function wovenFindSelect(el, navigate) {
  const hider = wovenFindHider(el);
  if (!hider) { wovenFindScrollTo(el); navigate(el); return null; }
  const steps = wovenFindWay(hider);
  if (!steps.length) {
    navigate(el);
    const part = wovenFindName(hider, true);
    return { text: 'On this page but hidden' + (part ? ', in ' + part : '') + '. It may show after a tab, menu or other state.' };
  }
  wovenFindScrollTo(steps[0]);
  navigate(steps[0]);
  return { text: 'Hidden until you open ' + steps.map(o => wovenFindName(o, false) || 'a control').join(', then ') + '. '
    + (steps.length > 1 ? 'The first control is selected.' : 'The control that opens it is selected.'),
    action: { label: 'Select it', title: 'Select the hidden match itself', run: () => navigate(el) } };
}
/* Paints the query on the page like a browser's find: every match on screen,
   and, for matches a closed pane or modal holds, a dashed mark on the control
   that leads to them. CSS Custom Highlights draw over text ranges without
   touching the page's DOM (the authoring copy is what gets saved), and their
   rules ride in an adopted sheet for the same reason. Returns the clean-up. */
const WOVEN_FIND_MARK_CSS = '::highlight(woven-find-hit) { background-color: rgba(255, 196, 0, 0.55); }'
  + ' ::highlight(woven-find-way) { background-color: rgba(255, 196, 0, 0.16); text-decoration: underline dashed rgb(214, 140, 0); }';
function wovenFindMark(doc, query, matchCase) {
  const win = doc && doc.defaultView;
  const reg = win && win.CSS && win.CSS.highlights;
  const re = wovenFindPattern(query, matchCase, false);
  if (!reg || !win.Highlight || !win.CSSStyleSheet || !doc.body) return () => {};
  const clear = () => { reg.delete('woven-find-hit'); reg.delete('woven-find-way'); };
  clear();
  if (!re) return clear;
  if (!doc.__wovenFindMarkSheet) {
    doc.__wovenFindMarkSheet = new win.CSSStyleSheet();
    doc.__wovenFindMarkSheet.replaceSync(WOVEN_FIND_MARK_CSS);
  }
  if (!doc.adoptedStyleSheets.includes(doc.__wovenFindMarkSheet)) doc.adoptedStyleSheets = [...doc.adoptedStyleSheets, doc.__wovenFindMarkSheet];
  const global = new RegExp(re.source, re.flags.includes('g') ? re.flags : re.flags + 'g');
  const hits = new win.Highlight(), ways = new win.Highlight(), hiders = new Map();
  const walk = doc.createTreeWalker(doc.body, 4);
  for (let t = walk.nextNode(); t; t = walk.nextNode()) {
    const host = t.parentElement;
    if (!host || /^(SCRIPT|STYLE|TEMPLATE|NOSCRIPT|TEXTAREA|OPTION)$/.test(host.tagName) || host.closest('.th-inspect-overlay, [data-zoom-injected]')) continue;
    global.lastIndex = 0;
    const found = [];
    for (let m; (m = global.exec(t.nodeValue));) {
      if (!m[0]) { global.lastIndex++; continue; }
      const r = doc.createRange();
      r.setStart(t, m.index); r.setEnd(t, m.index + m[0].length);
      found.push(r);
    }
    if (!found.length) continue;
    const hider = wovenFindHider(host);
    if (!hider) found.forEach(r => hits.add(r));
    else if (!hiders.has(hider)) hiders.set(hider, wovenFindWay(hider)[0] || null);
  }
  // The control's label: its first words, not the whole button. One already
  // showing a match keeps just that paint.
  const shown = Array.from(hits);
  for (const door of new Set(hiders.values())) {
    if (!door || shown.some(r => door.contains(r.startContainer))) continue;
    const words = doc.createTreeWalker(door, 4);
    for (let t = words.nextNode(); t; t = words.nextNode()) {
      const v = t.nodeValue, at = v.search(/\S/);
      if (at < 0) continue;
      const r = doc.createRange();
      r.setStart(t, at); r.setEnd(t, v.replace(/\s+$/, '').length);
      ways.add(r);
      break;
    }
  }
  reg.set('woven-find-hit', hits);
  reg.set('woven-find-way', ways);
  return clear;
}
/* Brings `el` to the middle of its own page when it is out of view. Only that
   document scrolls: scrollIntoView would also move the editor around it. */
function wovenFindScrollTo(el) {
  const doc = el.ownerDocument, win = doc.defaultView;
  if (!win) return;
  for (let n = el.parentElement; n && n !== doc.body && n !== doc.documentElement; n = n.parentElement) {
    if (n.scrollHeight <= n.clientHeight + 1 && n.scrollWidth <= n.clientWidth + 1) continue;
    const cs = win.getComputedStyle(n);
    if (!/auto|scroll|overlay/.test(cs.overflowY + ' ' + cs.overflowX)) continue;
    const box = n.getBoundingClientRect(), r = el.getBoundingClientRect();
    const dy = r.top < box.top || r.bottom > box.top + n.clientHeight ? r.top + r.height / 2 - (box.top + n.clientHeight / 2) : 0;
    const dx = r.left < box.left || r.right > box.left + n.clientWidth ? r.left + r.width / 2 - (box.left + n.clientWidth / 2) : 0;
    if (dx || dy) n.scrollTo({ top: n.scrollTop + dy, left: n.scrollLeft + dx, behavior: 'instant' });
  }
  const r = el.getBoundingClientRect(), h = win.innerHeight, w = win.innerWidth;
  const dy = r.top < 0 || r.bottom > h ? r.top + r.height / 2 - h / 2 : 0;
  const dx = r.left < 0 || r.right > w ? r.left + r.width / 2 - w / 2 : 0;
  if (dx || dy) win.scrollTo({ top: win.scrollY + dy, left: win.scrollX + dx, behavior: 'instant' });
}
/* Selects a hit on `doc` (the page `target.path` names) and reports when it
   is not there. Shared by a click on the current page and by the page a
   click opened, which mounts a fresh panel. When the authoring copy does not
   show it (or hides it with no control that leads there), `probe` runs the
   page for real to find it; a target the probe already placed is not probed
   again, and carries the note that says how it got there. */
function wovenFindShow(doc, target, navigate, setFind, probe) {
  const name = target.path.split('/').pop();
  if (target.head) {
    wovenFindMemo.revealed = { id: target.hit.id, path: target.path, found: false };
    setFind({ notice: { text: 'That match is in the head of ' + name + ' (its title or metadata), not on the screen.' } });
    return null;
  }
  const el = wovenFindLocate(doc, target.hit, target.query, target.matchCase, target.nth, target.tag);
  wovenFindMemo.revealed = { id: target.hit.id, path: target.path, found: !!el };
  const notice = el ? wovenFindSelect(el, navigate) : null;
  if ((!el || (notice && !notice.action)) && probe && !target.probed) { probe([target.path], target); return el; }
  setFind({ notice: notice || (target.note || !el ? { text: target.note || 'Not shown on ' + name + ' as it loads. It may sit behind a tab, menu or other state.' } : null) });
  return el;
}

/* ── Find tab: running pages to find text their scripts draw ───────────────── */
// A script or data hit is text a page builds at run time, and the authoring
// copy runs no scripts, so it cannot say where that text shows. The probe
// runs each candidate page for real in a hidden frame and, with no AI, clicks
// through what looks clickable (tabs and pane buttons first, then buttons,
// then rows and cards styled clickable) until the text is on screen, then
// hands that state to edit mode as its seed. The frame gets the page through
// document.write behind a guard: storage reads fall through to the real
// stores but writes stay in the frame, posts and beacons go nowhere, dialogs
// answer themselves, and a move to another page is cancelled and kept as a
// page to try next.
const WOVEN_PROBE_GUARD = `(function () {
  function overlay(real) {
    var set = new Map(), gone = new Set(), cleared = false;
    function get(k) { k = String(k); return set.has(k) ? set.get(k) : cleared || gone.has(k) ? null : real.getItem(k); }
    function keys() {
      var out = [];
      if (!cleared) for (var i = 0; i < real.length; i++) { var k = real.key(i); if (!gone.has(k) && !set.has(k)) out.push(k); }
      return out.concat(Array.from(set.keys()));
    }
    var api = {
      getItem: get,
      setItem: function (k, v) { set.set(String(k), String(v)); gone.delete(String(k)); },
      removeItem: function (k) { k = String(k); set.delete(k); gone.add(k); },
      clear: function () { set.clear(); gone.clear(); cleared = true; },
      key: function (i) { var k = keys()[i]; return k === undefined ? null : k; },
      get length() { return keys().length; }
    };
    return new Proxy(api, {
      get: function (t, p) { if (p in t) return t[p]; if (typeof p !== 'string') return undefined; var v = get(p); return v === null ? undefined : v; },
      set: function (t, p, v) { if (!(p in t)) api.setItem(p, v); return true; },
      deleteProperty: function (t, p) { api.removeItem(p); return true; },
      has: function (t, p) { return p in t || get(p) !== null; },
      ownKeys: function () { return keys(); },
      getOwnPropertyDescriptor: function (t, p) { var v = get(p); return v === null ? undefined : { value: v, writable: true, enumerable: true, configurable: true }; }
    });
  }
  try { Object.defineProperty(window, 'localStorage', { value: overlay(window.localStorage), configurable: true }); } catch (e) {}
  try { Object.defineProperty(window, 'sessionStorage', { value: overlay(window.sessionStorage), configurable: true }); } catch (e) {}
  var moves = window.__wovenProbeNav = [];
  function away(url) {
    try { var u = new URL(url, location.href); if (u.origin === location.origin && (u.pathname !== location.pathname || u.search !== location.search)) moves.push(u.href); } catch (e) {}
  }
  // A reload would load the page again unguarded: cancelled like a move.
  if (window.navigation) navigation.addEventListener('navigate', function (e) {
    if (e.destination.sameDocument) return;
    if (e.cancelable) e.preventDefault();
    if (e.navigationType !== 'reload') away(e.destination.url);
  });
  // Links and forms are stopped here too, in case the event above is off.
  document.addEventListener('click', function (e) {
    var a = e.target && e.target.closest && e.target.closest('a[href]');
    if (!a || /^\\s*(#|javascript:)/i.test(a.getAttribute('href'))) return;
    var u = new URL(a.href, location.href);
    if (u.pathname === location.pathname && u.search === location.search) return;
    e.preventDefault(); away(a.href);
  }, true);
  document.addEventListener('submit', function (e) { e.preventDefault(); }, true);
  window.open = function (u) { if (u) away(u); return null; };
  window.alert = window.print = function () {};
  window.confirm = function () { return true; };
  window.prompt = function (m, d) { return d == null ? '' : String(d); };
  try { Object.defineProperty(window, 'parent', { value: window, configurable: true }); } catch (e) {}
  try { Object.defineProperty(window, 'opener', { value: null, configurable: true }); } catch (e) {}
  var fetchReal = window.fetch;
  if (fetchReal) window.fetch = function (input, init) {
    var m = String((init && init.method) || (input && input.method) || 'GET').toUpperCase();
    if (m === 'GET' || m === 'HEAD') return fetchReal.apply(window, arguments);
    return Promise.resolve(new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } }));
  };
  var xhrOpen = XMLHttpRequest.prototype.open, xhrSend = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function (m) { this.__wovenWrite = !/^(GET|HEAD)$/i.test(String(m)); return xhrOpen.apply(this, arguments); };
  XMLHttpRequest.prototype.send = function () { if (!this.__wovenWrite) return xhrSend.apply(this, arguments); };
  if (navigator.sendBeacon) navigator.sendBeacon = function () { return true; };
  HTMLMediaElement.prototype.play = function () { return Promise.resolve(); };
})();`;
const wovenProbeUrl = path => apiUrl('/' + path.split('/').map(encodeURIComponent).join('/'));
// A page's own query (a record id), minus Woven's project and cache params.
const wovenProbeQuery = u => { const q = new URLSearchParams(u.search); for (const k of ['project', '_z', '_t', '_c']) q.delete(k); return q.toString(); };
/* The words that name a data hit's record (its id, name, title, code): a
   row, button or link carrying one of them leads to that record. */
function wovenProbeAnchors(file, hit) {
  const rec = hit.record != null && (file.records || []).find(r => r.key === hit.record);
  if (!rec) return [];
  return rec.fields.filter(f => /^(id|name|title|code|key|slug|label)$/i.test(String(f.key).split(/[.[]/).pop()))
    .map(f => String(f.value == null ? '' : f.value).trim().toLowerCase()).filter(v => v.length >= 2 && v.length <= 60);
}
/* Loads `url` live in a fresh hidden frame behind the guard. A new frame per
   page: document.open keeps the old window, and its globals would clash. */
async function wovenProbeOpen(url, run) {
  const r = await fetch(url, { cache: 'no-store' });
  if (!r.ok) throw new Error('could not load (' + r.status + ')');
  let html = await r.text();
  if (run.stopped) throw new Error('stopped');
  const frame = document.createElement('iframe');
  frame.setAttribute('aria-hidden', 'true');
  frame.tabIndex = -1;
  // No top navigation, popups or downloads: the page cannot move the editor.
  frame.setAttribute('sandbox', 'allow-scripts allow-same-origin allow-forms');
  // In the viewport (off-screen frames get throttled) but unseen and inert.
  frame.style.cssText = 'position:fixed;left:0;top:0;width:1440px;height:900px;border:0;opacity:0;pointer-events:none;z-index:-2147483647;';
  // A real (srcdoc) document first: the initial about:blank one has the
  // navigation API switched off, and the guard needs its navigate event.
  frame.srcdoc = '<!doctype html><title></title>';
  const loaded = new Promise(resolve => { frame.addEventListener('load', resolve, { once: true }); setTimeout(resolve, 3000); });
  document.body.appendChild(frame);
  run.frames.push(frame);
  await loaded;
  if (run.stopped) throw new Error('stopped');
  const doc = frame.contentDocument;
  // open() gives the frame this editor's URL, so replaceState can then give
  // it the page's own: relative links resolve and location.search reads.
  doc.open();
  try { frame.contentWindow.history.replaceState(null, '', url); } catch {}
  const guard = '<script data-woven-probe>' + WOVEN_PROBE_GUARD + '<\/script>';
  const head = /<head[^>]*>/i.exec(html);
  html = head ? html.slice(0, head.index + head[0].length) + guard + html.slice(head.index + head[0].length) : guard + html;
  doc.write(html);
  doc.close();
  await wovenProbeSettle(frame, doc, 6000, 300);
  return { frame, doc };
}
/* Resolves once the page stops changing for `idle` ms (or after `max`). */
function wovenProbeSettle(frame, doc, max, idle) {
  return new Promise(resolve => {
    const win = doc.defaultView, start = Date.now();
    let last = start;
    let mo = null;
    try {
      mo = new win.MutationObserver(() => { last = Date.now(); });
      mo.observe(doc.documentElement, { subtree: true, childList: true, characterData: true, attributes: true,
        attributeFilter: ['hidden', 'class', 'open', 'aria-hidden', 'aria-expanded', 'aria-selected'] });
    } catch {}
    const tick = () => {
      const now = Date.now();
      if (!frame.isConnected || frame.contentDocument !== doc || now - start > max || (doc.readyState === 'complete' && now - last >= idle)) {
        if (mo) mo.disconnect();
        resolve();
        return;
      }
      setTimeout(tick, 50);
    };
    tick();
  });
}
/* The words around a hit, flattened: the passage the click meant, so the
   same words elsewhere on a page do not count as it. A word the snippet cut
   short still works: the check is a substring. */
function wovenProbeContext(hit) {
  const flat = s => String(s || '').replace(/<[^>]*>?/g, ' ').replace(/\.\.\./g, ' ').replace(/\s+/g, ' ').trim().toLowerCase();
  // Text across a tag is not one run of words on screen: stop at the tag.
  const b = String(hit.before || '').split(/<[^>]*>?|>/).pop(), a = String(hit.after || '').split(/<|>/)[0];
  hit = { before: b, match: hit.match, after: a };
  const before = flat(b).split(' ').slice(-3).join(' '), after = flat(a).split(' ').slice(0, 3).join(' ');
  const match = flat(hit.match);
  return { lead: before ? before + (/\s$/.test(hit.before) ? ' ' : '') + match : '',
    tail: after ? match + (/^\s/.test(hit.after) ? ' ' : '') + after : '' };
}
/* An element showing the query on screen: { el, exact } where exact means it
   also shows the words around the hit (`context`), or null. Field values
   (an edit form's input, textarea, chosen option) count as shown text. */
function wovenProbeShows(doc, re, context) {
  if (!doc.body) return null;
  const flat = s => String(s || '').replace(/\s+/g, ' ').toLowerCase();
  const exact = text => !context || (!context.lead && !context.tail) || (context.lead && flat(text).includes(context.lead)) || (context.tail && flat(text).includes(context.tail));
  let loose = null;
  const consider = (el, text, around) => {
    re.lastIndex = 0;
    if (!text || !re.test(text) || wovenFindHider(el)) return null;
    if (exact(around)) return { el, exact: true };
    loose = loose || { el, exact: false };
    return null;
  };
  const walk = doc.createTreeWalker(doc.body, 4);
  for (let t = walk.nextNode(); t; t = walk.nextNode()) {
    const host = t.parentElement;
    if (!host || /^(SCRIPT|STYLE|TEMPLATE|NOSCRIPT|OPTION|TEXTAREA)$/.test(host.tagName)) continue;
    const hit = consider(host, t.nodeValue, (host.parentElement || host).textContent);
    if (hit) return hit;
  }
  for (const field of doc.body.querySelectorAll('input:not([type="hidden"]), textarea, select')) {
    const text = field.tagName === 'SELECT' ? (field.selectedOptions[0] || {}).text : field.value;
    const hit = consider(field, text, text);
    if (hit) return hit;
  }
  return loose;
}
const WOVEN_PROBE_FIRST = '[role="tab"], [data-tab], [data-pane], [aria-controls], [data-open-modal], [data-target], [data-toggle], summary';
const WOVEN_PROBE_CLICKABLE = 'button, a[href], [role="button"], [role="menuitem"], [role="link"], [role="option"], [onclick], [aria-expanded], [aria-haspopup]';
// Controls a sweep leaves alone: they end things rather than show them.
const WOVEN_PROBE_AVOID = /\b(delete|remove|reset|clear|log ?out|sign ?out|discard|withdraw|revoke|deactivate|archive|print|download|export|upload|close|cancel|dismiss|back)\b/i;
/* What a sweep can click on `doc`, tabs and pane buttons first, then buttons,
   then the outermost element styled clickable (rows, cards); `hidden` ones
   are reached through the controls that open them. Links to another page (or
   another record) are not clicked: they come back in `pages`. */
function wovenProbeControls(doc, anchors = []) {
  const win = doc.defaultView, here = new URL(doc.URL), clicks = [], pages = [];
  const names = text => { const t = String(text || '').toLowerCase(); return anchors.some(a => t.includes(a)); };
  for (const el of doc.body.querySelectorAll('*')) {
    if (/^(input|select|textarea|option|script|style|template|svg|path|g|use)$/i.test(el.tagName)) continue;
    let rank = el.matches(WOVEN_PROBE_FIRST) ? 0 : el.matches(WOVEN_PROBE_CLICKABLE) ? 1 : 2;
    if (rank === 2) {
      if (win.getComputedStyle(el).cursor !== 'pointer') continue;
      if (el.parentElement && win.getComputedStyle(el.parentElement).cursor === 'pointer') continue;
    }
    if (el.disabled || el.getAttribute('aria-disabled') === 'true') continue;
    const label = wovenFindName(el, false);
    if (!label || WOVEN_PROBE_AVOID.test(label)) continue;
    if (el.tagName === 'A' && !/^\s*(#|javascript:|$)/i.test(el.getAttribute('href') || '')) {
      let u = null;
      try { u = new URL(el.href); } catch {}
      if (u && u.origin === here.origin && (u.pathname !== here.pathname || wovenProbeQuery(u) !== wovenProbeQuery(here))) {
        let decoded = u.href;
        try { decoded = decodeURIComponent(u.href); } catch {}
        pages.push({ url: u.href, label, record: !!wovenProbeQuery(u), menu: !!el.closest('nav, aside, header, [role="navigation"]'), anchor: names(label) || names(decoded) });
      }
      continue;
    }
    const key = ['data-pane', 'data-tab', 'aria-controls', 'data-open-modal', 'data-target'].map(a => el.getAttribute(a) || '').join('|');
    // A control naming the hit's record goes before everything else on screen.
    clicks.push({ el, rank: names(label) || names(el.textContent) ? -1 : rank, label, hidden: !!wovenFindHider(el), sig: el.tagName + '|' + label + '|' + el.id + '|' + key });
  }
  return { clicks, pages };
}
/* Sweeps one page: the text on screen as it loads, else after clicking what
   it offers (new controls a click reveals go first), up to 60 clicks. A
   hidden control is reached by clicking the way to it first. The same words
   without the hit's passage (`loose`) are reported once and the sweep goes
   on looking for the passage itself. */
async function wovenProbePage(entry, re, context, anchors, budget, run, loose) {
  const { frame, doc } = await wovenProbeOpen(entry.url, run);
  const win = doc.defaultView, out = { frame, doc, steps: [], pages: [] };
  let sawLoose = false;
  const look = steps => {
    const seen = wovenProbeShows(doc, re, context);
    if (seen && !seen.exact && !sawLoose) { sawLoose = true; loose(doc, steps); }
    return seen && seen.exact ? seen.el : null;
  };
  const first = look([]);
  if (first) return { ...out, el: first };
  let scan = wovenProbeControls(doc, anchors);
  out.pages.push(...scan.pages);
  const order = list => list.sort((a, b) => a.hidden - b.hidden || a.rank - b.rank || !!b.fresh - !!a.fresh);
  order(scan.clicks);
  const done = new Set();
  let presses = 0;
  const press = async (el, label) => {
    budget.clicks--; presses++;
    const moves = (win.__wovenProbeNav || []).length;
    try { el.click(); } catch {}
    await wovenProbeSettle(frame, doc, 1500, 150);
    if (frame.contentDocument !== doc) return false;
    const named = anchors.some(a => String(label).toLowerCase().includes(a));
    for (const url of (win.__wovenProbeNav || []).slice(moves)) {
      let decoded = url;
      try { decoded = decodeURIComponent(url); } catch {}
      out.pages.push({ url, label, record: true, menu: false, anchor: named || anchors.some(a => decoded.toLowerCase().includes(a)) });
    }
    return true;
  };
  while (budget.ok() && presses < 60) {
    const next = scan.clicks.find(c => !done.has(c.sig) && c.el.isConnected);
    if (!next) break;
    done.add(next.sig);
    const steps = [];
    const hider = wovenFindHider(next.el);
    if (hider) {
      const way = wovenFindWay(hider);
      if (!way.length) continue;
      let alive = true;
      for (const w of way) {
        const label = wovenFindName(w, false);
        steps.push(label);
        if (!(alive = await press(w, label))) break;
      }
      if (!alive) break;
      if (wovenFindHider(next.el)) continue;
    }
    steps.push(next.label);
    if (!(await press(next.el, next.label))) break;
    const el = look(steps);
    if (el) return { ...out, el, steps };
    const known = new Set(scan.clicks.map(c => c.sig));
    scan = wovenProbeControls(doc, anchors);
    scan.clicks.forEach(c => { c.fresh = !known.has(c.sig); });
    order(scan.clicks);
    out.pages.push(...scan.pages);
  }
  return out;
}
function wovenProbeDrop(run, frame) {
  for (const f of frame ? [frame] : run.frames.slice()) { f.remove(); run.frames.splice(run.frames.indexOf(f), 1); }
}
/* Candidate pages, the likeliest first: the ones whose names share words
   with the file the hit is in (form-shipping-config.js puts form-shipping-version
   before form-notice). Words every candidate has (a prefix) do not count;
   ties keep their order. */
function wovenProbeRank(pages, file) {
  const words = p => new Set(p.split('/').pop().replace(/\.[^.]+$/, '').toLowerCase().split(/[^a-z0-9]+/).filter(w => w.length > 1));
  const everywhere = pages.length > 1 ? [...words(pages[0])].filter(w => pages.every(p => words(p).has(w))) : [];
  const want = [...words(file)].filter(w => !everywhere.includes(w));
  const score = p => { const have = words(p); return want.filter(w => have.has(w) || have.has(w.replace(/s$/, '')) || have.has(w + 's')).length; };
  return pages.map((p, i) => ({ p, i, s: score(p) })).sort((x, y) => y.s - x.s || x.i - y.i).map(x => x.p);
}
/* Runs `pages` (then, one level on, the record pages they link to), three
   at a time, until one shows `query` with the hit's passage (`context`).
   Returns { path, query, seed, steps, exact } or null; the first page that
   shows only the words is the answer when the passage never comes up, and
   once one does the search gets 12 more seconds. Bounded: 24 pages, 360
   clicks, 60 seconds. */
async function wovenFindProbe(pages, query, matchCase, context, anchors, run, say) {
  const re = wovenFindPattern(query, matchCase, false);
  if (!re || !pages.length) return null;
  const root = pages[0].split('/').slice(0, 2).join('/') + '/';
  let until = Date.now() + 60000, fallback = null, found = null, tried = 0;
  const budget = { clicks: 360, ok: () => !run.stopped && !found && Date.now() < until && budget.clicks > 0 };
  const queue = pages.map(path => ({ url: wovenProbeUrl(path), path, query: '', from: null }));
  const seen = new Set(), active = new Set();
  const snapshot = (entry, doc, steps, exact) => {
    doc.querySelectorAll('script[data-woven-probe]').forEach(n => n.remove());
    const out = { path: entry.path, exact, steps: steps.map(l => '"' + l + '"'),
      seed: typeof zoomLiveSeed === 'function' ? zoomLiveSeed(doc) : null,
      query: typeof zoomPageQuery === 'function' ? zoomPageQuery(doc.defaultView) : '' };
    if (entry.from) out.steps.unshift(...entry.from.via, '"' + entry.from.label + '" on ' + entry.from.path.split('/').pop());
    return out;
  };
  const report = () => say('Running ' + [...active].map(p => p.split('/').pop()).join(', ') + ' and clicking through to find the text (page '
    + tried + ' of ' + Math.min(24, tried + queue.length) + ')...');
  const worker = async () => {
    while (queue.length && tried < 24 && budget.ok()) {
      const entry = queue.shift(), key = entry.path + '?' + entry.query;
      if (seen.has(key)) continue;
      seen.add(key);
      tried++;
      active.add(entry.path);
      report();
      const loose = (doc, steps) => {
        if (fallback) return;
        try { fallback = snapshot(entry, doc, steps, false); } catch {}
        until = Math.min(until, Date.now() + 12000);
      };
      let res = null;
      try {
        res = await wovenProbePage(entry, re, context, anchors, budget, run, loose);
        if (res.el && !found) found = snapshot(entry, res.doc, res.steps, true);
      } catch {}
      if (res) wovenProbeDrop(run, res.frame);
      active.delete(entry.path);
      const depth = entry.from ? entry.from.depth : 0;
      if (!res || found || depth >= 2) continue;
      // On to the record pages this one links to, menus last: one hop, or two
      // along links naming the hit's record, which also jump the queue.
      const links = res.pages.filter(l => (!l.menu || l.record || l.anchor) && (!depth || l.anchor)).sort((a, b) => !!b.anchor - !!a.anchor || b.record - a.record);
      let added = 0;
      for (const l of links) {
        if (added >= 4 && !l.anchor) break;
        const u = new URL(l.url), path = decodeURIComponent(u.pathname.replace(/^\//, ''));
        if (!/\.html?$/i.test(path) || !path.startsWith(root)) continue;
        const via = entry.from ? entry.from.via.concat('"' + entry.from.label + '" on ' + entry.from.path.split('/').pop()) : [];
        const next = { url: l.url, path, query: wovenProbeQuery(u), from: { label: l.label, path: entry.path, depth: depth + 1, via } };
        if (l.anchor) queue.unshift(next); else queue.push(next);
        added++;
      }
    }
  };
  await Promise.all([worker(), worker(), worker()]);
  wovenProbeDrop(run);
  return found || fallback;
}
/* Runs the probe for `target` and opens what it finds (seeded with the state
   the clicks reached), with progress and a Stop in the notice. `host`: the
   panel's { find, pending }. */
async function wovenFindProbeReveal(pages, target, host) {
  const memo = wovenFindMemo;
  if (memo.probe) memo.probe.stop();
  if (host.pending) { wovenFindSet({ notice: { error: true, text: 'Save or discard the edits on this page first: finding it runs other pages.' } }); return; }
  const run = { stopped: false, frames: [], stop() { run.stopped = true; wovenProbeDrop(run); if (memo.probe === run) memo.probe = null; } };
  memo.probe = run;
  const stop = { label: 'Stop', title: 'Stop looking', run: () => { run.stop(); wovenFindSet({ notice: { text: 'Stopped looking.' } }); } };
  const say = text => { if (memo.probe === run) wovenFindSet({ notice: { text, action: stop } }); };
  say('Running ' + pages[0].split('/').pop() + ' to find it...');
  let found = null;
  try { found = await wovenFindProbe(pages, target.query, target.matchCase, wovenProbeContext(target.hit), target.anchors || [], run, say); } catch {}
  if (memo.probe !== run) return;
  memo.probe = null;
  wovenProbeDrop(run);
  const what = pages.length > 1 ? 'the ' + pages.length + ' pages that load it' : pages[0].split('/').pop();
  if (!found) {
    wovenFindSet({ notice: { text: 'Not on screen on ' + what + ', even after clicking through their tabs, buttons and rows. It may need typed input or a state no click reaches.' } });
    return;
  }
  const name = found.path.split('/').pop();
  const how = found.steps.length ? ' after clicking ' + found.steps.join(', then ') : ' as it runs';
  Object.assign(target, { path: found.path, probed: true, at: Date.now(),
    note: found.exact ? 'Shown on ' + name + how + '.' : 'The same words show on ' + name + how + ', but not that exact passage.' });
  if (!host.find || !host.find.openPage) { wovenFindSet({ notice: { text: target.note } }); return; }
  memo.reveal = target;
  memo.revealed = { id: target.hit.id, path: target.path, found: false };
  wovenFindSet({ notice: null });
  if (host.find.openPage(found.path, { seed: found.seed, query: found.query }) === false) {
    memo.reveal = null;
    wovenFindSet({ notice: { error: true, text: 'Could not open ' + name + '.' } });
  }
}
async function wovenFindRead(path) {
  // HTML goes through the edit store: its version makes the write conflict-checked.
  if (/\.html?$/i.test(path)) { const d = await WovenEdit.readSource(path, apiUrl); return { text: d.html, version: d.version }; }
  const url = apiUrl('/' + path.split('/').map(encodeURIComponent).join('/'));
  const r = await fetch(url + (url.includes('?') ? '&' : '?') + '_c=' + Date.now(), { cache: 'no-store' });
  if (!r.ok) throw new Error('could not be read (' + r.status + ')');
  return { text: await r.text(), version: null };
}
// `cache` (optional Map path -> { text, version }) keeps the files read, so a
// caller searching as the user types reads each file once.
async function wovenFindSearch(root, query, matchCase, cache = null) {
  const r = await fetch(apiUrl('/__list_files?root=' + root.split('/').map(encodeURIComponent).join('/') + '&exts=' + WOVEN_FIND_EXTS.join(',')));
  const listing = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(listing.error || 'Could not list the prototype files (' + r.status + ')');
  const listed = (listing.files || []).filter(f => !WOVEN_FIND_SKIP.test(f.path));
  const paths = listed.filter(f => f.size <= 1500000).map(f => f.path);
  // Files the search could not look inside. Reported, so "no matches" never
  // hides a file that was too large or unreadable.
  const skipped = listed.filter(f => f.size > 1500000).map(f => ({ path: f.path, reason: 'too large (' + (f.size / 1e6).toFixed(1) + ' MB)' }));
  const known = new Set(paths), files = [], refs = {};
  let next = 0;
  const worker = async () => {
    while (next < paths.length) {
      const path = paths[next++];
      try {
        let read = cache && cache.get(path);
        if (!read) { read = await wovenFindRead(path); if (cache) cache.set(path, read); }
        const { text, version } = read;
        if (!/\.json$/i.test(path)) refs[path] = wovenFindRefs(path, text, known);
        const found = wovenFindInSource(path, text, query, matchCase);
        if (found.hits.length) files.push({ path, text, version, ...found });
      } catch (e) { skipped.push({ path, reason: (e && e.message) || 'could not be read' }); }
    }
  };
  await Promise.all(Array.from({ length: Math.min(6, paths.length) }, worker));
  skipped.sort((a, b) => a.path.localeCompare(b.path));
  return { files, scanned: paths.length - skipped.filter(f => paths.includes(f.path)).length, refs, skipped };
}
async function wovenFindWrite(file, text) {
  const name = file.path.split('/').pop();
  if (file.version != null) {
    const r = await fetch(apiUrl('/__html_save'), { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: file.path, html: text, expectedVersion: file.version }) });
    const j = await r.json().catch(() => ({}));
    if (r.status === 409) throw new Error(name + ' changed since the search. Search again.');
    if (!r.ok) throw new Error(name + ': ' + (j.error || 'save failed (' + r.status + ')'));
    return;
  }
  const fresh = await wovenFindRead(file.path);
  if (fresh.text !== file.text) throw new Error(name + ' changed since the search. Search again.');
  const r = await fetch(apiUrl('/__write_text'), { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path: file.path, text }) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(name + ': ' + (j.error || 'save failed (' + r.status + ')'));
}

/* One data record, editable in place. Its literals are the only bytes a save
   touches; every screen that reads the record picks the change up. */
function WovenFindRecord({ file, record, disabled, onSave }) {
  const [values, setValues] = useState({});
  const [error, setError] = useState('');
  const changed = record.fields.filter(f => f.id in values && values[f.id] !== f.value && !(f.type === 'null' && /^(null)?$/.test(values[f.id].trim())));
  const set = (f, v) => { setError(''); setValues(prev => ({ ...prev, [f.id]: v })); };
  const save = async () => {
    if (disabled || !changed.length) return;
    const out = {};
    try { for (const f of changed) { wovenFindLiteral(f, values[f.id]); out[f.id] = values[f.id]; } }
    catch (e) { setError(e.message); return; }
    if (await onSave(out)) setValues({});
  };
  return html`<div className=${'woven-find-record' + (record.data ? ' is-data' : '')}>
    <div className="woven-find-record-head" title=${file.path + (record.where ? ' > ' + record.where : '')}>
      <${WovenInspectorIcon} name="data"/>
      <strong>${record.title || record.where || 'Record'}</strong>
    </div>
    <div className="woven-find-record-where">${file.path.split('/').pop()}${record.where ? ' · ' + record.where : ''}</div>
    ${record.fields.map(f => html`<label key=${f.id} className=${'woven-find-field' + (f.hit ? ' is-hit' : '')}>
      <span title=${f.key}>${f.key}</span>
      ${f.type === 'boolean'
        ? html`<select value=${values[f.id] ?? f.value} disabled=${disabled} onChange=${e => set(f, e.target.value)}><option value="true">true</option><option value="false">false</option></select>`
        : html`<input value=${values[f.id] ?? (f.type === 'null' ? '' : f.value)} placeholder=${f.type === 'null' ? 'null' : undefined} title=${f.type === 'null' ? 'Empty (null). Type a number, true / false, or text.' : values[f.id] ?? f.value} disabled=${disabled} inputMode=${f.type === 'number' ? 'decimal' : undefined}
            onChange=${e => set(f, e.target.value)} onKeyDown=${e => { e.stopPropagation(); if (e.key === 'Enter') save(); }}/>`}
    </label>`)}
    ${record.more > 0 && html`<small className="woven-find-more">${record.more} more fields not shown</small>`}
    <div className="woven-find-record-foot">
      <span>${record.data ? 'Seed data' : 'Inline data'}, linked to every screen that reads it</span>
      <button type="button" className="woven-find-action" disabled=${disabled || !changed.length} onClick=${save}>Save${changed.length > 1 ? ' ' + changed.length : ''}</button>
    </div>
    ${error && html`<div className="woven-find-notice is-error"><span>${error}</span></div>`}
  </div>`;
}

/* `find` (from the host surface): { branch?, path?, pendingCount,
   onSavePending, onDiscardPending, onSourcesChanged(paths), openPage(path)? }.
   openPage shows another page of the prototype; its panel then picks up
   memo.reveal. Writes and page switches are refused while the page has
   unsaved edits: they would race the replay ops. */
function WovenFindPanel({ doc, onNavigate, find, memo, setFind }) {
  const page = (find && find.path) || doc.querySelector('meta[name="woven-authoring"]')?.content || '';
  const slug = (find && find.branch) || (/^source\/([^/]+)\//.exec(page) || [])[1] || '';
  const root = slug ? 'source/' + slug : '';
  if (memo.root !== root) Object.assign(memo, { root, results: null, excluded: new Set(), collapsed: new Set(), notice: null, reveal: null, revealed: null });
  const [screenIdx, setScreenIdx] = useState(0);
  // Matches this page draws, apart from the ones it holds hidden (closed
  // panes, menus, modals): "on this screen" counts only what can be seen.
  const onScreen = useMemo(() => {
    const all = wovenFindOnScreen(doc, memo.query, memo.matchCase);
    const shown = all.filter(el => !wovenFindHider(el));
    return { shown, hidden: all.filter(el => !shown.includes(el)) };
  }, [doc, memo.query, memo.matchCase, memo.results]);
  // The query painted on the page while this tab is open.
  useEffect(() => {
    let clear = () => {};
    const timer = setTimeout(() => { try { clear = wovenFindMark(doc, memo.query, memo.matchCase); } catch {} }, 120);
    return () => { clearTimeout(timer); clear(); };
  }, [doc, memo.query, memo.matchCase]);
  const nextOnScreen = () => {
    const list = onScreen.shown.length ? onScreen.shown : onScreen.hidden, i = screenIdx % list.length;
    setScreenIdx(i + 1);
    setFind({ notice: wovenFindSelect(list[i], onNavigate) });
  };
  const pending = (find && find.pendingCount) || 0;
  const results = memo.results;
  const stale = !!results && (results.query !== memo.query.trim() || results.matchCase !== memo.matchCase);
  const plural = (n, word) => n + ' ' + word + (n === 1 ? '' : word.endsWith('ch') ? 'es' : 's');

  const search = async (query = memo.query.trim()) => {
    if (!query || !root) return;
    setFind({ busy: true, notice: null });
    try {
      const { files, scanned, refs, skipped } = await wovenFindSearch(root, query, memo.matchCase);
      const rank = f => (f.path === page ? 0 : f.records.some(r => r.data) ? 1 : 2);
      files.sort((a, b) => rank(a) - rank(b) || a.path.localeCompare(b.path));
      setFind({ results: { query, matchCase: memo.matchCase, files, scanned, refs, skipped }, excluded: new Set(), collapsed: new Set() });
    } catch (e) { setFind({ notice: { error: true, text: e.message } }); }
    finally { setFind({ busy: false }); }
  };
  const afterWrite = async (paths, errors, message) => {
    if (paths.length) try { window.dispatchEvent(new CustomEvent('th:asset-refresh', { detail: { paths } })); } catch {}
    await search(results ? results.query : undefined);
    const text = [message, errors.length ? 'Not written: ' + errors.join(' ') : ''].filter(Boolean).join('. ');
    setFind({ notice: text ? { error: errors.length > 0, text } : null });
    if (paths.length && find && find.onSourcesChanged) find.onSourcesChanged(paths);
  };
  const chosen = results ? results.files.map(file => ({ file, hits: file.hits.filter(h => !memo.excluded.has(h.id)) })).filter(c => c.hits.length) : [];
  const chosenCount = chosen.reduce((n, c) => n + c.hits.length, 0);
  const replace = async () => {
    if (pending || stale || !chosenCount || memo.busy) return;
    const ok = await uiConfirm('Replace ' + plural(chosenCount, 'match') + ' in ' + plural(chosen.length, 'file') + ' with "' + memo.replacement + '"? The files are written directly, no agent.',
      { title: 'Replace in prototype', okLabel: 'Replace' });
    if (!ok) return;
    setFind({ busy: true });
    const done = [], errors = [];
    let count = 0;
    for (const { file, hits } of chosen) {
      try { await wovenFindWrite(file, wovenFindApply(file.text, hits, memo.replacement)); done.push(file.path); count += hits.length; }
      catch (e) { errors.push(e.message); }
    }
    setFind({ busy: false });
    await afterWrite(done, errors, done.length ? 'Replaced ' + count + ' in ' + plural(done.length, 'file') : '');
  };
  const saveRecord = async (file, record, values) => {
    if (pending || memo.busy) return false;
    setFind({ busy: true });
    try {
      await wovenFindWrite(file, wovenRecordApply(file.text, record, values));
      setFind({ busy: false });
      await afterWrite([file.path], [], 'Saved to ' + file.path.split('/').pop() + '. Screens reading this record now show it');
      return true;
    } catch (e) { setFind({ busy: false, notice: { error: true, text: e.message } }); return false; }
  };
  const toggleHit = id => { const ex = new Set(memo.excluded); if (ex.has(id)) ex.delete(id); else ex.add(id); setFind({ excluded: ex }); };
  const toggleFile = file => {
    const ex = new Set(memo.excluded), all = file.hits.every(h => !ex.has(h.id));
    for (const h of file.hits) { if (all) ex.add(h.id); else ex.delete(h.id); }
    setFind({ excluded: ex });
  };
  const toggleOpen = path => { const c = new Set(memo.collapsed); if (c.has(path)) c.delete(path); else c.add(path); setFind({ collapsed: c }); };
  // A click on a match shows it on screen. The screen is the hit's own page;
  // for a script or data file it is this one when it shows the text, else
  // the probe runs the pages that load the file and opens the one (and the
  // state) that shows it.
  const probe = (pages, target) => wovenFindProbeReveal(pages, target, { find, pending });
  const reveal = (file, hit) => {
    if (memo.probe) memo.probe.stop();
    const like = h => wovenFindContext(h) + '|' + JSON.stringify(wovenFindTagAt(file.text, h));
    const target = { hit, query: results.query, matchCase: results.matchCase, path: file.path, at: Date.now(),
      nth: file.hits.slice(0, file.hits.indexOf(hit)).filter(h => like(h) === like(hit)).length,
      tag: wovenFindTagAt(file.text, hit), head: wovenFindInHead(file.text, hit), anchors: wovenProbeAnchors(file, hit) };
    if (!/\.html?$/i.test(file.path)) {
      // The same words on this screen only count when this page runs the file
      // (or nothing names it, e.g. a computed import).
      const pages = wovenFindPagesFor(file.path, results.refs), at = pages.findIndex(p => wovenFindSamePath(p, page));
      if ((at >= 0 || !pages.length) && wovenFindLocate(doc, hit, target.query, target.matchCase, target.nth)) target.path = page;
      else if (!pages.length) {
        memo.revealed = { id: hit.id, path: page, found: false };
        setFind({ notice: { text: 'Not on this screen, and no page loads ' + file.path.split('/').pop() + ' by name.' } });
        return;
      } else {
        memo.revealed = { id: hit.id, path: page, found: false };
        const ranked = wovenProbeRank(pages.filter(p => !wovenFindSamePath(p, page)), file.path);
        probe(at >= 0 ? [page, ...ranked] : ranked, target);
        return;
      }
    }
    const name = target.path.split('/').pop();
    if (wovenFindSamePath(target.path, page)) { wovenFindShow(doc, target, onNavigate, setFind, probe); return; }
    if (pending) { setFind({ notice: { error: true, text: 'Save or discard the edits on this page before opening ' + name + '.' } }); return; }
    if (!find || !find.openPage) { setFind({ notice: { text: 'This match is on ' + name + '. Open that page to see it.' } }); return; }
    memo.reveal = target;
    memo.revealed = { id: hit.id, path: target.path, found: false };
    setFind({ notice: null });
    if (find.openPage(target.path) === false) { memo.reveal = null; setFind({ notice: { error: true, text: 'Could not open ' + name + '.' } }); }
  };
  const records = results ? results.files.flatMap(file => file.records.map(record => ({ file, record }))).sort((a, b) => b.record.data - a.record.data) : [];
  const total = results ? results.files.reduce((n, f) => n + f.hits.length, 0) : 0;
  const keys = e => { e.stopPropagation(); };

  return html`<div className="woven-find">
    <div className="woven-find-fields">
      <div className="woven-find-row">
        <input type="search" aria-label="Find text in this prototype" placeholder="Find text in this prototype" value=${memo.query}
          onChange=${e => setFind({ query: e.target.value })} onKeyDown=${e => { keys(e); if (e.key === 'Enter') { e.preventDefault(); search(); } }}/>
        <button type="button" className="woven-find-toggle" data-tip-host="true" aria-pressed=${memo.matchCase} aria-label="Match case" onClick=${() => setFind({ matchCase: !memo.matchCase })}>Aa<span className="tab-tip">Match case</span></button>
        <button type="button" className="woven-find-toggle" data-tip-host="true" aria-pressed=${memo.replaceOpen} aria-label="Replace" onClick=${() => setFind({ replaceOpen: !memo.replaceOpen })}><${WovenInspectorIcon} name="replace"/><span className="tab-tip">Replace</span></button>
      </div>
      ${memo.replaceOpen && html`<div className="woven-find-row">
        <input aria-label="Replace with" placeholder="Replace with" value=${memo.replacement} onChange=${e => setFind({ replacement: e.target.value })} onKeyDown=${keys}/>
        <button type="button" className="woven-find-action" disabled=${!results || stale || !chosenCount || pending > 0 || memo.busy}
          title=${stale ? 'Search first' : 'Write the ticked matches to their files'} onClick=${replace}>Replace${chosenCount && !stale ? ' ' + chosenCount : ''}</button>
      </div>`}
      <div className="woven-find-row woven-find-meta">
        ${onScreen.shown.length
          ? html`<button type="button" className="woven-find-link" onClick=${nextOnScreen}
              title=${'Select the next one on this screen' + (onScreen.hidden.length ? ' (' + onScreen.hidden.length + ' more on this page, hidden)' : '')}>${onScreen.shown.length} on this screen</button>`
          : onScreen.hidden.length
          ? html`<button type="button" className="woven-find-link" title="On this page behind a tab, menu or other state. Select the next one" onClick=${nextOnScreen}>${onScreen.hidden.length} hidden here</button>`
          : html`<span>${memo.query.trim() ? 'Not on this screen' : ''}</span>`}
        <button type="button" className="woven-find-action" disabled=${!memo.query.trim() || !root || memo.busy} onClick=${() => search()}>${memo.busy ? 'Working...' : 'Search prototype'}</button>
      </div>
    </div>
    ${pending > 0 && html`<div className="woven-find-notice">
      <span>${plural(pending, 'unsaved edit')} on this page. Save or discard before writing files.</span>
      ${find.onSavePending && html`<button type="button" className="woven-find-action" onClick=${find.onSavePending}>Save</button>`}
      ${find.onDiscardPending && html`<button type="button" className="woven-find-action" onClick=${find.onDiscardPending}>Discard</button>`}
    </div>`}
    ${memo.notice && html`<div className=${'woven-find-notice' + (memo.notice.error ? ' is-error' : '')}><span>${memo.notice.text}</span>
      ${memo.notice.action && html`<button type="button" className="woven-find-action" title=${memo.notice.action.title}
        onClick=${() => { const run = memo.notice.action.run; setFind({ notice: null }); run(); }}>${memo.notice.action.label}</button>`}
    </div>`}
    <div className="woven-find-results">
      ${!root && html`<p className="woven-find-summary">Find works on prototype pages, under source/.</p>`}
      ${results && html`<p className="woven-find-summary">${stale ? 'The text changed. Search again.'
        : total ? plural(total, 'match') + ' in ' + plural(results.files.length, 'file') : 'No matches in ' + plural(results.scanned, 'file') + '.'}</p>`}
      ${results && !stale && results.skipped && results.skipped.length > 0 && html`<details className="woven-find-skipped">
        <summary>${plural(results.skipped.length, 'file')} not searched</summary>
        ${results.skipped.map(f => html`<div key=${f.path} title=${f.path}><span>${f.path.slice(root.length + 1)}</span><small>${f.reason}</small></div>`)}
      </details>`}
      ${!stale && records.length > 0 && html`<div className="woven-find-group">
        <div className="woven-find-heading"><strong>Linked data</strong><span>${records.length}</span></div>
        ${records.map(({ file, record }) => html`<${WovenFindRecord} key=${file.path + '#' + record.key} file=${file} record=${record}
          disabled=${pending > 0 || memo.busy} onSave=${values => saveRecord(file, record, values)}/>`)}
      </div>`}
      ${!stale && results && results.files.length > 0 && html`<div className="woven-find-group">
        <div className="woven-find-heading"><strong>Matches</strong><span>${total}</span></div>
        ${results.files.map(file => {
          const open = !memo.collapsed.has(file.path), included = file.hits.filter(h => !memo.excluded.has(h.id)).length;
          return html`<div key=${file.path} className="woven-find-file">
            <div className="woven-find-file-row" onClick=${() => toggleOpen(file.path)}>
              <span className="woven-layer-chevron" aria-hidden="true">${open ? '⌄' : '›'}</span>
              <span className="woven-find-file-name" title=${file.path}>${file.path.slice(root.length + 1)}</span>
              <span className="woven-find-count">${file.hits.length}</span>
              ${memo.replaceOpen && html`<input type="checkbox" aria-label=${'Replace in ' + file.path} checked=${included === file.hits.length}
                ref=${el => { if (el) el.indeterminate = included > 0 && included < file.hits.length; }}
                onClick=${e => e.stopPropagation()} onChange=${() => toggleFile(file)}/>`}
            </div>
            ${open && file.hits.map(h => html`<div key=${h.id} role="button" tabIndex="0"
              className=${'woven-find-hit' + (memo.revealed && memo.revealed.id === h.id ? ' is-current' : '')}
              title=${'Line ' + h.line + (h.record != null ? ', linked data' : '') + '. Show it on screen'}
              onClick=${() => reveal(file, h)} onKeyDown=${e => { keys(e); if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); reveal(file, h); } }}>
              <span className="woven-find-line">${h.line}</span>
              ${h.record != null && html`<${WovenInspectorIcon} name="data"/>`}
              <span className="woven-find-snippet">${h.before}<mark>${h.match}</mark>${h.after}</span>
              ${memo.replaceOpen && html`<input type="checkbox" aria-label="Replace this one" checked=${!memo.excluded.has(h.id)}
                onClick=${e => e.stopPropagation()} onKeyDown=${e => e.stopPropagation()} onChange=${() => toggleHit(h.id)}/>`}
            </div>`)}
          </div>`;
        })}
      </div>`}
    </div>
  </div>`;
}

/* Host adapters for the shared node control kit. */
function WovenNodeIcon({ name }) {
  return html`<span className="wn-icon" dangerouslySetInnerHTML=${{ __html: WovenNodeControls.icon(name) }}/>`;
}
function WovenNodeMenu({ label = "More actions", icon = "more", items }) {
  useEffect(() => () => WovenNodeControls.close(), []);
  return html`<button type="button" className="wn-button" title=${label} aria-label=${label} aria-haspopup="menu"
    onPointerDown=${e => e.stopPropagation()} onMouseDown=${e => e.stopPropagation()}
    onClick=${e => { e.stopPropagation(); WovenNodeControls.menu(e.currentTarget, items); }}><${WovenNodeIcon} name=${icon}/></button>`;
}
function WovenNodeToolGroup({ tools, active, onChoose, label }) {
  const remembered = React.useRef(tools[0].id), button = React.useRef(null), caret = React.useRef(null);
  const latest = React.useRef(null);
  if (tools.some(t => t.id === active)) remembered.current = active;
  const current = tools.find(t => t.id === remembered.current) || tools[0];
  latest.current = { tools, active, onChoose };
  useEffect(() => {
    if (tools.length < 2) return;
    return WovenNodeControls.group(button.current, caret.current, () => latest.current.tools.map(t => ({ label:t.label, shortcut:t.key, checked:t.id === latest.current.active, run:() => latest.current.onChoose(t.id) })));
  }, [tools.length]);
  return html`<div className="wn-tool-group" role="group" aria-label=${label}>
    <button ref=${button} type="button" className="wn-button" aria-label=${current.label} title=${current.label + " (" + current.key + ")"}
      aria-pressed=${tools.some(t => t.id === active)} onMouseDown=${e => e.stopPropagation()} onClick=${e => {e.stopPropagation();onChoose(current.id);}}><${current.icon}/></button>
    ${tools.length > 1 && html`<button ref=${caret} type="button" className="wn-caret" title=${label} aria-label=${label} aria-haspopup="menu" onMouseDown=${e => e.stopPropagation()}><${WovenNodeIcon} name="chevron"/></button>`}
  </div>`;
}
