/* Caretaker UI: the Caretaker tab on the home screen (its chat, Now, Jobs,
   Recent runs), the review card and waiting bar in its chat, and the
   Proposed lists in the places finds would live (Capabilities > Design
   library, Custom fonts). Waiting items show only there and in the chat.

   Loaded BEFORE app.js as a plain script. Everything it borrows from app.js
   (html, the React hooks, Icon, apiUrl, SystemSectionHead, ChipToggleRow,
   uiPrompt, uiAlert, fmtSystemThreadWhen, dispatchChatImageZoom) is looked up when a component
   renders, never at load, so the order is safe. Top-level names are
   Caretaker* / CK_* so they cannot collide with app.js's globals.

   Daemon side: editor/caretaker.py (routes /__caretaker*). */

/* <caretaker-review run="KEY"></caretaker-review> in a Caretaker message: the
   chat's card-tag splitter in app.js renders it as a CaretakerReviewCard. */
const CARETAKER_REVIEW_RE_G = /<caretaker-review\b([^>]*)>([\s\S]*?)<\/caretaker-review>/gi;

const CK_WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const CK_HOURS = Array.from({ length: 24 }, (_, h) => h);

function caretakerChanged() {
  try { window.dispatchEvent(new Event("th:caretaker-changed")); } catch {}
}

async function caretakerPost(path, body) {
  const r = await fetch(apiUrl(path), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  let j = {};
  try { j = await r.json(); } catch {}
  if (!r.ok || j.ok === false) throw new Error(j.error || `HTTP ${r.status}`);
  return j;
}

/* How many passed items wait for the user: all of them, or only the kinds a
   place shows (Design library: entries and images; Custom fonts: fonts). */
function useCaretakerPending(kinds) {
  const [n, setN] = useState(0);
  const key = (kinds || []).join(",");
  useEffect(() => {
    let alive = true;
    const load = () => fetch(apiUrl("/__caretaker?lite=1"))
      .then(r => (r.ok ? r.json() : null))
      .then(j => {
        if (!alive || !j) return;
        const by = j.pendingByKind;
        setN(key && by ? key.split(",").reduce((t, k) => t + (by[k] || 0), 0) : (j.pending || 0));
      })
      .catch(() => {});
    load();
    const t = setInterval(load, 60000);
    window.addEventListener("th:caretaker-changed", load);
    return () => { alive = false; clearInterval(t); window.removeEventListener("th:caretaker-changed", load); };
  }, [key]);
  return n;
}

function caretakerAgo(t) {
  if (!t) return "never";
  const s = Date.now() / 1000 - t;
  if (s < 90) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  return `${Math.round(s / 86400)}d ago`;
}

/* Bring up the Caretaker chat in its tab: jump to a message (`query`, e.g. a
   run key) or put the cursor in the message box. Parked on window so the tab
   picks it up when it mounts after a tab switch. */
function caretakerFocusChat(detail) {
  window.__ckFocus = detail || {};
  try { window.dispatchEvent(new Event("th:caretaker-focus-chat")); } catch {}
}

/* "Show me what is waiting": waiting items live in the thread, on the card
   Caretaker posted for their run, so this jumps the chat to the newest one. */
async function caretakerShowReview() {
  let key = "";
  try {
    const j = await fetch(apiUrl("/__caretaker/proposals?status=pending")).then(r => r.json());
    const newest = (j.proposals || []).slice().sort((a, b) => (b.createdAt || 0) - (a.createdAt || 0))[0];
    key = (newest && newest.runKey) || "";
  } catch {}
  caretakerFocusChat(key ? { query: key } : { composer: true });
}

/* The strip above the message box in the Caretaker chat: what is waiting for
   your review, one click away (it jumps to the card in the thread). Hidden
   when nothing is waiting. */
function CaretakerChatBar({ onShow }) {
  const n = useCaretakerPending();
  if (!n) return null;
  return html`
    <div className="chat-target">
      <button className="sysadd-bar-btn" style=${{ ...ckBtn, padding: "3px 10px", fontSize: "12px" }} onClick=${onShow}>
        <span>${n} waiting for review</span>
      </button>
    </div>`;
}

/* Accept or Reject one approved proposal. Resolves true when it went through. */
async function caretakerDecide(p, act) {
  let reason = "";
  const L = caretakerLabels(p);
  if (act === "reject") {
    reason = await uiPrompt("Why not? Caretaker passes it on to the worker, so a reason steers what it brings next.", "",
      { title: "Reject", okLabel: "Reject", placeholder: "Optional", multiline: true });
    if (reason === null) return false;
  }
  try {
    const j = await caretakerPost(`/__caretaker/proposals/${p.id}/${act}`, { reason });
    if (act === "accept") {
      try { window.dispatchEvent(new Event("th:system-changed")); } catch {}
      if (j.installed) {
        try { window.dispatchEvent(new CustomEvent("th:fonts-changed")); } catch {}
        try { window.dispatchEvent(new CustomEvent("th:caretaker-font-added")); } catch {}
      }
      if (j.notes && j.notes.length) await uiAlert(j.notes.join("\n"), { title: "Done, with a note" });
    }
    caretakerChanged();
    return true;
  } catch (e) {
    await uiAlert(e.message || String(e), { title: act === "accept"
      ? ({ font: "Could not add the font", note: "Could not save", image: "Could not add the image" })[L.kind] || "Could not add it"
      : "Could not reject" });
    return false;
  }
}

/* A worker's run-of-the-mill controls, for the page only (the daemon refuses
   them from an agent). */
async function caretakerWorkerAction(id, act, body) {
  if (act === "remove" && !(await uiConfirm("Remove this worker? It stops running; what it already delivered stays.",
      { title: "Remove worker", okLabel: "Remove", danger: true }))) return false;
  try {
    await caretakerPost(`/__caretaker/workers/${encodeURIComponent(id)}/${act}`, body || {});
    caretakerChanged();
    return true;
  } catch (e) {
    await uiAlert(e.message || String(e), { title: "Could not " + (act === "config" ? "save" : act) });
    return false;
  }
}

/* Open the Caretaker thread in the system chat drawer, creating it (with a
   short intro turn) when there is none yet. */
async function caretakerOpenThread(onOpenThread, runId) {
  let rid = runId;
  if (!rid) {
    const j = await caretakerPost("/__caretaker/chat", {});
    rid = j.threadRunId;
  }
  let row = null;
  try {
    const r = await fetch(apiUrl("/__system_runs?section=caretaker"));
    const j = r.ok ? await r.json() : null;
    row = ((j && j.runs) || []).find(x => x.runId === rid) || null;
  } catch {}
  onOpenThread && onOpenThread(row || { runId: rid, scope: "system", section: "caretaker", title: "Caretaker" });
}

const ckRow = { display: "flex", alignItems: "center", gap: "10px", minHeight: "34px" };
const ckMeta = { fontSize: "12px", color: "var(--text-muted)", whiteSpace: "nowrap" };
const ckSelect = { font: "inherit", fontSize: "12px", padding: "3px 6px", border: "1px solid var(--border)",
                   borderRadius: "6px", background: "var(--surface)", color: "var(--text)" };
const ckNum = { ...ckSelect, width: "52px" };
const ckBtn = { whiteSpace: "nowrap", flex: "0 0 auto" };
const ckOff = { opacity: 0.45, cursor: "not-allowed" };
// A page section: one column that never grows wider than the page.
const ckSection = { display: "grid", gap: "8px", gridTemplateColumns: "minmax(0, 1fr)", minWidth: 0 };

function CaretakerSchedule({ job, onPatch }) {
  return html`
    <span style=${{ display: "inline-flex", gap: "6px", alignItems: "center" }}>
      <select style=${ckSelect} value=${job.cadence} onChange=${e => onPatch({ cadence: e.target.value })}
        aria-label="How often">
        <option value="none">No schedule</option>
        <option value="daily">Daily</option>
        <option value="weekly">Weekly</option>
      </select>
      ${job.cadence === "weekly" && html`
        <select style=${ckSelect} value=${job.weekday} onChange=${e => onPatch({ weekday: +e.target.value })}
          aria-label="Day">
          ${CK_WEEKDAYS.map((d, i) => html`<option key=${d} value=${i}>${d}</option>`)}
        </select>`}
      ${job.cadence !== "none" && html`
        <select style=${ckSelect} value=${job.hour} onChange=${e => onPatch({ hour: +e.target.value })}
          aria-label="Time">
          ${CK_HOURS.map(h => html`<option key=${h} value=${h}>${String(h).padStart(2, "0")}:00</option>`)}
        </select>`}
    </span>`;
}

function caretakerScheduleText(job) {
  if (!job.cadence || job.cadence === "none") return "No schedule";
  if (!job.enabled) return "Off";
  const hh = `${String(job.hour).padStart(2, "0")}:00`;
  return job.cadence === "weekly" ? `Weekly, ${CK_WEEKDAYS[job.weekday] || ""} ${hh}` : `Daily, ${hh}`;
}

function caretakerFor(sec) {
  if (!sec) return "";
  const m = Math.max(0, Math.round((Date.now() / 1000 - sec) / 60));
  if (m < 1) return "just started";
  return m < 60 ? `for ${m} min` : `for ${Math.floor(m / 60)}h ${m % 60}m`;
}

/* One job: on/off, its schedule in words, Run now, and what it is for. The
   schedule itself is edited in the settings popup. */
function CaretakerJobRow({ job, avail, busy, onToggle, onRun, about, extra, more }) {
  const running = job.running;
  const can = !avail || avail.ok;
  const unscheduled = !job.cadence || job.cadence === "none";
  return html`
    <div style=${{ display: "grid", gap: "2px", padding: "6px 12px", minWidth: 0, gridTemplateColumns: "minmax(0, 1fr)" }}>
      <div style=${{ ...ckRow, minWidth: 0 }}>
        <button className="orchestrator-toggle" data-enabled=${job.enabled ? "true" : "false"}
          style=${!job.enabled && (!can || unscheduled) ? ckOff : null}
          disabled=${busy || (!job.enabled && (!can || unscheduled))} onClick=${() => onToggle(!job.enabled)}
          title=${!can && !job.enabled ? `Turn on - ${avail.reason}`
            : unscheduled && !job.enabled ? "Turn on - pick a schedule in settings first; until then it runs when you press Run now"
            : job.enabled ? "On: runs on its schedule while Woven is open" : "Off: runs only when you press Run now"}>
          <span className="orchestrator-toggle-track"><span className="orchestrator-toggle-knob"/></span>
        </button>
        <span style=${{ fontWeight: 700, fontSize: "13px", flex: "0 1 auto", minWidth: 0, overflow: "hidden",
                        textOverflow: "ellipsis", whiteSpace: "nowrap" }}>${job.label}</span>
        <span style=${{ marginLeft: "auto", display: "inline-flex", gap: "12px", flex: "0 0 auto", alignItems: "center" }}>
          ${more}
          ${running
            ? html`<span style=${ckMeta}>Running</span>`
            : html`<button className="th-git-link" style=${{ display: "inline-flex", gap: "4px", alignItems: "center", ...(can ? {} : ckOff) }}
                disabled=${busy || !can} onClick=${onRun}
                title=${!can ? `Run now - ${avail.reason}` : "Run now - run it once"}>
                <${Icon.Play}/>Run now
              </button>`}
        </span>
      </div>
      <div style=${{ ...ckMeta, whiteSpace: "normal", paddingLeft: "60px", minWidth: 0 }}>
        ${caretakerScheduleText(job)}${job.enabled && job.nextRunAt && !running ? `, next ${fmtSystemThreadWhen(job.nextRunAt)}` : ""}
        ${` · last run ${caretakerAgo(job.lastRunAt)}`}${extra}
      </div>
      <div style=${{ paddingLeft: "60px", minWidth: 0 }}>${about}</div>
    </div>`;
}

/* What a job is for, how it draws images, and why it can't run when it can't. */
function CaretakerAbout({ text, avail, images, note }) {
  const warn = (msg, strong) => html`
    <div style=${{ display: "flex", gap: "6px", alignItems: "flex-start", fontSize: "12px",
                   color: strong ? "var(--danger)" : "var(--text-muted)" }}>
      <span style=${{ flex: "0 0 auto", display: "inline-flex", marginTop: "1px" }}><${Icon.Alert}/></span>
      <span>${msg}</span>
    </div>`;
  return html`
    <div style=${{ display: "grid", gap: "3px", maxWidth: "860px" }}>
      <div style=${{ fontSize: "12.5px", color: "var(--text-muted)", lineHeight: 1.45 }}>${text}</div>
      ${avail && !avail.ok
        ? warn(html`<strong>Can't run on this install.</strong> ${avail.reason}`, true)
        : note ? warn(note, false) : null}
    </div>`;
}

/* The top of the page: what is running right now, what it is doing, for how
   long and how long that usually takes. Idle says when the next run is. */
function CaretakerNow({ st }) {
  const now = st.now || [];
  const [, setTick] = useState(0);
  useEffect(() => {
    if (!now.length) return;
    const t = setInterval(() => setTick(x => x + 1), 15000);
    return () => clearInterval(t);
  }, [now.length]);
  const box = { border: "1px solid var(--border)", borderRadius: "10px", overflow: "hidden" };
  if (!now.length) {
    const next = [...["muse", "backfill"].map(j => st.jobs[j]),
                  ...(st.workers || []).map(w => ({ label: w.name, enabled: w.enabled, nextRunAt: w.nextRunAt }))]
      .filter(j => j && j.enabled && j.nextRunAt).sort((a, b) => a.nextRunAt - b.nextRunAt)[0];
    return html`
      <div style=${{ ...box, ...ckRow, padding: "10px 12px" }}>
        <span className="system-threads-dot is-stopped"></span>
        <span style=${{ fontSize: "13px", fontWeight: 600 }}>Idle</span>
        <span style=${ckMeta}>${next ? `Next: ${next.label}, ${fmtSystemThreadWhen(next.nextRunAt)}` : "Nothing is scheduled. Press Run now on a job, or ask Caretaker."}</span>
      </div>`;
  }
  return html`
    <div style=${box}>
      ${now.map((n, i) => {
        const c = n.counts || {};
        const counts = (n.job === "muse" || (n.job === "chat" && c.proposals))
          ? `${c.proposals || 0} drafted · ${c.approved || 0} passed · ${c.dropped || 0} dropped` : "";
        return html`
          <div key=${n.key || "chat"} style=${{ display: "grid", gap: "2px", padding: "8px 12px", minWidth: 0,
                                                  gridTemplateColumns: "minmax(0, 1fr)",
                                                  borderTop: i ? "1px solid var(--border)" : "none" }}>
            <div style=${ckRow}>
              <span className=${"system-threads-dot is-" + (n.live || n.phase === "Drawing images" ? "live" : "waiting")}></span>
              <span style=${{ fontSize: "13px", fontWeight: 700, whiteSpace: "nowrap" }}>${n.title}${n.forUser ? ", for you" : ""}</span>
              <span style=${{ fontSize: "13px", whiteSpace: "nowrap" }}>${n.phase}</span>
              <span style=${{ ...ckMeta, whiteSpace: "normal", flex: "1 1 120px", minWidth: 0 }}>
                ${caretakerFor(n.since)}${n.typical ? `, usually about ${n.typical} min` : ""}
              </span>
              ${n.job !== "chat" && html`
                <button className="th-git-link" style=${{ marginLeft: "auto", whiteSpace: "nowrap" }}
                  onClick=${() => caretakerOpenWork({ ...n, name: n.title })}>${caretakerWorkLabel(n.job)}</button>`}
            </div>
            ${(n.detail || counts) && html`
              <div style=${{ ...ckMeta, paddingLeft: "18px", overflow: "hidden", textOverflow: "ellipsis" }}>
                ${n.detail}${n.detail && counts ? " · " : ""}${counts}
              </div>`}
          </div>`;
      })}
    </div>`;
}

/* Settings you change once in a blue moon: schedules, families, caps, the
   taste brief. Every change saves as it is made. */
function CaretakerSettingsModal({ st, onClose, onPatch, onBrief }) {
  const [brief, setBrief] = useState(st.brief || "");
  const muse = st.jobs.muse, bf = st.jobs.backfill;
  const fams = new Set(muse.families || []);
  const row = { display: "grid", gridTemplateColumns: "72px minmax(0, 1fr)", gap: "10px", alignItems: "center" };
  const lab = { fontSize: "12px", color: "var(--text-muted)" };
  const ctl = { display: "flex", gap: "8px", alignItems: "center", flexWrap: "wrap", minWidth: 0 };
  const close = async () => { if (brief !== (st.brief || "")) await onBrief(brief); onClose(); };
  return createPortal(html`
    <div className="sysadd-overlay" onMouseDown=${(e) => { if (e.target === e.currentTarget) close(); }}>
      <div className="sysadd-card" role="dialog" aria-modal="true" aria-label="Caretaker settings">
        <div className="sysadd-head">
          <h2>Caretaker settings</h2>
          <button className="sysadd-close" onClick=${close} aria-label="Close" title="Close"><${Icon.X}/></button>
        </div>
        <div className="sysadd-body">
          <div className="sysadd-field">
            <span className="sysadd-label">Muse</span>
            <div style=${row}><span style=${lab}>Schedule</span><${CaretakerSchedule} job=${muse} onPatch=${p => onPatch("muse", p)}/></div>
            <div style=${{ ...row, alignItems: "start" }}><span style=${{ ...lab, paddingTop: "6px" }}>Families</span>
              <${ChipToggleRow} options=${st.families} selected=${fams}
                onToggle=${id => {
                  const next = new Set(fams);
                  next.has(id) ? next.delete(id) : next.add(id);
                  if (next.size) onPatch("muse", { families: [...next] });
                }}/>
            </div>
            <div style=${row}><span style=${lab}>Per run</span>
              <span style=${ctl}>
                <input type="number" min="1" max="30" style=${ckNum} value=${muse.perRun}
                  onChange=${e => onPatch("muse", { perRun: +e.target.value })} aria-label="Drafts per run"/>
                <span style=${ckMeta}>drafts, at most</span>
                <input type="number" min="0" max="60" style=${ckNum} value=${muse.maxImages}
                  onChange=${e => onPatch("muse", { maxImages: +e.target.value })} aria-label="Images per run"/>
                <span style=${ckMeta}>images</span>
              </span>
            </div>
          </div>
          <div className="sysadd-field">
            <span className="sysadd-label">Image backfill</span>
            <div style=${row}><span style=${lab}>Schedule</span><${CaretakerSchedule} job=${bf} onPatch=${p => onPatch("backfill", p)}/></div>
            <div style=${row}><span style=${lab}>Per run</span>
              <span style=${ctl}>
                <input type="number" min="1" max="30" style=${ckNum} value=${bf.perRun}
                  onChange=${e => onPatch("backfill", { perRun: +e.target.value })} aria-label="Images per run"/>
                <span style=${ckMeta}>images</span>
              </span>
            </div>
          </div>
          ${(st.workers || []).filter(w => w.status === "active").map(w => html`
            <div key=${w.id} className="sysadd-field">
              <span className="sysadd-label">${w.name}</span>
              <div style=${row}><span style=${lab}>Schedule</span>
                <${CaretakerSchedule} job=${w} onPatch=${p => caretakerWorkerAction(w.id, "config", p)}/></div>
              <div style=${row}><span style=${lab}>Per run</span>
                <span style=${ctl}>
                  <input type="number" min="1" max="10" style=${ckNum} value=${w.maxFindings}
                    onChange=${e => caretakerWorkerAction(w.id, "config", { maxFindings: +e.target.value })} aria-label="Findings per run"/>
                  <span style=${ckMeta}>findings, at most</span>
                </span>
              </div>
            </div>`)}
          <label className="sysadd-field">
            <span className="sysadd-label">Taste brief</span>
            <span className="sysadd-hint">What Caretaker and its workers should lean toward or avoid. Caretaker reads it every run and updates it when you give it direction in chat.</span>
            <textarea className="sysadd-textarea" rows="4" value=${brief}
              placeholder="e.g. lean toward print: risograph, 70s Japanese ads. No more lacquer materials."
              onInput=${e => setBrief(e.target.value)} onBlur=${() => brief !== (st.brief || "") && onBrief(brief)}></textarea>
          </label>
        </div>
        <div className="sysadd-foot">
          <span className="sysadd-foot-note">Changes save as you make them.</span>
          <div className="sysadd-foot-actions">
            <button className="sysadd-btn-go" onClick=${close}>Done</button>
          </div>
        </div>
      </div>
    </div>
  `, document.body);
}

/* One past run: what it was, when and how it started, and the first line of
   its summary. Click to read the whole summary. */
function CaretakerRunRow({ r, first: isFirst, label }) {
  const [open, setOpen] = useState(false);
  const summary = (r.summary || "").trim() || `${r.proposals || 0} drafted, ${r.approved || 0} passed, ${r.dropped || 0} dropped`;
  const first = summary.split("\n")[0];
  const rest = summary.slice(first.length).trim();
  const more = !!rest || first.length > 110;
  const how = { scheduled: "scheduled", manual: "Run now", chat: "from chat" }[r.trigger] || "";
  return html`
    <div style=${{ borderTop: isFirst ? "none" : "1px solid var(--border)", minWidth: 0 }}>
      <div data-ck-run=${r.key} style=${{ display: "grid", gap: "1px", padding: "6px 12px", minWidth: 0,
                                           gridTemplateColumns: "minmax(0, 1fr)", cursor: more ? "pointer" : "default" }}
        onClick=${(e) => { if (more && !e.target.closest("button")) setOpen(o => !o); }}>
        <div style=${{ display: "flex", alignItems: "baseline", gap: "10px", minWidth: 0 }}>
          <span style=${{ fontWeight: 600, fontSize: "12px", flex: "0 0 auto", whiteSpace: "nowrap" }}
            >${label || (r.job === "muse" ? "Muse" : r.job === "backfill" ? "Backfill" : r.job)}</span>
          <span style=${{ ...ckMeta, flex: "0 1 auto", minWidth: 0, overflow: "hidden", textOverflow: "ellipsis" }}>
            ${fmtSystemThreadWhen(r.startedAt)}${how ? ` · ${how}` : ""}
          </span>
          <span style=${{ ...ckMeta, flex: "0 0 auto", color: r.status === "failed" ? "var(--danger)" : "var(--text-muted)" }}>${r.status}</span>
          <span style=${{ marginLeft: "auto", display: "inline-flex", gap: "12px", flex: "0 0 auto", alignItems: "baseline" }}>
            ${more && html`<span style=${ckMeta}>${open ? "Less" : "More"}</span>`}
            <button className="th-git-link" style=${{ marginLeft: 0, whiteSpace: "nowrap" }}
              onClick=${() => caretakerOpenWork({ ...r, name: label || r.job })}>${caretakerWorkLabel(r.job)}</button>
          </span>
        </div>
        <div style=${{ fontSize: "12px", minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: open ? "normal" : "nowrap" }}>
          ${first}
        </div>
      </div>
      ${open && rest && html`
        <div data-ck-run-detail=${r.key} style=${{ fontSize: "12px", lineHeight: 1.5, whiteSpace: "pre-wrap",
                                                   overflowWrap: "anywhere", padding: "0 12px 8px",
                                                   color: "var(--text)" }}>${rest}</div>`}
    </div>`;
}

/* The Caretaker tab: its chat, always open, beside what it is doing. `chat`
   renders the chat panel for the thread (app.js owns the chat). */
function CaretakerTab({ onOpenThread, chat }) {
  const [row, setRow] = useState(null);          // null: loading; false: no thread yet
  const [avail, setAvail] = useState(null);
  const [starting, setStarting] = useState(false);
  const doneRef = useRef(null);
  const rowRef = useRef(null);
  rowRef.current = row;
  const load = useCallback(async () => {
    try {
      const st = await fetch(apiUrl("/__caretaker")).then(r => r.json());
      setAvail((st.availability || {}).caretaker || null);
      const tid = st.threadRunId;
      if (!tid) { setRow(false); return; }
      const j = await fetch(apiUrl("/__system_runs?section=caretaker")).then(r => (r.ok ? r.json() : null)).catch(() => null);
      const r = ((j && j.runs) || []).find(x => x.runId === tid) || { runId: tid, scope: "system", section: "caretaker", title: "Caretaker" };
      // A turn the daemon started (a schedule, Run now, a review) reopens the live tail.
      if (doneRef.current && r.done === false) {
        try { window.dispatchEvent(new CustomEvent("th:run-replied", { detail: { runId: tid } })); } catch {}
      }
      doneRef.current = r.done !== false;
      setRow(prev => (prev && prev.runId === r.runId
        ? { ...r, focusQuery: prev.focusQuery, focusRole: prev.focusRole, focusTick: prev.focusTick } : r));
    } catch {}
  }, []);
  const embedded = typeof chat === "function";   // `chat` is a new function every render: key on this
  useEffect(() => {
    if (!embedded) return;
    load();
    const t = setInterval(load, 5000);
    window.addEventListener("th:caretaker-changed", load);
    window.addEventListener("th:system-changed", load);
    return () => { clearInterval(t); window.removeEventListener("th:caretaker-changed", load); window.removeEventListener("th:system-changed", load); };
  }, [load, embedded]);
  const focus = useCallback(() => {
    const f = window.__ckFocus;
    if (!f || !rowRef.current) return;              // kept until the chat is there
    window.__ckFocus = null;
    if (!f.query) {
      setTimeout(() => { const t = document.querySelector(".caretaker-tab-chat textarea"); t && t.focus(); }, 50);
      return;
    }
    // A run shows best as its review card; a run started from chat names its
    // key nowhere else. Then the newest message naming the key (the daemon's
    // "finished run" notes are user bubbles, not .chat-row); else the chat's
    // own search, which also says when the message is older than it loaded.
    const body = document.querySelector(".caretaker-tab-chat .chat-body");
    const hit = body && (body.querySelector(`[data-caretaker-review="${String(f.query).replace(/["\\]/g, "")}"]`)
      || [...body.querySelectorAll(".chat-row, .chat-bubble")].reverse().find(r => (r.textContent || "").includes(f.query)));
    if (!hit) {   // most often a run still going: its latest messages are at the bottom
      if (body) body.scrollTo({ top: body.scrollHeight, behavior: "smooth" });
      setRow(prev => (prev ? { ...prev, focusQuery: f.query, focusRole: "", focusTick: Date.now() } : prev));
      return;
    }
    hit.scrollIntoView({ block: "center", behavior: "smooth" });
    hit.classList.remove("chat-row-hit"); void hit.offsetWidth; hit.classList.add("chat-row-hit");
    setTimeout(() => hit.classList.remove("chat-row-hit"), 2600);
  }, []);
  useEffect(() => {
    window.addEventListener("th:caretaker-focus-chat", focus);
    return () => window.removeEventListener("th:caretaker-focus-chat", focus);
  }, [focus]);
  useEffect(() => { if (row) focus(); }, [!!row, focus]);
  const start = async () => {
    setStarting(true);
    try { await caretakerPost("/__caretaker/chat", {}); await load(); }
    catch (e) { await uiAlert(e.message || String(e), { title: "Could not start the Caretaker chat" }); }
    finally { setStarting(false); }
  };

  if (!embedded) return html`
    <div className="caretaker-tab-page"><${CaretakerLanding} onOpenThread=${onOpenThread}/></div>`;
  const off = avail && !avail.ok;
  return html`
    <div className="caretaker-tab">
      <div className="caretaker-tab-chat">
        ${row ? chat(row) : html`
          <div className="caretaker-tab-chat-empty">
            ${row === null ? html`<span style=${ckMeta}>Loading the chat…</span>` : html`
              <div style=${{ fontSize: "14px", fontWeight: 600 }}>Talk to Caretaker</div>
              <div style=${{ ...ckMeta, whiteSpace: "normal", maxWidth: "340px", textAlign: "center" }}>
                ${off ? avail.reason : "Ask what it found, steer what its workers look for, or tell it what to look after."}
              </div>
              <button className="sysadd-bar-btn" style=${off ? { ...ckBtn, ...ckOff } : ckBtn} disabled=${starting || off} onClick=${start}>
                <${Icon.Bot}/><span>${starting ? "Starting…" : "Start the chat"}</span>
              </button>`}
          </div>`}
      </div>
      <div className="caretaker-tab-page">
        <${CaretakerLanding} onOpenThread=${onOpenThread} embedded=${true}/>
      </div>
    </div>`;
}

function CaretakerLanding({ onOpenThread, embedded }) {
  const [st, setSt] = useState(null);
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(null);
  const [settings, setSettings] = useState(false);

  const load = useCallback(async () => {
    try {
      const r = await fetch(apiUrl("/__caretaker"));
      const j = await r.json();
      if (!r.ok) throw new Error(j.error || `HTTP ${r.status}`);
      setSt(j); setErr(null);
    } catch (e) { setErr(e.message || String(e)); }
  }, []);
  // Poll fast while something is running so the Now panel stays live.
  const active = !!(st && st.now && st.now.length);
  useEffect(() => {
    load();
    const t = setInterval(load, active ? 4000 : 15000);
    window.addEventListener("th:caretaker-changed", load);
    return () => { clearInterval(t); window.removeEventListener("th:caretaker-changed", load); };
  }, [load, active]);

  const patch = async (job, p) => {
    setBusy(job);
    try { setSt(await caretakerPost("/__caretaker/config", { jobs: { [job]: p } })); caretakerChanged(); }
    catch (e) { await uiAlert(e.message || String(e), { title: p.enabled ? "Can't turn this on" : "Could not save" }); await load(); }
    finally { setBusy(null); }
  };
  const run = async (job) => {
    setBusy(job);
    try { await caretakerPost(`/__caretaker/run?job=${job}`, {}); await load(); caretakerChanged(); }
    catch (e) { await uiAlert(e.message || String(e), { title: "Could not start" }); }
    finally { setBusy(null); }
  };
  // Beside the chat (the Caretaker tab), "show" jumps to the run's message in it.
  const chat = async (key) => {
    if (embedded) return caretakerFocusChat(typeof key === "string" ? { query: key } : { composer: true });
    setBusy("chat");
    try { await caretakerOpenThread(onOpenThread, st && st.threadRunId); await load(); }
    catch (e) { await uiAlert(e.message || String(e), { title: "Could not open the Caretaker chat" }); }
    finally { setBusy(null); }
  };
  const saveBrief = async (text) => {
    try { await caretakerPost("/__caretaker/brief", { text }); await load(); }
    catch (e) { await uiAlert(e.message || String(e), { title: "Could not save the brief" }); }
  };


  if (err && !st) return html`<div className="orchestrators-error">Caretaker unavailable: ${err}. The daemon may need a restart to pick it up.</div>`;
  if (!st) return html`<div className="ref-loading">Loading caretaker…</div>`;

  // "Last run" counts every run of the job, chat-started ones included.
  const withLast = (id) => {
    const j = st.jobs[id];
    const seen = (st.recentRuns || []).filter(r => r.job === id).map(r => r.startedAt || 0);
    return { ...j, lastRunAt: Math.max(j.lastRunAt || 0, ...seen) || null };
  };
  // One team: the built-in pair and every worker, grouped by area.
  const team = caretakerTeam(st);
  const memberRow = (m) => {
    if (!m.core) {
      const w = (st.workers || []).find(x => x.id === m.id) || m;
      return html`<${CaretakerWorkerRow} key=${m.id} w=${w} avail=${av.muse} busy=${busy === m.id} onRun=${() => run(m.id)}/>`;
    }
    const avail = av[m.id === "backfill" ? "backfill" : "muse"];
    return html`<${CaretakerJobRow} key=${m.id} job=${withLast(m.id)} avail=${avail} busy=${busy === m.id}
      onToggle=${on => patch(m.id, { enabled: on })} onRun=${() => run(m.id)}
      extra=${m.id === "backfill" ? html`<span style=${{ ...ckMeta, whiteSpace: "normal" }}> · ${st.missingImages} image${st.missingImages === 1 ? "" : "s"} missing</span>` : null}
      about=${html`<${CaretakerAbout} avail=${avail} note=${m.id === "muse" ? imagesNote : null}
        text=${caretakerSentence(m.purpose)}/>`}/>`;
  };
  const av = st.availability || {};
  const imagesNote = av.images && !av.images.ok
    ? `Sample images are off. ${av.images.reason} Muse still drafts entries; Image backfill can draw their images later.`
    : null;

  return html`
    <div className="ref-root">
      <${SystemSectionHead}
        name="Caretaker"
        desc="Your background agents. You talk to Caretaker: it runs its workers on their schedules, checks what they bring back, and only shows you what passes."
        action=${html`
          <span style=${{ display: "inline-flex", gap: "6px" }}>
            ${!embedded && html`
              <button className="sysadd-bar-btn" style=${av.caretaker && !av.caretaker.ok ? { ...ckBtn, ...ckOff } : ckBtn}
                disabled=${busy === "chat" || (av.caretaker && !av.caretaker.ok)} onClick=${() => chat()}
                title=${av.caretaker && !av.caretaker.ok ? `Chat - ${av.caretaker.reason}` : "Chat - talk to Caretaker"}>
                <${Icon.Bot}/><span>Chat with Caretaker</span>
              </button>`}
            <button className="sysadd-bar-btn" style=${ckBtn} onClick=${() => setSettings(true)}
              title="Settings - schedules, families, limits, taste brief" aria-label="Caretaker settings">
              <${Icon.Gear}/>
            </button>
          </span>`}
      />

      <div style=${ckSection}>
        <div className="ref-group-title">Now</div>
        <${CaretakerNow} st=${st}/>
      </div>


      <div style=${ckSection}>
        <div className="ref-group-title">Jobs</div>
        ${caretakerAreas(team).map(area => html`
          <div key=${area} style=${{ border: "1px solid var(--border)", borderRadius: "10px", overflow: "hidden" }}>
            <div style=${{ ...ckMeta, padding: "8px 12px 2px", fontWeight: 600, letterSpacing: "0.02em" }}>${area}</div>
            ${team.filter(m => (m.area || "Other") === area).map((m, i) => html`
              ${i > 0 && html`<div key=${"d-" + m.id} style=${{ borderTop: "1px solid var(--border)" }}/>`}
              ${memberRow(m)}`)}
          </div>`)}
        <div style=${ckMeta}>Want another agent? Ask Caretaker in its chat for the specific one you want.</div>
        ${av.images && av.images.ok && html`<div style=${ckMeta}>Images are drawn with ${av.images.label}.</div>`}
      </div>

      <div style=${{ ...ckSection, gap: "4px" }}>
        <div className="ref-group-title">Recent runs <span className="ref-group-count">${st.recentRuns.length}</span></div>
        ${st.recentRuns.length === 0 && html`<div className="ref-empty">No runs yet. Turn a job on, or press Run now.</div>`}
        ${st.recentRuns.length > 0 && html`
          <div style=${{ ...ckSection, gap: 0, border: "1px solid var(--border)", borderRadius: "10px", overflow: "hidden" }}>
            ${st.recentRuns.map((r, i) => html`<${CaretakerRunRow} key=${r.key} r=${r} first=${i === 0}
              label=${(st.jobLabels || {})[r.job]}/>`)}
          </div>`}
      </div>
      ${settings && html`<${CaretakerSettingsModal} st=${st} onClose=${() => setSettings(false)}
        onPatch=${patch} onBrief=${saveBrief}/>`}
      <${CaretakerWorkPopup}/>
    </div>`;
}

/* Something a worker brought back and Caretaker passed, the same card for
   every worker. The kind of thing it is (the daemon's DELIVERABLES) decides
   the preview and what the primary button does; Reject always asks why and
   tells the worker. */
const CK_KINDS = {
  entry: { button: "Add to library", done: "Added to the library" },
  image: { button: "Add image", done: "Image added" },
  font: { button: "Add to my fonts", done: "Added to your fonts" },
  note: { button: "Got it", done: "Seen" },
};

function caretakerKind(p) {
  if (p.deliverable && CK_KINDS[p.deliverable]) return p.deliverable;
  if (p.kind === "image") return "image";
  if (p.kind !== "finding") return "entry";
  return p.font && !p.font.installed ? "font" : "note";
}

function caretakerLabels(p) {
  const k = caretakerKind(p);
  return { kind: k, button: p.button || CK_KINDS[k].button, done: p.doneLabel || CK_KINDS[k].done };
}

function caretakerTitle(p) { return (p.font && p.font.family) || p.title; }

function caretakerChip(p) {
  const k = caretakerKind(p);
  if (k === "entry") return p.slug;
  if (k === "image") return `${p.target} · new image${(p.images || []).length === 1 ? "" : "s"}`;
  if (p.font) return ["font", p.font.cat].filter(Boolean).join(" · ");
  return p.about || "note";
}

function caretakerFrom(p) {
  return p.jobLabel || ({ muse: "Muse", backfill: "Image backfill" })[p.job] || p.job;
}

function CaretakerProposalCard({ p, busy, onAccept, onReject, onOpenThread, onZoom }) {
  const [open, setOpen] = useState(false);
  const L = caretakerLabels(p);
  const body = (p.body || "").trim();
  const imgs = p.images || [];
  const fileUrl = L.kind === "entry" ? apiUrl(`/__caretaker/file/${p.id}/${encodeURIComponent(p.file || "")}`) : "";
  const row = (label, value) => html`
    <div className="proto-catalog-card-meta-row">
      <span className="proto-catalog-card-meta-label">${label}</span>
      <span className="proto-catalog-card-meta-value">${value}</span>
    </div>`;
  return html`
    <article className="proto-catalog-card is-open" data-cat=${p.family || L.kind} data-kind=${L.kind}>
      <header className="proto-catalog-card-head" style=${{ cursor: "default", gridTemplateColumns: "minmax(0, 1fr) auto" }}>
        <div className="proto-catalog-card-titles">
          <div className="proto-catalog-card-title">${caretakerTitle(p)}</div>
          <code className="proto-catalog-card-slug">${caretakerChip(p)}</code>
        </div>
        <span style=${{ marginLeft: "auto", display: "inline-flex", gap: "6px", flex: "0 0 auto", alignSelf: "start" }}>
          <button className="sysadd-btn-go" style=${{ padding: "4px 10px", borderRadius: "6px", border: 0, fontWeight: 600, cursor: "pointer", whiteSpace: "nowrap" }}
            disabled=${busy} onClick=${onAccept}><${Icon.Check}/> ${L.button}</button>
          <button className="sysadd-btn-cancel" style=${{ padding: "4px 10px", borderRadius: "6px", cursor: "pointer", whiteSpace: "nowrap" }}
            disabled=${busy} onClick=${onReject}>Reject</button>
        </span>
      </header>
      ${p.summary && html`<div className="proto-catalog-card-summary">${caretakerSentence(p.summary)}</div>`}
      ${(L.kind === "entry" || L.kind === "image" || imgs.length > 0) && html`
        <div className="proto-catalog-card-imgstrip" data-empty=${!imgs.length}>
          ${imgs.map(img => html`
            <figure key=${img.src} className=${"proto-catalog-thumb" + (img.exists ? "" : " is-missing")}>
              <button type="button" className="proto-catalog-thumb-btn" disabled=${!img.exists}
                onClick=${() => img.exists && onZoom && onZoom({ src: img.url, reason: img.reason, title: caretakerTitle(p) })}>
                ${img.exists
                  ? html`<img src=${apiUrl(img.url)} alt=${img.reason || p.title} loading="lazy" decoding="async"/>`
                  : html`<span className="proto-catalog-thumb-placeholder">not generated yet</span>`}
              </button>
              ${img.reason && html`<figcaption className="proto-catalog-thumb-caption">${img.reason}${img.source && html`
                ${" "}<a className="proto-catalog-card-meta-link" href=${img.source} target="_blank" rel="noopener">Source</a>`}</figcaption>`}
            </figure>`)}
        </div>`}
      ${p.font && html`<${CaretakerFontSpecimen} p=${p}/>`}
      ${open && body && html`
        <div data-ck-finding-body="" style=${{ fontSize: "12.5px", lineHeight: 1.5, minWidth: 0, overflowWrap: "anywhere" }}>
          ${typeof Markdown === "function" ? html`<${Markdown} text=${body}/>` : html`<div style=${{ whiteSpace: "pre-wrap" }}>${body}</div>`}
        </div>`}
      <div className="proto-catalog-card-meta">
        ${p.review && p.review.note && row("Caretaker", p.review.note)}
        ${p.why && row("Why now", p.why)}
        ${p.font && row("Font", html`
          <span style=${{ display: "flex", flexWrap: "wrap", columnGap: "10px", rowGap: "2px", minWidth: 0 }}>
            <span style=${{ whiteSpace: "nowrap" }}>${(p.font.faces || []).length} file${(p.font.faces || []).length === 1 ? "" : "s"}${p.font.cat ? `, ${p.font.cat}` : ""}</span>
            <a className="proto-catalog-card-meta-link" href=${p.font.licenceUrl} target="_blank" rel="noopener">${p.font.licence}</a>
            ${p.font.installed && L.kind !== "font" && html`<span style=${{ whiteSpace: "nowrap" }}>Already in your fonts</span>`}
          </span>`)}
        ${(p.sources || []).length > 0 && row("Sources", html`
          <span style=${{ display: "grid", gap: "2px" }}>
            ${p.sources.map(src => html`<a key=${src.url} className="proto-catalog-card-meta-link" href=${src.url} target="_blank" rel="noopener">${src.title}</a>`)}
          </span>`)}
        ${p.closest && html`
          <div className="proto-catalog-card-meta-row">
            <span className="proto-catalog-card-meta-label">Closest</span>
            <code className="ref-chip ref-chip-path">${p.closest}</code>
          </div>`}
        ${p.roster && p.roster.group && row("Roster group", p.roster.group)}
        ${row("From", html`
          <span style=${{ display: "flex", flexWrap: "wrap", columnGap: "10px", rowGap: "2px", alignItems: "center", minWidth: 0 }}>
            <span style=${{ whiteSpace: "nowrap" }}>${caretakerFrom(p)}, checked by Caretaker</span>
            <span style=${{ whiteSpace: "nowrap" }}>${fmtSystemThreadWhen(p.createdAt)}</span>
            ${fileUrl
              ? html`<a className="proto-catalog-card-meta-link" style=${{ whiteSpace: "nowrap" }} href=${fileUrl} target="_blank" rel="noopener">Read the entry</a>`
              : body && html`<button className="th-git-link" style=${{ whiteSpace: "nowrap", marginLeft: 0 }}
                  onClick=${() => setOpen(o => !o)}>${open ? "Hide the note" : "Read the full note"}</button>`}
            ${onOpenThread && html`
              <button className="th-git-link" style=${{ whiteSpace: "nowrap", marginLeft: 0 }}
                onClick=${() => caretakerOpenThread(onOpenThread).catch(e => uiAlert(e.message || String(e)))}>Ask Caretaker about it</button>`}
          </span>`)}
      </div>
    </article>`;
}

function CaretakerProposals({ onOpenThread, query, bare, kinds }) {
  const [rows, setRows] = useState(null);
  const [busy, setBusy] = useState(null);
  const [zoom, setZoom] = useState(null);
  const load = useCallback(async () => {
    try {
      const r = await fetch(apiUrl("/__caretaker/proposals?status=pending"));
      const j = await r.json();
      setRows(r.ok ? (j.proposals || []) : []);
    } catch { setRows([]); }
  }, []);
  useEffect(() => {
    load();
    window.addEventListener("th:caretaker-changed", load);
    return () => window.removeEventListener("th:caretaker-changed", load);
  }, [load]);

  const decide = async (p, act) => {
    setBusy(p.id);
    try { if (await caretakerDecide(p, act)) await load(); }
    finally { setBusy(null); }
  };

  if (!rows) return html`<div className="ref-loading">Loading proposals…</div>`;
  const mine = kinds ? rows.filter(p => kinds.includes(caretakerKind(p))) : rows;
  const q = (query || "").trim().toLowerCase();
  const shown = q ? mine.filter(p => `${caretakerTitle(p)} ${p.slug || p.target || ""} ${p.summary}`.toLowerCase().includes(q)) : mine;
  return html`
    <div className="ref-group proto-catalog-group" data-cat="proposed" style=${{ minWidth: 0 }}>
      ${!bare && html`
        <div className="ref-group-head">
          <div className="ref-group-title">Proposed <span className="ref-group-count">${mine.length}</span></div>
          <div className="ref-group-desc">Found by Caretaker's workers and checked by Caretaker. Reject drops it and tells Caretaker why.</div>
        </div>`}
      ${shown.length === 0 && html`<div className="ref-empty">${mine.length ? "No proposals match the filter." : "Nothing waiting. Ask Caretaker in its chat, or turn on a job in the Caretaker tab."}</div>`}
      <div className="proto-catalog-grid" style=${{ gridTemplateColumns: "repeat(auto-fit, minmax(min(480px, 100%), 1fr))" }}>
        ${shown.map(p => html`<${CaretakerProposalCard} key=${p.id} p=${p} busy=${busy === p.id}
          onAccept=${() => decide(p, "accept")} onReject=${() => decide(p, "reject")}
          onOpenThread=${onOpenThread} onZoom=${setZoom}/>`)}
      </div>
      ${zoom && createPortal(html`
        <div className="proto-catalog-zoom" onClick=${() => setZoom(null)} role="dialog" aria-label="Image preview">
          <button title="Close preview" className="proto-catalog-zoom-close" onClick=${(e) => { e.stopPropagation(); setZoom(null); }} aria-label="Close preview"><${Icon.X}/></button>
          <figure className="proto-catalog-zoom-figure" onClick=${(e) => e.stopPropagation()}>
            <img className="proto-catalog-zoom-img" src=${apiUrl(zoom.src)} alt=${zoom.reason || zoom.title}/>
            <figcaption className="proto-catalog-zoom-caption"><strong>${zoom.title}</strong>${zoom.reason ? ` · ${zoom.reason}` : ""}</figcaption>
          </figure>
        </div>`, document.body)}
    </div>`;
}


/* A run's own work, for the user to judge both sides: the worker's chat
   (read-only, live while it works; every round, first pass and fixes) beside
   what Caretaker decided on each of its drafts, dropped ones and the reasons
   included. The user never talks to a worker; changes go through Caretaker. */
function caretakerOpenWork(run) {
  try { window.dispatchEvent(new CustomEvent("th:caretaker-open-work", { detail: run })); } catch {}
}

function caretakerWorkLabel(job) { return job === "backfill" ? "See its work" : "Open its chat"; }

function caretakerVerdict(p) {
  const back = p.revisionNote ? `Sent back once: ${p.revisionNote}` : "";
  const fixing = p.revisionNote && (p.revisedAt || 0) < (p.revisionAt || 0);
  const passed = (p.review && p.review.note) || "";
  if (p.status === "dropped") return { word: "Dropped by Caretaker", note: p.dropReason || "", back, color: "var(--danger)" };
  if (p.status === "draft" && p.userNote) return { word: "You asked Caretaker to look again",
    note: p.userNote !== "(no note)" ? `Your note: ${p.userNote}` : "", back: p.previousDrop ? `It had dropped it: ${p.previousDrop}` : "",
    color: "var(--text)" };
  if (p.status === "draft") return fixing ? { word: "Sent back, being fixed", note: p.revisionNote, back: "", color: "var(--text-muted)" }
                                          : { word: "Not checked yet", note: "", back, color: "var(--text-muted)" };
  if (p.status === "pending") return { word: "Passed, waiting for you", note: passed, back, color: "var(--text)" };
  if (p.status === "accepted") return { word: p.overriddenFrom && p.overriddenFrom !== "rejected" ? "You took it over Caretaker's call"
                                            : "Passed, you took it", note: passed, back, color: "var(--success)" };
  return { word: "Passed, you rejected it", note: p.reason ? `Your reason: ${p.reason}` : passed, back,
           color: "var(--text-muted)" };
}

function CaretakerWorkPopup() {
  const [run, setRun] = useState(null);
  const [round, setRound] = useState(0);
  const [chatRun, setChatRun] = useState(null);
  const [items, setItems] = useState(null);
  const [busyId, setBusyId] = useState(null);
  // Overrule Caretaker ("take") or ask it to look again ("again"), page only.
  const overrule = async (p, what) => {
    let note = "";
    if (what === "again") {
      note = await uiPrompt("What did Caretaker miss? It reads this before it looks again.", "",
        { title: "Ask Caretaker again", okLabel: "Ask again", placeholder: "Optional", multiline: true });
      if (note === null) return;
    }
    setBusyId(p.id);
    try {
      const j = await caretakerPost(`/__caretaker/proposals/${p.id}/${what}`, what === "again" ? { note } : {});
      if (j.installed) {
        try { window.dispatchEvent(new CustomEvent("th:fonts-changed")); } catch {}
        try { window.dispatchEvent(new CustomEvent("th:caretaker-font-added")); } catch {}
      }
      try { window.dispatchEvent(new Event("th:system-changed")); } catch {}
      caretakerChanged();
      if (j.notes && j.notes.length) await uiAlert(j.notes.join("\n"), { title: "Done, with a note" });
    } catch (e) {
      await uiAlert(e.message || String(e), { title: what === "take" ? "Could not take it" : "Could not ask again" });
    } finally { setBusyId(null); }
  };
  useEffect(() => {
    const on = (e) => {
      const r = e.detail || null;
      setRun(r); setItems(null); setChatRun(null);
      setRound(Math.max(0, ((r && (r.workerRuns || (r.workerRunId ? [r.workerRunId] : []))) || []).length - 1));
    };
    window.addEventListener("th:caretaker-open-work", on);
    return () => window.removeEventListener("th:caretaker-open-work", on);
  }, []);
  const ids = (run && (run.workerRuns || (run.workerRunId ? [run.workerRunId] : []))) || [];
  const rid = ids[round] || "";
  useEffect(() => {
    if (!rid) return;
    let alive = true;
    const fallback = { runId: rid, scope: "system", section: "caretaker-work", title: "", historical: true, done: true };
    fetch(apiUrl("/__system_runs?section=caretaker-work")).then(r => r.json())
      .then(j => { if (alive) setChatRun(((j && j.runs) || []).find(x => x.runId === rid) || fallback); })
      .catch(() => { if (alive) setChatRun(fallback); });
    return () => { alive = false; };
  }, [rid]);
  const key = run && run.key;
  useEffect(() => {
    if (!key) return;
    let alive = true;
    const load = () => fetch(apiUrl(`/__caretaker/proposals?status=all&audit=1&run=${encodeURIComponent(key)}`))
      .then(r => r.json()).then(j => { if (alive) setItems((j && j.proposals) || []); })
      .catch(() => { if (alive) setItems([]); });
    load();
    const t = setInterval(load, 8000);
    window.addEventListener("th:caretaker-changed", load);
    return () => { alive = false; clearInterval(t); window.removeEventListener("th:caretaker-changed", load); };
  }, [key]);
  useEffect(() => {
    if (!run) return;
    const k = (e) => { if (e.key === "Escape") setRun(null); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [!!run]);
  if (!run) return null;
  const name = run.name || run.title || run.job;
  const agent = run.job !== "backfill";
  const checked = !!(run.wokenAt || run.inChat);
  const close = () => setRun(null);
  const link = { whiteSpace: "nowrap", marginLeft: 0, padding: 0 };
  const hasChat = agent && ids.length > 0;
  return createPortal(html`
    <div className="sysadd-overlay" onMouseDown=${(e) => { if (e.target === e.currentTarget) close(); }}>
      <div role="dialog" aria-modal="true" aria-label=${`${name}'s work`} data-ck-work=${key}
        style=${{ width: "min(1180px, 94vw)", height: "88vh", display: "grid", gridTemplateRows: "auto minmax(0, 1fr)",
                  background: "var(--bg)", border: "1px solid var(--border)", borderRadius: "14px",
                  boxShadow: "0 18px 48px rgba(0, 0, 0, 0.18)", overflow: "hidden" }}>
        <div style=${{ display: "flex", alignItems: "flex-start", gap: "12px", padding: "14px 18px",
                       borderBottom: "1px solid var(--border)", minWidth: 0 }}>
          <div style=${{ display: "grid", gap: "4px", minWidth: 0, flex: "1 1 auto" }}>
            <div style=${{ fontSize: "15px", fontWeight: 700 }}>${agent ? `${name}'s chat` : `${name}'s work`}</div>
            <div style=${{ ...ckMeta, whiteSpace: "normal" }}>
              Run ${key}${run.startedAt ? `, ${fmtSystemThreadWhen(run.startedAt)}` : ""}. Read-only: ${name} works for
              Caretaker, so to change anything, ask Caretaker.
            </div>
            <div style=${{ display: "flex", flexWrap: "wrap", gap: "14px", alignItems: "center" }}>
              ${ids.length > 1 && ids.map((id, i) => html`
                <button key=${id} className="th-git-link" style=${{ ...link, fontWeight: i === round ? 700 : 400 }}
                  onClick=${() => setRound(i)}>${i === 0 ? "First pass" : "Fixes after the send-back"}</button>`)}
              ${checked && html`<button className="th-git-link" style=${link}
                onClick=${() => { close(); caretakerFocusChat({ query: key }); }}>Where Caretaker checked it</button>`}
            </div>
          </div>
          <button className="sysadd-close" onClick=${close} aria-label="Close" title="Close"><${Icon.X}/></button>
        </div>
        <div className="ck-work-body" style=${{ display: "grid", gap: "16px", padding: "16px", minHeight: 0,
                                                 gridTemplateColumns: hasChat ? "minmax(0, 3fr) minmax(280px, 2fr)" : "minmax(0, 1fr)" }}>
          ${hasChat && html`<div style=${{ minHeight: 0, minWidth: 0, height: "100%" }}>
            ${chatRun && typeof ChatDrawer === "function"
              ? html`<${ChatDrawer} key=${chatRun.runId} run=${chatRun} variant="system" embedded=${true} readOnly=${true}
                  onClose=${() => {}} onStop=${() => {}} onRunComplete=${() => {}} onStatusChange=${() => {}}/>`
              : html`<div style=${{ ...ckMeta, padding: "24px" }}>Loading its chat…</div>`}
          </div>`}
          <div style=${{ minHeight: 0, overflowY: "auto", display: "grid", gap: "10px", alignContent: "start", minWidth: 0 }}>
            <div className="ref-group-title">What Caretaker decided</div>
            ${!hasChat && html`<div style=${{ ...ckMeta, whiteSpace: "normal" }}>${agent
              ? "This run started before workers kept their own chat."
              : `${name} is Woven drawing images itself, so it has no chat. Here is what it drew and what Caretaker decided.`}</div>`}
            ${run.summary && html`<div style=${{ fontSize: "12.5px", lineHeight: 1.5, whiteSpace: "pre-wrap", maxWidth: "760px" }}>${run.summary}</div>`}
            ${items === null && html`<div style=${ckMeta}>Loading…</div>`}
            ${items && items.length === 0 && html`<div style=${{ ...ckMeta, whiteSpace: "normal" }}>Nothing delivered${run.status === "running" ? " yet" : ""}.</div>`}
            ${(items || []).map(p => {
              const v = caretakerVerdict(p);
              return html`
                <div key=${p.id} style=${{ border: "1px solid var(--border)", borderRadius: "10px", padding: "10px 12px",
                                           background: "var(--surface)", display: "grid", gap: "4px", minWidth: 0 }}>
                  <span style=${{ fontWeight: 600, fontSize: "13px", minWidth: 0, overflowWrap: "anywhere" }}>${caretakerTitle(p)}</span>
                  <code style=${{ ...ckMeta, fontFamily: "var(--font-mono)", overflow: "hidden", textOverflow: "ellipsis" }}>${caretakerChip(p)}</code>
                  <div style=${{ fontSize: "12.5px", fontWeight: 600, color: v.color, marginTop: "2px" }}>${v.word}</div>
                  ${v.note && html`<div style=${{ fontSize: "12.5px", lineHeight: 1.45, color: "var(--text-muted)" }}>${v.note}</div>`}
                  ${v.back && html`<div style=${{ fontSize: "12px", lineHeight: 1.45, color: "var(--text-muted)" }}>${v.back}</div>`}
                  ${(p.status === "dropped" || p.status === "rejected" || (p.status === "draft" && !p.userNote && run.status !== "running")) && html`
                    <span style=${{ display: "inline-flex", flexWrap: "wrap", gap: "6px", marginTop: "4px" }}>
                      <button className="sysadd-btn-go" disabled=${busyId === p.id} onClick=${() => overrule(p, "take")}
                        style=${{ padding: "3px 10px", borderRadius: "6px", border: 0, fontSize: "12px", fontWeight: 600, cursor: "pointer", whiteSpace: "nowrap" }}>
                        <${Icon.Check}/> ${p.status === "rejected" ? "Take it after all" : "Take it anyway"}</button>
                      ${p.status !== "rejected" && html`
                        <button className="sysadd-btn-cancel" disabled=${busyId === p.id} onClick=${() => overrule(p, "again")}
                          style=${{ padding: "3px 10px", borderRadius: "6px", fontSize: "12px", cursor: "pointer", whiteSpace: "nowrap" }}>Ask Caretaker again</button>`}
                    </span>`}
                  ${(p.images || []).some(im => im.exists) && html`
                    <div style=${{ display: "flex", flexWrap: "wrap", gap: "8px", marginTop: "4px" }}>
                      ${p.images.filter(im => im.exists).map(im => html`
                        <button key=${im.src} type="button" title="Preview image"
                          onClick=${() => typeof dispatchChatImageZoom === "function" && dispatchChatImageZoom(apiUrl(im.url), im.reason || p.title)}
                          style=${{ padding: 0, border: 0, background: "none", cursor: "zoom-in" }}>
                          <img src=${apiUrl(im.url)} alt=${im.reason || p.title} loading="lazy"
                            style=${{ width: hasChat ? "88px" : "140px", height: hasChat ? "66px" : "105px", objectFit: "cover", display: "block",
                                      borderRadius: "6px", border: "1px solid var(--border)" }}/>
                        </button>`)}
                    </div>`}
                </div>`;
            })}
            <div aria-hidden="true" style=${{ position: "sticky", bottom: 0, height: "28px", marginTop: "-18px", pointerEvents: "none",
                                              background: "linear-gradient(to bottom, transparent, var(--bg))" }}/>
          </div>
        </div>
      </div>
    </div>
  `, document.body);
}


/* Proposed items of some kinds, at the top of the place they would live
   (Custom fonts). Nothing when nothing of those kinds waits. */
function CaretakerProposed({ kinds, onOpenThread }) {
  const n = useCaretakerPending(kinds);
  if (!n) return null;
  return html`
    <div style=${{ display: "grid", gap: "8px", marginBottom: "36px", minWidth: 0 }}>
      <div className="ref-group-title">Proposed <span className="ref-group-count">${n}</span></div>
      <div style=${ckMeta}>Found by Caretaker's workers and checked by Caretaker. Reject drops it and tells Caretaker why.</div>
      <${CaretakerProposals} kinds=${kinds} onOpenThread=${onOpenThread} bare=${true}/>
    </div>`;
}


/* A card Caretaker puts in its chat: <caretaker-review run="..."> at the end
   of a run, <caretaker-review worker="..."> for a new worker to approve. */
function CaretakerReviewCard({ run, worker }) {
  return worker ? html`<${CaretakerWorkerCard} id=${worker}/>` : html`<${CaretakerRunCard} run=${run}/>`;
}

/* The end-of-run card: what passed review, with images, Caretaker's note on
   each, and Accept / Reject (findings: Got it / Not useful) right there. */
function CaretakerRunCard({ run }) {
  const [rows, setRows] = useState(null);
  const [busy, setBusy] = useState(null);
  const load = useCallback(async () => {
    if (!run) { setRows([]); return; }
    try {
      const r = await fetch(apiUrl(`/__caretaker/proposals?status=all&run=${encodeURIComponent(run)}`));
      const j = await r.json();
      setRows(r.ok ? (j.proposals || []) : []);
    } catch { setRows([]); }
  }, [run]);
  useEffect(() => {
    load();
    window.addEventListener("th:caretaker-changed", load);
    return () => window.removeEventListener("th:caretaker-changed", load);
  }, [load]);
  const decide = async (p, act) => {
    setBusy(p.id);
    try { if (await caretakerDecide(p, act)) await load(); }
    finally { setBusy(null); }
  };

  const box = { border: "1px solid var(--border)", borderRadius: "10px", background: "var(--surface)",
                margin: "8px 0", overflow: "hidden" };
  if (!rows) return html`<div style=${{ ...box, padding: "10px 12px", ...ckMeta }}>Loading the review…</div>`;
  const shown = rows.filter(p => p.status !== "dropped");
  const dropped = rows.length - shown.length;
  const btn = { padding: "3px 10px", borderRadius: "6px", fontSize: "12px", cursor: "pointer", whiteSpace: "nowrap" };
  return html`
    <div style=${box} data-caretaker-review=${run}>
      <div style=${{ ...ckMeta, padding: "8px 12px", borderBottom: shown.length ? "1px solid var(--border)" : "none" }}>
        Checked by Caretaker · ${shown.length} passed${dropped ? ` · ${dropped} dropped` : ""}
      </div>
      ${shown.map((p, i) => {
        const imgs = (p.images || []).filter(im => im.exists);
        const L = caretakerLabels(p);
        const decided = p.status === "accepted" || p.status === "rejected";
        return html`
          <div key=${p.id} style=${{ padding: "8px 12px", minWidth: 0,
                                       borderBottom: i < shown.length - 1 ? "1px solid var(--border)" : "none" }}>
            <div style=${{ minWidth: 0, display: "grid", gap: "2px" }}>
              <div style=${{ display: "flex", gap: "8px", alignItems: "baseline", minWidth: 0 }}>
                <span style=${{ fontWeight: 600, fontSize: "13px", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis",
                                flex: "0 0 auto", maxWidth: "100%" }}>${caretakerTitle(p)}</span>
                <code style=${{ ...ckMeta, fontFamily: "var(--font-mono)", overflow: "hidden", textOverflow: "ellipsis",
                                flex: "0 100 auto", minWidth: 0 }}>${caretakerChip(p)}</code>
              </div>
              <div style=${{ fontSize: "12px", color: "var(--text-muted)", lineHeight: 1.4 }}>${caretakerSentence(p.summary || (p.review && p.review.note))}</div>
              ${(p.font || imgs.length > 0) && html`
                <div style=${{ display: "flex", flexWrap: "wrap", gap: "6px", marginTop: "4px" }}>
                  ${p.font && html`<${CaretakerFontThumb} p=${p}/>`}
                  ${imgs.map(im => html`
                    <button key=${im.src} type="button" title="Preview image"
                      onClick=${(e) => { e.stopPropagation(); dispatchChatImageZoom(apiUrl(im.url), im.reason || p.title); }}
                      style=${{ flex: "0 0 auto", padding: 0, border: 0, background: "none", cursor: "zoom-in" }}>
                      <img src=${apiUrl(im.url)} alt=${im.reason || p.title} loading="lazy"
                        style=${{ width: "75px", height: "56px", objectFit: "cover", borderRadius: "6px", display: "block",
                                  border: "1px solid var(--border)" }}/></button>`)}
                </div>`}
              <span style=${{ display: "inline-flex", gap: "6px", alignItems: "center", marginTop: "4px" }}>
                ${decided
                  ? html`<span style=${ckMeta}>${p.status === "accepted" ? L.done : "Rejected"}</span>`
                  : html`
                    <button className="sysadd-btn-go" style=${btn} disabled=${busy === p.id} onClick=${() => decide(p, "accept")}>
                      <${Icon.Check}/> ${L.button}
                    </button>
                    <button className="sysadd-btn-cancel" style=${btn} disabled=${busy === p.id} onClick=${() => decide(p, "reject")}>Reject</button>`}
              </span>
            </div>
          </div>`;
      })}
      ${shown.length === 0 && html`<div style=${{ padding: "8px 12px", fontSize: "12px" }}>Nothing from this run passed.</div>`}
    </div>`;
}


/* Areas the custom workers belong to, in a stable order. */
/* Everyone on the team, from the daemon (falls back for a daemon that
   predates the team list). */
function caretakerTeam(st) {
  if (Array.isArray(st.team)) return st.team;
  return [
    { id: "muse", core: true, name: "Muse", area: "Design library",
      purpose: "Finds styles and techniques the library lacks and drafts them as entries with images" },
    { id: "backfill", core: true, name: "Image backfill", area: "Design library",
      purpose: "Draws the sample images some entries name but never got, so they stop showing blank" },
    ...(st.workers || [])];
}

function caretakerSentence(text) {
  const t = (text || "").trim();
  return t && !/[.!?]$/.test(t) ? t + "." : t;
}

function caretakerAreas(workers) {
  const seen = [];
  for (const w of workers || []) { const a = w.area || "Other"; if (!seen.includes(a)) seen.push(a); }
  return seen;
}

/* One custom worker in Jobs. A draft waits for Approve / Reject; an active
   worker has its switch, schedule, Run now and Remove. */
function CaretakerWorkerRow({ w, avail, busy, onRun }) {
  if (w.status === "draft") {
    return html`
      <div style=${{ display: "grid", gap: "2px", padding: "6px 12px", minWidth: 0, gridTemplateColumns: "minmax(0, 1fr)" }}>
        <div style=${{ ...ckRow, minWidth: 0 }}>
          <span style=${{ width: "50px", flex: "0 0 auto" }}/>
          <span style=${{ fontWeight: 700, fontSize: "13px", flex: "0 1 auto", minWidth: 0, overflow: "hidden",
                          textOverflow: "ellipsis", whiteSpace: "nowrap" }}>${w.name}</span>
          <span style=${{ marginLeft: "auto", display: "inline-flex", gap: "12px", flex: "0 0 auto" }}>
            <button className="th-git-link" style=${{ marginLeft: 0, color: "var(--text-muted)" }}
              onClick=${() => caretakerWorkerAction(w.id, "reject")}>Reject</button>
            <button className="th-git-link" style=${{ marginLeft: 0 }} onClick=${() => caretakerWorkerAction(w.id, "approve")}>Approve</button>
          </span>
        </div>
        <div style=${{ ...ckMeta, whiteSpace: "normal", paddingLeft: "60px" }}>New, waiting for your approval</div>
        <div style=${{ paddingLeft: "60px", minWidth: 0 }}><${CaretakerAbout} text=${caretakerSentence(w.purpose)}/></div>
      </div>`;
  }
  const job = { ...w, label: w.name };
  return html`<${CaretakerJobRow} job=${job} avail=${avail} busy=${busy}
    onToggle=${on => caretakerWorkerAction(w.id, "config", { enabled: on })} onRun=${onRun}
    more=${html`<button className="th-git-link" style=${{ marginLeft: 0, color: "var(--text-muted)" }}
      onClick=${() => caretakerWorkerAction(w.id, "remove")}>Remove</button>`}
    about=${html`<${CaretakerAbout} avail=${avail} text=${caretakerSentence(w.purpose)}/>`}/>`;
}

/* A finding's attached font (Font scout), loaded under its own alias so the
   preview never mixes with an installed family of the same name. */
const CK_FONT_LOADS = new Map();
function useCaretakerFont(p) {
  const font = p && p.font;
  const alias = font ? `ck-font-${p.id}` : "";
  const [state, setState] = useState(() => (alias && CK_FONT_LOADS.get(alias) === true ? "ready" : "loading"));
  useEffect(() => {
    if (!alias) return;
    if (typeof FontFace === "undefined") { setState("missing"); return; }
    let live = true;
    let job = CK_FONT_LOADS.get(alias);
    if (job === true) { setState("ready"); return; }
    if (!job) {
      job = Promise.allSettled((font.faces || []).map(f => new FontFace(alias, `url("${apiUrl(f.url)}")`,
        { weight: String(f.weight || 400), style: f.style || "normal", ...(f.stretch ? { stretch: f.stretch } : {}) })
        .load().then(x => { document.fonts.add(x); }))).then(rs => {
          if (!rs.some(r => r.status === "fulfilled")) { CK_FONT_LOADS.delete(alias); throw new Error("no face loaded"); }
          CK_FONT_LOADS.set(alias, true);
        });
      CK_FONT_LOADS.set(alias, job);
    }
    job.then(() => live && setState("ready"), () => live && setState("missing"));
    return () => { live = false; };
  }, [alias]);
  return { family: state === "ready" ? `"${alias}", var(--font-sans)` : "var(--font-sans)", state };
}

const CK_WEIGHT_NAMES = { 100: "Thin", 200: "ExtraLight", 300: "Light", 400: "Regular", 500: "Medium",
                          600: "SemiBold", 700: "Bold", 800: "ExtraBold", 900: "Black" };

/* The styles to show: each file's own, or a spread across a variable range. */
function caretakerFontStyles(font) {
  const out = [];
  for (const f of (font && font.faces) || []) {
    const style = f.style === "italic" ? "italic" : "normal";
    const range = String(f.weight || 400).split(/\s+/).map(Number);
    const ws = range.length > 1
      ? [...new Set([range[0], 400, 700, range[1]].filter(w => w >= range[0] && w <= range[1]))]
      : range;
    for (const w of ws) out.push({ weight: w, style });
  }
  out.sort((a, b) => (a.style === b.style ? a.weight - b.weight : a.style === "italic" ? 1 : -1));
  return out.filter((x, i) => !i || x.weight !== out[i - 1].weight || x.style !== out[i - 1].style).map(x => ({
    ...x, label: `${CK_WEIGHT_NAMES[Math.round(x.weight / 100) * 100] || x.weight}${x.style === "italic" ? " Italic" : ""}` }));
}

function CaretakerFontThumb({ p }) {
  const { family } = useCaretakerFont(p);
  return html`<span aria-hidden="true" style=${{ flex: "0 0 auto", width: "56px", height: "56px", borderRadius: "6px",
    display: "grid", placeItems: "center", background: "var(--surface-2)", fontFamily: family, fontSize: "26px",
    lineHeight: 1 }}>Aa</span>`;
}

function CaretakerFontSpecimen({ p }) {
  const { family, state } = useCaretakerFont(p);
  const styles = caretakerFontStyles(p.font);
  const base = styles.find(s => s.style === "normal" && s.weight >= 400) || styles[0] || { weight: 400, style: "normal" };
  const line = { fontFamily: family, fontWeight: base.weight, fontStyle: base.style, minWidth: 0 };
  return html`
    <div data-ck-font=${p.font.family} style=${{ border: "1px solid var(--border)", borderRadius: "8px", background: "var(--surface-2)",
      padding: "12px 14px", display: "grid", gap: "6px", minWidth: 0, overflow: "hidden",
      opacity: state === "loading" ? 0.5 : 1, transition: "opacity .2s" }}>
      <div style=${{ ...line, fontSize: "30px", lineHeight: 1.15, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>${p.font.family}</div>
      <div style=${{ ...line, fontSize: "15px", lineHeight: 1.4, overflowWrap: "anywhere" }}>The quick brown fox jumps over the lazy dog 0123456789</div>
      ${state === "missing"
        ? html`<div style=${ckMeta}>The preview could not load; the files are checked again when you add it.</div>`
        : html`<div style=${{ display: "flex", flexWrap: "wrap", columnGap: "14px", rowGap: "2px", fontSize: "12.5px", color: "var(--text)" }}>
            ${styles.map(s => html`<span key=${s.weight + s.style} style=${{ fontFamily: family, fontWeight: s.weight, fontStyle: s.style,
                                                                          whiteSpace: "nowrap" }}>${s.label}</span>`)}
          </div>`}
    </div>`;
}

/* The card Caretaker shows when the user asked for a new worker: what it
   would do, when, its limits and instructions, and Approve / Reject. It runs
   only after Approve. */
function CaretakerWorkerCard({ id }) {
  const [w, setW] = useState(null);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);
  const load = useCallback(async () => {
    try {
      const r = await fetch(apiUrl(`/__caretaker/workers/${encodeURIComponent(id)}`));
      const j = await r.json();
      setW(r.ok ? j.worker : { missing: true });
    } catch { setW({ missing: true }); }
  }, [id]);
  useEffect(() => {
    load();
    window.addEventListener("th:caretaker-changed", load);
    return () => window.removeEventListener("th:caretaker-changed", load);
  }, [load]);
  const act = async (a) => { setBusy(true); try { if (await caretakerWorkerAction(id, a)) await load(); } finally { setBusy(false); } };
  const box = { border: "1px solid var(--border)", borderRadius: "10px", background: "var(--surface)", margin: "8px 0", overflow: "hidden" };
  if (!w) return html`<div style=${{ ...box, padding: "10px 12px", ...ckMeta }}>Loading the worker…</div>`;
  if (w.missing) return html`<div style=${{ ...box, padding: "10px 12px", ...ckMeta }}>This worker no longer exists.</div>`;
  const state = { draft: "", active: `Approved. ${caretakerScheduleText(w)}.`, rejected: "Rejected.", removed: "Removed." }[w.status] || "";
  const meta = { display: "grid", gridTemplateColumns: "86px minmax(0, 1fr)", gap: "4px 10px", fontSize: "12px", alignItems: "baseline" };
  return html`
    <div style=${box} data-caretaker-worker=${id}>
      <div style=${{ ...ckMeta, padding: "8px 12px", borderBottom: "1px solid var(--border)" }}>New worker · ${w.area}</div>
      <div style=${{ padding: "10px 12px", display: "grid", gap: "8px", minWidth: 0 }}>
        <div style=${{ fontWeight: 700, fontSize: "14px" }}>${w.name}</div>
        <div style=${meta}>
          <span style=${{ color: "var(--text-muted)" }}>Does</span><span>${w.purpose}</span>
          <span style=${{ color: "var(--text-muted)" }}>Runs</span>
          <span>${w.cadence === "weekly" ? `Weekly, ${CK_WEEKDAYS[w.weekday] || ""} at ${String(w.hour).padStart(2, "0")}:00`
                 : w.cadence === "daily" ? `Daily at ${String(w.hour).padStart(2, "0")}:00` : "Only when you press Run now"}, up to ${w.maxFindings} findings each time</span>
          <span style=${{ color: "var(--text-muted)" }}>Delivers</span><span>Read-only findings, checked by Caretaker before you see them</span>
          <span style=${{ color: "var(--text-muted)" }}>You asked</span><span style=${{ overflowWrap: "anywhere" }}>${w.request}</span>
        </div>
        <div>
          <button className="th-git-link" style=${{ marginLeft: 0, padding: 0 }} onClick=${() => setOpen(o => !o)}>
            ${open ? "Hide its instructions" : "Show its instructions"}</button>
          ${open && html`<div style=${{ marginTop: "6px", padding: "8px 10px", background: "var(--surface-2)", borderRadius: "8px",
                                         fontSize: "12px", lineHeight: 1.5, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>${w.brief}</div>`}
        </div>
      </div>
      <div style=${{ ...ckRow, padding: "8px 12px", borderTop: "1px solid var(--border)", justifyContent: "flex-end" }}>
        ${w.status === "draft"
          ? html`
            <button className="sysadd-btn-go" style=${{ padding: "3px 10px", borderRadius: "6px", fontSize: "12px", cursor: "pointer" }}
              disabled=${busy} onClick=${() => act("approve")}><${Icon.Check}/> Approve</button>
            <button className="sysadd-btn-cancel" style=${{ padding: "3px 10px", borderRadius: "6px", fontSize: "12px", cursor: "pointer" }}
              disabled=${busy} onClick=${() => act("reject")}>Reject</button>`
          : html`<span style=${ckMeta}>${state}</span>`}
      </div>
    </div>`;
}
