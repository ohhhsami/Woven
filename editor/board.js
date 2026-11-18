/* The board: the home screen's first tab, in three lists. Suggestions (the
   Caretaker's waiting finds, the first screen), My taste (the user's own pins
   and every card they marked) and Catalog (the entries builds draw on, and
   fonts). Each list is a masonry board with filter chips and the user's taste
   on each card:
   a like or "not my taste", tags that are liked / disliked / neutral and
   scoped (everywhere, one kind, or one family), boxes on parts of an image,
   and notes with #tags and [[links]].

   Loaded BEFORE app.js as a plain script, like caretaker.js. Everything it
   borrows from app.js (html, the React hooks, createPortal, Icon, apiUrl,
   uiAlert, uiConfirm, uiPrompt, dsFontFamilyFromFilename) is looked up when a
   component renders, never at load. Top-level names are Board* / BD_*.

   Daemon side: editor/taste.py (/__catalog/board, /__taste/*, /__thumb). */

/* Three lists: what the Caretaker brings (the first screen), the user's own
   taste, and the catalog every build draws on. Each has its own filter chips;
   Removed holds what was taken off that list. */
const BD_LISTS = [
  { id: "suggest", label: "Suggestions", sort: "foryou", removed: ["p:"],
    tip: "What the Caretaker found for you, waiting for your yes or no" },
  { id: "taste", label: "My taste", sort: "newest", removed: ["o:"],
    tip: "Your pins and every card you liked, turned down, tagged or wrote about" },
  { id: "catalog", label: "Catalog", sort: "foryou", removed: ["e:", "f:", "g:"],
    tip: "The vibes and patterns every build draws on, and your fonts. The same for every brand; likes here are yours" },
];
const BD_LIST_SCOPES = {
  // by what the find would add: a new entry, a sample image for an entry
  // already in the catalog, a note (fonts have their family chip)
  suggest: [{ id: "all", label: "All" }, { id: "d:entry", label: "New entries" }, { id: "d:image", label: "Sample images" },
            { id: "d:note", label: "Notes" }, { id: "removed", label: "Removed" }],
  taste: [{ id: "all", label: "Everything" }, { id: "liked", label: "Liked" }, { id: "disliked", label: "Not my taste" },
          { id: "mine", label: "My pins" }, { id: "removed", label: "Removed" }],
  catalog: [{ id: "all", label: "All" }, { id: "untagged", label: "Not marked yet" }, { id: "removed", label: "Removed" }],
};
const BD_SORTS = [["foryou", "For you"], ["newest", "Newest"], ["az", "A to Z"]];
let bdLastList = "suggest";   // kept while the page is open; a fresh load starts on Suggestions
const BD_MINE = "mine";
const BD_TASTE_KEY = "th.board.taste";
/* The taste picked on the board: the user's own ("mine") or a brand. It
   scopes Suggestions and My taste; the Catalog is the same for every brand
   and always shows (and saves) the user's own marks. */
function bdStoredTaste() {
  try { return localStorage.getItem(BD_TASTE_KEY) || BD_MINE; } catch { return BD_MINE; }
}
/* Whose taste the board marks right now: the picked one, or "mine" on the
   Catalog. Kept here as well as in the board's state so the save helpers,
   the detail and the map write to it without threading a prop through. */
let bdActiveTaste = bdStoredTaste();
const BD_COL_W = 236;
const BD_GAP = 12;
const BD_BATCH = 48;
const BD_STARTER_KEY = "th.board.starter.v1";
const BD_IMAGE_RE = /\.(png|jpe?g|webp|gif)$/i;
const BD_VIDEO_RE = /\.(mp4|webm|mov)$/i;
const BD_FONT_RE = /\.(woff2?|ttf|otf)$/i;

function boardChanged() {
  try { window.dispatchEvent(new Event("th:catalog-changed")); } catch {}
}

async function boardPost(path, body) {
  const r = await fetch(apiUrl(path), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  let j = {};
  try { j = await r.json(); } catch {}
  if (!r.ok || j.ok === false) throw new Error(j.error || (j.errors && j.errors[0] && j.errors[0].error) || `HTTP ${r.status}`);
  return j;
}

/* Open the board with a preset filter from anywhere (Capabilities links, the
   Caretaker chat): parked on window so the board picks it up when it mounts. */
function boardFocus(detail) {
  window.__bdFocus = detail || {};
  try { window.dispatchEvent(new Event("th:catalog-focus")); } catch {}
}

function bdFamilyLabel(data, key) {
  const f = ((data && data.families) || []).find(x => x.key === key);
  return f ? f.label : (key || "Unsorted");
}

function bdThumb(img, w) {
  if (!img) return "";
  return apiUrl(img.thumb ? `${img.thumb}&w=${w}` : img.src);
}

/* Entry summaries are markdown; cards show plain text. */
function bdPlain(s) {
  return String(s || "").replace(/\*\*([^*]+)\*\*/g, "$1").replace(/(^|[^*])\*([^*\n]+)\*/g, "$1$2")
    .replace(/`([^`]+)`/g, "$1").replace(/\[([^\]]+)\]\([^)]+\)/g, "$1");
}

function bdTags(item) {
  return ((item.taste && item.taste.tags) || []);
}

function bdPending(item) {
  return item.source === "proposal" && item.status === "pending";
}

/* Every card can be removed. A find already turned down only leaves the
   board; its "no" stays with the Caretaker. */
function bdCanRemove(item) {
  return !!item;
}

/* Videos play silently while on screen and pause off it, or while the tab
   is hidden: one observer for every card. */
let bdVideoIO = null;
const bdVideos = new Set();
function bdVideoSync(v) {
  if (v.__inView && !document.hidden) { const p = v.play(); if (p && p.catch) p.catch(() => {}); }
  else v.pause();
}
function bdVideoObserver() {
  if (bdVideoIO || typeof IntersectionObserver === "undefined") return bdVideoIO;
  bdVideoIO = new IntersectionObserver((es) => {
    for (const e of es) { e.target.__inView = e.isIntersecting; bdVideoSync(e.target); }
  }, { threshold: 0.2 });
  document.addEventListener("visibilitychange", () => bdVideos.forEach(bdVideoSync));
  return bdVideoIO;
}
function BoardVideo({ m }) {
  const ref = useRef(null);
  useEffect(() => {
    const v = ref.current, io = bdVideoObserver();
    if (!v) return;
    v.muted = true;
    if (!io) return;
    bdVideos.add(v); io.observe(v);
    return () => { io.unobserve(v); bdVideos.delete(v); v.pause(); };
  }, [m.src]);
  return html`<video ref=${ref} src=${apiUrl(m.src)} poster=${m.thumb ? bdThumb(m, 480) : undefined}
    muted loop playsInline preload="metadata"/>`;
}

function bdHost(url) {
  try { return new URL(url).host.replace(/^www\./, ""); } catch { return ""; }
}

/* An embed's name for a card with no still: the provider of its player. */
function bdEmbedName(m) {
  const h = bdHost(m.embed || "");
  return /youtube/.test(h) ? "YouTube" : /vimeo/.test(h) ? "Vimeo" : /twitter|x\.com/.test(h) ? "X post" : "Video";
}

function bdMarked(item) {
  const t = item.taste || {};
  return !!(t.pol || (t.tags || []).length || t.regions || t.notes);
}

function bdInList(item, list, taste) {
  if (list === "suggest") return item.source === "proposal" && item.status === "pending";
  // own pins belong to the taste they were pinned for; marks to the taste shown
  if (list === "taste") return (item.source === "own" && (item.home || BD_MINE) === (taste || BD_MINE)) || bdMarked(item);
  return item.source === "entry" || item.source === "font" || item.source === "gfont";
}

/* A Google Fonts card. `f` is a row of /__gfonts/meta, or just {family} for
   one the user marked that the page has not listed. */
function bdGfontItem(f, data) {
  const spec = (f.weights || []).length ? (f.weights.includes(400) ? "400" : String(f.weights[0])) : "400";
  return {
    id: "g:" + f.family, source: "gfont", family: "font", kind: "vibe", title: f.family,
    summary: [f.category, (f.designers || []).join(", ")].filter(Boolean).join(" · "),
    images: [], createdAt: f.dateAdded ? Date.parse(f.dateAdded) / 1000 : 0, gf: f,
    font: { family: f.family, cssUrl: `https://fonts.googleapis.com/css2?family=${encodeURIComponent(f.family).replace(/%20/g, "+")}:wght@${spec}&display=swap`,
            weights: f.weights || [], hasItalic: f.hasItalic },
    labels: [String(f.category || "").toLowerCase().replace(/\s+/g, "-"), ...(f.classifications || []).map(c => c.toLowerCase())].filter(Boolean),
    taste: ((data.gtaste || {})["g:" + f.family]) || {},
  };
}

function bdMatches(item, q) {
  if (!q) return true;
  const words = q.toLowerCase().split(/\s+/).filter(Boolean);
  const tags = bdTags(item).map(t => t.tag);
  const hay = [item.title, item.summary, item.family, (item.labels || []).join(" "), tags.join(" ")]
    .join(" ").toLowerCase();
  return words.every(w => (w.startsWith("#") ? tags.includes(w.slice(1)) || (item.labels || []).includes(w.slice(1))
                                               : hay.includes(w)));
}

/* "For you": liked families and tags float up, disliked sink; with no taste
   yet, a round-robin across families so the first screen shows the range.
   The taste is read from `basis` (every card), so a list of new finds is
   ranked by what the user marked anywhere. */
function bdForYou(items, basis) {
  const scores = (pick) => {
    const famScore = {}, tagScore = {}, fams = new Set();
    let marks = 0;
    for (const it of basis || items) {
      const t = pick(it) || {};
      if (t.pol) { famScore[it.family] = (famScore[it.family] || 0) + t.pol; marks++; fams.add(it.family); }
      for (const g of t.tags || []) if (g.pol) { tagScore[g.tag] = (tagScore[g.tag] || 0) + g.pol; marks++; fams.add(it.family); }
    }
    return { famScore, tagScore, fams, marks };
  };
  // With a brand shown, each card also carries the user's own marks (`mine`):
  // families the brand never marked are ranked by those, as builds do.
  const own = scores(it => it.taste);
  const mine = scores(it => it.mine);
  const marks = own.marks + mine.marks;
  const forFam = (fam) => (own.fams.has(fam) || !mine.marks ? own : mine);
  if (!marks) {
    const byFam = {};
    for (const it of items) (byFam[it.family || ""] = byFam[it.family || ""] || []).push(it);
    for (const k in byFam) byFam[k].sort((a, b) => (b.images.length > 0) - (a.images.length > 0));
    const fams = Object.keys(byFam);
    const out = [];
    for (let i = 0; out.length < items.length; i++)
      for (const f of fams) if (byFam[f][i]) out.push(byFam[f][i]);
    return out;
  }
  const score = (it) => {
    const t = it.taste || {};
    if (t.pol < 0) return -1000;
    const sc = forFam(it.family);
    if (sc === mine && (it.mine || {}).pol < 0) return -500;
    let s = (it.source === "proposal" || it.source === "own") && !t.pol ? 50 : 0;
    s += (sc.famScore[it.family] || 0) * 3 + (t.pol > 0 ? 5 : 0) + (sc === mine && (it.mine || {}).pol > 0 ? 5 : 0);
    for (const w of [...(it.labels || []), ...(t.tags || []).map(g => g.tag)]) s += (sc.tagScore[w] || 0) * 2;
    return s + (it.images.length ? 1 : 0);
  };
  return items.map((it, i) => [score(it), i, it]).sort((a, b) => b[0] - a[0] || a[1] - b[1]).map(x => x[2]);
}

/* The last board payload, so coming back to the landing paints the board at
   once and refreshes it behind (one slot: the last taste loaded). */
let bdDataCache = null;   // {taste, data}

/* The board request index.html started while the scripts were still
   downloading, if it is for this URL and recent. Taken once. */
function bdTakePrefetch(url) {
  const all = window.__wovenPrefetch;
  const hit = all && all[url];
  if (!hit) return null;
  delete all[url];
  return Date.now() - hit.at < 30000 ? hit.res : null;
}

function useBoardData(taste) {
  const key = taste || BD_MINE;
  const [data, setData] = useState(() => (bdDataCache && bdDataCache.taste === key ? bdDataCache.data : null));
  const [err, setErr] = useState("");
  const load = useCallback(() => {
    const url = apiUrl(`/__catalog/board?taste=${encodeURIComponent(key)}`);
    (bdTakePrefetch(url) || fetch(url))
      .then(r => (r.ok ? r.json() : r.json().then(j => Promise.reject(new Error(j.error || `HTTP ${r.status}`)))))
      .then(j => { setData(j); setErr(""); })
      .catch(e => setErr(e.message || String(e)));
  }, [key]);
  // Every change lands in the cache, in-place mark patches included.
  useEffect(() => { if (data) bdDataCache = { taste: data.active || BD_MINE, data }; }, [data]);
  useEffect(() => {
    load();
    const evs = ["th:catalog-changed", "th:caretaker-changed", "th:fonts-changed", "th:system-changed"];
    evs.forEach(e => window.addEventListener(e, load));
    return () => evs.forEach(e => window.removeEventListener(e, load));
  }, [load]);
  // Patch one card's marks in place after a save, without a refetch: the
  // loaded taste's in `taste`, the user's own (on a brand's board) in `mine`.
  const patchTaste = useCallback((id, note, inTaste) => {
    setData(d => {
      if (!d) return d;
      const t = inTaste || d.active || BD_MINE;
      const own = t !== (d.active || BD_MINE);
      if (own && t !== BD_MINE) return d;          // another brand: not on this board
      const view = bdTasteFromNote(note);
      if (id.startsWith("g:")) {
        const key = own ? "gtasteMine" : "gtaste";
        return { ...d, [key]: { ...(d[key] || {}), [id]: view } };
      }
      return { ...d, items: d.items.map(it => it.id !== id ? it : { ...it, [own ? "mine" : "taste"]: view }) };
    });
  }, []);
  return { data, err, load, patchTaste };
}

function bdTasteFromNote(note) {
  if (!note || note.deleted) return {};
  return { pol: note.pol || 0, tags: note.tagsAll || note.tags || [], regions: (note.regions || []).length,
           notes: !!(note.notes || "").trim(), updatedAt: note.updatedAt || 0, suggested: note.suggested || null };
}

/* Load a font family's @font-face stylesheet once. */
function bdUseFontCss(url) {
  useEffect(() => {
    if (!url || document.querySelector(`link[data-bd-font="${CSS.escape(url)}"]`)) return;
    const l = document.createElement("link");
    l.rel = "stylesheet"; l.href = /^https?:/.test(url) ? url : apiUrl(url); l.dataset.bdFont = url;
    document.head.appendChild(l);
  }, [url]);
}

async function bdSaveMarks(item, patch, taste) {
  // A turned-down find keeps its "no" when it is first tagged or noted.
  const keepNo = item.source === "proposal" && item.status === "rejected" && !("pol" in patch)
    && (item.taste || {}).pol < 0 ? { pol: -1 } : {};
  const j = await boardPost("/__taste/pin", { id: item.id, family: item.family, title: item.title,
                                             taste: taste || bdActiveTaste, ...keepNo, ...patch });
  return j.note;
}

/* Cut one box (fractions of the picture) out of an image the daemon serves,
   as a data URL: at most 1600 px on its long side. */
async function bdCropPart(src, box) {
  const im = new Image();
  im.src = apiUrl(src);
  await im.decode();
  const sw = Math.max(1, Math.round(box[2] * im.naturalWidth)), sh = Math.max(1, Math.round(box[3] * im.naturalHeight));
  const k = Math.min(1, 1600 / Math.max(sw, sh));
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(sw * k)); c.height = Math.max(1, Math.round(sh * k));
  c.getContext("2d").drawImage(im, Math.round(box[0] * im.naturalWidth), Math.round(box[1] * im.naturalHeight), sw, sh, 0, 0, c.width, c.height);
  return /\.jpe?g($|\?)/i.test(src) ? c.toDataURL("image/jpeg", 0.92) : c.toDataURL("image/png");
}

async function bdUploadFiles(files) {
  const added = [];
  for (const file of files) {
    if (BD_FONT_RE.test(file.name) || /^font\//.test(file.type || "")) {
      const family = dsFontFamilyFromFilename(file.name);
      const r = await fetch(apiUrl(`/__upload_font?name=${encodeURIComponent(family)}&scope=global`), {
        method: "POST", headers: { "Content-Type": file.type || "application/octet-stream" }, body: file,
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(`${file.name}: ${j.error || `HTTP ${r.status}`}`);
      try { window.dispatchEvent(new CustomEvent("th:fonts-changed")); } catch {}
      added.push(family);
    } else if (BD_VIDEO_RE.test(file.name) || /^video\//.test(file.type || "")) {
      // raw bytes: a video as a data URL would be a third larger and held whole
      const r = await fetch(apiUrl(`/__taste/own-file?name=${encodeURIComponent(file.name)}&taste=${encodeURIComponent(bdActiveTaste)}`),
        { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: file });
      const j = await r.json().catch(() => ({}));
      if (!r.ok || j.ok === false) throw new Error(`${file.name}: ${j.error || `HTTP ${r.status}`}`);
      added.push(j.item);
    } else if (BD_IMAGE_RE.test(file.name) || /^image\//.test(file.type || "")) {
      const dataUrl = await new Promise((res, rej) => {
        const fr = new FileReader();
        fr.onload = () => res(fr.result); fr.onerror = () => rej(fr.error); fr.readAsDataURL(file);
      });
      const j = await boardPost("/__taste/own", { image: dataUrl, title: file.name.replace(/\.[^.]+$/, ""), taste: bdActiveTaste });
      added.push(j.item);
    }
  }
  return added;
}

/* ── the board ─────────────────────────────────────────────────────────── */

function CatalogBoard({ onOpenCaretaker, setupNeeded, onFinishSetup }) {
  const [taste, setTasteRaw] = useState(bdStoredTaste);
  const { data, err, load, patchTaste } = useBoardData(taste);
  const [list, setListRaw] = useState(bdLastList);
  // The Catalog is the same for every brand: it shows the user's own marks.
  const viewTaste = list === "catalog" ? BD_MINE : taste;
  useLayoutEffect(() => { bdActiveTaste = viewTaste; }, [viewTaste]);
  const [scope, setScope] = useState("all");
  const [kind, setKind] = useState("");
  const [fams, setFams] = useState(() => new Set());
  const [tagSel, setTagSel] = useState(() => new Set());
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState(() => BD_LISTS.find(l => l.id === bdLastList).sort);
  const [open, setOpen] = useState(null);           // card id in the detail view
  const [selected, setSelected] = useState(() => new Set());
  const [limit, setLimit] = useState(BD_BATCH);
  const [cols, setCols] = useState(4);
  const [toast, setToast] = useState(null);         // {text, undo}
  const [dropping, setDropping] = useState(false);
  const [busy, setBusy] = useState("");
  const [starterOff, setStarterOff] = useState(() => { try { return localStorage.getItem(BD_STARTER_KEY) === "off"; } catch { return false; } });
  const [view, setView] = useState("board");        // board | map
  const [gfOn, setGfOn] = useState(false);          // Google Fonts cards under Fonts
  const [gfRows, setGfRows] = useState(null);
  const [gfErr, setGfErr] = useState("");
  const rootRef = useRef(null);
  const sentinelRef = useRef(null);
  const toastTimer = useRef(null);

  const showToast = useCallback((text, undo) => {
    setToast({ text, undo });
    clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => setToast(null), undo ? 7000 : 3000);
  }, []);

  // Whose taste Suggestions and My taste show: the user's own or a brand.
  const setTaste = useCallback((t) => {
    const next = t || BD_MINE;
    try { localStorage.setItem(BD_TASTE_KEY, next); } catch {}
    setTasteRaw(next);
    setSelected(new Set()); setTagSel(new Set());
    if (scope.startsWith && scope.startsWith("t:")) setScope("all");
  }, [scope]);
  useEffect(() => { if (data && data.active && data.active !== taste) setTaste(data.active); }, [data && data.active]);

  // While Muse brings more samples for a find, look again every few seconds.
  const fetching = !!(data && data.items.some(it => it.moreRun));
  useEffect(() => {
    if (!fetching) return;
    const t = setInterval(load, 6000);
    return () => clearInterval(t);
  }, [fetching, load]);

  // Switching lists starts that list fresh: its own sort, no filters.
  const setList = useCallback((id) => {
    bdLastList = id;
    setListRaw(id);
    setScope("all"); setKind(""); setFams(new Set()); setTagSel(new Set()); setQuery(""); setSelected(new Set());
    setSort(BD_LISTS.find(l => l.id === id).sort);
    setGfOn(false);
  }, []);

  // A preset filter from elsewhere (Capabilities, the Caretaker chat).
  useEffect(() => {
    const apply = () => {
      const f = window.__bdFocus; window.__bdFocus = null;
      if (!f) return;
      const l = f.list || (f.scope === "new" ? "suggest" : ["mine", "liked", "disliked"].includes(f.scope) ? "taste" : null);
      if (l) setList(l);
      if (f.scope && f.scope !== "new" && (BD_LIST_SCOPES[l || list] || []).some(s => s.id === f.scope)) setScope(f.scope);
      if (f.kind !== undefined) setKind(f.kind);
      if (f.family) setFams(new Set([f.family]));
      if (f.query !== undefined) setQuery(f.query);
      if (f.open) setOpen(f.open);
    };
    apply();
    window.addEventListener("th:catalog-focus", apply);
    return () => window.removeEventListener("th:catalog-focus", apply);
  }, []);

  // Columns follow the width.
  useEffect(() => {
    const el = rootRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(([e]) => {
      const w = e.contentRect.width;
      setCols(Math.max(1, Math.floor((w + BD_GAP) / (BD_COL_W + BD_GAP))));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [!!data]);

  // On the Catalog with a brand picked, cards carry the user's own marks.
  const viewData = useMemo(() => {
    if (!data || viewTaste === (data.active || BD_MINE)) return data;
    return { ...data, gtaste: data.gtasteMine || {}, regions: data.regionsMine || [],
             items: data.items.map(it => ({ ...it, taste: it.mine || {}, mine: undefined })) };
  }, [data, viewTaste]);

  const showGf = gfOn && fams.has("font") && list === "catalog";
  useEffect(() => {
    if (!showGf) return;
    const q = query.trim().startsWith("#") ? "" : query.trim();
    const t = setTimeout(() => {
      fetch(apiUrl(`/__gfonts/meta?sort=${sort === "newest" ? "newest" : "trending"}&limit=60${q ? "&q=" + encodeURIComponent(q) : ""}`))
        .then(r => r.json().then(j => (r.ok ? j : Promise.reject(new Error(j.error || `HTTP ${r.status}`)))))
        .then(j => { setGfRows(j.families || []); setGfErr(""); })
        .catch(e => setGfErr(e.message || String(e)));
    }, q ? 250 : 0);
    return () => clearTimeout(t);
  }, [showGf, sort, query]);
  const gfItems = useMemo(() => {
    if (!showGf || !gfRows || !viewData) return [];
    const have = new Set(viewData.items.filter(i => i.source === "font").map(i => i.title.toLowerCase()));
    const hidden = new Set((viewData.removed || []).map(r => r.id));
    return gfRows.filter(f => !have.has(f.family.toLowerCase()) && !hidden.has("g:" + f.family)).map(f => bdGfontItem(f, viewData));
  }, [showGf, gfRows, viewData]);
  // Google Fonts families the user marked belong to My taste even when the
  // Google Fonts list is not loaded.
  const gfMarked = useMemo(() => {
    if (!viewData) return [];
    const listed = new Set(gfItems.map(i => i.id));
    return Object.keys(viewData.gtaste || {}).filter(id => !listed.has(id))
      .map(id => bdGfontItem({ family: id.slice(2) }, viewData)).filter(bdMarked);
  }, [viewData, gfItems]);
  const allItems = useMemo(() => (viewData ? [...viewData.items, ...gfItems, ...gfMarked] : []), [viewData, gfItems, gfMarked]);
  const items = useMemo(() => allItems.filter(it => bdInList(it, list, taste)), [allItems, list, taste]);
  // The tag vocabulary, live: your tags first (by use), then the catalog's
  // own words, so a tag added a moment ago completes right away.
  const vocab = useMemo(() => {
    const m = new Map();
    for (const it of allItems) for (const g of bdTags(it)) { const r = m.get(g.tag) || { tag: g.tag, count: 0, mine: true }; r.count++; m.set(g.tag, r); }
    const mine = [...m.values()].sort((a, b) => b.count - a.count);
    const words = new Map();
    for (const it of allItems) for (const w of it.labels || []) if (!m.has(w)) words.set(w, (words.get(w) || 0) + 1);
    return mine.concat([...words.entries()].sort((a, b) => b[1] - a[1]).map(([tag, count]) => ({ tag, count, mine: false })));
  }, [allItems]);
  // Family chips show only families this list has (Catalog shows them all).
  const famsHere = useMemo(() => new Set(items.map(it => it.family)), [items]);
  const familiesOfKind = ((data && data.families) || [])
    .filter(f => (!kind || f.kind === kind) && (list === "catalog" || famsHere.has(f.key)));
  const filtered = useMemo(() => {
    let out = items.filter(it => {
      const t = it.taste || {};
      if (scope === "mine" && it.source !== "own") return false;
      if (scope.startsWith("d:") && it.deliverable !== scope.slice(2)) return false;
      if (scope.startsWith("t:") && (it.forTaste || BD_MINE) !== scope.slice(2)) return false;
      if (scope === "liked" && !(t.pol > 0)) return false;
      if (scope === "disliked" && !(t.pol < 0)) return false;
      if (scope === "untagged" && bdMarked(it)) return false;
      if (kind && it.kind !== kind) return false;
      if (fams.size && !fams.has(it.family)) return false;
      if (tagSel.size) { const have = new Set(bdTags(it).map(g => g.tag)); for (const g of tagSel) if (!have.has(g)) return false; }
      return bdMatches(it, query.trim());
    });
    // My taste: newest means most recently marked.
    const when = (it) => (list === "taste" ? Math.max((it.taste || {}).updatedAt || 0, it.createdAt || 0) : it.createdAt || 0);
    if (sort === "az") out = out.slice().sort((a, b) => a.title.localeCompare(b.title));
    else if (sort === "newest") out = out.slice().sort((a, b) => when(b) - when(a)
      || ((b.taste || {}).updatedAt || 0) - ((a.taste || {}).updatedAt || 0));
    else out = bdForYou(out, allItems);
    // Suggestions: finds for the taste shown come first.
    if (list === "suggest" && taste !== BD_MINE) out = [...out.filter(it => it.forTaste === taste), ...out.filter(it => it.forTaste !== taste)];
    return out;
  }, [items, allItems, list, taste, scope, kind, fams, tagSel, query, sort]);

  useEffect(() => { setLimit(BD_BATCH); }, [list, scope, kind, fams, tagSel, query, sort]);
  const shown = filtered.slice(0, limit);
  const hasMore = shown.length < filtered.length;
  useEffect(() => {
    const el = sentinelRef.current;
    if (!hasMore || !el || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(es => { if (es.some(e => e.isIntersecting)) setLimit(l => l + BD_BATCH); },
                                        { rootMargin: "800px 0px" });
    io.observe(el);
    return () => io.disconnect();
  }, [hasMore, shown.length]);

  // Masonry: each card goes into the shortest column by its known height,
  // in order, so appending a batch never moves the cards above.
  const columns = useMemo(() => {
    const out = Array.from({ length: cols }, () => []);
    const h = Array(cols).fill(0);
    for (const it of shown) {
      const img = it.images[0];
      const ratio = img && img.w && img.h ? Math.min(1.8, Math.max(0.5, img.h / img.w))
        : img && img.type && img.type !== "image" ? 0.5625 : (it.font ? 0.5 : 0.42);
      let c = 0;
      for (let i = 1; i < cols; i++) if (h[i] < h[c] - 1) c = i;
      out[c].push(it);
      h[c] += ratio * BD_COL_W + 58;
    }
    return out;
  }, [shown, cols]);

  // ── taste writes ──
  const mark = useCallback(async (item, patch, inTaste) => {
    try {
      const t = inTaste || viewTaste;
      const note = await bdSaveMarks(item, patch, t);
      patchTaste(item.id, note, t);
      return note;
    } catch (e) { await uiAlert(e.message || String(e), { title: "Could not save" }); return null; }
  }, [patchTaste, viewTaste]);

  const setPol = useCallback(async (item, pol) => {
    const cur = (item.taste || {}).pol || 0;
    const next = cur === pol ? 0 : pol;
    if (bdPending(item) && next < 0) return notMyTaste(item);
    await mark(item, { pol: next });
  }, [mark]);

  // A waiting find marked "not my taste" is turned down at the Caretaker too,
  // with the dislike tags and note as the reason (that steers its next run).
  const notMyTaste = useCallback(async (item, reason) => {
    const note = await mark(item, { pol: -1 }, item.forTaste || BD_MINE);
    const why = reason || [...bdTags({ taste: bdTasteFromNote(note) }).filter(t => t.pol < 0).map(t => "#" + t.tag)].join(" ");
    try {
      await boardPost(`/__caretaker/proposals/${item.id.slice(2)}/reject`, { reason: why });
      try { window.dispatchEvent(new Event("th:caretaker-changed")); } catch {}
    } catch (e) { await uiAlert(e.message || String(e), { title: "Could not turn it down" }); }
  }, [mark]);

  const remove = useCallback(async (ids) => {
    if (!ids.length) return;
    const entries = ids.filter(id => id.startsWith("e:"));
    if (entries.length && !(await uiConfirm(
      `Take ${entries.length === 1 ? "this entry" : entries.length + " entries"} out of the catalog? Builds stop seeing ${entries.length === 1 ? "it" : "them"}. You can restore from Removed.`,
      { title: "Remove from catalog", okLabel: "Remove", danger: true }))) return;
    try {
      const j = await boardPost("/__taste/remove", { ids });
      setSelected(new Set());
      load();
      showToast(`Removed ${j.removed.length}`, async () => {
        try { await boardPost("/__taste/restore", { ids: j.removed }); load(); } catch (e) { uiAlert(e.message || String(e), { title: "Could not restore" }); }
      });
      if (ids.some(id => id.startsWith("f:"))) try { window.dispatchEvent(new CustomEvent("th:fonts-changed")); } catch {}
      if (ids.some(id => id.startsWith("p:"))) try { window.dispatchEvent(new Event("th:caretaker-changed")); } catch {}
    } catch (e) { await uiAlert(e.message || String(e), { title: "Could not remove" }); }
  }, [load, showToast]);

  const restore = useCallback(async (ids) => {
    try { await boardPost("/__taste/restore", { ids }); load(); } catch (e) { uiAlert(e.message || String(e), { title: "Could not restore" }); }
  }, [load]);

  // ── adding own pins ──
  const addFiles = useCallback(async (files) => {
    const list = [...files].filter(f => BD_IMAGE_RE.test(f.name) || BD_VIDEO_RE.test(f.name) || BD_FONT_RE.test(f.name)
      || /^(image|video|font)\//.test(f.type || ""));
    if (!list.length) return;
    setBusy(`Adding ${list.length}…`);
    try {
      const added = await bdUploadFiles(list);
      load();
      showToast(`Added ${added.length} to your board`);
    } catch (e) { await uiAlert(e.message || String(e), { title: "Could not add it" }); }
    finally { setBusy(""); }
  }, [load, showToast]);

  const addLink = useCallback(async (url) => {
    setBusy("Fetching the link…");
    try { await boardPost("/__taste/own", { url, taste: bdActiveTaste }); load(); showToast("Added to your board"); }
    catch (e) { await uiAlert(e.message || String(e), { title: "Could not add the link" }); }
    finally { setBusy(""); }
  }, [load, showToast]);

  useEffect(() => {
    const onAdd = async (e) => {
      const d = e.detail || {};
      if (d.files) return addFiles(d.files);
      if (d.link) {
        const url = await uiPrompt("Paste a link to an image or a video (a file, YouTube, Vimeo or an X post), or to a page with a preview.", "",
          { title: "Add from a link", okLabel: "Add", placeholder: "https://" });
        if (url && url.trim()) addLink(url.trim());
      }
    };
    window.addEventListener("th:board-add", onAdd);
    return () => window.removeEventListener("th:board-add", onAdd);
  }, [addFiles, addLink]);

  // Paste an image or a link anywhere on the board (not while typing).
  useEffect(() => {
    const onPaste = (e) => {
      const t = e.target;
      if (open || (t && (t.closest && t.closest("input, textarea, [contenteditable=true]")))) return;
      const files = [...((e.clipboardData && e.clipboardData.files) || [])];
      if (files.length) { e.preventDefault(); addFiles(files); return; }
      const text = ((e.clipboardData && e.clipboardData.getData("text")) || "").trim();
      if (/^https?:\/\/\S+$/i.test(text)) { e.preventDefault(); addLink(text); }
    };
    window.addEventListener("paste", onPaste);
    return () => window.removeEventListener("paste", onPaste);
  }, [open, addFiles, addLink]);

  const onDrop = (e) => {
    e.preventDefault(); setDropping(false);
    const files = [...((e.dataTransfer && e.dataTransfer.files) || [])];
    if (files.length) return addFiles(files);
    const url = ((e.dataTransfer && (e.dataTransfer.getData("text/uri-list") || e.dataTransfer.getData("text"))) || "").trim().split("\n")[0];
    if (/^https?:\/\//i.test(url)) addLink(url);
  };

  const toggleSel = (id) => setSelected(s => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });
  const openCard = (it, e) => {
    if (e && (e.shiftKey || e.metaKey) ) { toggleSel(it.id); return; }
    if (selected.size) { toggleSel(it.id); return; }
    setOpen(it.id);
  };

  const bulk = async (act) => {
    const list = items.filter(it => selected.has(it.id));
    if (act === "remove") return remove(list.filter(bdCanRemove).map(it => it.id));
    if (act === "like" || act === "dislike") {
      for (const it of list) {
        if (act === "dislike" && bdPending(it)) await notMyTaste(it);
        else await mark(it, { pol: act === "like" ? 1 : -1 });
      }
      setSelected(new Set());
      return;
    }
    if (act === "tag") {
      const tag = await uiPrompt("Tag every selected card. Start with - for a dislike, + for a like.", "",
        { title: "Add a tag", okLabel: "Add", placeholder: "warm-grain" });
      if (!tag || !tag.trim()) return;
      const raw = tag.trim();
      const pol = raw.startsWith("-") ? -1 : raw.startsWith("+") ? 1 : 0;
      const name = raw.replace(/^[+-]?#?/, "");
      for (const it of list) {
        const cur = ((it.taste || {}).tags || []).filter(t => !t.fromNotes);
        await mark(it, { tags: [...cur, { tag: name, pol, scope: it.family || "global" }] });
      }
      setSelected(new Set());
    }
  };

  if (err && !data) return html`<div className="ref-empty">Could not load the board: ${err}</div>`;
  if (!data) return html`<${BoardSkeleton}/>`;

  // The open card stays open when a change moves it out of this list.
  const openItem = open && allItems.find(it => it.id === open);
  const order = filtered.map(it => it.id);
  const listDef = BD_LISTS.find(l => l.id === list);
  const removedHere = (data.removed || []).filter(r => listDef.removed.some(p => String(r.id).startsWith(p)));
  // Counts follow the picked taste, also while the Catalog shows the user's own.
  const countItems = viewData === data ? allItems
    : [...data.items, ...Object.entries(data.gtaste || {}).map(([id, t]) => ({ id, source: "gfont", taste: t }))];
  const listCounts = Object.fromEntries(BD_LISTS.map(l => [l.id,
    (l.id === "catalog" ? allItems : countItems).filter(it => bdInList(it, l.id, taste)).length]));
  const tastes = data.tastes || [{ slug: BD_MINE, name: "Mine", brand: false }];
  const tasteName = (slug) => (tastes.find(t => t.slug === slug) || {}).name || slug;
  const brand = taste !== BD_MINE ? tastes.find(t => t.slug === taste) : null;
  // Suggestions: one chip per taste the waiting finds were found for.
  const findTastes = list === "suggest" ? [...new Set(items.map(it => it.forTaste || BD_MINE))] : [];
  const tasteChips = findTastes.length > 1 ? findTastes.sort((a, b) => (a === BD_MINE ? -1 : b === BD_MINE ? 1 : a.localeCompare(b)))
    .map(t => ({ id: "t:" + t, label: t === BD_MINE ? "For me" : "For " + tasteName(t) })) : [];
  const counts = {
    mine: items.filter(i => i.source === "own").length,
    liked: items.filter(i => (i.taste || {}).pol > 0).length,
    disliked: items.filter(i => (i.taste || {}).pol < 0).length,
    removed: removedHere.length,
  };
  for (const it of items) if (it.deliverable) counts["d:" + it.deliverable] = (counts["d:" + it.deliverable] || 0) + 1;
  if (findTastes.length > 1) for (const it of items) counts["t:" + (it.forTaste || BD_MINE)] = (counts["t:" + (it.forTaste || BD_MINE)] || 0) + 1;
  const kindsOfFind = Object.keys(counts).filter(k => k.startsWith("d:")).length;
  const scopesHere = [...BD_LIST_SCOPES[list].slice(0, 1), ...tasteChips, ...BD_LIST_SCOPES[list].slice(1)]
    .filter(s => scope === s.id || s.id === "all" || s.id === "untagged" || s.id.startsWith("t:")
      || (counts[s.id] && (!s.id.startsWith("d:") || kindsOfFind > 1)));
  const kindsHere = (data.kinds || []).filter(k => list === "catalog" || items.some(it => it.kind === k.key));
  const anyTaste = allItems.some(bdMarked);
  const starterDone = () => { setStarterOff(true); try { localStorage.setItem(BD_STARTER_KEY, "off"); } catch {} };
  const starter = !starterOff && !anyTaste
    ? html`<${BoardStarter} items=${allItems} onMark=${(it, pol) => mark(it, { pol })} onDone=${starterDone}/>` : null;
  const unfiltered = scope === "all" && !query && !kind && !fams.size && !tagSel.size;
  // Tags used in this list, most used first.
  const tagUse = new Map();
  for (const it of items) for (const g of bdTags(it)) tagUse.set(g.tag, (tagUse.get(g.tag) || 0) + 1);
  const topTags = [...tagUse.entries()].sort((a, b) => b[1] - a[1]).slice(0, 12).map(([tag]) => ({ tag }));
  // After a yes or no on a suggestion, the next one opens.
  const stepFrom = (id) => {
    const i = order.indexOf(id);
    setOpen(list === "suggest" ? (order[i + 1] || order[i - 1] || null) : null);
  };
  const accept = async (item) => {
    try {
      const j = await boardPost(`/__caretaker/proposals/${item.id.slice(2)}/accept`, {});
      try { window.dispatchEvent(new Event("th:system-changed")); window.dispatchEvent(new Event("th:caretaker-changed")); } catch {}
      if (j.installed) try { window.dispatchEvent(new CustomEvent("th:fonts-changed")); } catch {}
      if (j.notes && j.notes.length) await uiAlert(j.notes.join("\n"), { title: "Done, with a note" });
      else showToast(item.deliverable === "image" ? `Image added to ${item.title.replace(/^New image: /, "")}`
        : item.deliverable === "font" ? `Added ${item.title} to your fonts`
        : item.deliverable === "note" ? "Marked as seen" : `Added ${item.title} to the catalog`);
      return true;
    } catch (e) { await uiAlert(e.message || String(e), { title: "Could not add it" }); return false; }
  };
  const openSchedule = () => {
    window.__sysSection = "caretaker";
    try {
      window.dispatchEvent(new CustomEvent("th:landing-tab", { detail: "system" }));
      window.dispatchEvent(new CustomEvent("th:system-section", { detail: "caretaker" }));
    } catch {}
  };

  return html`
    <div className=${"bd-root" + (dropping ? " is-dropping" : "")} ref=${rootRef}
      onDragOver=${(e) => { if (e.dataTransfer && [...e.dataTransfer.types].some(t => t === "Files" || t === "text/uri-list")) { e.preventDefault(); setDropping(true); } }}
      onDragLeave=${(e) => { if (e.currentTarget === e.target) setDropping(false); }}
      onDrop=${onDrop}>
      ${setupNeeded && html`
        <div className="bd-setup">
          <span>Finish setting up a model before you build. Your board works meanwhile.</span>
          <button className="bd-btn" onClick=${onFinishSetup}>Finish setup</button>
        </div>`}

      <div className="ref-filter-row bd-filters">
        <div className="bd-lists" role="tablist" aria-label="Lists">
          ${BD_LISTS.map(l => html`
            <button key=${l.id} role="tab" aria-selected=${list === l.id} className=${"bd-list" + (list === l.id ? " is-active" : "")}
              title=${l.id === "taste" && brand ? `${brand.name} - its pins and every card marked for it` : l.tip}
              onClick=${() => list !== l.id && setList(l.id)}>
              ${l.id === "taste" && brand ? brand.name : l.label}${listCounts[l.id] ? html` <span className="bd-list-count">${listCounts[l.id]}</span>` : null}
            </button>`)}
        </div>
        ${list !== "catalog" && html`<${BoardTastePicker} tastes=${tastes} taste=${taste} onPick=${setTaste} onChanged=${load}/>`}
        ${(scopesHere.length > 1 || kindsHere.length > 1) && html`<span className="bd-filter-sep" aria-hidden="true"></span>`}
        ${scopesHere.length > 1 && scopesHere.map(s => html`
          <button key=${s.id} className=${"ref-filter-chip" + (scope === s.id ? " is-active" : "")} onClick=${() => setScope(s.id)}>
            ${s.label}${counts[s.id] ? html` <span className="ref-filter-count">${counts[s.id]}</span>` : null}
          </button>`)}
        ${scopesHere.length > 1 && kindsHere.length > 1 && html`<span className="bd-filter-sep" aria-hidden="true"></span>`}
        ${kindsHere.length > 1 && kindsHere.map(k => html`
          <button key=${k.key} className=${"ref-filter-chip" + (kind === k.key ? " is-active" : "")} title=${k.description}
            onClick=${() => { setKind(kind === k.key ? "" : k.key); setFams(new Set()); }}>${k.label}</button>`)}
        <div className="bd-filters-end">
        <select className="bd-sort" value=${sort} onChange=${(e) => setSort(e.target.value)} aria-label="Sort">
          ${BD_SORTS.map(([v, l]) => html`<option key=${v} value=${v}>${l}</option>`)}
        </select>
        <div className="dscz-scheme-switch bd-view-switch" role="group" aria-label="View">
          <button type="button" className=${"dscz-scheme-opt" + (view === "board" ? " is-active" : "")} onClick=${() => setView("board")}
            title="Board" aria-label="Board"><${Icon.Grid}/></button>
          <button type="button" className=${"dscz-scheme-opt" + (view === "map" ? " is-active" : "")} onClick=${() => setView("map")}
            title="Taste map - cards placed by how they look and by your tags" aria-label="Taste map"><${Icon.Crosshair}/></button>
        </div>
        </div>
      </div>
      <div className="ref-filter-row bd-filters bd-filters-sub">
        ${familiesOfKind.length > 1 && familiesOfKind.map(f => html`
          <button key=${f.key} className=${"ref-filter-chip" + (fams.has(f.key) ? " is-active" : "")}
            onClick=${() => setFams(s => { const n = new Set(s); n.has(f.key) ? n.delete(f.key) : n.add(f.key); return n; })}>${f.label}</button>`)}
        ${fams.has("font") && list === "catalog" && html`
          <button className=${"ref-filter-chip" + (gfOn ? " is-active" : "")} onClick=${() => setGfOn(o => !o)}
            title="Google Fonts - trending or newest families you do not have yet">Google Fonts</button>`}
        ${showGf && gfErr && html`<span className="bd-muted">${gfErr}</span>`}
        ${showGf && !gfRows && !gfErr && html`<span className="bd-muted">Loading Google Fonts…</span>`}
        ${topTags.length > 0 && familiesOfKind.length > 1 && html`<span className="bd-filter-sep" aria-hidden="true"></span>`}
        ${topTags.map(t => html`
          <button key=${t.tag} className=${"bd-tag-filter" + (tagSel.has(t.tag) ? " is-active" : "")}
            onClick=${() => setTagSel(s => { const n = new Set(s); n.has(t.tag) ? n.delete(t.tag) : n.add(t.tag); return n; })}
          >#${t.tag}</button>`)}
        <input className="proto-catalog-search bd-search" placeholder="Search, or #tag" value=${query}
          onInput=${(e) => setQuery(e.target.value)} name="th-board-search" autoComplete="off" spellCheck=${false}/>
      </div>

      ${selected.size > 0 && html`
        <div className="bd-selbar">
          <span>${selected.size} selected</span>
          <button className="bd-btn" onClick=${() => bulk("like")}><${Icon.ThumbUp}/> Like</button>
          <button className="bd-btn" onClick=${() => bulk("dislike")}><${Icon.ThumbDown}/> Not my taste</button>
          <button className="bd-btn" onClick=${() => bulk("tag")}>Add tag</button>
          <button className="bd-btn" onClick=${() => bulk("remove")}><${Icon.Trash}/> Remove</button>
          <button className="bd-btn" onClick=${() => setSelected(new Set())}>Clear</button>
        </div>`}

      ${busy && html`<div className="bd-busy">${busy}</div>`}

      ${brand && list === "taste" && scope !== "removed" && html`<${BoardBrandHead} brand=${brand}
        onChanged=${load} onDeleted=${() => { setTaste(BD_MINE); load(); }}/>`}

      ${scope === "removed" ? html`<${BoardRemoved} rows=${removedHere} onRestore=${restore}/>`
      : filtered.length === 0 && list === "suggest" && unfiltered ? html`<${BoardSuggestEmpty} starter=${starter}
          onCaretaker=${() => onOpenCaretaker && onOpenCaretaker()} onSchedule=${openSchedule} onBrowse=${() => setList("catalog")}/>`
      : filtered.length === 0 && list === "taste" && unfiltered ? html`
          <div className="bd-empty-list">
            <div className="ref-empty">Nothing here yet. Like or turn down cards in Suggestions or the Catalog, or drop your own images here to pin them.</div>
            ${starter}
          </div>`
      : view === "map" ? html`<${BoardMap} items=${filtered} data=${viewData} vocab=${vocab} onOpen=${setOpen} onChanged=${load}/>` : html`
        ${list === "taste" && unfiltered && starter}
        ${filtered.length === 0 && html`<div className="ref-empty">${
          scope === "mine" ? "Drop or paste an image here, or add one from a link, to pin your own references."
          : "Nothing matches these filters."}</div>`}
        <div className="bd-masonry" style=${{ gap: BD_GAP + "px" }}>
          ${columns.map((col, ci) => html`
            <div key=${ci} className="bd-col" style=${{ gap: BD_GAP + "px" }}>
              ${col.map(it => html`<${BoardCard} key=${it.id} item=${it} data=${data}
                forName=${it.forTaste && it.forTaste !== BD_MINE ? tasteName(it.forTaste) : ""}
                selected=${selected.has(it.id)}
                onOpen=${(e) => openCard(it, e)}
                onPol=${(pol) => setPol(it, pol)}
                onAccept=${bdPending(it) ? () => accept(it) : null}
                onRemove=${bdCanRemove(it) ? () => remove([it.id]) : null}/>`)}
            </div>`)}
        </div>
        ${hasMore && html`<div ref=${sentinelRef} className="proto-catalog-sentinel" aria-hidden="true">
          <span className="proto-catalog-sentinel-spinner"></span>Loading more… ${shown.length} of ${filtered.length}</div>`}
      `}

      ${dropping && html`<div className="bd-dropzone">Drop images, videos, fonts or a link to pin them</div>`}
      ${toast && html`<div className="bd-toast" role="status">
        <span>${toast.text}</span>
        ${toast.undo && html`<button onClick=${() => { const u = toast.undo; setToast(null); u(); }}>Undo</button>`}
      </div>`}
      ${openItem && html`<${BoardPinDetail} item=${openItem} data=${data} order=${order} vocab=${vocab}
        tastes=${tastes} canPick=${list === "catalog" && tastes.length > 1} onTastesChanged=${load}
        onNavigate=${setOpen}
        onClose=${() => setOpen(null)}
        onSaved=${(note, t) => patchTaste(openItem.id, note, t)}
        onNotMyTaste=${async (reason) => { const id = openItem.id; await notMyTaste(openItem, reason); stepFrom(id); }}
        onRemove=${bdCanRemove(openItem) ? () => { stepFrom(openItem.id); remove([openItem.id]); } : null}
        onAccept=${async () => { const id = openItem.id; if (await accept(openItem)) stepFrom(id); }}
        onPromote=${async () => {
          try {
            await boardPost("/__caretaker/promote", { id: openItem.id });
            showToast("Caretaker is drafting a catalog entry from this pin");
            load();
          } catch (e) { await uiAlert(e.message || String(e), { title: "Could not start it" }); }
        }}
        onCaretaker=${onOpenCaretaker}
        onFontsChanged=${(msg) => { load(); try { window.dispatchEvent(new CustomEvent("th:fonts-changed")); } catch {} if (msg) { setOpen(null); showToast(msg); } }}
        onSamplesChanged=${load} onToast=${showToast}
        onPartsKept=${(j) => {
          const n = (j.items || []).length, gone = j.removed || [];
          stepFrom(openItem.id);
          load();
          showToast(`Kept ${n} part${n === 1 ? "" : "s"} in ${viewTaste === BD_MINE ? "My taste" : "this taste"}`, gone.length ? async () => {
            try { await boardPost("/__taste/restore", { ids: gone }); load(); } catch (e) { uiAlert(e.message || String(e), { title: "Could not restore" }); }
          } : null);
          if (gone.some(id => id.startsWith("p:"))) try { window.dispatchEvent(new Event("th:caretaker-changed")); } catch {}
        }}/>`}
    </div>`;
}

/* The board's shape while its data loads: the boot veil's own markup
   (window.WovenSkeleton, index.html), so the veil fades onto an identical
   placeholder instead of a jump. */
function BoardSkeleton() {
  const markup = window.WovenSkeleton ? window.WovenSkeleton.board() : "";
  return html`<div className="bd-root bd-skel" aria-busy="true" aria-label="Loading the board"
    dangerouslySetInnerHTML=${{ __html: markup }}/>`;
}

function BoardCard({ item, data, selected, onOpen, onPol, onAccept, onRemove, forName }) {
  const t = item.taste || {};
  const img = item.images[0];
  bdUseFontCss(item.font && item.font.cssUrl);
  const tags = (t.tags || []).slice(0, 3);
  const ratio = img && img.w && img.h ? Math.min(1.8, Math.max(0.5, img.h / img.w)) : null;
  return html`
    <div className=${"bd-card" + (selected ? " is-selected" : "") + (t.pol < 0 ? " is-disliked" : "")}
      data-card-id=${item.id} onClick=${onOpen} role="button" tabIndex="0"
      onKeyDown=${(e) => { if (e.key === "Enter") onOpen(e); }}>
      ${img ? html`
        <div className=${"bd-card-media" + (img.type === "video" ? " is-video" : img.type === "embed" ? " is-embed" : "")}
          style=${ratio ? { aspectRatio: `${img.w} / ${img.h}` } : img.type && img.type !== "image" ? { aspectRatio: "16 / 9" } : null}>
          ${img.type === "video" ? html`<${BoardVideo} m=${img}/>`
            : img.thumb ? html`<${ShimmerImg} src=${bdThumb(img, 480)} alt=${item.title} loading="lazy" decoding="async" draggable=${false}/>`
            : html`<span className="bd-card-embed-name">${bdEmbedName(img)}</span>`}
          ${img.type === "embed" && html`<span className="bd-card-play" aria-hidden="true"><${Icon.Play}/></span>`}
          ${bdPending(item) && item.images.length > 1 && html`<span className="bd-card-count" title=${item.images.length + " samples to choose from"}>${item.images.length} samples</span>`}
        </div>`
      : item.font ? html`
        <div className="bd-card-font" style=${{ fontFamily: `"${item.font.family}", var(--font-sans)` }}>
          <span className="bd-card-font-aa">Aa</span><span className="bd-card-font-name">${item.title}</span>
        </div>`
      : html`<div className="bd-card-text">${bdPlain(item.summary) || item.title}</div>`}
      <div className="bd-card-foot">
        <div className="bd-card-titles">
          <span className="bd-card-title">${item.title}</span>
          <span className="bd-card-fam">
            ${item.source === "proposal" && html`<span className="bd-card-new" title=${bdPending(item) ? "New from Caretaker" : "From Caretaker"}><${Icon.Spark}/></span>`}
            ${item.source === "own" && html`<span className="bd-card-own" title=${item.part ? "A part you kept from " + (item.part.title || "a reference") : "Your pin"}>${item.part ? html`<${Icon.Crop}/>` : html`<${Icon.Pin}/>`}</span>`}
            ${bdFamilyLabel(data, item.family)}
            ${forName && html`<span className="bd-card-for" title=${"Found for " + forName}>for ${forName}</span>`}
          </span>
        </div>
        ${t.pol > 0 && html`<span className="bd-pol is-like" title="Liked"><${Icon.ThumbUp}/></span>`}
        ${t.pol < 0 && html`<span className="bd-pol is-dislike" title="Not my taste"><${Icon.ThumbDown}/></span>`}
      </div>
      ${bdPending(item) && item.summary && html`<div className="bd-card-why">${bdPlain(item.summary)}</div>`}
      ${tags.length > 0 && html`<div className="bd-card-tags">
        ${tags.map(g => html`<span key=${g.tag + g.scope} className=${"bd-tag pol-" + g.pol}>#${g.tag}</span>`)}
      </div>`}
      <div className="bd-card-actions" onClick=${(e) => e.stopPropagation()}>
        ${onAccept && html`<button className="bd-act" title=${item.button || "Add to catalog"} aria-label=${item.button || "Add to catalog"} onClick=${onAccept}><${Icon.Plus}/></button>`}
        <button className=${"bd-act" + (t.pol > 0 ? " is-on" : "")} title="Like" aria-label="Like" onClick=${() => onPol(1)}><${Icon.ThumbUp}/></button>
        <button className=${"bd-act" + (t.pol < 0 ? " is-on" : "")} title="Not my taste" aria-label="Not my taste" onClick=${() => onPol(-1)}><${Icon.ThumbDown}/></button>
        ${onRemove && html`<button className="bd-act" title="Remove - takes it off the board, not a dislike" aria-label="Remove" onClick=${onRemove}><${Icon.Trash}/></button>`}
      </div>
    </div>`;
}

/* First visit, nothing marked yet: twelve varied cards to say yes or no to. */
function BoardStarter({ items, onMark, onDone }) {
  const pick = useMemo(() => {
    const withImg = items.filter(it => it.images.length && it.images[0].thumb && it.source === "entry");
    const byFam = {};
    for (const it of withImg) (byFam[it.family] = byFam[it.family] || []).push(it);
    const out = [];
    const fams = Object.keys(byFam);
    for (let i = 0; out.length < 12 && i < 20; i++)
      for (const f of fams) { const it = byFam[f][(i * 7) % byFam[f].length]; if (it && out.length < 12 && !out.includes(it)) out.push(it); }
    return out;
  }, [items.length]);
  const [done, setDone] = useState(() => new Set());
  if (done.size >= pick.length) { setTimeout(onDone, 0); return null; }
  return html`
    <div className="bd-starter">
      <div className="bd-starter-head">
        <strong>Teach Woven your taste</strong>
        <span>Say yes or no to a few. The board, the Caretaker and later your builds lean on it.</span>
        <button className="newproj-close" title="Hide" aria-label="Hide" onClick=${onDone}><${Icon.Close}/></button>
      </div>
      <div className="bd-starter-row">
        ${pick.filter(it => !done.has(it.id)).map(it => html`
          <div key=${it.id} className="bd-starter-card">
            <img src=${bdThumb(it.images[0], 240)} alt=${it.title} loading="lazy"/>
            <span className="bd-starter-title">${it.title}</span>
            <div className="bd-starter-acts">
              <button className="bd-act" title="Like" aria-label="Like" onClick=${() => { onMark(it, 1); setDone(s => new Set(s).add(it.id)); }}><${Icon.ThumbUp}/></button>
              <button className="bd-act" title="Not my taste" aria-label="Not my taste" onClick=${() => { onMark(it, -1); setDone(s => new Set(s).add(it.id)); }}><${Icon.ThumbDown}/></button>
            </div>
          </div>`)}
      </div>
    </div>`;
}

/* Whose taste the board marks: the user's own, or one of their brands.
   `forLabel` reads "For me" / "For Bolt" (a card's detail on the Catalog). */
function BoardTastePicker({ tastes, taste, onPick, onChanged, forLabel }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return;
    const off = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false); };
    window.addEventListener("mousedown", off);
    return () => window.removeEventListener("mousedown", off);
  }, [open]);
  const cur = tastes.find(t => t.slug === taste) || tastes[0];
  const create = async () => {
    setOpen(false);
    const name = await uiPrompt("A brand keeps its own taste apart from yours. Projects that follow it lean on it first.",
      "", { title: "New brand", okLabel: "Create", placeholder: "Brand name" });
    if (!name || !name.trim()) return;
    try {
      const j = await boardPost("/__taste/brands", { op: "create", name: name.trim() });
      onChanged && onChanged();
      onPick(j.brand.slug);
    } catch (e) { uiAlert(e.message || String(e), { title: "Could not create the brand" }); }
  };
  return html`
    <div className="bd-taste" ref=${ref}>
      <button className=${"bd-taste-btn" + (taste !== BD_MINE ? " is-brand" : "")} onClick=${() => setOpen(o => !o)}
        title=${forLabel ? "Marks on this card go to " + (taste === BD_MINE ? "your own taste" : cur.name)
                         : "Taste - " + (taste === BD_MINE ? "yours" : cur.name)}
        aria-haspopup="menu" aria-expanded=${open}>
        <span className="bd-taste-name">${forLabel ? (taste === BD_MINE ? "For me" : "For " + cur.name)
                                                   : taste === BD_MINE ? "Mine" : cur.name}</span><${Icon.Chev}/>
      </button>
      ${open && html`
        <div className="popover bd-taste-menu" role="menu">
          ${tastes.map(t => html`
            <button key=${t.slug} className=${"popover-item" + (t.slug === taste ? " is-active" : "")} role="menuitemradio"
              aria-checked=${t.slug === taste} onClick=${() => { setOpen(false); onPick(t.slug); }}>
              <span className="popover-item-icon">${t.slug === taste ? html`<${Icon.Check}/>` : null}</span>
              <span className="bd-taste-item">${t.slug === BD_MINE ? "Mine" : t.name}</span>
              <span className="popover-item-meta">${t.marks || ""}</span>
            </button>`)}
          <div className="bd-menu-sep"></div>
          <button className="popover-item" onClick=${create}>
            <span className="popover-item-icon"><${Icon.Plus}/></span><span>New brand…</span></button>
        </div>`}
    </div>`;
}

/* My taste with a brand shown: what the brand is, who follows it, and its
   settings (name, description, design systems, delete). */
function BoardBrandHead({ brand, onChanged, onDeleted }) {
  const [menu, setMenu] = useState(false);
  const [dsList, setDsList] = useState(null);
  const ref = useRef(null);
  useEffect(() => {
    if (!menu) return;
    const off = (e) => { if (ref.current && !ref.current.contains(e.target)) { setMenu(false); setDsList(null); } };
    window.addEventListener("mousedown", off);
    return () => window.removeEventListener("mousedown", off);
  }, [menu]);
  const op = async (body, failTitle) => {
    try { const j = await boardPost("/__taste/brands", { slug: brand.slug, ...body }); onChanged && onChanged(); return j; }
    catch (e) { uiAlert(e.message || String(e), { title: failTitle }); return null; }
  };
  const rename = async () => {
    setMenu(false);
    const name = await uiPrompt("", brand.name, { title: "Rename brand", okLabel: "Rename" });
    if (name && name.trim() && name.trim() !== brand.name) op({ op: "rename", name: name.trim() }, "Could not rename");
  };
  const describe = async () => {
    setMenu(false);
    const d = await uiPrompt("Who the brand is, its voice and its no-gos. Builds read this first.", brand.description || "",
      { title: "Brand description", okLabel: "Save", multiline: true });
    if (d !== null && d !== undefined) op({ op: "describe", description: d }, "Could not save");
  };
  const remove = async () => {
    setMenu(false);
    const n = (brand.projects || []).length;
    if (!(await uiConfirm(`Delete ${brand.name}? Its marks move to the trash and can be restored.${n ? ` ${n === 1 ? "One project follows" : n + " projects follow"} it; they go back to your own taste.` : ""}`,
      { title: "Delete brand", okLabel: "Delete", danger: true }))) return;
    if (await op({ op: "delete" }, "Could not delete")) onDeleted && onDeleted();
  };
  const loadDs = async () => {
    try {
      const j = await fetch(apiUrl("/__global_ds")).then(r => r.json());
      const rows = (j.items || j.designSystems || j.list || []).map(d => ({ id: d.id, label: d.label || d.id }));
      setDsList(rows);
    } catch { setDsList([]); }
  };
  const linked = new Set((brand.designSystems || []).map(d => d.id));
  const toggleDs = (id) => {
    const next = new Set(linked);
    next.has(id) ? next.delete(id) : next.add(id);
    op({ op: "link-ds", designSystems: [...next] }, "Could not link the design system");
  };
  const users = brand.projects || [];
  return html`
    <div className="bd-brand-head">
      <div className="bd-brand-text">
        <strong>${brand.name}</strong>
        <span className="bd-brand-desc">${brand.description || "No description yet. Add who the brand is, so builds know it."}</span>
        <span className="bd-muted">${users.length ? `Followed by ${users.map(u => u.label).join(", ")}` : "No project follows it yet"}${
          (brand.designSystems || []).length ? ` · design system ${brand.designSystems.map(d => d.label).join(", ")}` : ""}</span>
      </div>
      <div className="bd-brand-tools" ref=${ref}>
        <button className="bd-btn" onClick=${() => { setMenu(m => !m); setDsList(null); }} aria-haspopup="menu">Edit <${Icon.Chev}/></button>
        ${menu && html`
          <div className="popover bd-brand-menu" role="menu">
            ${dsList === null ? html`
              <button className="popover-item" onClick=${rename}><span className="popover-item-icon"></span><span>Rename…</span></button>
              <button className="popover-item" onClick=${describe}><span className="popover-item-icon"></span><span>Description…</span></button>
              <button className="popover-item" onClick=${loadDs}><span className="popover-item-icon"></span><span>Design systems…</span></button>
              <div className="bd-menu-sep"></div>
              <button className="popover-item" onClick=${remove}><span className="popover-item-icon"><${Icon.Trash}/></span><span>Delete brand</span></button>`
            : dsList.length === 0 ? html`<div className="bd-muted bd-menu-note">No global design systems yet. Promote one from a project's design system to link it.</div>`
            : dsList.map(d => html`
              <button key=${d.id} className="popover-item" role="menuitemcheckbox" aria-checked=${linked.has(d.id)} onClick=${() => toggleDs(d.id)}>
                <span className="popover-item-icon">${linked.has(d.id) ? html`<${Icon.Check}/>` : null}</span><span>${d.label}</span>
              </button>`)}
          </div>`}
      </div>
    </div>`;
}

/* Suggestions with nothing waiting: what the Caretaker is doing, a way to
   start it, and (with no taste yet) the starter that tells it what to look
   for. */
function BoardSuggestEmpty({ starter, onCaretaker, onSchedule, onBrowse }) {
  const [st, setSt] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let alive = true;
    const load = () => fetch(apiUrl("/__caretaker")).then(r => (r.ok ? r.json() : null))
      .then(j => { if (alive && j) setSt(j); }).catch(() => {});
    load();
    const t = setInterval(load, 20000);
    window.addEventListener("th:caretaker-changed", load);
    return () => { alive = false; clearInterval(t); window.removeEventListener("th:caretaker-changed", load); };
  }, []);
  const muse = (st && st.jobs && st.jobs.muse) || {};
  const av = (st && st.availability && st.availability.muse) || { ok: true };
  const working = !!(st && (st.now || []).length);
  const findNow = async () => {
    setBusy(true);
    try {
      await boardPost("/__caretaker/run?job=muse", {});
      try { window.dispatchEvent(new Event("th:caretaker-changed")); } catch {}
    } catch (e) { await uiAlert(e.message || String(e), { title: "Could not start" }); }
    finally { setBusy(false); }
  };
  const when = (t) => new Date(t * 1000).toLocaleString([], { weekday: "long", hour: "numeric", minute: "2-digit" });
  const line = !st ? "" : !av.ok ? av.reason
    : working ? "It is looking now. What it finds shows here once it has checked it."
    : muse.nextRunAt ? `It looks again ${when(muse.nextRunAt)}.`
    : "It looks when you ask, or on a schedule.";
  return html`
    <div className="bd-empty-list">
      <div className="bd-suggest-empty">
        <strong>Nothing new from the Caretaker</strong>
        ${line && html`<span>${line}</span>`}
        <div className="bd-detail-actions">
          ${av.ok && !working && html`<button className="bd-btn bd-primary" disabled=${busy || !st} onClick=${findNow}>
            <${Icon.Spark}/> ${busy ? "Starting…" : "Find new references"}</button>`}
          <button className="bd-btn" onClick=${onCaretaker}>Ask Caretaker</button>
          ${!muse.nextRunAt && html`<button className="bd-btn" onClick=${onSchedule}>Set a schedule</button>`}
          <button className="bd-btn" onClick=${onBrowse}>Browse the catalog</button>
        </div>
      </div>
      ${starter}
    </div>`;
}

function BoardRemoved({ rows, onRestore }) {
  if (!rows.length) return html`<div className="ref-empty">Nothing removed.</div>`;
  return html`
    <div className="bd-removed">
      ${rows.map(r => html`
        <div key=${r.id} className="bd-removed-row">
          <span className="bd-removed-title">${r.title}</span>
          <span className="bd-removed-kind">${r.id.startsWith("e:") ? "Catalog entry" : r.id.startsWith("o:") ? "Your pin"
            : r.id.startsWith("g:") ? "Google Fonts" : r.id.startsWith("p:") ? "Caretaker find" : "Card"}</span>
          <button className="bd-btn" onClick=${() => onRestore([r.id])}>Restore</button>
        </div>`)}
    </div>`;
}

/* ── pin detail ────────────────────────────────────────────────────────── */

const BD_POL_CYCLE = { "0": 1, "1": -1, "-1": 0 };

function bdScopeOptions(data, family) {
  const fam = ((data && data.families) || []).find(f => f.key === family);
  const out = [];
  if (fam) out.push([fam.key, fam.label + " only"]);
  if (fam) out.push([fam.kind, fam.kind === "pattern" ? "All patterns" : "All vibes"]);
  out.push(["global", "Everywhere"]);
  return out;
}

function BoardPinDetail({ item, data, order, vocab, tastes, canPick, onTastesChanged, onNavigate, onClose, onSaved, onNotMyTaste, onRemove, onAccept, onPromote, onCaretaker, onFontsChanged, onSamplesChanged, onToast, onPartsKept }) {
  // Whose marks this detail shows and saves: the board's, or (on the Catalog)
  // a brand picked here; it holds while stepping through cards.
  const [forTaste, setForTaste] = useState(bdActiveTaste);
  const tasteLabel = forTaste !== BD_MINE ? ((tastes || []).find(t => t.slug === forTaste) || {}).name || forTaste : "";
  const [note, setNote] = useState(null);
  const [imgIdx, setImgIdx] = useState(0);
  // A find's samples open side by side; one opens large (with boxes) on click.
  const [single, setSingle] = useState(false);
  const [picks, setPicks] = useState({});           // sample key -> pick, ahead of the board's next load
  const [asking, setAsking] = useState(false);
  const [keeping, setKeeping] = useState(false);
  const [drawing, setDrawing] = useState(false);
  const [selRegion, setSelRegion] = useState(-1);
  const [tagInput, setTagInput] = useState("");
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const notesTimer = useRef(null);
  bdUseFontCss(item.font && item.font.cssUrl);

  useEffect(() => {
    let alive = true;
    setNote(null); setImgIdx(0); setSelRegion(-1); setDrawing(false); setTagInput(""); setSingle(false); setPicks({});
    fetch(apiUrl(`/__taste/pin?id=${encodeURIComponent(item.id)}&taste=${encodeURIComponent(forTaste)}`)).then(r => r.json()).then(j => {
      if (!alive) return;
      setNote(j.note || { id: item.id }); setNotes((j.note && j.note.notes) || "");
    }).catch(() => { if (alive) { setNote({ id: item.id }); setNotes(""); } });
    return () => { alive = false; };
  }, [item.id, forTaste]);

  const save = useCallback(async (patch) => {
    setSaving(true);
    try {
      const n = await bdSaveMarks(item, patch, forTaste);
      setNote(prev => ({ ...(prev || {}), ...n, backlinks: (prev && prev.backlinks) || [] }));
      onSaved(n, forTaste);
      return n;
    } catch (e) { await uiAlert(e.message || String(e), { title: "Could not save" }); return null; }
    finally { setSaving(false); }
  }, [item.id, forTaste]);

  // Keys: Esc closes, arrows step through the filtered board.
  useEffect(() => {
    const onKey = (e) => {
      const typing = e.target && e.target.closest && e.target.closest("input, textarea, select");
      if (e.key === "Escape" && !typing) { e.preventDefault(); onClose(); }
      if (typing) return;
      const i = order.indexOf(item.id);
      if (e.key === "ArrowRight" && i >= 0 && i < order.length - 1) onNavigate(order[i + 1]);
      if (e.key === "ArrowLeft" && i > 0) onNavigate(order[i - 1]);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [item.id, order]);

  const flushNotes = () => {
    clearTimeout(notesTimer.current);
    if (note && notes !== (note.notes || "")) save({ notes });
  };
  useEffect(() => () => clearTimeout(notesTimer.current), []);

  const ownTags = ((note && note.tags) || []);
  const allTags = (note && note.tagsAll) || ownTags;
  const regions = (note && note.regions) || [];
  const pol = note && "pol" in note ? (note.pol || 0) : forTaste === bdActiveTaste ? ((item.taste || {}).pol || 0) : 0;
  const scopes = bdScopeOptions(data, item.family);
  const defScope = item.family || "global";
  const img = item.images[imgIdx];
  const suggested = (note && note.suggested) || (item.taste && item.taste.suggested) || null;
  const haveTag = new Set(allTags.map(t => t.tag));
  const sugTags = [...new Set([...(item.labels || []), ...((suggested && suggested.tags) || [])])].filter(t => t && !haveTag.has(t)).slice(0, 10);

  const setTags = (tags) => save({ tags: tags.filter(t => !t.fromNotes) });
  const addTag = (raw) => {
    const s = String(raw || "").trim();
    if (!s) return;
    const p = s.startsWith("-") ? -1 : s.startsWith("+") ? 1 : 0;
    const name = s.replace(/^[+-]?#?/, "").trim().toLowerCase().replace(/\s+/g, "-");
    if (!name) return;
    const existing = ownTags.find(t => t.tag === name);
    if (existing) return setTags(ownTags.map(t => t.tag === name ? { ...t, pol: p || t.pol } : t));
    setTags([...ownTags, { tag: name, pol: p, scope: defScope }]);
    setTagInput("");
  };
  const fromNotesToOwn = (t, patch) => setTags([...ownTags, { tag: t.tag, pol: t.pol, scope: t.scope, ...patch }]);
  const cycleTag = (t) => t.fromNotes ? fromNotesToOwn(t, { pol: 1 })
    : setTags(ownTags.map(x => x.tag === t.tag && x.scope === t.scope ? { ...x, pol: BD_POL_CYCLE[String(x.pol || 0)] } : x));
  const scopeTag = (t, scope) => t.fromNotes ? fromNotesToOwn(t, { scope })
    : setTags(ownTags.map(x => x.tag === t.tag && x.scope === t.scope ? { ...x, scope } : x));
  const dropTag = (t) => setTags(ownTags.filter(x => !(x.tag === t.tag && x.scope === t.scope)));

  const setRegions = (rs) => save({ regions: rs });
  const famLabel = bdFamilyLabel(data, item.family);
  const isProposal = item.source === "proposal", isPending = bdPending(item), isOwn = item.source === "own";
  // A waiting find with several samples: keep or drop each, ask for more like the keepers.
  const pickOf = (im) => (im.key in picks ? picks[im.key] : im.pick || 0);
  const compare = isPending && item.images.length > 1;
  const kept = item.images.filter(im => pickOf(im) > 0).length;
  const dropped = item.images.filter(im => pickOf(im) < 0).length;
  const pickSample = async (im, pick) => {
    setPicks(p => ({ ...p, [im.key]: pick }));
    try { await boardPost(`/__caretaker/proposals/${item.id.slice(2)}/samples`, { sample: im.key, pick }); onSamplesChanged && onSamplesChanged(); }
    catch (e) { setPicks(p => { const n = { ...p }; delete n[im.key]; return n; }); uiAlert(e.message || String(e), { title: "Could not save" }); }
  };
  const askMore = async () => {
    setAsking(true);
    try {
      await boardPost(`/__caretaker/proposals/${item.id.slice(2)}/more`, {});
      onToast && onToast("Muse is finding more like your keepers");
      onSamplesChanged && onSamplesChanged();
    } catch (e) { uiAlert(e.message || String(e), { title: "Could not ask for more" }); }
    finally { setAsking(false); }
  };

  // Parts: the boxes marked yes or no. A find or a pin can be let go with
  // only those kept, each as a card of its own in this taste.
  const marked = regions.filter(r => r.pol && r.img);
  const canKeepParts = !!onPartsKept && (isProposal || isOwn) && !item.part;
  const keepParts = async () => {
    flushNotes();
    setKeeping(true);
    try {
      const parts = [];
      for (const r of marked.slice(0, 12)) {
        const im = item.images.find(x => x.src === r.img) || {};
        parts.push({ ...r, image: await bdCropPart(r.img, r.box), source: im.source || item.sourceUrl || "" });
      }
      const j = await boardPost("/__taste/parts", { id: item.id, title: item.title, family: item.family, taste: forTaste, parts, remove: true });
      onPartsKept(j);
    } catch (e) { await uiAlert(e.message || String(e), { title: "Could not keep the parts" }); }
    finally { setKeeping(false); }
  };

  return createPortal(html`
    <div className="fontprev-overlay" onClick=${(e) => { if (e.target === e.currentTarget) { flushNotes(); onClose(); } }}>
      <div className="fontprev-card bd-detail">
        <header className="fontprev-head">
          <div className="fontprev-titles">
            <h2>${item.title}</h2>
            <p>${famLabel}${isPending ? " · new from Caretaker" : isProposal ? " · from Caretaker, you turned it down" : item.part ? " · a part you kept from " + (item.part.title || "a reference") : isOwn ? " · your pin" : item.file ? " · catalog/" + item.file : ""}</p>
          </div>
          <div className="fontprev-tools">
            ${canPick && html`<${BoardTastePicker} tastes=${tastes} taste=${forTaste} forLabel
              onPick=${(t) => { flushNotes(); setForTaste(t); }} onChanged=${onTastesChanged}/>`}
            <button className=${"bd-act bd-act-lg" + (pol > 0 ? " is-on" : "")} title="Like" aria-label="Like"
              onClick=${() => save({ pol: pol > 0 ? 0 : 1 })}><${Icon.ThumbUp}/></button>
            <button className=${"bd-act bd-act-lg" + (pol < 0 ? " is-on" : "")} title="Not my taste" aria-label="Not my taste"
              onClick=${async () => {
                if (isPending && pol >= 0) { flushNotes(); await onNotMyTaste(); return; }
                save({ pol: pol < 0 ? 0 : -1 });
              }}><${Icon.ThumbDown}/></button>
            ${onRemove && html`<button className="bd-act bd-act-lg" title="Remove - takes it off the board, not a dislike" aria-label="Remove"
              onClick=${() => { flushNotes(); onRemove(); }}><${Icon.Trash}/></button>`}
            <button title="Close" type="button" className="newproj-close" onClick=${() => { flushNotes(); onClose(); }} aria-label="Close"><${Icon.Close}/></button>
          </div>
        </header>
        <div className="bd-detail-body">
          <div className="bd-detail-stage">
            ${compare && !single ? html`
              <div className="bd-samples-bar">
                <span className="bd-muted">${kept ? `${kept} kept` : "Keep the ones you like"}${dropped ? `, ${dropped} dropped` : ""}. Adding it keeps only your keepers. Open one to mark the parts you want or do not.</span>
                ${item.deliverable === "entry" && html`<button className="bd-btn" disabled=${!kept || asking || !!item.moreRun}
                  title=${kept ? "More like my keepers - Muse brings a few new samples that mix what you kept" : "More like my keepers - keep at least one first"}
                  onClick=${askMore}><${Icon.Spark}/> ${item.moreRun ? "Finding more…" : "More like my keepers"}</button>`}
              </div>
              <div className="bd-samples">
                ${item.images.map((im, i) => html`
                  <div key=${im.key || i} className=${"bd-sample" + (pickOf(im) > 0 ? " is-kept" : pickOf(im) < 0 ? " is-dropped" : "")}>
                    <button className="bd-sample-media" title=${im.reason || "Open large"} aria-label=${"Open sample " + (i + 1)}
                      onClick=${() => { setImgIdx(i); setSingle(true); setSelRegion(-1); setDrawing(false); }}>
                      ${im.type === "video" ? html`<${BoardVideo} m=${im}/>`
                        : im.thumb ? html`<img src=${bdThumb(im, 480)} alt="" loading="lazy"/>`
                        : html`<span className="bd-card-embed-name">${bdEmbedName(im)}</span>`}
                      ${im.type === "embed" && html`<span className="bd-card-play" aria-hidden="true"><${Icon.Play}/></span>`}
                      ${im.new && html`<span className="bd-sample-new">New</span>`}
                    </button>
                    <div className="bd-sample-foot">
                      <span className="bd-sample-what" title=${im.source || im.reason || ""}>${im.kind === "capture" ? (bdHost(im.source || "") || "Captured") : "Generated"}</span>
                      <button className=${"bd-act" + (pickOf(im) > 0 ? " is-on" : "")} title="Keep - accepting adds only the samples you keep" aria-label="Keep"
                        onClick=${() => pickSample(im, pickOf(im) > 0 ? 0 : 1)}><${Icon.ThumbUp}/></button>
                      <button className=${"bd-act" + (pickOf(im) < 0 ? " is-on" : "")} title="Drop" aria-label="Drop"
                        onClick=${() => pickSample(im, pickOf(im) < 0 ? 0 : -1)}><${Icon.ThumbDown}/></button>
                    </div>
                  </div>`)}
              </div>`
            : img && img.type === "video" ? html`
              <div className="bd-detail-player">
                <video key=${img.src} src=${apiUrl(img.src)} poster=${img.thumb ? bdThumb(img, 960) : undefined}
                  controls autoPlay muted loop playsInline/>
              </div>`
            : img && img.type === "embed" ? html`
              <div className=${"bd-detail-player is-embed" + (/platform\.twitter\.com/.test(img.embed) ? " is-tall" : "")}>
                <iframe key=${img.embed} src=${img.embed} title=${item.title} referrerPolicy="strict-origin-when-cross-origin"
                  allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowFullScreen=${true}></iframe>
              </div>`
            : img ? html`
              <${BoardRegionStage} img=${img} regions=${regions.filter(r => !r.img || r.img === img.src)}
                allRegions=${regions} drawing=${drawing} selected=${selRegion}
                onSelect=${setSelRegion}
                onChange=${(rs) => setRegions(rs)}
                onDrawn=${(box) => {
                  const r = { img: img.src, box, tag: "", pol: 1, scope: defScope, note: "" };   // a yes until flipped
                  const next = [...regions, r];
                  setRegions(next); setSelRegion(next.length - 1); setDrawing(false);
                }}/>`
            : item.font ? html`<div className="bd-detail-font" style=${{ fontFamily: `"${item.font.family}", var(--font-sans)` }}>
                <div className="bd-detail-font-big">Aa Gg Rr</div>
                <div>The quick brown fox jumps over the lazy dog</div>
                <div className="bd-detail-font-small">0123456789 · ${(item.font.weights || []).join(" ") || "one weight"}${item.font.hasItalic ? " · italics" : ""}</div>
              </div>`
            : html`<div className="bd-detail-text">${bdPlain(item.summary)}</div>`}
            ${!(compare && !single) && img && ((img.type || "image") === "image" || item.images.length > 1 || (img.source && img.source !== item.sourceUrl)) && html`<div className="bd-stage-tools">
              ${compare && html`<button className="bd-btn" onClick=${() => { setSingle(false); setDrawing(false); setSelRegion(-1); }}>All samples</button>`}
              ${(img.type || "image") === "image" && html`<button className=${"bd-btn" + (drawing ? " is-active" : "")} onClick=${() => { setDrawing(d => !d); setSelRegion(-1); }}>
                <${Icon.SquareTool}/> ${drawing ? "Drag on the image" : "Mark a part"}</button>`}
              ${item.images.length > 1 && item.images.map((im, i) => html`
                <button key=${im.src + "|" + (im.embed || "")} className=${"bd-stage-thumb" + (i === imgIdx ? " is-active" : "")}
                  onClick=${() => { setImgIdx(i); setSelRegion(-1); setDrawing(false); }}
                  title=${im.reason || (im.type === "video" ? "Video " : "Image ") + (i + 1)} aria-label=${(im.type === "video" ? "Video " : "Image ") + (i + 1)}>
                  ${im.thumb ? html`<img src=${bdThumb(im, 240)} alt=""/>` : html`<span className="bd-stage-thumb-blank"></span>`}
                  ${im.type && im.type !== "image" && html`<span className="bd-stage-thumb-play" aria-hidden="true"><${Icon.Play}/></span>`}
                </button>`)}
              ${img.source && img.source !== item.sourceUrl && html`<a className="bd-link bd-stage-source" href=${img.source} target="_blank" rel="noopener"
                title=${img.source}>From ${bdHost(img.source)} <${Icon.External}/></a>`}
            </div>`}
            ${selRegion >= 0 && regions[selRegion] && html`<${BoardRegionEditor} region=${regions[selRegion]} scopes=${scopes}
              onChange=${(r) => setRegions(regions.map((x, i) => i === selRegion ? r : x))}
              onDelete=${() => { setRegions(regions.filter((_, i) => i !== selRegion)); setSelRegion(-1); }}/>`}
          </div>
          <aside className="bd-detail-side">
            ${item.summary && (img || item.font) && html`<p className="bd-detail-summary">${bdPlain(item.summary)}</p>`}
            ${item.reason && html`<p className="bd-detail-reason">You turned it down: ${item.reason}</p>`}
            ${(item.source === "font" || item.source === "gfont") && html`<${BoardFontPanel} item=${item} onChanged=${onFontsChanged}/>`}
            ${(isPending || isOwn || (canKeepParts && marked.length > 0)) && html`<div className="bd-detail-actions">
              ${isPending && html`<button className="bd-btn bd-primary" onClick=${onAccept}>${item.button || "Add to catalog"}${compare && kept ? ` with ${kept} sample${kept === 1 ? "" : "s"}` : ""}</button>`}
              ${canKeepParts && (isPending || marked.length > 0) && html`<button className="bd-btn" disabled=${!marked.length || keeping || saving}
                title=${marked.length ? "Keep the parts only - each marked part joins your taste as its own card, the rest is removed"
                  : "Keep the parts only - mark a part of a picture first"}
                onClick=${keepParts}><${Icon.Crop}/> ${keeping ? "Keeping…" : marked.length ? `Keep ${marked.length} part${marked.length === 1 ? "" : "s"} only` : "Keep parts only"}</button>`}
              ${isOwn && !item.proposal && html`<button className="bd-btn bd-primary" onClick=${onPromote}
                title="Caretaker drafts a catalog entry from this pin, its tags and notes">Add to catalog</button>`}
              ${isOwn && item.proposal && html`<span className="bd-muted">Caretaker is drafting an entry from this pin</span>`}
              ${item.sourceUrl && html`<a className="bd-link" href=${item.sourceUrl} target="_blank" rel="noopener">Source <${Icon.External}/></a>`}
            </div>`}

            <div className="bd-side-sec">
              <div className="bd-side-head">Tags${tasteLabel ? html` <span className="bd-muted">for ${tasteLabel}</span>` : null} ${saving && html`<span className="bd-muted">saving…</span>`}</div>
              ${allTags.length === 0 && html`<div className="bd-muted">No tags yet. Click a tag to cycle like, not my taste, neutral.</div>`}
              ${allTags.map(t => html`
                <div key=${t.tag + "|" + t.scope} className="bd-tagrow">
                  <button className=${"bd-tagpol pol-" + (t.pol || 0)} onClick=${() => cycleTag(t)}
                    title=${t.pol > 0 ? "Liked - click for not my taste" : t.pol < 0 ? "Not my taste - click for neutral" : "Neutral - click to like"}>
                    ${t.pol > 0 ? html`<${Icon.ThumbUp}/>` : t.pol < 0 ? html`<${Icon.ThumbDown}/>` : html`<span className="bd-dot"></span>`}
                    <span>#${t.tag}</span>
                  </button>
                  <select className="bd-scope" value=${t.scope} onChange=${(e) => scopeTag(t, e.target.value)} aria-label="Where this holds">
                    ${scopes.concat(scopes.some(s => s[0] === t.scope) ? [] : [[t.scope, t.scope]]).map(([v, l]) => html`<option key=${v} value=${v}>${l}</option>`)}
                  </select>
                  ${!t.fromNotes && html`<button className="bd-act" title="Remove tag" aria-label="Remove tag" onClick=${() => dropTag(t)}><${Icon.X}/></button>`}
                </div>`)}
              <input className="bd-taginput" placeholder="Add a tag (start with - for a no)" value=${tagInput}
                onInput=${(e) => setTagInput(e.target.value)} name="th-board-tag" autoComplete="off" spellCheck=${false}
                onKeyDown=${(e) => { if (e.key === "Enter") { e.preventDefault(); addTag(tagInput); } }}/>
              ${sugTags.length > 0 && html`<div className="bd-sugs">
                <span className="bd-muted">${suggested ? "Caretaker suggests" : "From the catalog"}</span>
                ${sugTags.map(s => html`<button key=${s} className="bd-sug" onClick=${() => addTag(s)}>+ #${s}</button>`)}
              </div>`}
              ${suggested && suggested.note && html`<div className="bd-muted bd-sug-note">${suggested.note}</div>`}
            </div>

            <div className="bd-side-sec">
              <div className="bd-side-head">Notes</div>
              <${BoardNotes} value=${notes} items=${data.items} tags=${vocab}
                onChange=${(v) => { setNotes(v); clearTimeout(notesTimer.current); notesTimer.current = setTimeout(() => save({ notes: v }), 900); }}
                onBlur=${flushNotes}/>
              ${note && (note.links || []).length > 0 && html`<div className="bd-links"><span className="bd-muted">Links</span>
                ${note.links.map(l => { const t = data.items.find(x => x.id === l || x.id.slice(2) === l || x.title.toLowerCase() === l.toLowerCase());
                  return html`<button key=${l} className="bd-linkbtn" disabled=${!t} onClick=${() => t && onNavigate(t.id)}>${t ? t.title : l}</button>`; })}
              </div>`}
              ${note && (note.backlinks || []).length > 0 && html`<div className="bd-links"><span className="bd-muted">Linked from</span>
                ${note.backlinks.map(b => html`<button key=${b.id} className="bd-linkbtn" onClick=${() => onNavigate(b.id)}>${b.title}</button>`)}
              </div>`}
            </div>

            <div className="bd-side-sec bd-side-foot">
              <button className="bd-btn" onClick=${() => { flushNotes(); onCaretaker && onCaretaker(item); }}>
                <${Icon.Spark}/> Ask Caretaker about this</button>
            </div>
          </aside>
        </div>
      </div>
    </div>`, document.body);
}

const BD_FONT_ROLES = ["display", "text", "mono"];
const BD_FONT_CATS = ["sans", "serif", "mono", "condensed", "serif-condensed", "script"];

/* A font card's own facts and controls: a Google Fonts family can be added;
   an installed one keeps its library fields (roles, class, note) and opens
   the design-system preview. */
function BoardFontPanel({ item, onChanged }) {
  const [about, setAbout] = useState(null);
  const [lib, setLib] = useState(null);          // /__fonts rows, for the installed family and preview
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState(false);
  const [noteText, setNoteText] = useState("");
  const slug = item.source === "font" ? item.id.slice(2) : "";
  useEffect(() => {
    let alive = true;
    setAbout(null);
    if (item.source === "gfont") {
      fetch(apiUrl(`/__gfonts/about?family=${encodeURIComponent(item.title)}`)).then(r => r.json())
        .then(j => { if (alive) setAbout(j); }).catch(() => { if (alive) setAbout({ text: "" }); });
    } else {
      fetch(apiUrl("/__fonts?scope=global")).then(r => r.json())
        .then(j => { if (!alive) return; setLib(j.items || []); const me = (j.items || []).find(x => x.slug === slug); setNoteText((me && me.note) || ""); })
        .catch(() => {});
    }
    return () => { alive = false; };
  }, [item.id]);
  const me = lib && lib.find(x => x.slug === slug);
  const saveFont = async (patch) => {
    try {
      const r = await fetch(apiUrl(`/__font_note?scope=global&slug=${encodeURIComponent(slug)}`), {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(patch) });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.error || `HTTP ${r.status}`);
      setLib(l => l && l.map(x => x.slug === slug ? { ...x, ...patch } : x));
      onChanged && onChanged();
    } catch (e) { uiAlert(e.message || String(e), { title: "Could not save the font" }); }
  };
  const install = async () => {
    setBusy(true);
    try {
      const r = await fetch(apiUrl("/__gfonts/install"), { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ family: item.title }) });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.error || `HTTP ${r.status}`);
      onChanged && onChanged(j.already ? `${item.title} is already in your fonts` : `Added ${item.title} to your fonts`);
    } catch (e) { uiAlert(e.message || String(e), { title: "Could not add the font" }); }
    finally { setBusy(false); }
  };
  const gf = item.gf;
  const roles = (me && me.roles) || [];
  return html`
    <div className="bd-side-sec bd-font-panel">
      ${gf && html`
        ${gf.category && html`<div className="bd-font-facts">${[gf.category, (gf.designers || []).join(", "), gf.dateAdded && "added " + gf.dateAdded,
          (gf.axes || []).length ? (gf.axes.map(a => a.tag).join(" ") + " axes") : `${(gf.weights || []).length} weights`].filter(Boolean).join(" · ")}</div>`}
        <div className="bd-detail-actions bd-font-actions">
          <button className="bd-btn bd-primary" disabled=${busy} onClick=${install}>${busy ? "Adding…" : "Add to my fonts"}</button>
          <a className="bd-link" href=${"https://fonts.google.com/specimen/" + encodeURIComponent(item.title).replace(/%20/g, "+")} target="_blank" rel="noopener">Google Fonts <${Icon.External}/></a>
        </div>
        ${about === null ? html`<div className="bd-muted">Loading the description…</div>`
          : about.text ? html`<p className="bd-font-about">${about.text}</p>` : null}
        ${about && about.licence && html`<div className="bd-muted">${about.licence}</div>`}`}
      ${item.source === "font" && html`
        <div className="bd-side-head">In your fonts</div>
        <div className="bd-font-row">
          <span className="bd-muted">Use for</span>
          ${BD_FONT_ROLES.map(r => html`<button key=${r} className=${"bd-btn" + (roles.includes(r) ? " is-active" : "")}
            onClick=${() => saveFont({ roles: roles.includes(r) ? roles.filter(x => x !== r) : [...roles, r] })}>${r}</button>`)}
        </div>
        <div className="bd-font-row">
          <span className="bd-muted">Class</span>
          <select className="bd-scope" value=${(me && me.cat) || ""} onChange=${(e) => saveFont({ cat: e.target.value })} aria-label="Letterform class">
            <option value="">Not set</option>
            ${BD_FONT_CATS.map(c => html`<option key=${c} value=${c}>${c}</option>`)}
          </select>
        </div>
        <textarea className="bd-notes-text" rows="3" value=${noteText} placeholder="How it reads (agents read this when they pick type)"
          onInput=${(e) => setNoteText(e.target.value)} onBlur=${() => { if (me && noteText !== (me.note || "")) saveFont({ note: noteText }); }}></textarea>
        <div><button className="bd-btn" disabled=${!me} onClick=${() => setPreview(true)}>Preview in a design system</button></div>
        ${preview && me && html`<${DsFontPreviewModal} font=${me} library=${lib} onClose=${() => setPreview(false)}/>`}`}
    </div>`;
}

/* Boxes on parts of an image: draw, move, resize. Positions are fractions of
   the image (x, y, w, h), so they survive any display size. */
function BoardRegionStage({ img, regions, allRegions, drawing, selected, onSelect, onChange, onDrawn }) {
  const frameRef = useRef(null);
  const [temp, setTemp] = useState(null);
  const [live, setLive] = useState(null);   // {i, box} while moving or resizing
  const norm = (e, rect) => [Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width)),
                             Math.min(1, Math.max(0, (e.clientY - rect.top) / rect.height))];

  const startDraw = (e) => {
    if (!drawing) { onSelect(-1); return; }
    e.preventDefault();
    const rect = frameRef.current.getBoundingClientRect();
    const [x0, y0] = norm(e, rect);
    let box = [x0, y0, 0, 0];
    const move = (ev) => {
      const [x1, y1] = norm(ev, rect);
      box = [Math.min(x0, x1), Math.min(y0, y1), Math.abs(x1 - x0), Math.abs(y1 - y0)];
      setTemp(box);
    };
    const up = () => {
      window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up);
      setTemp(null);
      if (box[2] > 0.01 && box[3] > 0.01) onDrawn(box.map(v => Math.round(v * 10000) / 10000));
    };
    window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
  };

  const startEdit = (e, i, mode) => {
    e.preventDefault(); e.stopPropagation();
    onSelect(allRegions.indexOf(regions[i]));
    const rect = frameRef.current.getBoundingClientRect();
    const [sx, sy] = norm(e, rect);
    const b0 = regions[i].box;
    let box = b0;
    const move = (ev) => {
      const [x, y] = norm(ev, rect);
      const dx = x - sx, dy = y - sy;
      box = mode === "move"
        ? [Math.min(1 - b0[2], Math.max(0, b0[0] + dx)), Math.min(1 - b0[3], Math.max(0, b0[1] + dy)), b0[2], b0[3]]
        : [b0[0], b0[1], Math.max(0.02, Math.min(1 - b0[0], b0[2] + dx)), Math.max(0.02, Math.min(1 - b0[1], b0[3] + dy))];
      setLive({ i, box });
    };
    const up = () => {
      window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up);
      setLive(null);
      if (box !== b0) {
        const gi = allRegions.indexOf(regions[i]);
        onChange(allRegions.map((r, k) => k === gi ? { ...r, box: box.map(v => Math.round(v * 10000) / 10000) } : r));
      }
    };
    window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
  };

  const pct = (b) => ({ left: b[0] * 100 + "%", top: b[1] * 100 + "%", width: b[2] * 100 + "%", height: b[3] * 100 + "%" });
  return html`
    <div className=${"bd-stage" + (drawing ? " is-drawing" : "")}>
      <div className="bd-stage-frame" ref=${frameRef} onPointerDown=${startDraw}>
        <img src=${apiUrl(img.src)} alt="" draggable=${false}/>
        ${regions.map((r, i) => {
          const box = live && live.i === i ? live.box : r.box;
          const gi = allRegions.indexOf(r);
          return html`
            <div key=${i} className=${"bd-region pol-" + (r.pol || 0) + (gi === selected ? " is-selected" : "")} style=${pct(box)}
              onPointerDown=${(e) => startEdit(e, i, "move")}>
              ${(r.tag || r.pol !== 0) && html`<span className="bd-region-tag">${r.pol > 0 ? "+" : r.pol < 0 ? "-" : ""}${r.tag ? "#" + r.tag : ""}</span>`}
              <span className="bd-region-handle" onPointerDown=${(e) => startEdit(e, i, "resize")}></span>
            </div>`;
        })}
        ${temp && html`<div className="bd-region is-temp" style=${pct(temp)}></div>`}
      </div>
    </div>`;
}

function BoardRegionEditor({ region, scopes, onChange, onDelete }) {
  const [tag, setTag] = useState(region.tag || "");
  const [noteText, setNoteText] = useState(region.note || "");
  useEffect(() => { setTag(region.tag || ""); setNoteText(region.note || ""); }, [region.box.join(",")]);
  const commit = (patch) => onChange({ ...region, tag, note: noteText, ...patch });
  return html`
    <div className="bd-region-editor">
      <button className=${"bd-act" + (region.pol > 0 ? " is-on" : "")} title="Like this part" aria-label="Like this part"
        onClick=${() => commit({ pol: region.pol > 0 ? 0 : 1 })}><${Icon.ThumbUp}/></button>
      <button className=${"bd-act" + (region.pol < 0 ? " is-on" : "")} title="Not my taste - this part" aria-label="Not my taste - this part"
        onClick=${() => commit({ pol: region.pol < 0 ? 0 : -1 })}><${Icon.ThumbDown}/></button>
      <input className="bd-taginput" placeholder="Tag this part" value=${tag} name="th-board-region-tag" autoComplete="off"
        onInput=${(e) => setTag(e.target.value)} onBlur=${() => commit({})}
        onKeyDown=${(e) => { if (e.key === "Enter") { e.preventDefault(); commit({}); } }}/>
      <input className="bd-taginput" placeholder="Why (optional)" value=${noteText} name="th-board-region-note" autoComplete="off"
        onInput=${(e) => setNoteText(e.target.value)} onBlur=${() => commit({})}/>
      <select className="bd-scope" value=${region.scope} onChange=${(e) => commit({ scope: e.target.value })} aria-label="Where this holds">
        ${scopes.map(([v, l]) => html`<option key=${v} value=${v}>${l}</option>`)}
      </select>
      <button className="bd-act" title="Delete this mark" aria-label="Delete this mark" onClick=${onDelete}><${Icon.Trash}/></button>
    </div>`;
}

/* Notes with #tag and [[link]] completion, as in a linked notebook. */
function BoardNotes({ value, items, tags, onChange, onBlur }) {
  const ref = useRef(null);
  const caretRef = useRef(null);          // where the caret goes once a completion is in
  const [sug, setSug] = useState(null);   // {kind, start, list}
  // Before the next key lands, so fast typing continues after the completion.
  useLayoutEffect(() => {
    if (caretRef.current == null || !ref.current) return;
    const pos = caretRef.current; caretRef.current = null;
    ref.current.focus(); ref.current.setSelectionRange(pos, pos);
  }, [value]);
  const look = (text, caret) => {
    const before = text.slice(0, caret);
    let m = before.match(/\[\[([^\]\n]{0,40})$/);
    if (m) {
      const q = m[1].toLowerCase();
      const list = items.filter(it => it.title.toLowerCase().includes(q) || it.id.slice(2).includes(q)).slice(0, 8)
        .map(it => ({ label: it.title, insert: it.source === "entry" ? it.id.slice(2) : it.title }));
      return list.length ? { kind: "link", start: caret - m[1].length, list } : null;
    }
    m = before.match(/(^|\s)#([\w/-]{0,30})$/);
    if (m) {
      const q = m[2].toLowerCase();
      const list = tags.map(t => t.tag).filter(t => t.startsWith(q) && t !== q).slice(0, 8).map(t => ({ label: "#" + t, insert: t }));
      return list.length ? { kind: "tag", start: caret - m[2].length, list } : null;
    }
    return null;
  };
  const pickSug = (s) => {
    const el = ref.current;
    const caret = el.selectionStart;
    const tail = sug.kind === "link" ? "]] " : " ";
    const next = value.slice(0, sug.start) + s.insert + tail + value.slice(caret);
    caretRef.current = sug.start + s.insert.length + tail.length;
    onChange(next);
    setSug(null);
  };
  return html`
    <div className="bd-notes">
      <textarea ref=${ref} className="bd-notes-text" value=${value} rows="6" name="th-board-notes"
        placeholder="What you like or not about it. #tags and [[links]] work here."
        onInput=${(e) => { onChange(e.target.value); setSug(look(e.target.value, e.target.selectionStart)); }}
        onKeyDown=${(e) => { if (sug && (e.key === "Tab" || e.key === "Enter")) { e.preventDefault(); pickSug(sug.list[0]); } else if (e.key === "Escape" && sug) { e.stopPropagation(); setSug(null); } }}
        onBlur=${() => { setTimeout(() => setSug(null), 150); onBlur(); }}></textarea>
      ${sug && html`<div className="bd-notes-sug">
        ${sug.list.map(s => html`<button key=${s.insert} onMouseDown=${(e) => { e.preventDefault(); pickSug(s); }}>${s.label}</button>`)}
      </div>`}
    </div>`;
}

/* Slide the Caretaker's chat in, optionally about one card (its title and id
   are typed into the message box). */
function boardOpenCaretaker(item) {
  caretakerFocusChat({ composer: true, draft: item ? `About "${item.title}" (${item.id}): ` : "" });
}

/* ── taste map ─────────────────────────────────────────────────────────────
   Every card placed by what its picture looks like (CLIP image embeddings,
   computed in the browser, kept by the daemon so each picture is embedded
   once) and by your tags (pick two tags as the ends of an axis). Coloured by
   your marks. Lasso a group to name it as a region; regions reach the
   Caretaker and your builds through the taste digest. */

const BD_CLIP_MODEL = "Xenova/clip-vit-base-patch32";
const BD_TF_URL = "https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.7.6";

function bdClipWorkerSrc() {
  return `
import { AutoProcessor, AutoTokenizer, CLIPVisionModelWithProjection, CLIPTextModelWithProjection, RawImage } from "${BD_TF_URL}";
let vis, proc, tok, txt;
const norm = (a) => { let s = 0; for (const v of a) s += v * v; s = Math.sqrt(s) || 1; return Float32Array.from(a, v => v / s); };
self.onmessage = async (e) => {
  const m = e.data;
  try {
    if (m.type === "images") {
      if (!vis) {
        proc = await AutoProcessor.from_pretrained("${BD_CLIP_MODEL}");
        vis = await CLIPVisionModelWithProjection.from_pretrained("${BD_CLIP_MODEL}",
          { dtype: "q8", progress_callback: (p) => self.postMessage({ type: "progress", p }) });
      }
      for (const it of m.items) {
        try {
          const img = it.url ? await RawImage.fromURL(it.url) : new RawImage(new Uint8ClampedArray(it.rgba), it.w, it.h, 4);
          const { image_embeds } = await vis(await proc(img));
          self.postMessage({ type: "vec", key: it.key, vec: norm(image_embeds.data) });
        } catch (err) { self.postMessage({ type: "vec", key: it.key, error: String((err && err.message) || err) }); }
      }
      self.postMessage({ type: "done" });
    } else if (m.type === "texts") {
      if (!txt) {
        tok = await AutoTokenizer.from_pretrained("${BD_CLIP_MODEL}");
        txt = await CLIPTextModelWithProjection.from_pretrained("${BD_CLIP_MODEL}", { dtype: "q8" });
      }
      const { text_embeds } = await txt(tok(m.texts, { padding: true, truncation: true }));
      const d = text_embeds.dims[1];
      const vecs = m.texts.map((_, i) => norm(text_embeds.data.slice(i * d, (i + 1) * d)));
      self.postMessage({ type: "texts", id: m.id, vecs });
    }
  } catch (err) { self.postMessage({ type: "error", id: m.id, error: String((err && err.message) || err) }); }
};`;
}

function bdB64(vec) {
  const b = new Uint8Array(Float32Array.from(vec).buffer);
  let s = ""; for (let i = 0; i < b.length; i++) s += String.fromCharCode(b[i]);
  return btoa(s);
}
function bdUnB64(s) {
  const bin = atob(s); const b = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) b[i] = bin.charCodeAt(i);
  return new Float32Array(b.buffer);
}

/* The embedding key of a card: its first picture (the thumbnail URL carries
   the file's mtime) or, for a font, the family. */
function bdEmbedKey(it) {
  if (it.images && it.images[0] && it.images[0].thumb) return it.images[0].thumb;
  if (it.font) return "font:" + it.font.family;
  return "";
}

/* A font has no picture: draw a specimen (also kept for the Caretaker's checks). */
async function bdSpecimen(it) {
  const fam = it.font.family;
  try { await document.fonts.load(`64px "${fam}"`); } catch {}
  const c = document.createElement("canvas"); c.width = 224; c.height = 224;
  const g = c.getContext("2d");
  g.fillStyle = "#fff"; g.fillRect(0, 0, 224, 224); g.fillStyle = "#111";
  g.font = `96px "${fam}", sans-serif`; g.fillText("Aa", 16, 112);
  g.font = `30px "${fam}", sans-serif`; g.fillText("Rag Tg 0", 16, 176);
  try { boardPost("/__taste/specimen", { slug: it.id.replace(/[^a-z0-9]+/gi, "-").toLowerCase(), image: c.toDataURL("image/png") }); } catch {}
  return { rgba: Array.from(g.getImageData(0, 0, 224, 224).data), w: 224, h: 224 };
}

/* Embeddings: what the daemon kept, plus a CLIP worker for the rest. Tests
   set window.__bdEmbed = {images(items) -> {key: vec}, texts(list) -> [vec]}. */
function useBoardEmbeddings() {
  const [vecs, setVecs] = useState(() => new Map());
  const [status, setStatus] = useState({ state: "idle", text: "" });
  const workerRef = useRef(null);
  const textWait = useRef(new Map());
  useEffect(() => {
    fetch(apiUrl(`/__taste/embeddings?model=${encodeURIComponent(BD_CLIP_MODEL)}`)).then(r => r.json()).then(j => {
      const m = new Map();
      for (const [k, v] of Object.entries(j.vectors || {})) m.set(k, bdUnB64(v));
      setVecs(m);
    }).catch(() => {});
    return () => { if (workerRef.current) workerRef.current.terminate(); };
  }, []);
  const worker = () => {
    if (workerRef.current) return workerRef.current;
    const w = new Worker(URL.createObjectURL(new Blob([bdClipWorkerSrc()], { type: "text/javascript" })), { type: "module" });
    workerRef.current = w;
    return w;
  };
  const embedImages = useCallback(async (items) => {
    const todo = items.filter(it => bdEmbedKey(it) && !vecs.has(bdEmbedKey(it)));
    if (!todo.length) return;
    const fresh = {};
    const keep = (k, v) => { fresh[k] = v; setVecs(m => { const n = new Map(m); n.set(k, v); return n; }); };
    const flush = async () => {
      const batch = Object.entries(fresh).splice(0, 1000);
      if (!batch.length) return;
      for (const [k] of batch) delete fresh[k];
      try { await boardPost("/__taste/embeddings", { model: BD_CLIP_MODEL, vectors: Object.fromEntries(batch.map(([k, v]) => [k, bdB64(v)])) }); } catch {}
    };
    if (window.__bdEmbed) {
      const got = await window.__bdEmbed.images(todo);
      for (const [k, v] of Object.entries(got)) keep(k, Float32Array.from(v));
      await flush();
      setStatus({ state: "ready", text: "" });
      return;
    }
    setStatus({ state: "loading", text: "Loading the image model (about 90 MB, once)…" });
    const payload = [];
    for (const it of todo) {
      if (it.images && it.images[0] && it.images[0].thumb) payload.push({ key: bdEmbedKey(it), url: new URL(apiUrl(`${it.images[0].thumb}&w=240`), location.href).href });
      else if (it.font) payload.push({ key: bdEmbedKey(it), ...(await bdSpecimen(it)) });
    }
    let done = 0, failed = 0;
    await new Promise((resolve) => {
      const w = worker();
      w.onmessage = async (e) => {
        const m = e.data;
        if (m.type === "progress" && m.p && m.p.status === "progress" && /vision/.test(m.p.file || ""))
          setStatus({ state: "loading", text: `Loading the image model… ${Math.round(m.p.progress || 0)}%` });
        if (m.type === "vec") {
          done++;
          if (m.vec) keep(m.key, m.vec); else failed++;
          setStatus({ state: "embedding", text: `Reading pictures… ${done} of ${payload.length}` });
          if (done % 50 === 0) flush();
        }
        if (m.type === "texts" || (m.type === "error" && m.id)) {
          const r = textWait.current.get(m.id); textWait.current.delete(m.id);
          if (r) r(m.vecs || null);
        }
        if (m.type === "done") resolve();
        if (m.type === "error" && !m.id) { setStatus({ state: "error", text: m.error }); resolve(); }
      };
      w.postMessage({ type: "images", items: payload });
    });
    await flush();
    setStatus(s => s.state === "error" ? s : { state: "ready", text: failed ? `${failed} pictures could not be read` : "" });
  }, [vecs]);
  const embedTexts = useCallback(async (texts) => {
    if (window.__bdEmbed) return window.__bdEmbed.texts(texts).map(v => Float32Array.from(v));
    const id = Math.random().toString(36).slice(2);
    const w = worker();
    const prev = w.onmessage;
    return new Promise((resolve) => {
      textWait.current.set(id, resolve);
      if (!prev) w.onmessage = (e) => { const m = e.data; const r = textWait.current.get(m.id); if (r) { textWait.current.delete(m.id); r(m.vecs || null); } };
      w.postMessage({ type: "texts", id, texts });
    });
  }, []);
  return { vecs, status, embedImages, embedTexts };
}

/* Top two principal directions of the vectors (power iteration). */
function bdPca(rows) {
  const n = rows.length, d = rows[0].length;
  const mean = new Float32Array(d);
  for (const r of rows) for (let i = 0; i < d; i++) mean[i] += r[i] / n;
  const X = rows.map(r => Float32Array.from(r, (v, i) => v - mean[i]));
  const comps = [];
  for (let c = 0; c < 2; c++) {
    let v = Float32Array.from({ length: d }, (_, i) => Math.sin(i * 12.9898 + c * 78.233));
    for (let it = 0; it < 40; it++) {
      const w = new Float32Array(d);
      for (const x of X) { let s = 0; for (let i = 0; i < d; i++) s += x[i] * v[i]; for (let i = 0; i < d; i++) w[i] += s * x[i]; }
      for (const p of comps) { let s = 0; for (let i = 0; i < d; i++) s += w[i] * p[i]; for (let i = 0; i < d; i++) w[i] -= s * p[i]; }
      let nn = 0; for (let i = 0; i < d; i++) nn += w[i] * w[i]; nn = Math.sqrt(nn) || 1;
      v = Float32Array.from(w, x => x / nn);
    }
    comps.push(v);
  }
  return X.map(x => comps.map(p => { let s = 0; for (let i = 0; i < d; i++) s += x[i] * p[i]; return s; }));
}

function bdSpread(vals) {
  const s = vals.filter(v => v != null).slice().sort((a, b) => a - b);
  if (!s.length) return vals.map(() => 0);
  const lo = s[Math.floor(s.length * 0.02)], hi = s[Math.ceil(s.length * 0.98) - 1];
  const span = (hi - lo) || 1;
  return vals.map(v => v == null ? null : Math.max(-1, Math.min(1, ((v - lo) / span) * 2 - 1)));
}

function bdHash(s) { let h = 2166136261; for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619); return ((h >>> 0) % 1000) / 1000; }

function bdInPoly(x, y, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

function bdHull(pts) {
  if (pts.length < 3) return pts;
  const p = pts.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const lo = [], up = [];
  for (const q of p) { while (lo.length >= 2 && cross(lo[lo.length - 2], lo[lo.length - 1], q) <= 0) lo.pop(); lo.push(q); }
  for (const q of p.slice().reverse()) { while (up.length >= 2 && cross(up[up.length - 2], up[up.length - 1], q) <= 0) up.pop(); up.push(q); }
  return lo.slice(0, -1).concat(up.slice(0, -1));
}

const BD_FONT_AXES = [["thickness", "Font weight"], ["width", "Font width"], ["slant", "Font slant"]];

function BoardMap({ items, data, vocab, onOpen, onChanged }) {
  const { vecs, status, embedImages, embedTexts } = useBoardEmbeddings();
  const [ax, setAx] = useState({ x: "look1", y: "look2", xa: "", xb: "", ya: "", yb: "" });
  const [poles, setPoles] = useState({});             // tag -> text vector
  const [hover, setHover] = useState(null);           // {it, x, y}
  const [lasso, setLasso] = useState(null);
  const [focusRegion, setFocusRegion] = useState("");
  const svgRef = useRef(null);
  const W = 1000, H = 640, PAD = 34;
  const myTags = vocab.filter(t => t.mine).map(t => t.tag);
  const hasLook = items.some(it => vecs.has(bdEmbedKey(it)));
  const missing = items.filter(it => bdEmbedKey(it) && !vecs.has(bdEmbedKey(it))).length;
  const hasFontMetrics = items.some(it => it.gf && it.gf.metrics);

  // Text vectors for the tag poles in use.
  useEffect(() => {
    const want = [ax.x === "tags" && ax.xa, ax.x === "tags" && ax.xb, ax.y === "tags" && ax.ya, ax.y === "tags" && ax.yb]
      .filter(t => t && !poles[t]);
    if (!want.length || !hasLook) return;
    let alive = true;
    embedTexts(want.map(t => `a design with a ${t.replace(/[-_/]+/g, " ")} look`)).then(v => {
      if (!alive || !v) return;
      setPoles(p => { const n = { ...p }; want.forEach((t, i) => { n[t] = v[i]; }); return n; });
    });
    return () => { alive = false; };
  }, [ax, hasLook]);

  const pts = useMemo(() => {
    const withVec = items.filter(it => vecs.has(bdEmbedKey(it)));
    const pca = withVec.length >= 3 && (ax.x.startsWith("look") || ax.y.startsWith("look")) ? bdPca(withVec.map(it => vecs.get(bdEmbedKey(it)))) : [];
    const pcaOf = new Map(withVec.map((it, i) => [it.id, pca[i]]));
    const tagged = (it, t) => bdTags(it).some(g => g.tag === t && g.pol >= 0) || (it.labels || []).includes(t);
    const axis = (mode, a, b, it, which) => {
      if (mode === "look1" || mode === "look2") { const p = pcaOf.get(it.id); return p ? p[mode === "look1" ? 0 : 1] : null; }
      if (mode === "tags") {
        if (a && tagged(it, a) && !(b && tagged(it, b))) return 1.2;
        if (b && tagged(it, b) && !(a && tagged(it, a))) return -1.2;
        const v = vecs.get(bdEmbedKey(it));
        if (v && poles[a]) {
          const pa = poles[a], pb = b && poles[b];
          let s = 0; for (let i = 0; i < v.length; i++) s += v[i] * (pa[i] - (pb ? pb[i] : 0));
          return s;
        }
        return 0;   // no picture reading yet: untagged cards wait in the middle
      }
      const m = it.gf && it.gf.metrics; return m && m[mode] != null ? m[mode] : null;
    };
    const xs = items.map(it => axis(ax.x, ax.xa, ax.xb, it, "x"));
    const ys = items.map(it => axis(ax.y, ax.ya, ax.yb, it, "y"));
    const sx = bdSpread(xs.map(v => (v === 1.2 || v === -1.2) ? null : v));
    const sy = bdSpread(ys.map(v => (v === 1.2 || v === -1.2) ? null : v));
    return items.map((it, i) => {
      let x = xs[i] === 1.2 ? 1 : xs[i] === -1.2 ? -1 : sx[i];
      let y = ys[i] === 1.2 ? 1 : ys[i] === -1.2 ? -1 : sy[i];
      if (x == null || y == null) return null;
      x += (bdHash(it.id) - 0.5) * 0.04; y += (bdHash(it.id + "y") - 0.5) * 0.04;
      return { it, x: PAD + (x + 1) / 2 * (W - 2 * PAD), y: PAD + (1 - (y + 1) / 2) * (H - 2 * PAD) };
    }).filter(Boolean);
  }, [items, vecs, ax, poles]);

  const toSvg = (e) => {
    const r = svgRef.current.getBoundingClientRect();
    return [(e.clientX - r.left) / r.width * W, (e.clientY - r.top) / r.height * H];
  };
  const startLasso = (e) => {
    if (e.target.closest("[data-pt]")) return;
    e.preventDefault();
    const path = [toSvg(e)];
    setLasso(path.slice());
    const move = (ev) => { path.push(toSvg(ev)); setLasso(path.slice()); };
    const up = async () => {
      window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up);
      setLasso(null);
      if (path.length < 6) return;
      const members = pts.filter(p => bdInPoly(p.x, p.y, path)).map(p => p.it.id);
      if (members.length < 2) return;
      const name = await uiPrompt(`Name these ${members.length} cards as a region of your taste.`, "",
        { title: "Name a region", okLabel: "Save", placeholder: "soft print" });
      if (!name || !name.trim()) return;
      const liked = members.filter(id => ((items.find(i => i.id === id) || {}).taste || {}).pol > 0).length;
      const disliked = members.filter(id => ((items.find(i => i.id === id) || {}).taste || {}).pol < 0).length;
      try {
        await boardPost("/__taste/region", { name: name.trim(), members, pol: liked > disliked ? 1 : disliked > liked ? -1 : 0, taste: bdActiveTaste });
        onChanged && onChanged();
      } catch (err) { uiAlert(err.message || String(err), { title: "Could not save the region" }); }
    };
    window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
  };
  const removeRegion = async (name) => {
    if (!(await uiConfirm(`Forget the region "${name}"? The cards stay.`, { title: "Forget region", okLabel: "Forget" }))) return;
    try { await boardPost("/__taste/region", { name, delete: true, taste: bdActiveTaste }); onChanged && onChanged(); } catch (err) { uiAlert(err.message || String(err)); }
  };

  const posOf = new Map(pts.map(p => [p.it.id, p]));
  const regions = (data.regions || []).map(r => ({ ...r, hull: bdHull(r.members.map(m => posOf.get(m)).filter(Boolean).map(p => [p.x, p.y])) }));
  const axisSel = (k) => {
    const mode = ax[k];
    return html`
      <span className="bd-map-axis">
        <span className="bd-muted">${k === "x" ? "Across" : "Up"}</span>
        <select className="bd-scope" value=${mode} onChange=${(e) => setAx(a => ({ ...a, [k]: e.target.value }))} aria-label=${k === "x" ? "Across" : "Up"}>
          <option value="look1">Look, first difference</option>
          <option value="look2">Look, second difference</option>
          <option value="tags">Between two tags</option>
          ${hasFontMetrics && BD_FONT_AXES.map(([v, l]) => html`<option key=${v} value=${v}>${l}</option>`)}
        </select>
        ${mode === "tags" && html`
          <select className="bd-scope" value=${ax[k + "a"]} onChange=${(e) => setAx(a => ({ ...a, [k + "a"]: e.target.value }))} aria-label="Toward">
            <option value="">Pick a tag</option>${myTags.map(t => html`<option key=${t} value=${t}>#${t}</option>`)}
          </select>
          <span className="bd-muted">vs</span>
          <select className="bd-scope" value=${ax[k + "b"]} onChange=${(e) => setAx(a => ({ ...a, [k + "b"]: e.target.value }))} aria-label="Away from">
            <option value="">anything else</option>${myTags.map(t => html`<option key=${t} value=${t}>#${t}</option>`)}
          </select>`}
      </span>`;
  };
  return html`
    <div className="bd-map">
      <div className="bd-map-bar">
        ${axisSel("x")}${axisSel("y")}
        <span className="bd-map-status">
          ${status.text ? html`<span className="bd-muted">${status.text}</span>`
            : missing > 0 ? html`<button className="bd-btn" onClick=${() => embedImages(items)}>
                ${hasLook ? `Read ${missing} new pictures` : "Load the image model (about 90 MB, once)"}</button>` : null}
        </span>
      </div>
      ${(data.regions || []).length > 0 && html`<div className="bd-map-regions">
        <span className="bd-muted">Regions</span>
        ${data.regions.map(r => html`<span key=${r.name} className=${"bd-map-region" + (focusRegion === r.name ? " is-active" : "")}>
          <button className="bd-linkbtn" onClick=${() => setFocusRegion(f => f === r.name ? "" : r.name)}>${r.name}</button>
          <span className="bd-muted">${r.members.length}</span>
          <button className="bd-act" title="Forget region" aria-label="Forget region" onClick=${() => removeRegion(r.name)}><${Icon.X}/></button>
        </span>`)}
      </div>`}
      ${!hasLook && !pts.length ? html`<div className="ref-empty">Load the image model to place cards by how they look, or pick "Between two tags" once you have tagged a few.</div>` : html`
      <div className="bd-map-stage">
        <svg ref=${svgRef} viewBox=${`0 0 ${W} ${H}`} className="bd-map-svg" onPointerDown=${startLasso}
          onPointerLeave=${() => setHover(null)} role="img" aria-label="Taste map">
          ${regions.filter(r => r.hull.length >= 3).map(r => html`
            <g key=${r.name} className=${"bd-map-hull pol-" + r.pol + (focusRegion && focusRegion !== r.name ? " is-dim" : "")}>
              <polygon points=${r.hull.map(p => p.join(",")).join(" ")}/>
              <text x=${r.hull[0][0]} y=${r.hull[0][1] - 8}>${r.name}</text>
            </g>`)}
          ${pts.map(p => {
            const t = p.it.taste || {};
            const inFocus = !focusRegion || (data.regions.find(r => r.name === focusRegion) || { members: [] }).members.includes(p.it.id);
            return html`<circle key=${p.it.id} data-pt="1" cx=${p.x} cy=${p.y} r=${t.pol ? 6 : 4.5}
              className=${"bd-map-pt pol-" + (t.pol || 0) + " src-" + p.it.source + (inFocus ? "" : " is-dim")}
              onPointerEnter=${(e) => { const r = svgRef.current.getBoundingClientRect(); setHover({ it: p.it, x: p.x / W * r.width, y: p.y / H * r.height }); }}
              onClick=${() => onOpen(p.it.id)}/>`;
          })}
          ${lasso && html`<polyline className="bd-map-lasso" points=${lasso.map(p => p.join(",")).join(" ")}/>`}
        </svg>
        ${hover && html`<div className="bd-map-tip" style=${{ left: Math.min(hover.x + 12, 9999) + "px", top: hover.y + 12 + "px" }}>
          ${hover.it.images[0] && hover.it.images[0].thumb ? html`<img src=${bdThumb(hover.it.images[0], 240)} alt=""/>`
            : hover.it.font ? html`<div className="bd-map-tip-font" style=${{ fontFamily: `"${hover.it.font.family}", var(--font-sans)` }}>Aa</div>` : null}
          <span>${hover.it.title}</span>
        </div>`}
        <div className="bd-map-legend"><span className="pol-1">Liked</span><span className="pol--1">Not my taste</span><span className="pol-0">Not marked</span><span>Drag around a group to name it</span></div>
      </div>`}
    </div>`;
}
