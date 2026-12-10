"""Caretaker: a manager agent that looks after the catalog while the
daemon runs. The user talks ONLY to the manager; the manager sends workers
out, vets what they bring back, and shows the user only what passes.

  Caretaker  The manager: one agent thread (system scope, section
             "caretaker"). ONE thread on screen, a FRESH session per run:
             each run starts with a handoff marker (the compact-by-handoff
             machinery in serve.py) so the model never replays earlier runs.
             What carries over lives in small files instead (taste brief,
             rejections, drops, run summaries), handed over by
             GET /__caretaker/context.
  muse       A research worker (.claude/agents/caretaker-muse.md) the manager
             dispatches as a subagent. It drafts new entries with sample
             images through GET /__caretaker/worker + the proposal endpoints.
  backfill   Daemon-side: draws the sample images that catalog entries
             declare in their `images:` frontmatter but never got, then wakes
             the manager to review them.

Proposal states: draft (worker output, hidden from the user) -> pending (the
manager approved it; shows in Catalog > Proposed) -> accepted /
rejected (the user). The manager can also send a draft back once (revise) or
drop it (dropped, logged for the workers).

Storage (survives app updates: the workspace, not the install):
  <workspace>/.caretaker/caretaker.json   config (user) + state (daemon)
  <workspace>/.caretaker/muse-brief.md    lasting direction, agent-curated
  <workspace>/.caretaker/rejections.jsonl one line per user Reject
  <workspace>/.caretaker/drops.jsonl      one line per manager drop
  <workspace>/.caretaker/proposals/<id>/  proposal.json + entry .md + images
  <workspace>/.caretaker/accepted/        copies of accepted files, put back
                                          on boot if an app update removed
                                          them from the install's library
  <tmp>/woven-muse/<run>/                 the agent's only writable place

Accept is deterministic daemon code, never the agent: copy into
INSTALL_ROOT/catalog/, rebuild the generated indexes, add the
PROTOTYPE.md roster line for aesthetics and styles.

serve.py binds this module at import (bind) and routes /__caretaker* here.
Everything from serve is read off `S` at call time.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import uuid

import catalog as _catalog
import media as _media

S = None  # the serve module


def bind(serve_module) -> None:
    """First binder wins. The daemon runs serve.py as __main__ and binds here
    at import. kinds/capabilities.py later imports a SECOND copy of serve.py
    under the name "serve" (_editor_import), and that copy's top level calls
    bind again: while it loads it lacks most globals, and once loaded it has
    its own empty RUNS, so it must never replace the real daemon module."""
    global S
    if S is None:
        S = serve_module


_LOCK = threading.RLock()

# Catalog families the muse may propose for. `images` is the convention the
# existing entries follow (filename template, the `reason` line, aspect).
# Which families have a generated index comes from editor/catalog.py.
FAMILIES = {
    "aesthetic": {
        "label": "Aesthetics",
        "exemplar": "aesthetic-y2k-memphis-loud.md",
        "images": [("{slug}-ui.png", "Aesthetic vocabulary in UI.", "1:1"),
                   ("{slug}-isolated.png", "Signature motif, isolated.", "1:1")],
        "roster": True,
        "note": "The cultural identity: era, movement, subculture. Needs Tag, Canonical "
                "references, Cultural identity, an oklch Palette anchor and a Failure mode, "
                "like the exemplar.",
    },
    "style": {
        "label": "Styles",
        "exemplar": "style-aurorism.md",
        "images": [("{slug}-ui.png", "Style surface UI mockup.", "1:1"),
                   ("{slug}-isolated.png", "Signature surface, isolated.", "1:1")],
        "roster": True,
        "note": "The surface treatment (how components are drawn), independent of era.",
    },
    "illust": {
        "label": "Illustration",
        "exemplar": "illust-saul-bass-cutout.md",
        "images": [("{slug}.png", "Illustration style sample.", "1:1")],
        "note": "Frontmatter styleId / name / category / subCategory / role / pairsPrototypes / "
                "notForUseWhen, then Visual signatures and Prompt keywords.",
    },
    "photo": {
        "label": "Photography",
        "exemplar": "photo-golden-hour-indoor-warm.md",
        "images": [("{slug}.png", "Photography style sample.", "1:1")],
        "note": "",
    },
    "material": {
        "label": "Materials",
        "exemplar": "material-ceramic-glaze.md",
        "images": [("{slug}.png", "Material fidelity sample.", "1:1")],
        "note": "See material-risograph.md too for scope / fxStack.",
    },
    "shader": {
        "label": "Shaders",
        "exemplar": "shader-bokeh-blur.md",
        "images": [("{slug}.png", "Shader fill preview.", "16:9")],
        "note": "",
    },
    "motion": {
        "label": "Motion scenes",
        "exemplar": "motion-ambient-loop-atmosphere.md",
        "images": [("{slug}-ui.png", "Motion technique UI mockup.", "16:9"),
                   ("{slug}-isolated.png", "Signature technique, isolated.", "16:9")],
        "note": "",
    },
}

# Nothing runs on a timer until the user picks a schedule: cadence "none"
# means Run now only. weekday/hour are just what the picker starts from.
CADENCES = ("none", "daily", "weekly")
DEFAULT_CONFIG = {
    "muse": {"enabled": False, "cadence": "none", "weekday": 0, "hour": 9,
             "families": ["aesthetic", "illust", "material", "shader"],
             "perRun": 5, "maxImages": 8, "maxVideos": 2, "enabledAt": None},
    "backfill": {"enabled": False, "cadence": "none", "weekday": 0, "hour": 3,
                 "perRun": 6, "enabledAt": None},
}

# The team. Every worker, built in or added later, is described the same way:
# what it is for, what it delivers and how it runs. The Caretaker's
# instructions are generated from this list and from each worker's own files,
# never written per worker. Muse and Image backfill are built in; the others
# live in <root>/workers/<id>/ (see the custom workers section).
CORE_WORKERS = {
    "muse": {"name": "Muse", "area": "Catalog", "delivers": ["entry", "image"], "runner": "agent",
             "agent": "caretaker-muse",
             "purpose": "Researches current visual culture and drafts new catalog entries (styles, "
                        "aesthetics, materials, shaders) with samples to choose from: real captures and "
                        "generated takes"},
    "backfill": {"name": "Image backfill", "area": "Catalog", "delivers": ["image"], "runner": "daemon",
                 "purpose": "Draws the sample images some catalog entries name but never got, so they stop "
                            "showing blank"},
}
JOB_LABELS = {k: v["name"] for k, v in CORE_WORKERS.items()}

# Where Muse starts its research: sites the user trusts, by area, a few per
# run (least recently used first, so every site comes round). A site marked
# signIn is read in the Woven browser with the user's logins; without that
# browser it is skipped. The list is the user's to edit (Capabilities >
# Caretaker); the seed is used only until they first change it.
SOURCE_AREAS = {
    "vibe": {"label": "Vibe and motion", "families": ["aesthetic", "style", "material", "shader", "motion"]},
    "layout": {"label": "Layout and patterns", "families": ["shell", "recipe", "motion"]},
    "brand": {"label": "Brand and image", "families": ["aesthetic", "photo", "illust"]},
}
DEFAULT_SOURCES = [
    ("https://noiced.com/", "Noiced", ["vibe"], False),
    ("https://posts.design/", "Posts", ["vibe"], False),
    ("https://motionin.design/", "Motion in design", ["vibe"], False),
    ("https://recent.design/", "Recent", ["vibe", "layout"], False),
    ("https://www.inspora.design/", "Inspora", ["vibe"], False),
    ("https://x.com/i/communities/1670368534373777409", "X design community", ["vibe"], True),
    ("https://vgpu.sh/", "vgpu", ["vibe"], False),
    ("https://canvasui.dev/components", "Canvas UI", ["vibe", "layout"], False),
    ("https://mesh3d.gallery/", "Mesh3D gallery", ["vibe", "layout", "brand"], False),
    ("https://60fps.design/", "60fps", ["vibe", "layout"], False),
    ("https://refero.design/", "Refero", ["layout"], True),
    ("https://layers.to/explore", "Layers", ["layout"], False),
    ("https://www.figma.com/community/feed", "Figma community", ["layout"], True),
    ("https://collectui.com/", "Collect UI", ["layout"], False),
    ("https://visualjournal.it/", "Visual Journal", ["brand"], False),
    ("https://logosystem.co/", "Logo System", ["brand"], False),
    ("https://www.rebrand.gallery/", "Rebrand gallery", ["brand"], False),
    ("https://www.deck.gallery/", "Deck gallery", ["brand"], False),
]
SOURCES_MAX = 80
SOURCES_PER_RUN = 6

# Several takes per find, side by side for the user to keep or drop: real
# captures from the sources first, generated takes to fill. "More like my
# keepers" brings up to MORE_TAKES new ones; accepting keeps only keepers.
SAMPLES_FIRST = 6
SAMPLES_MAX = 9
MORE_TAKES = 3
# Families whose point is movement: a draft there needs at least one sample
# that moves (a video, or a YouTube, Vimeo or X post), not only stills.
MOVING_FAMILIES = ("motion", "shader")
# A generated video take: only for those families, one per draft, a few per
# run (config muse.maxVideos; each is a paid render of some minutes).
VIDEOS_PER_RUN = 2
VIDEO_TAKE_S = 4
VIDEO_CALL_S = 960
SLUG_OK = re.compile(r"^[a-z0-9][a-z0-9-]{2,90}$")
BRIEF_MAX = 4000
IMAGE_WAIT_S = 100


# ── storage ────────────────────────────────────────────────────────────────

def _root() -> str:
    return os.path.join(S.WORKSPACE_DIR or S.INSTALL_ROOT, ".caretaker")


def _lib_dir() -> str:
    return os.path.join(S.INSTALL_ROOT, "catalog")


def _p(*parts) -> str:
    return os.path.join(_root(), *parts)


def _read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _write_json(path, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def _append_jsonl(path, row) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _read_jsonl(path) -> list:
    rows = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except Exception:
                        pass
    except FileNotFoundError:
        pass
    return rows


def load() -> dict:
    """{config: {muse, backfill}, state: {threadRunId, jobs, runs, sourceUse},
    sources: [...]}"""
    d = _read_json(_p("caretaker.json"), {})
    cfg = {}
    for job, dflt in DEFAULT_CONFIG.items():
        cur = dict(dflt)
        cur.update((d.get("config") or {}).get(job) or {})
        cfg[job] = cur
    st = d.get("state") or {}
    st.setdefault("threadRunId", None)
    st.setdefault("jobs", {})
    st.setdefault("runs", {})
    for job in DEFAULT_CONFIG:
        st["jobs"].setdefault(job, {})
    st.setdefault("sourceUse", {})
    sources = d.get("sources")
    if not isinstance(sources, list):
        sources = [_source_row({"url": u, "label": lab, "areas": areas, "signIn": sign})
                   for u, lab, areas, sign in DEFAULT_SOURCES]
    return {"config": cfg, "state": st, "sources": sources}


def _source_id(url: str) -> str:
    u = urllib.parse.urlparse(url)
    return re.sub(r"[^a-z0-9]+", "-", (u.netloc + u.path).lower().replace("www.", "", 1)).strip("-")[:80]


def _source_row(s: dict) -> dict:
    """One source, checked: an http(s) link, a short label, at least one area."""
    url = str(s.get("url") or "").strip()
    if not re.match(r"^https?://[^\s/]+\.[^\s]+$", url):
        raise ValueError("A source needs a full link (https://...): %r" % url[:80])
    areas = [a for a in s.get("areas") or [] if a in SOURCE_AREAS] or ["vibe"]
    host = urllib.parse.urlparse(url).netloc.replace("www.", "", 1)
    label = re.sub(r"\s+", " ", str(s.get("label") or "").strip())[:60] or host
    return {"id": _source_id(url), "url": url, "label": _undash(label), "areas": areas,
            "signIn": bool(s.get("signIn")), "on": s.get("on") is not False}


def save(d: dict) -> None:
    runs = d["state"].get("runs") or {}
    if len(runs) > 40:   # keep the newest 40 run records
        keep = sorted(runs.items(), key=lambda kv: kv[1].get("startedAt") or 0)[-40:]
        d["state"]["runs"] = dict(keep)
    _write_json(_p("caretaker.json"), d)


def _undash(s):
    """The library's house rule: no em or en dashes anywhere."""
    if not isinstance(s, str):
        return s
    return re.sub(r"[ \t]*\u2014[ \t]*", " - ", s).replace("\u2013", "-")


def _brief() -> str:
    try:
        with open(_p("muse-brief.md"), encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


def _set_brief(text: str) -> str:
    text = _undash((text or "").strip())[:BRIEF_MAX]
    os.makedirs(_root(), exist_ok=True)
    with open(_p("muse-brief.md"), "w", encoding="utf-8") as f:
        f.write(text + ("\n" if text else ""))
    return text


# ── schedule ───────────────────────────────────────────────────────────────

def _slot_before(cfg: dict, now: datetime.datetime) -> datetime.datetime:
    """The most recent scheduled moment at or before `now` (local time)."""
    hour = max(0, min(23, int(cfg.get("hour") or 0)))
    slot = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if cfg.get("cadence") == "weekly":
        back = (slot.weekday() - int(cfg.get("weekday") or 0)) % 7
        slot -= datetime.timedelta(days=back)
        if slot > now:
            slot -= datetime.timedelta(days=7)
    elif slot > now:
        slot -= datetime.timedelta(days=1)
    return slot


def _scheduled(cfg: dict) -> bool:
    return cfg.get("cadence") in ("daily", "weekly")


def _next_slot(cfg: dict, now: datetime.datetime) -> datetime.datetime:
    step = datetime.timedelta(days=7 if cfg.get("cadence") == "weekly" else 1)
    return _slot_before(cfg, now) + step


def _due(cfg: dict, jstate: dict, now: datetime.datetime) -> bool:
    """A slot passed since the job last ran and since it was switched on.
    Only slots after `enabledAt` count, so switching a job on does not fire it
    at once (Run now is for that), but a slot missed while Woven was closed
    still runs on the next start."""
    if not cfg.get("enabled") or not _scheduled(cfg):
        return False
    slot = _slot_before(cfg, now).timestamp()
    since = max(float(jstate.get("lastRunAt") or 0), float(cfg.get("enabledAt") or 0))
    return slot > since


# ── threads ────────────────────────────────────────────────────────────────

def _state_for(run_id):
    if not run_id:
        return None
    with S.RUNS_LOCK:
        st = S.RUNS.get(run_id)
    if st is None:
        try:
            st = S._rehydrate_system_run(run_id)
        except Exception:
            st = None
    return st


def _thread_busy(st) -> bool:
    if st is None:
        return False
    proc = getattr(st, "proc", None)
    if proc is not None and proc.poll() is None and not getattr(st, "turn_done", False):
        return True
    return bool(getattr(st, "msg_queue", None))


def _build_busy() -> bool:
    """A project thread is mid-turn. Scheduled runs wait so they never compete
    with the user's own work; Run now does not wait."""
    with S.RUNS_LOCK:
        states = list(S.RUNS.values())
    for st in states:
        if getattr(st, "scope", None) == "system":
            continue
        if _thread_busy(st):
            return True
    return False


def _self_post(path: str, body: dict, timeout: int = 120):
    req = urllib.request.Request(
        "http://127.0.0.1:%s%s" % (S.PORT, path),
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8") or "{}")
        except Exception:
            return e.code, {"error": str(e)}
    except Exception as e:
        return 0, {"error": str(e)}


RUNTIME_NAMES = {"claude": "Claude Code", "codex": "Codex", "opencode": "OpenCode", "gemini": "Gemini CLI"}


def runtime() -> str:
    """The agent CLI the Caretaker and its team run on: the user's agent CLI
    (Settings > Default models > Chat/agent), the one builds use too."""
    rt = S._agent_default_runtime()
    return rt if rt in S.AGENT_DEFS else "claude"


def _agent_model():
    """The Settings agent default model (it belongs to runtime()'s provider);
    None lets the CLI pick."""
    try:
        return S._agent_default_model() or None
    except Exception:
        return None


def _thread():
    """(id, state) of the Caretaker's thread on the current CLI. A session
    cannot move between CLIs, so when the user switched agent CLIs in
    Settings the old thread is set aside (once it is idle) and the next
    message starts a new one."""
    tid = load()["state"].get("threadRunId")
    st = _state_for(tid) if tid else None
    if st is None or getattr(st, "agent_id", None) in (None, runtime()) or _thread_busy(st):
        return (tid if st is not None else None), st
    with _LOCK:
        d = load()
        if d["state"].get("threadRunId") == tid:
            d["state"]["threadRunId"] = None
            d["state"]["resumeQueue"] = [k for k in (d["state"].get("resumeQueue") or []) if k != "chat"]
            save(d)
    return None, None


THREAD_TITLE = "Caretaker"
_HANDOFF = (
    "Caretaker thread. Every run starts a FRESH session on purpose, so nothing "
    "from earlier runs is in your context. What carries over lives in the "
    "caretaker files, and the run context endpoint hands you all of it: the "
    "user's taste brief, rejections, your own drops and short summaries of "
    "recent runs. Start by fetching that context.")


def _fresh_session(st, run_key: str, label: str) -> None:
    """Retire the thread's current session with a handoff marker, so the next
    message seeds a fresh one (same thread on screen, small context)."""
    with st.lock:
        events = list(st.events)
    last = next((e for e in reversed(events) if e.get("type") == "agent"
                 and isinstance(e.get("data"), dict) and e["data"].get("type") == "compact"), None)
    if not st.session_id and last is not None and last["data"].get("reason") == "caretaker" \
            and S.context_policy.event_watermark(events) == last.get("seq"):
        return   # already at a fresh boundary (an earlier start that never resumed)
    try:
        ctx = S._run_context_tokens(st)
    except Exception:
        ctx = None
    covered = S.context_policy.event_watermark(events)
    info = S._compact_commit(st, _HANDOFF, ctx, "caretaker", covered,
                             extra={"label": label, "runKey": run_key})
    if info.get("deferred"):
        raise RuntimeError("the Caretaker thread is busy")
    proc = getattr(st, "proc", None)
    deadline = time.time() + 12
    while proc is not None and proc.poll() is None and time.time() < deadline:
        time.sleep(0.25)


def _run_record(job: str, trigger: str, focus: str = "") -> str:
    key = "%s-%s-%s" % (job if job in ("muse", "backfill") else "work", time.strftime("%Y%m%d-%H%M"),
                        uuid.uuid4().hex[:4])
    with _LOCK:
        d = load()
        d["state"]["runs"][key] = {"key": key, "job": job, "trigger": trigger,
                                   "focus": _undash(str(focus or "").strip())[:600],
                                   "startedAt": time.time(), "status": "running",
                                   "proposals": 0, "images": 0, "approved": 0, "dropped": 0,
                                   "summary": "", "round": 1,
                                   # set when the Caretaker is handed the run to check
                                   "wokenAt": None}
        if trigger != "chat":
            d["state"]["jobs"].setdefault(job, {})["lastRunAt"] = time.time()
            d["state"]["jobs"][job]["lastRunKey"] = key
        save(d)
    return key


def _finish_run(key: str, status: str, summary: str = "") -> None:
    with _LOCK:
        d = load()
        r = d["state"]["runs"].get(key)
        if not r:
            return
        r["status"] = status
        r["finishedAt"] = time.time()
        if summary:
            r["summary"] = _undash(summary)[:2000]
        d["state"]["jobs"].setdefault(r["job"], {})["lastStatus"] = status
        save(d)
    if summary:
        _append_jsonl(_p("runs.jsonl"), {"key": key, "job": r["job"], "at": time.time(),
                                         "status": status, "summary": _undash(summary)[:2000],
                                         "proposals": r.get("proposals", 0),
                                         "images": r.get("images", 0),
                                         "approved": r.get("approved", 0),
                                         "dropped": r.get("dropped", 0)})


def _when(ts) -> str:
    return datetime.datetime.fromtimestamp(ts).strftime("%b %d").replace(" 0", " ")


def _wake_message(key: str, job: str, trigger: str, drafts: int = 0) -> str:
    """Hands a finished run to the Caretaker to check."""
    name = job_label(job)
    asked = [p for p in list_proposals("draft") if p.get("runKey") == key and p.get("userNote")]
    if asked:
        head = "The user asked you to look again at %s from %s's run `%s`" % (
            ", ".join(p.get("title") or p["id"] for p in asked), name, key)
    elif drafts:
        head = "%s finished run `%s`: %d draft%s to check" % (name, key, drafts, "" if drafts == 1 else "s")
    else:
        head = "%s finished run `%s` with nothing to show, and the user asked for it" % (name, key)
    return ("%s. Fetch your run context first and follow it:\n"
            "`curl -sS \"$TH_DAEMON_URL/__caretaker/context?run=%s\"`" % (head, key))


def _title_thread(tid: str, st=None) -> None:
    """Threads created before the manager existed are titled Muse."""
    try:
        if st is not None and getattr(st, "title", None) != THREAD_TITLE:
            st.title = THREAD_TITLE
        path = S._system_run_titles_path()
        if S._run_titles_load(path).get(tid) != THREAD_TITLE:
            S._run_titles_set(path, tid, THREAD_TITLE)
    except Exception:
        pass


def ensure_thread(intro: bool = True):
    """The Caretaker thread id, creating the thread (with a short intro turn)
    when there is none yet. Returns (runId, error)."""
    tid, st = _thread()
    if st is not None:
        _title_thread(tid, st)
        return tid, None
    if not intro:
        return None, None
    text = ("The user opened the Caretaker chat. Fetch your context first:\n"
            "`curl -sS \"$TH_DAEMON_URL/__caretaker/context?chat=1\"`\n"
            "then introduce yourself in two or three lines (what you look after, "
            "when the next run is, what is waiting for review) and wait for them.")
    return _create_thread(text)


def _create_thread(text: str):
    code, body = _self_post("/__run", {
        "scope": "system", "section": "caretaker", "prompt": text, "title": THREAD_TITLE,
        "agentId": runtime(), "kind": "freeform", "permissionMode": "bypassPermissions",
        "auto": "caretaker", **({"model": _agent_model()} if _agent_model() else {}),
    })
    rid = body.get("runId") if 200 <= code < 300 else None
    if not rid:
        return None, body.get("error") or "could not start the Caretaker thread (HTTP %s)" % code
    with _LOCK:
        d = load()
        d["state"]["threadRunId"] = rid
        save(d)
    return rid, None


def _close_lost_jobs(st) -> None:
    """Close the jobs of an agent that is gone. A subagent lives inside its
    thread's CLI process, so once that process is gone (the daemon stopped
    mid-review, every restart reloads such a job as `unknown`) the job can
    never finish. Left open, it holds the thread busy for good: the fresh
    session the handoff needs refuses while a job is open, so no run ever
    reaches the Caretaker again. Closed the way Stop closes them."""
    if st is None:
        return
    proc = getattr(st, "proc", None)
    gone = proc is None or proc.poll() is not None
    with st.lock:
        lost = [dict(j) for j in st.jobs.values()
                if j.get("source") == "native" and j.get("status") not in S.run_jobs.TERMINAL
                and (gone or j.get("status") == "unknown")]
    for job in lost:
        st.append("agent", {**job, "status": "stopped", "detail": "its agent stopped with the daemon"})
    if lost:
        print("[caretaker] closed %d job%s left open by a stopped agent" % (
            len(lost), "" if len(lost) == 1 else "s"), flush=True)


def _handoff_busy(st) -> bool:
    """Busy by the rule the handoff itself applies (serve _compact_commit):
    mid-turn, or one of its agents still at work. Checking less made the
    loop retry a refused handoff every minute while the queue never moved."""
    if st is None:
        return False
    _close_lost_jobs(st)
    return _thread_busy(st) or bool(S._pending_run_jobs(st))


def _manager_busy() -> bool:
    return _handoff_busy(_thread()[1])


def _wake_manager(key: str, text: str, label: str) -> dict:
    """Hand a run to the manager: a fresh session in the one Caretaker thread
    (or the thread itself, the first time) whose first message is `text`."""
    tid, st = _thread()
    if _handoff_busy(st):
        return {"ok": False, "error": "Caretaker is busy in its thread; try again when it is idle", "busy": True}
    with _LOCK:
        d = load()
        if d["state"]["runs"].get(key):
            d["state"]["runs"][key]["wokenAt"] = time.time()
            save(d)
    if st is None:
        rid, err = _create_thread(text)
        if err:
            return {"ok": False, "error": err}
        return {"ok": True, "runKey": key, "threadRunId": rid}
    _title_thread(tid, st)
    try:
        _fresh_session(st, key, label)
    except Exception as e:
        return {"ok": False, "error": "could not start a fresh session: %s" % e}
    code, body = _self_post("/__run/%s/resume" % tid, {"text": text, "auto": "caretaker"})
    if not (200 <= code < 300):
        return {"ok": False, "error": body.get("error") or "HTTP %s" % code}
    return {"ok": True, "runKey": key, "threadRunId": tid}


def start_muse(trigger: str) -> dict:
    return start_job("muse", trigger)


def _try_reviews() -> None:
    """Hand finished runs to the Caretaker to check, one at a time, whenever
    its thread is idle (a conversation in progress always comes first)."""
    d = load()
    queue = list(d["state"].get("reviewQueue") or [])
    if not queue or _manager_busy() or not availability()["muse"]["ok"]:
        return
    # a failed review waits out its retry delay; the runs behind it do not
    key = next((k for k in queue if (d["state"]["runs"].get(k) or {}).get("retryAt", 0) <= time.time()), None)
    if key is None:
        return
    run = d["state"]["runs"].get(key)
    drafts = len([p for p in list_proposals("draft") if p.get("runKey") == key])
    if run and (drafts or run.get("trigger") == "chat"):
        text = _wake_message(key, run["job"], run.get("trigger") or "", drafts)
        if run.get("retryReason"):
            text += ("\nYour last check of this run failed before it finished (%s). Verdicts you already "
                     "saved are kept: check only the drafts still waiting." % run["retryReason"])
        res = _wake_manager(key, text, "%s results, %s" % (job_label(run["job"]), _when(time.time())))
        if not res.get("ok"):
            return   # stays queued; next tick tries again
    elif run:
        _finish_run(key, "done", run.get("summary") or (run.get("workerReport") or "").strip()[:600]
                    or "Nothing left to review.")
    with _LOCK:
        d = load()
        d["state"]["reviewQueue"] = [k for k in (d["state"].get("reviewQueue") or []) if k != key]
        save(d)


def _reconcile_runs() -> None:
    """A run the manager was given still has to end when its thread goes idle
    without a report, or it would show as running forever."""
    d = load()
    resuming = set(d["state"].get("resumeQueue") or []) | set(d["state"].get("reviewQueue") or [])
    # Only runs the Caretaker holds; a worker still at work is not its to end.
    open_runs = [r for r in d["state"]["runs"].values()
                 if r.get("wokenAt") and r["key"] not in resuming and (
                     r.get("status") == "reviewing" or (r.get("status") == "running" and not r.get("workerRunId")
                                                        and r.get("job") != "backfill"))]
    if not open_runs or _manager_busy():
        return
    failed_key, failure = _manager_turn_failure()
    for r in open_runs:
        if time.time() - (r.get("wokenAt") or 0) > 180:
            left = len([p for p in list_proposals("draft") if p.get("runKey") == r["key"]])
            if left and failure and failed_key == r["key"]:
                _queue_review_retry(r["key"], failure)
                continue
            _finish_run(r["key"], "ended", "%d draft%s left unreviewed." % (left, "" if left == 1 else "s")
                        if left else "")


# A review whose turn failed (an API error, a dead stream) is tried again,
# with no limit: drafts left unreviewed never reach the user. The wait grows
# so a provider outage is not hammered every minute.
REVIEW_RETRY_WAITS = (300, 600, 1200, 3600)


def _manager_turn_failure():
    """(run key, reason) when the Caretaker's latest turn failed before it
    finished; (None, "") when it ended normally or is not about a run."""
    st = _thread()[1]
    if st is None:
        return None, ""
    with st.lock:
        events = list(st.events)
    _, failure = _worker_report(st)
    return (_turn_run_key(events), failure) if failure else (None, "")


def _queue_review_retry(key: str, reason: str) -> None:
    with _LOCK:
        d = load()
        r = d["state"]["runs"].get(key)
        if not r:
            return
        tries = int(r.get("reviewRetries") or 0) + 1
        wait = REVIEW_RETRY_WAITS[min(tries, len(REVIEW_RETRY_WAITS)) - 1]
        r.update(status="reviewing", reviewRetries=tries, retryAt=time.time() + wait,
                 retryReason=_undash(reason)[:300])
        q = d["state"].get("reviewQueue") or []
        if key not in q:
            q.append(key)
        d["state"]["reviewQueue"] = q
        save(d)
    print("[caretaker] review of %s failed (%s); trying again in %d min" % (key, reason[:80], wait // 60),
          flush=True)


def review_retries() -> list:
    """Runs whose review failed and is being tried again, for the UI toast."""
    d = load()
    out = []
    for k in d["state"].get("reviewQueue") or []:
        r = d["state"]["runs"].get(k) or {}
        if r.get("retryReason") and r.get("status") in ("reviewing", "running"):
            out.append({"key": k, "job": job_label(r.get("job") or ""), "reason": r["retryReason"],
                        "tries": r.get("reviewRetries") or 0, "retryAt": r.get("retryAt") or 0})
    # a retry in progress: the run was handed back and its turn is running
    for r in d["state"]["runs"].values():
        if r.get("retryReason") and r.get("status") == "reviewing" and r["key"] not in (
                d["state"].get("reviewQueue") or []):
            out.append({"key": r["key"], "job": job_label(r.get("job") or ""), "reason": r["retryReason"],
                        "tries": r.get("reviewRetries") or 0, "retryAt": 0, "now": True})
    return out


# ── workers at work: every run is its own background agent ───────────────
#
# A run's worker is a separate agent process, not a subagent inside the
# Caretaker's reply: the Caretaker hands work off and stays free to talk. When
# the worker finishes, the run waits in reviewQueue until the Caretaker's
# thread is idle, then the Caretaker checks the drafts and shows the user
# what passes. One send-back per run: the worker fixes those drafts in the
# background and the Caretaker checks them once more.

WORKER_SECTION = "caretaker-work"   # their transcripts; never listed as threads


def _member(job: str):
    return next((m for m in team() if m["id"] == job), None)


def _deny(args: list, tools) -> None:
    """Add tools to the spawn's --disallowedTools list."""
    if "--disallowedTools" in args:
        i = args.index("--disallowedTools") + 1
        args[i:i] = [t for t in tools if t not in args]
    else:
        args += ["--disallowedTools", *tools]


def _worker_prompt(key: str, why: str = "start") -> str:
    brief = "`curl -sS \"$TH_DAEMON_URL/__caretaker/worker?run=%s\"`" % key
    if why == "redo":
        return ("Run key: %s. The Caretaker sent some of your drafts back. Fetch your brief, which lists them "
                "with what to fix: %s. Fix only those, then report what you changed." % (key, brief))
    if why == "resume":
        return ("Run key: %s. A daemon restart cut your work off. Fetch your brief, which lists what you "
                "already delivered: %s. Finish the rest, then report." % (key, brief))
    return ("Run key: %s. Fetch your brief first and follow it: %s. Your final message is your report "
            "to the Caretaker." % (key, brief))


def _worker_args(spec: str, model: str, worker: bool = True) -> list:
    """A worker's claude args: no subagents or edits, its spec as the system
    prompt, the workspace and install readable. worker=False is the image
    checker: it only reads, never the browser or the web."""
    defs = S.AGENT_DEFS["claude"]
    args = list(defs["args"])
    _deny(args, ("Task", "Agent", "Edit", "MultiEdit", "NotebookEdit"))
    if not worker:
        _deny(args, ("Write", "WebSearch", "WebFetch"))
    # With the Woven browser on, workers research in it, signed in, and only
    # read there (agent_browser.py): no input tools.
    browser = S._agent_browser.caretaker_spawn_args() if worker else []
    if browser:
        args += browser
        _deny(args, S._agent_browser.caretaker_denied_tools())
    args += S._agent_model_spawn_args("claude", defs, model, resolved=True)
    args += ["--allow-dangerously-skip-permissions", "--dangerously-skip-permissions",
             "--append-system-prompt", spec]
    root = S.WORKSPACE_DIR or S.INSTALL_ROOT
    for extra in sorted({root, S.INSTALL_ROOT}):
        args += ["--add-dir", extra]
    return args


def _agent_spec(agent: str) -> str:
    with open(os.path.join(S.INSTALL_ROOT, ".claude", "agents", agent + ".md"), encoding="utf-8") as f:
        return re.sub(r"^---\n.*?\n---\n", "", f.read(), count=1, flags=re.S).strip()


def _spawn_agent(spec: str, text: str, title: str, worker: bool = True):
    """Start one of the Caretaker's background agents on runtime(), its spec
    as the system prompt and `text` its one message: a worker, or (worker=
    False) the image checker. On codex, opencode and gemini the spec goes in
    front of the message and the limits Claude gets from --disallowedTools
    come from serve.py's restricted spawn. Returns (run_id, state)."""
    rt = runtime()
    defs = S.AGENT_DEFS[rt]
    bin_path = S.detect_agent_bin(rt)
    if not bin_path:
        raise RuntimeError("%s is not installed" % RUNTIME_NAMES.get(rt, rt))
    # The Caretaker row of Settings > Context and cost (model_policy.py) picks
    # the tier; on its default the agent default model, as before.
    setting = None
    try:
        setting = S._model_policy_pick(["caretaker"], rt, text).get("setting")
    except Exception:
        setting = None
    profile = S.model_routing.resolve(setting or _agent_model() or "inherit", rt, config=S._compact_config())
    root = S.WORKSPACE_DIR or S.INSTALL_ROOT
    restrict = None
    if rt == "claude":
        args = _worker_args(spec, profile["model"], worker)
    else:
        restrict = {"id": "caretaker-worker" if worker else "caretaker-checker",
                    "servers": S._agent_browser.caretaker_servers() if worker else {},
                    "off": list(WORKER_OFF if worker else MANAGER_OFF)}
        args = list(defs["args"]) + S._agent_model_spawn_args(rt, defs, profile["model"], resolved=True)
        args.append("===== HARNESS PREAMBLE =====\n" + spec + "\n\n" + _ARGV_TOOLS_NOTE
                    + "\n===== END HARNESS PREAMBLE =====\n\n===== YOUR TASK =====\n" + text)
    run_id = uuid.uuid4().hex[:16]
    env = S._build_child_env(rt, run_id, project_root=root, project_id="__system")
    # One short turn in its own context that cannot start the image checker
    # (no subagents): looking at pictures is part of its job.
    env["TH_VISUAL_GUARD"] = "0"
    proc = S._spawn_runtime_process(rt, [bin_path, *args], restrict=restrict, cwd=root,
                                    stdin=subprocess.PIPE if defs["prompt_via_stdin"] else subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, bufsize=1,
                                    start_new_session=True)
    st = S.RunState(run_id, proc, rt, "main", "freeform", title, project_id="__system", project_root=root)
    st.scope, st.section, st.bin_path = "system", WORKER_SECTION, bin_path
    st.model, st.execution_profile, st.permission_mode = profile["model"], profile, "bypassPermissions"
    st.append("status", {"label": "spawned", "agentId": rt, "binPath": bin_path, "branch": "main",
                         "kind": "freeform", "scope": "system", "section": WORKER_SECTION,
                         "permissionMode": "bypassPermissions", "promptPreview": text[:240]})
    st.append("user_message", {"text": text, "auto": "caretaker"})
    with S.RUNS_LOCK:
        S.RUNS[run_id] = st
    if defs["prompt_via_stdin"]:
        try:
            proc.stdin.write(S._claude_user_frame(text))
            proc.stdin.flush()
        except Exception as e:
            st.append("error", {"message": "failed to write prompt to stdin: %s" % e})
    threading.Thread(target=S._drain_stdout, args=(st,), daemon=True, name="run-%s-stdout" % run_id).start()
    threading.Thread(target=S._drain_stderr, args=(st,), daemon=True, name="run-%s-stderr" % run_id).start()
    return run_id, st


def _spawn_worker(key: str, why: str = "start") -> str:
    """Start the run's worker as its own background agent."""
    run = load()["state"]["runs"][key]
    member = _member(run["job"]) or {}
    spec = _agent_spec(member.get("agent") or "caretaker-worker")
    run_id, _st = _spawn_agent(spec, _worker_prompt(key, why),
                               "%s, run %s" % (member.get("name") or run["job"], key))
    with _LOCK:
        d = load()
        r = d["state"]["runs"].get(key)
        if r:
            r.update(status="running", workerRunId=run_id, workerStartedAt=time.time(), wokenAt=None)
            # every round's chat (first pass, fixes), for the user to look through
            r["workerRuns"] = (r.get("workerRuns") or []) + [run_id]
            save(d)
    threading.Thread(target=_watch_worker, args=(key, run_id), daemon=True, name="caretaker-%s" % key).start()
    return run_id


# The image checker. Looking at a picture is the most expensive thing the
# Caretaker does (every picture an agent opens stays in its context and breaks
# the prompt cache), so a picture is looked at ONCE and the daemon works in
# this order:
#   0. a picture (or video) already checked and unchanged since is answered
#      from the stored verdict (<caretaker>/looks.json, whatever the question
#      and across restarts); only `force` looks again;
#   1. every picture is shrunk to LOOK_EDGE px on its long edge (a copy);
#   2. the typed image judge (Clef or any set-up judge) answers two yes/no
#      questions per picture, one small call each. A video (its file, or its
#      .poster.jpg beside it) is checked across LOOK_FRAMES frames spread over
#      the clip: no frame may show chrome, a pop-up, garbled text, a logo or a
#      watermark, the effect must show in most frames, and the frames must
#      differ (code measures that, a still clip fails);
#   3. only what the judge could not decide goes to the visual-verifier, at
#      most LOOK_AGENT_MAX per check, each opened exactly once (a video as one
#      contact sheet of its frames).
# A run may start LOOK_MAX_PER_RUN checks that needed a look. Runs on every
# runtime: the Caretaker is told to use it on all.
LOOK_MAX = 24
LOOK_WAIT_S = 55
LOOK_EDGE = 720
LOOK_AGENT_MAX = 8
LOOK_MAX_PER_RUN = 4
LOOK_PARALLEL = 4
LOOK_FRAMES = 4
LOOK_MOVE_MIN = 1.5      # mean grey difference (0-255) between two frames that counts as movement
LOOK_STORE_MAX = 5000
_VIDEO_EXT = (".mp4", ".webm", ".mov", ".m4v")
_LOOKS: dict = {}        # job id -> {"at", "judging", "lines", "runId", "tmp", "order", "pairs"}
_LOOK_RUNS: dict = {}    # run key -> checks started
_LOOK_CLEAN = ("The picture has no garbled or unreadable text, no brand logo and no watermark, and no "
               "website header, pop-up, cookie banner or verification box.")


def _look_store_path() -> str:
    return os.path.join(_root(), "looks.json")


def _look_store() -> dict:
    try:
        with open(_look_store_path(), "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _look_key(rp: str) -> str:
    """A picture or video as it is now: its path, change time and size."""
    st = os.stat(rp)
    return "%s|%d|%d" % (rp, st.st_mtime_ns, st.st_size)


def _look_remember(entries: dict) -> None:
    if not entries:
        return
    with _LOCK:
        d = _look_store()
        d.update(entries)
        while len(d) > LOOK_STORE_MAX:
            d.pop(next(iter(d)))
        try:
            os.makedirs(_root(), exist_ok=True)
            tmp = _look_store_path() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f)
            os.replace(tmp, _look_store_path())
        except OSError:
            pass


def _look_video_of(rp: str):
    """The video a path stands for: itself, or the clip beside its .poster.jpg."""
    low = rp.lower()
    if low.endswith(_VIDEO_EXT):
        return rp
    if low.endswith(_media.POSTER):
        base = rp[:-len(_media.POSTER)]
        for ext in _VIDEO_EXT:
            if os.path.isfile(base + ext):
                return base + ext
    return None


def _look_copy(src: str, tmp: str, n: int) -> str:
    """A LOOK_EDGE px JPEG copy of one picture, or the picture itself when it
    cannot be shrunk (Pillow missing, an odd file)."""
    try:
        from PIL import Image
        img = Image.open(src)
        img.load()
        if max(img.size) > LOOK_EDGE:
            f = LOOK_EDGE / float(max(img.size))
            img = img.resize((max(1, int(img.width * f)), max(1, int(img.height * f))),
                             getattr(Image, "LANCZOS", 1))
        out = os.path.join(tmp, "%02d-%s.jpg" % (n, re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(src))[:60]))
        img.convert("RGB").save(out, "JPEG", quality=80)
        return out
    except Exception:
        return src


def _look_frames(video: str, tmp: str, n: int = LOOK_FRAMES) -> list:
    """n frame files spread over the clip (ffmpeg), [] when it cannot be read."""
    ff = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    fp = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"
    try:
        out = subprocess.run([fp, "-v", "error", "-show_entries", "format=duration", "-of",
                              "default=nw=1:nk=1", video], capture_output=True, text=True, timeout=20).stdout
        dur = float((out or "0").strip() or 0)
    except Exception:
        dur = 0.0
    times = [dur * (i + 0.5) / n for i in range(n)] if dur > 0 else [0.0]
    base = re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(video))[:40]
    frames = []
    for i, t in enumerate(times):
        dest = os.path.join(tmp, "f%d-%s.jpg" % (i + 1, base))
        try:
            subprocess.run([ff, "-loglevel", "error", "-y", "-ss", "%.2f" % t, "-i", video, "-frames:v", "1",
                            "-vf", "scale='min(%d,iw)':-2" % LOOK_EDGE, "-q:v", "4", dest],
                           capture_output=True, timeout=40)
        except Exception:
            continue
        if os.path.isfile(dest) and os.path.getsize(dest) > 0:
            frames.append(dest)
    return frames


def _look_moves(frames: list) -> bool:
    """True when two of the frames differ: code measures movement, the judge cannot."""
    try:
        from PIL import Image, ImageChops, ImageStat
        grey = [Image.open(f).convert("L").resize((64, 64)) for f in frames]
        return any(ImageStat.Stat(ImageChops.difference(a, b)).mean[0] >= LOOK_MOVE_MIN
                   for a, b in zip(grey, grey[1:]))
    except Exception:
        return True      # cannot measure: do not call a clip still


def _look_sheet(frames: list, tmp: str, name: str) -> str:
    """One contact sheet of a clip's frames (left to right, top to bottom)."""
    try:
        from PIL import Image
        cell = LOOK_EDGE // 2
        imgs = []
        for f in frames:
            im = Image.open(f).convert("RGB")
            k = cell / float(im.width)
            imgs.append(im.resize((cell, max(1, int(im.height * k)))))
        rows = (len(imgs) + 1) // 2
        rh = max(i.height for i in imgs)
        sheet = Image.new("RGB", (cell * 2, rh * rows), (16, 16, 24))
        for i, im in enumerate(imgs):
            sheet.paste(im, ((i % 2) * cell, (i // 2) * rh))
        out = os.path.join(tmp, "sheet-%s.jpg" % re.sub(r"[^A-Za-z0-9._-]", "_", name)[:50])
        sheet.save(out, "JPEG", quality=80)
        return out
    except Exception:
        return frames[0]


def _look_judge_ready() -> bool:
    """True when a typed image judge is set up and switched on."""
    try:
        if not S._compact_config().get("typedJudgeVisual"):
            return False
        return S.typed_judge.pick("image", 1, resolve_key=S._resolve_provider_key) is not None
    except Exception:
        return False


def _look_answers(copy: str, question: str) -> dict:
    """{"shows": True|False|None, "clean": ...} from the typed image judge for
    one picture; None is "could not decide" (or no answer)."""
    tj = S.typed_judge
    qs = {"shows": {"type": "noul", "instructions": "The picture shows what this says: " + question[:600]},
          "clean": {"type": "noul", "instructions": _LOOK_CLEAN}}
    try:
        res = tj.judge({"check": "caretaker sample picture"}, qs, tier="image", images=[copy],
                       kind="caretaker_image", resolve_key=S._resolve_provider_key,
                       timeout=30, max_retries=1, image_roots=[os.path.dirname(copy)])
    except Exception:
        return {"shows": None, "clean": None}
    th = tj.thresholds("caretaker_image", res.get("provider"))
    out = {}
    for qid in ("shows", "clean"):
        v = tj.noul_verdict((res.get("answers") or {}).get(qid), th)
        out[qid] = None if (v["pass"] is None or v["band"] == "escalate") else bool(v["pass"])
    return out


_LOOK_BAD = {"shows": "does not show what it should", "clean": "garbled text, logo, watermark or site chrome"}


def _look_one(copy: str, question: str):
    """(verdict, why): ('PASS'|'FAIL'|None, text) for one picture. None when the
    judge could not decide or could not answer."""
    a = _look_answers(copy, question)
    bad = [_LOOK_BAD[k] for k in ("shows", "clean") if a.get(k) is False]
    if bad:
        return "FAIL", "; ".join(bad)
    return (None, "the judge was not sure") if None in a.values() else ("PASS", "")


def _look_video(frames: list, question: str):
    """(verdict, why) for one clip from its frames: any frame with chrome or
    garbage fails it, the effect must show in most frames, and the frames must
    differ."""
    if not frames:
        return None, "no frames could be read"
    answers = [_look_answers(f, question) for f in frames]
    for i, a in enumerate(answers):
        if a.get("clean") is False:
            return "FAIL", "frame %d has %s" % (i + 1, _LOOK_BAD["clean"])
    seen = [a["shows"] for a in answers if a.get("shows") is not None]
    if len(seen) < len(answers) or any(a.get("clean") is None for a in answers):
        return None, "the judge was not sure"
    if sum(1 for s in seen if s) * 2 < len(seen):
        return "FAIL", "the effect is not visible in most frames"
    if len(frames) > 1 and not _look_moves(frames):
        return "FAIL", "no movement across %d frames" % len(frames)
    return "PASS", ""


def _look_agent(job: dict, pairs: list, question: str, run: str, sheets: set) -> None:
    """Hand what the judge could not decide, as [(original, file)], to the
    visual-verifier: at most LOOK_AGENT_MAX of them."""
    for orig, _c in pairs[LOOK_AGENT_MAX:]:
        job["lines"][orig] = "UNCHECKED: too many to look at in one check; decide from its name or drop it"
    pairs = pairs[:LOOK_AGENT_MAX]
    if not pairs:
        return
    job["pairs"] = pairs
    copies = [c for _o, c in pairs]
    sheet_note = ""
    if any(c in sheets for c in copies):
        sheet_note = ("A picture named sheet-* is a contact sheet of 4 frames spread over one video (left to "
                      "right, top to bottom): judge that the effect is clearly visible and moving across them "
                      "and that NO frame shows a site header, pop-up, cookie banner, verification box or "
                      "watermark. ")
    brief = ("Check these pictures for the Caretaker. Open each one EXACTLY ONCE, in the order listed, and "
             "judge it with your own eyes. Never open a picture twice, never resize, copy or tile them, and "
             "answer straight after the last one. %sAnswer in text only, one line per picture: its path, PASS "
             "or FAIL, and why in a few words. Never use em or en dashes.\n\nWhat each must show: %s\n\n"
             "Pictures:\n%s\n" % (sheet_note, question, "\n".join(copies)))
    run_id, _st = _spawn_agent(_agent_spec("visual-verifier"), brief,
                               "Image check%s" % (", run %s" % run if run else ""), worker=False)
    job["runId"] = run_id


def _look_job(jid: str, order: list, prep: dict, question: str, run: str, judged: bool) -> None:
    """Background half of one check: judge every picture, then the agent for the rest.
    prep[orig] = {"copy": file the agent would open, "frames": [..] or None}."""
    job = _LOOKS[jid]
    try:
        todo, sheets = [], set()
        if judged:
            from concurrent.futures import ThreadPoolExecutor

            def one(orig):
                p = prep[orig]
                if p.get("frames") is not None:
                    return orig, _look_video(p["frames"], question)
                return orig, _look_one(p["copy"], question)
            with ThreadPoolExecutor(max_workers=LOOK_PARALLEL) as ex:
                results = list(ex.map(one, order))
        else:
            results = [(o, (None, "")) for o in order]
        keep = {}
        for orig, (verdict, why) in results:
            if verdict is None:
                todo.append(orig)
                continue
            line = verdict if verdict == "PASS" else "FAIL: " + why
            job["lines"][orig] = line
            keep[prep[orig]["key"]] = line
        _look_remember(keep)
        if todo:
            pairs = []
            for o in todo:
                p = prep[o]
                if p.get("frames"):
                    sheet = _look_sheet(p["frames"], job["tmp"], os.path.basename(o))
                    sheets.add(sheet)
                    pairs.append((o, sheet))
                else:
                    pairs.append((o, p["copy"]))
            _look_agent(job, pairs, question, run, sheets)
    except Exception as e:
        for o in order:
            job["lines"].setdefault(o, "UNCHECKED: the image check failed (%s)" % str(e)[:80])
    finally:
        job["judging"] = False


def start_look(body: dict) -> dict:
    paths = body.get("paths")
    if not isinstance(paths, list) or not paths:
        raise ValueError("send `paths`: absolute paths of the pictures to check")
    if len(paths) > LOOK_MAX:
        raise ValueError("at most %d pictures per check" % LOOK_MAX)
    roots = [os.path.realpath(r) for r in (_root(), _lib_dir(), tempfile.gettempdir())]
    real = []
    for p in paths:
        rp = os.path.realpath(str(p))
        if not os.path.isfile(rp) or not any(rp.startswith(r + os.sep) for r in roots):
            raise ValueError("not a picture the Caretaker keeps: %s" % p)
        if rp not in real:
            real.append(rp)
    question = _undash(str(body.get("question") or "Does each picture show what its caption says?"))[:2000]
    run = str(body.get("run") or "")[:80]
    force = bool(body.get("force"))
    # What was checked before and has not changed is not looked at again.
    store = {} if force else _look_store()
    lines, need, keys = {}, [], {}
    for rp in real:
        video = _look_video_of(rp)
        try:
            keys[rp] = _look_key(video or rp)
        except OSError:
            keys[rp] = rp
        if keys[rp] in store:
            lines[rp] = store[keys[rp]]
        else:
            need.append(rp)
    jid = uuid.uuid4().hex[:12]
    for k in [k for k, v in _LOOKS.items() if time.time() - v["at"] > 3600]:
        shutil.rmtree((_LOOKS.pop(k, None) or {}).get("tmp") or "", ignore_errors=True)
    tmp = tempfile.mkdtemp(prefix="woven-caretaker-look-")
    _LOOKS[jid] = {"at": time.time(), "judging": bool(need), "lines": lines, "tmp": tmp, "order": real}
    nxt = {"ok": True, "job": jid, "done": False,
           "next": "GET /__caretaker/look?job=%s&wait=50 until done is true" % jid}
    if not need:
        return nxt          # all answered from before: no look, no count against the run
    if run:
        _LOOK_RUNS[run] = _LOOK_RUNS.get(run, 0) + 1
        if _LOOK_RUNS[run] > LOOK_MAX_PER_RUN:
            _LOOKS.pop(jid, None)
            shutil.rmtree(tmp, ignore_errors=True)
            raise ValueError("this run has had %d image checks already: decide with the verdicts you "
                             "have, or drop what you cannot tell" % LOOK_MAX_PER_RUN)
    prep = {}
    for i, rp in enumerate(need):
        video = _look_video_of(rp)
        frames = _look_frames(video, tmp) if video else None
        if video and not frames:
            frames = None   # the clip cannot be read: judge its still like a picture
        prep[rp] = {"copy": _look_copy(rp, tmp, i), "frames": frames, "key": keys[rp]}
    judged = _look_judge_ready()
    if judged:
        threading.Thread(target=_look_job, args=(jid, need, prep, question, run, True),
                         daemon=True, name="caretaker-look-%s" % jid).start()
    else:
        _look_job(jid, need, prep, question, run, False)   # no judge: the agent, at once
    return nxt


def _look_lines(job: dict) -> list:
    got = job.get("lines") or {}
    return ["%s: %s" % (o, got[o]) for o in job.get("order", []) if o in got]


def look_wait(jid: str, wait: float) -> dict:
    job = _LOOKS.get(jid)
    if not job:
        return {"ok": False, "error": "unknown image check"}
    again = {"ok": True, "done": False, "job": jid,
             "next": "GET /__caretaker/look?job=%s&wait=50 until done is true" % jid}
    deadline = time.time() + max(0.0, min(wait, LOOK_WAIT_S))
    while job.get("judging"):
        if time.time() >= deadline:
            return again
        time.sleep(0.5)
    run_id = job.get("runId")
    if not run_id:
        shutil.rmtree(job.get("tmp") or "", ignore_errors=True)
        return {"ok": True, "done": True, "failed": False, "verdict": "\n".join(_look_lines(job))}
    while True:
        with S.RUNS_LOCK:
            st = S.RUNS.get(run_id)
        if st is None or getattr(st, "turn_done", False) or getattr(st, "done", False):
            break
        if time.time() >= deadline:
            return again
        time.sleep(1)
    report, failed = _worker_report(st) if st is not None else ("", "its agent run was lost")
    try:
        if st is not None and st.proc is not None and st.proc.stdin:
            st.proc.stdin.close()      # one turn: let a claude checker exit
    except Exception:
        pass
    # What the agent saw were copies: name them by the picture the caller sent,
    # and keep each verdict so that picture is never looked at again.
    keep = {}
    out_lines = []
    for ln in (report or "").splitlines():
        for orig, copy in job.get("pairs") or []:
            if os.path.basename(copy) in ln or copy in ln:
                ln = ln.replace(copy, orig).replace(os.path.basename(copy), os.path.basename(orig))
                if not failed and re.search(r"\b(PASS|FAIL)\b", ln):
                    try:
                        keep[_look_key(_look_video_of(orig) or orig)] = re.search(r"\b(PASS|FAIL)\b.*", ln).group(0)
                    except OSError:
                        pass
                break
        out_lines.append(ln)
    _look_remember(keep)
    report = "\n".join(out_lines)
    if failed and report and report != failed:
        verdict = "%s\n(The image checker's turn then failed: %s)" % (report, failed)
    elif failed:
        verdict = "The image checker could not run: %s" % failed
    else:
        verdict = report or "The image checker returned nothing: check again once, or say the pictures could not be checked."
    shutil.rmtree(job.get("tmp") or "", ignore_errors=True)
    mine = _look_lines(job)
    if mine:
        verdict = "\n".join(mine) + "\n" + verdict
    return {"ok": True, "done": True, "failed": bool(failed or not report), "verdict": verdict}


def _watch_worker(key: str, run_id: str) -> None:
    while True:
        time.sleep(3)
        with S.RUNS_LOCK:
            st = S.RUNS.get(run_id)
        if st is None:
            return
        if getattr(st, "turn_done", False) or getattr(st, "done", False):
            break
    _finalize_worker(key, run_id)


def _worker_report(st):
    """The worker's final message, and why its turn failed ("" when it did
    not). A failed turn does not always say so in its label: the CLI closes
    a turn it could not even start (an expired sign-in, a dead stream) as
    "done" with is_error set and the error as its only text, so the result
    frame is read the way serve.py's node hook reads it. A process that
    died without a result frame failed too."""
    with st.lock:
        events = list(st.events)
    start = max((i for i, ev in enumerate(events) if ev.get("type") == "user_message"), default=0)
    text, failure, result = [], "", False
    for ev in events[start:]:
        d = ev.get("data") if isinstance(ev.get("data"), dict) else {}
        if ev.get("type") == "error":
            failure = failure or str(d.get("message") or "the agent hit an error")[:300]
            continue
        if ev.get("type") == "end":
            code = d.get("effectiveExitCode", d.get("exitCode"))
            if not result and not d.get("stopReason") and code not in (0, None):
                failure = failure or "the agent exited with code %s before it finished" % code
            continue
        if ev.get("type") != "agent" or d.get("sidechain") or d.get("parentToolUseId"):
            continue
        if d.get("type") == "text_delta":
            text.append(d.get("delta") or "")
        elif d.get("type") == "tool_use":
            text = []          # only what it said after its last step
        elif d.get("type") == "status" and d.get("label") in ("done", "error"):
            result = True      # the turn's own verdict: the last one counts
            if d.get("label") == "error":
                failure = str(d.get("result") or d.get("subtype") or "the turn ended in an error")
            else:
                failure = S._turn_result_failure(d) or ""
            failure = failure.strip().splitlines()[0][:300] if failure.strip() else ""
    return _undash("".join(text).strip()), _undash(failure)


# What a CLI says when it cannot sign in. Strict on purpose: a match holds
# the Caretaker's runs until the sign-in changes (see availability()).
_AUTH_FAIL_RX = re.compile(
    r"failed to authenticate|oauth (?:session|token)\b[^\n]{0,40}\b(?:expired|revoked|invalid)"
    r"|\bnot (?:logged|signed) in\b|please run /login|invalid api key|authentication_error"
    r"|\b401\b[^\n]{0,20}unauthori[sz]ed",
    re.IGNORECASE)


def _note_auth(failure: str) -> None:
    """Remember (or forget) that a run on runtime() could not sign in."""
    is_auth = bool(failure and _AUTH_FAIL_RX.search(failure))
    stamp = _login_probe(runtime()).get("stamp") if is_auth else None
    with _LOCK:
        d = load()
        had = d["state"].get("authFailure")
        if is_auth:
            d["state"]["authFailure"] = {"at": time.time(), "runtime": runtime(), "reason": failure[:300],
                                         "login": stamp}
        elif not failure and had:
            d["state"].pop("authFailure", None)   # a turn ran: the sign-in works
        else:
            return
        save(d)
    _AVAIL["val"] = None


def _finalize_worker(key: str, run_id: str) -> None:
    """A worker finished its turn: its drafts go to the Caretaker to check."""
    with S.RUNS_LOCK:
        st = S.RUNS.get(run_id)
    report, failed = _worker_report(st) if st is not None else ("", "its agent run was lost")
    drafts = len([p for p in list_proposals("draft") if p.get("runKey") == key])
    auth = bool(failed and _AUTH_FAIL_RX.search(failed))
    with _LOCK:
        d = load()
        r = d["state"]["runs"].get(key)
        if not r or r.get("status") != "running" or r.get("workerRunId") != run_id:
            return
        r["workerReport"] = report[:4000]
        if failed:
            r["workerError"] = failed
        else:
            r.pop("workerError", None)
        # time the worker itself took (all rounds): what "usually about" is based on
        r["workSeconds"] = round(float(r.get("workSeconds") or 0) + time.time() - float(r.get("workerStartedAt") or time.time()))
        more = r.get("more")
        # Drafts it saved before a failed turn are still checked. With none, a
        # failed turn ends the run as failed with its reason; a run the user
        # asked for in chat still goes to the Caretaker, who tells them why,
        # unless the CLI could not sign in (the Caretaker cannot run either).
        review = (bool(drafts) or (r.get("trigger") == "chat" and not auth)) and not more
        if review:
            r["status"], r["wokenAt"] = "reviewing", None
            d["state"]["reviewQueue"] = [k for k in (d["state"].get("reviewQueue") or []) if k != key] + [key]
        save(d)
    try:
        if st is not None and st.proc is not None and st.proc.stdin:
            st.proc.stdin.close()      # one turn per worker: let the process exit
    except Exception:
        pass
    if more:
        with _LOCK:
            prop = _load_prop(more)
            if prop and prop.get("moreRun") == key:
                prop.pop("moreRun", None)
                _save_prop(prop)
    _note_auth(failed)
    if review:
        _try_reviews()
    elif failed:
        why = failed[:1].upper() + failed[1:]
        _finish_run(key, "failed", why + ("\n" + report[:1500] if report and report != failed else ""))
    else:
        first = report.split("\n")[0][:300] if report else ""
        _finish_run(key, "done", first or "Nothing new this time.")


def _check_workers() -> None:
    """The tick's safety net for a watcher that died: finish any worker whose
    turn is over."""
    for r in list(load()["state"]["runs"].values()):
        rid = r.get("workerRunId")
        if r.get("status") != "running" or not rid:
            continue
        with S.RUNS_LOCK:
            st = S.RUNS.get(rid)
        if st is not None and (getattr(st, "turn_done", False) or getattr(st, "done", False)):
            _finalize_worker(r["key"], rid)


def start_job(job: str, trigger: str, focus: str = "") -> dict:
    """Start any team member's run. It works in the background; the Caretaker
    is woken to check what it brings back."""
    if job == "backfill":
        return start_backfill(trigger)
    member = _member(job)
    if not member:
        return {"ok": False, "error": "no worker %r on the team" % job}
    av = availability(fresh=True)["muse"]
    if not av["ok"]:
        return {"ok": False, "error": av["reason"], "unavailable": True}
    if any(r.get("job") == job and r.get("status") == "running" and not r.get("more")
           for r in load()["state"]["runs"].values()):
        return {"ok": False, "error": "%s is already working" % member["name"], "busy": True}
    key = _run_record(job, trigger, focus)
    if _is_worker(job) and trigger != "chat":
        with _LOCK:
            w = load_worker(job)
            if w:
                w["lastRunAt"] = time.time()
                _save_worker(w)
    try:
        _spawn_worker(key)
    except Exception as e:
        _finish_run(key, "failed", "Could not start %s: %s" % (member["name"], e))
        return {"ok": False, "error": "could not start %s: %s" % (member["name"], e)}
    return {"ok": True, "runKey": key, "worker": member["name"]}


def redo_run(key: str) -> dict:
    """The Caretaker sends a run's weak drafts back: the worker fixes them in
    the background and the Caretaker checks them once more. Once per run."""
    r = load()["state"]["runs"].get(key)
    if not r:
        raise ValueError("unknown run key %r" % key)
    member = _member(r["job"]) or {}
    if member.get("runner") != "agent":
        raise ValueError("%s cannot fix drafts: re-draw an image yourself or drop it" % job_label(r["job"]))
    if r.get("status") != "reviewing":
        raise ValueError("only a run you are checking can be sent back")
    if int(r.get("round") or 1) >= 2:
        raise ValueError("this run was already sent back once: approve or drop what is left")
    redo = [p for p in list_proposals("draft") if p.get("runKey") == key and p.get("revisionNote")
            and (p.get("revisedAt") or 0) < (p.get("revisionAt") or 0)]
    if not redo:
        raise ValueError("give `revise` verdicts first: they say what to fix")
    with _LOCK:
        d = load()
        d["state"]["runs"][key]["round"] = 2
        save(d)
    try:
        _spawn_worker(key, "redo")
    except Exception as e:
        raise ValueError("could not restart %s: %s; approve or drop these drafts instead" % (member["name"], e))
    return {"ok": True, "runKey": key, "sentBack": len(redo)}


def rework_proposal(pid: str, note: str) -> dict:
    """The user wants something that is waiting changed (they said so in the
    chat): back to its worker with the note, then checked again."""
    note = _undash((note or "").strip())[:600]
    if not note:
        raise ValueError("say what to change")
    prop = _load_prop(pid)
    if not prop or prop.get("status") not in ("pending", "draft"):
        raise ValueError("no waiting item %r" % pid)
    r = load()["state"]["runs"].get(prop.get("runKey") or "")
    member = _member(r["job"]) if r else None
    if not member or member.get("runner") != "agent":
        raise ValueError("this one has no worker to redo it: re-draw an image with the image endpoint instead")
    if r.get("status") in ("running", "reviewing"):
        raise ValueError("its run is still going: send it back while you check that run")
    with _LOCK:
        prop = _load_prop(pid)
        _back_to_draft(prop)
        prop.update(revisionNote=note, revisionAt=time.time(), revisions=int(prop.get("revisions") or 0) + 1)
        _save_prop(prop)
        d = load()
        d["state"]["runs"][r["key"]].update(round=2, status="running")
        save(d)
    try:
        _spawn_worker(r["key"], "redo")
    except Exception as e:
        _finish_run(r["key"], "failed", "Could not restart %s: %s" % (member["name"], e))
        raise ValueError("could not restart %s: %s" % (member["name"], e))
    return {"ok": True, "id": pid, "runKey": r["key"]}


# ── library helpers ────────────────────────────────────────────────────────

def _frontmatter(text: str):
    m = re.match(r"^---\s*\n(.*?)\n---\s*(\n|$)", text or "", re.S)
    return (m.group(1), m.end()) if m else ("", 0)


IMAGE_KEYS = ("reason", "type", "poster", "source", "embed")


def _fm_images(fm: str) -> list:
    """[{src, reason, ...}] from an `images:` block (the library's form:
    `- src: x.png` then `reason: ...`; a capture also has `type`, `poster`,
    `source` and `embed` lines)."""
    out = []
    in_block = False
    for line in fm.split("\n"):
        if re.match(r"^images:\s*$", line):
            in_block = True
            continue
        if in_block:
            if line and not line.startswith(" ") and not line.startswith("-"):
                break
            m = re.match(r"^\s*-\s*src:\s*(.+?)\s*$", line)
            if m:
                out.append({"src": m.group(1).strip().strip("'\""), "reason": ""})
                continue
            m = re.match(r"^\s*(%s):\s*(.+?)\s*$" % "|".join(IMAGE_KEYS), line)
            if m and out:
                out[-1][m.group(1)] = m.group(2).strip().strip("'\"")
    return out


def _set_fm_images(md: str, images: list) -> str:
    """Replace an entry's `images:` block with these items."""
    fm, end = _frontmatter(md)
    if not end:
        return md
    lines, out, skip = fm.split("\n"), [], False
    for line in lines:
        if re.match(r"^images:\s*$", line):
            skip = True
            continue
        if skip and (not line or line.startswith(" ") or line.startswith("-")):
            continue
        skip = False
        out.append(line)
    block = ["images:"]
    for i in images:
        block.append("  - src: %s" % i["src"])
        for k in IMAGE_KEYS:
            if i.get(k):
                block.append("    %s: %s" % (k, str(i[k]).replace("\n", " ")))
    body = "\n".join(out).rstrip("\n")
    return "---\n" + body + "\n" + "\n".join(block) + "\n---\n" + md[end:]


def _fm_list(fm: str, key: str) -> list:
    m = re.search(r"^%s:\s*\[(.*?)\]\s*$" % re.escape(key), fm, re.M)
    if not m:
        return []
    return [x.strip().strip("'\"") for x in m.group(1).split(",") if x.strip()]


def _title_of(text: str, slug: str) -> str:
    fm, end = _frontmatter(text)
    m = re.search(r"^name:\s*(.+?)\s*$", fm, re.M)
    if m:
        return m.group(1).strip().strip("'\"")
    m = re.search(r"^#\s+(.+?)\s*$", text[end:], re.M)
    return m.group(1).strip() if m else slug


def _library_slugs(prefix: str) -> list:
    out = []
    lib = _lib_dir()
    try:
        names = sorted(os.listdir(lib))
    except Exception:
        return out
    for n in names:
        if n.endswith(".md") and n.startswith(prefix + "-"):
            try:
                with open(os.path.join(lib, n), encoding="utf-8") as f:
                    head = f.read(4000)
            except Exception:
                head = ""
            out.append((n[:-3], _title_of(head, n[:-3])))
    return out


def _roster_groups(prefix: str) -> list:
    """Bold group headings in PROTOTYPE.md whose bullets link `<prefix>-*.md`."""
    try:
        with open(os.path.join(S.INSTALL_ROOT, "PROTOTYPE.md"), encoding="utf-8") as f:
            lines = f.read().split("\n")
    except Exception:
        return []
    groups, cur = [], None
    for line in lines:
        m = re.match(r"^\*\*(.+?):?\*\*:?\s*$", line.strip())
        if m:
            cur = m.group(1).strip().rstrip(":")
            continue
        if cur and line.startswith("- ") and ("./catalog/%s-" % prefix) in line:
            if cur not in groups:
                groups.append(cur)
    return groups


def missing_images() -> list:
    """[(entry_file, src, reason)] for declared sample images not on disk."""
    out = []
    lib = _lib_dir()
    try:
        names = sorted(os.listdir(lib))
    except Exception:
        return out
    for n in names:
        if not n.endswith(".md") or n.split("-", 1)[0] not in FAMILIES:
            continue
        try:
            with open(os.path.join(lib, n), encoding="utf-8") as f:
                fm, _ = _frontmatter(f.read(6000))
        except Exception:
            continue
        for img in _fm_images(fm):
            src = img["src"]
            if "/" in src or not src.endswith(".png"):
                continue
            if not os.path.isfile(os.path.join(lib, src)):
                out.append((n, src, img["reason"]))
    return out


# ── proposals ──────────────────────────────────────────────────────────────

def _prop_dir(pid: str) -> str:
    if not SLUG_OK.match(pid or ""):
        raise ValueError("bad proposal id")
    return _p("proposals", pid)


def _load_prop(pid: str):
    return _read_json(os.path.join(_prop_dir(pid), "proposal.json"), None)


def _save_prop(prop: dict) -> None:
    _write_json(os.path.join(_prop_dir(prop["id"]), "proposal.json"), prop)


def _deliverable(p: dict) -> str:
    """Which kind of deliverable a proposal is. A font already in the user's
    collection has nothing to install, so it is a note."""
    if p.get("kind") == "image":
        return "image"
    if p.get("kind") != "finding":
        return "entry"
    font = p.get("font")
    if not font:
        return "note"
    if p.get("status") == "accepted":
        return "font" if p.get("installed") else "note"
    return "note" if font.get("installed") else "font"


def _installed_fonts() -> dict:
    try:
        return S._read_fonts_manifest(S._global_fonts_dir())
    except Exception:
        return {}


def list_proposals(status: str = "pending", run: str = "") -> list:
    out, fonts = [], None
    try:
        ids = os.listdir(_p("proposals"))
    except Exception:
        return out
    for pid in ids:
        try:
            prop = _load_prop(pid)
        except ValueError:
            continue
        if not prop or (status != "all" and prop.get("status") != status):
            continue
        if run and prop.get("runKey") != run:
            continue
        for img in prop.get("images") or []:
            src = img.get("src") or ""
            img["exists"] = bool(img.get("embed")) or bool(src and os.path.isfile(os.path.join(_prop_dir(pid), src)))
            img["url"] = "/__caretaker/file/%s/%s" % (pid, urllib.parse.quote(src)) if src else ""
        prop["jobLabel"] = job_label(prop.get("job") or "")
        prop["tasteName"] = _taste_label(prop)
        if prop.get("kind") == "finding":   # the card can open the whole note
            prop["body"] = _finding_body(pid)[:8000]
            if prop.get("font"):
                if fonts is None:
                    fonts = _installed_fonts()
                prop["font"]["installed"] = S._font_slug(prop["font"].get("family")) in fonts
                for face in prop["font"].get("faces") or []:
                    face["url"] = "/__caretaker/file/%s/%s" % (pid, face["file"])
        # one card for every worker: what kind of thing it is decides its preview and its button
        kind = _deliverable(prop)
        prop.update(deliverable=kind, button=DELIVERABLES[kind]["button"], doneLabel=DELIVERABLES[kind]["done"])
        out.append(prop)
    out.sort(key=lambda p: p.get("createdAt") or 0, reverse=True)
    return out


def _run_counts(key: str):
    d = load()
    r = d["state"]["runs"].get(key)
    return d, r


def _bump_run(key: str, field: str) -> None:
    with _LOCK:
        d = load()
        r = d["state"]["runs"].get(key)
        if r:
            r[field] = int(r.get(field) or 0) + 1
            save(d)


def _with_images(md: str, slug: str, family: str):
    """Make sure the entry declares its sample images; returns (md, images)."""
    fm, end = _frontmatter(md)
    imgs = _fm_images(fm)
    conv = FAMILIES[family]["images"]
    if not imgs:
        block = "images:\n" + "".join("  - src: %s\n    reason: %s\n" % (t.format(slug=slug), r)
                                      for t, r, _ in conv)
        if end:
            md = "---\n" + fm.rstrip("\n") + "\n" + block + "---\n" + md[end:]
        else:
            md = "---\n" + block + "---\n\n" + md
        imgs = [{"src": t.format(slug=slug), "reason": r} for t, r, _ in conv]
    aspects = {t.format(slug=slug): a for t, _, a in conv}
    for img in imgs:
        img["aspect"] = aspects.get(img["src"], conv[0][2])
    return md, imgs


def _scratch(run_key: str) -> str:
    """The agent's scratch folder. The temp dir, not the workspace: a system
    thread's cwd is the install, and Bash can always write here."""
    return os.path.join(tempfile.gettempdir(), "woven-muse", run_key or "chat")


def _scratch_path(path: str) -> str:
    """A file an agent hands over: only from the temp dir, never arbitrary paths."""
    real = os.path.realpath(str(path or ""))
    allowed = [os.path.realpath(tempfile.gettempdir()), "/tmp", "/private/tmp"]
    if not any(real == a or real.startswith(a + os.sep) for a in allowed):
        raise ValueError("files must come from your scratch dir")
    return real


def _read_scratch(path: str) -> str:
    """markdownFile / promptFile."""
    with open(_scratch_path(path), encoding="utf-8") as f:
        return f.read()


def create_proposal(run_key: str, body: dict) -> dict:
    d, run = _run_counts(run_key)
    if not run:
        raise ValueError("unknown run key %r" % run_key)
    cap = int(d["config"]["muse"].get("perRun") or 5)
    if int(run.get("proposals") or 0) >= cap:
        raise ValueError("this run already has %d proposals (the cap)" % cap)
    family = (body.get("family") or "").strip()
    if family not in FAMILIES:
        raise ValueError("family must be one of %s" % ", ".join(FAMILIES))
    slug = (body.get("slug") or "").strip().lower()
    if not slug.startswith(family + "-"):
        slug = family + "-" + slug
    if not SLUG_OK.match(slug):
        raise ValueError("slug must be lowercase letters, digits and hyphens")
    if os.path.exists(os.path.join(_lib_dir(), slug + ".md")):
        raise ValueError("%s already exists in the library" % slug)
    for p in list_proposals("draft") + list_proposals("pending"):
        if p.get("slug") == slug:
            raise ValueError("%s is already drafted or waiting for review" % slug)
    md = body.get("markdown") or ""
    if not md and body.get("markdownFile"):
        md = _read_scratch(body["markdownFile"])
    md = _undash(md).strip() + "\n"
    if len(md) < 200:
        raise ValueError("markdown is missing or too short")
    md, imgs = _with_images(md, slug, family)
    fm, _ = _frontmatter(md)
    bad = [x for x in _fm_list(fm, "pairsPrototypes")
           if not os.path.isfile(os.path.join(_lib_dir(), x + ".md"))]
    if bad:
        raise ValueError("pairsPrototypes names entries that do not exist: %s" % ", ".join(bad))
    roster = body.get("roster") if isinstance(body.get("roster"), dict) else None
    if FAMILIES[family].get("roster") and not roster:
        raise ValueError("%s entries need roster {group, line} for PROTOTYPE.md" % family)
    taste = _taste_slug(body)
    pid = slug + "-" + uuid.uuid4().hex[:4]
    sources = [s for s in (body.get("sources") or []) if isinstance(s, dict) and s.get("url")][:8]
    prop = {
        "id": pid, "kind": "entry", "runKey": run_key, "job": "muse", "status": "draft", "taste": taste,
        "createdAt": time.time(), "family": family, "slug": slug, "file": slug + ".md",
        "title": _undash((body.get("title") or _title_of(md, slug)).strip())[:120],
        "summary": _undash((body.get("summary") or "").strip())[:400],
        "why": _undash((body.get("why") or "").strip())[:600],
        "closest": _undash((body.get("closest") or "").strip())[:200],
        "sources": [{"title": _undash(str(s.get("title") or s["url"]))[:160],
                     "url": str(s["url"])[:500]} for s in sources],
        "roster": ({"group": _undash(str(roster.get("group") or "")).strip()[:120],
                    "line": _undash(str(roster.get("line") or "")).strip()[:600]}
                   if roster else None),
        "images": [{"src": i["src"], "reason": i["reason"], "aspect": i["aspect"], "kind": "take"} for i in imgs],
    }
    os.makedirs(_prop_dir(pid), exist_ok=True)
    with open(os.path.join(_prop_dir(pid), prop["file"]), "w", encoding="utf-8") as f:
        f.write(md)
    _save_prop(prop)
    _bump_run(run_key, "proposals")
    return {"ok": True, "id": pid, "status": "draft", "images": prop["images"],
            "next": "add real captures with POST /__caretaker/media, draw each image in `images` with POST "
                    "/__caretaker/image, and add takes (src \"new\") until it has 4 to %d samples%s" % (
                        SAMPLES_FIRST, (". " + NEEDS_MOVING[0].upper() + NEEDS_MOVING[1:])
                        if family in MOVING_FAMILIES else "")}


def revise_proposal(pid: str, body: dict) -> dict:
    with _LOCK:
        prop = _load_prop(pid)
        if not prop or prop.get("status") not in ("draft", "pending"):
            raise ValueError("no draft or waiting proposal %r" % pid)
        if prop.get("kind") == "finding":
            _back_to_draft(prop)
            text = body.get("body") or (_read_scratch(body["bodyFile"]) if body.get("bodyFile") else "")
            if text:
                with open(os.path.join(_prop_dir(pid), "finding.md"), "w", encoding="utf-8") as f:
                    f.write(_undash(str(text).strip())[:20000] + "\n")
            for k, n in (("title", 140), ("summary", 400), ("about", 120)):
                if isinstance(body.get(k), str):
                    prop[k] = _undash(body[k].strip())[:n]
            if isinstance(body.get("sources"), list):
                prop["sources"] = [{"title": _undash(str(s.get("title") or s.get("url")))[:160],
                                    "url": str(s.get("url"))[:500]}
                                   for s in body["sources"] if isinstance(s, dict) and s.get("url")][:8]
            if "font" in body:
                font, copies = _font_spec(body["font"]) if body["font"] else (None, [])
                _copy_font(pid, copies)
                prop.pop("font", None)
                if font:
                    prop["font"] = font
            if "images" in body:
                images, shots = _samples_spec(body["images"]) if body["images"] else ([], [])
                _copy_samples(pid, shots)
                prop["images"] = images
            prop["revisedAt"] = time.time()
            _save_prop(prop)
            return {"ok": True, "id": pid, "status": "draft"}
        if prop.get("kind") != "entry":
            raise ValueError("image proposals have no text to revise; regenerate the image instead")
        _back_to_draft(prop)
        md = body.get("markdown") or ""
        if not md and body.get("markdownFile"):
            md = _read_scratch(body["markdownFile"])
        if md:
            md, imgs = _with_images(_undash(md).strip() + "\n", prop["slug"], prop["family"])
            with open(os.path.join(_prop_dir(pid), prop["file"]), "w", encoding="utf-8") as f:
                f.write(md)
            # the entry's own images, then the samples added since (captures,
            # extra takes): new text never throws those away
            had = prop.get("images") or []
            old = {i["src"]: i for i in had if i.get("src")}
            named = [dict(old.get(i["src"]) or {}, src=i["src"], reason=i["reason"], aspect=i["aspect"])
                     for i in imgs]
            names = {i["src"] for i in named}
            prop["images"] = named + [i for i in had if i.get("src") not in names
                                      and (i.get("kind") == "capture" or "-take-" in (i.get("src") or ""))]
        for k, n in (("title", 120), ("summary", 400), ("why", 600), ("closest", 200)):
            if isinstance(body.get(k), str):
                prop[k] = _undash(body[k].strip())[:n]
        if isinstance(body.get("roster"), dict):
            prop["roster"] = {"group": _undash(str(body["roster"].get("group") or ""))[:120],
                              "line": _undash(str(body["roster"].get("line") or ""))[:600]}
        if isinstance(body.get("sources"), list):
            prop["sources"] = [{"title": _undash(str(s.get("title") or s.get("url")))[:160],
                                "url": str(s.get("url"))[:500]}
                               for s in body["sources"] if isinstance(s, dict) and s.get("url")][:8]
        prop["revisedAt"] = time.time()
        _save_prop(prop)
    return {"ok": True, "id": pid, "status": "draft", "images": prop["images"]}


def _back_to_draft(prop: dict) -> None:
    """A changed proposal is unreviewed again: the manager vets it before the
    user sees it (again)."""
    if prop.get("status") == "pending":
        prop["status"] = "draft"
        prop.pop("review", None)


def review_proposal(pid: str, verdict: str, note: str) -> dict:
    """The manager's verdict on a draft: approve (the user sees it, with the
    note), revise (back to the worker once, with what to fix) or drop."""
    note = _undash((note or "").strip())[:600]
    with _LOCK:
        prop = _load_prop(pid)
        if not prop or prop.get("status") != "draft":
            raise ValueError("no draft %r to review" % pid)
        if verdict == "approve":
            if not note:
                raise ValueError("approve needs a note: one or two sentences for the user on why it passes")
            prop["status"] = "pending"
            prop["review"] = {"note": note, "at": time.time()}
            field = "approved"
        elif verdict == "revise":
            if int(prop.get("revisions") or 0) >= 1:
                raise ValueError("this draft was already sent back once: approve it or drop it")
            if not note:
                raise ValueError("revise needs a note saying exactly what to fix")
            prop["revisions"] = int(prop.get("revisions") or 0) + 1
            prop["revisionNote"] = note
            prop["revisionAt"] = time.time()
            field = None
        elif verdict == "drop":
            prop["status"] = "dropped"
            prop["dropReason"] = note or "no reason given"
            prop["decidedAt"] = time.time()
            field = "dropped"
        else:
            raise ValueError("verdict must be approve, revise or drop")
        _save_prop(prop)
    if field:
        _bump_run(prop.get("runKey") or "", field)
    if verdict == "drop":
        _append_jsonl(_p("drops.jsonl"), {"at": time.time(), "kind": prop.get("kind"),
                                          "slug": prop.get("slug") or prop.get("target"),
                                          "family": prop.get("family"), "title": prop.get("title"),
                                          "reason": prop["dropReason"]})
    return {"ok": True, "id": pid, "status": prop["status"]}


# ── images ─────────────────────────────────────────────────────────────────

_IMAGE_JOBS: dict = {}   # job id -> {"done": Event, "result": dict}


# Text-to-image renderers in serve.py, all (api_key, prompt, model, aspect, options) -> bytes.
_IMAGE_FNS = {
    "openai": "_openai_generate_image", "fal": "_fal_generate_image", "xai": "_xai_generate_image",
    "volcengine": "_volcengine_generate_image", "bfl": "_bfl_generate_image",
    "nanobanana": "_gemini_generate_image", "leonardo": "_leonardo_generate_image",
    "imagerouter": "_imagerouter_generate_image", "higgsfield": "_higgsfield_generate_image",
}
_PROVIDER_NAMES = {"openai": "OpenAI", "fal": "fal", "xai": "xAI", "volcengine": "Volcengine", "bfl": "Black Forest Labs",
                   "nanobanana": "Gemini", "leonardo": "Leonardo", "imagerouter": "ImageRouter", "higgsfield": "Higgsfield"}
NO_IMAGES = ("No image generation is set up. Add an image key in Settings > API keys "
             "(OpenAI, fal, Gemini and the others work), or sign in to the Codex CLI.")


def _image_route():
    """How library images get drawn on this install, or why they can't be:
    the Settings image default when its key is set, else OpenAI gpt-image-2
    with a key, else the signed-in Codex CLI (OpenAI images, no key).
    Returns {"ok", "label", "provider", "model", "codex"} or {"ok": False, "reason"}."""
    ud = (S._default_providers_get() or {}).get("image") or {}
    prov, model = (ud.get("provider") or "").lower(), (ud.get("model") or "").strip()
    if prov in _IMAGE_FNS and model and S._resolve_provider_key(prov):
        return {"ok": True, "provider": prov, "model": model,
                "label": "%s %s" % (_PROVIDER_NAMES.get(prov, prov), model)}
    oa_model = model if prov == "openai" and model else "gpt-image-2"
    if S._resolve_provider_key("openai"):
        return {"ok": True, "provider": "openai", "model": oa_model, "label": "OpenAI " + oa_model}
    if S.detect_agent_bin("codex") and S._agent_logged_in("codex") is not False:
        return {"ok": True, "provider": "openai", "model": oa_model, "codex": True,
                "label": "OpenAI %s via the Codex CLI" % oa_model}
    return {"ok": False, "reason": NO_IMAGES}


_AVAIL = {"at": 0.0, "val": None}
# After a run could not sign in, runs wait until the sign-in changes, for at
# most this long (a refresh that failed once may work the next time).
AUTH_HOLD_S = 6 * 3600


def _iso_ts(s):
    try:
        s = re.sub(r"\.\d+", "", str(s).strip()).replace("Z", "+00:00")
        return datetime.datetime.fromisoformat(s).timestamp()
    except Exception:
        return None


def _login_probe(rt: str) -> dict:
    """Is the user signed in to the CLI `rt`, as far as a cheap check can
    tell: {"ok": True | False | None, "reason", "stamp"}. serve's
    _agent_logged_in only sees that a login is stored (a credentials file or
    keychain entry), so an expired one still looks signed in. For Claude
    Code, `claude auth status --json` (local, no model call, well under a
    second) also says when the login expires; that expiry is the `stamp`,
    which changes when the user signs in again. A token the server revoked
    early still passes: only a real turn finds that, and _note_auth keeps
    what the last one found."""
    name = RUNTIME_NAMES.get(rt, rt)
    if rt == "claude":
        bin_path = S.detect_agent_bin("claude")
        info = None
        if bin_path:
            try:
                r = subprocess.run([bin_path, "auth", "status", "--json"], capture_output=True, text=True,
                                   timeout=8, stdin=subprocess.DEVNULL)
                info = json.loads(r.stdout or "{}")
            except Exception:
                info = None
        if isinstance(info, dict) and "loggedIn" in info:
            stamp = str(info.get("loginExpiresAt") or "") or None
            if not info.get("loggedIn"):
                return {"ok": False, "reason": "sign in to %s first." % name, "stamp": stamp}
            exp = _iso_ts(stamp) if stamp else None
            if exp and exp < time.time():
                lt = time.localtime(exp)
                return {"ok": False, "stamp": stamp,
                        "reason": "your %s sign-in expired on %s %d: sign in to %s again." % (
                            name, time.strftime("%b", lt), lt.tm_mday, name)}
            return {"ok": True, "reason": "", "stamp": stamp}
    ok = S._agent_logged_in(rt)
    return {"ok": ok, "reason": "sign in to %s first." % name if ok is False else "", "stamp": None}


def _auth_hold(rt: str, stamp):
    """The last run's sign-in failure, while it still stands: same CLI, the
    same login as then (only known where the probe has a stamp), and less
    than AUTH_HOLD_S ago."""
    af = load()["state"].get("authFailure")
    if not isinstance(af, dict) or af.get("runtime") != rt:
        return None
    if time.time() - float(af.get("at") or 0) > AUTH_HOLD_S:
        return None
    if not af.get("login") or not stamp or af["login"] != stamp:
        return None
    return af


def availability(fresh: bool = False) -> dict:
    """Can each job run on this install, and if not, why. Every job runs on
    runtime(). Cached for a minute: a sign-in check can touch the keychain."""
    if not fresh and _AVAIL["val"] and time.time() - _AVAIL["at"] < 60:
        return _AVAIL["val"]
    images = _image_route()
    rt = runtime()
    name = RUNTIME_NAMES.get(rt, rt)
    probe = _login_probe(rt) if S.detect_agent_bin(rt) else {}
    held = _auth_hold(rt, probe.get("stamp")) if probe.get("ok") is not False else None
    if not S.detect_agent_bin(rt):
        manager = {"ok": False, "reason": "Caretaker runs on your agent CLI (%s, set in Settings), and %s is not "
                                          "installed." % (name, name)}
    elif probe.get("ok") is False:
        manager = {"ok": False, "reason": "Caretaker runs on your agent CLI (%s, set in Settings): %s"
                                          % (name, probe.get("reason") or "sign in to %s first." % name)}
    elif held:
        manager = {"ok": False, "reason": "Caretaker runs on your agent CLI (%s, set in Settings), and its last run "
                                          "could not sign in (%s): sign in to %s again."
                                          % (name, str(held.get("reason") or "").rstrip("."), name)}
    else:
        manager = {"ok": True}
    manager["runtime"] = rt
    if not manager["ok"]:
        backfill = {"ok": False, "reason": "Caretaker reviews every image before you see it. " + manager["reason"]}
    elif not images["ok"]:
        backfill = {"ok": False, "reason": images["reason"]}
    else:
        backfill = {"ok": True}
    # Muse is the manager's worker, so it can run exactly when the manager can.
    val = {"caretaker": manager, "muse": manager, "backfill": backfill, "images": images}
    _AVAIL.update(at=time.time(), val=val)
    return val


# One image call's limit, in seconds the machine is awake. Provider calls
# carry their own socket timeouts (OpenAI's is 600 s per read), which is how
# a backfill spent hours on a few images.
IMAGE_CALL_S = 420


class ImageCallSlept(RuntimeError):
    """An image call that failed because the machine slept during it (the
    connection died with it), not because of the image."""


def _limited(fn, limit: float, what: str):
    """fn() in a thread, given at most `limit` awake seconds. Thread.join
    times out on the monotonic clock, which stands still while a Mac sleeps,
    so sleep does not use up the limit; a call that fails across a sleep
    raises ImageCallSlept. A call past its limit is abandoned (its thread
    ends with the provider's own timeout, its result unused)."""
    box = {}
    wall, mono = time.time(), time.monotonic()

    def run():
        try:
            box["value"] = fn()
        except Exception as e:   # handed to the caller
            box["error"] = e
    t = threading.Thread(target=run, daemon=True, name="caretaker-limited")
    t.start()
    t.join(limit)
    err = None
    if t.is_alive():
        err = TimeoutError("%s took longer than %d minutes" % (what, round(limit / 60)))
    elif "error" in box:
        err = box["error"]
    if err is None:
        return box.get("value")
    if (time.time() - wall) - (time.monotonic() - mono) > 60:
        raise ImageCallSlept("the computer slept during it (%s)" % str(err)[:160]) from err
    raise err


def _generate_png(prompt: str, aspect: str, out_path: str) -> None:
    route = _image_route()
    if not route["ok"]:
        raise RuntimeError(route["reason"])
    if route.get("codex"):
        tmp = _p("tmp")
        os.makedirs(tmp, exist_ok=True)
        data = _limited(lambda: S._codex_cli_generate_image(prompt, route["model"], aspect, tmp,
                                                            timeout=IMAGE_CALL_S),
                        IMAGE_CALL_S + 30, "the image")
    else:
        fn = getattr(S, _IMAGE_FNS[route["provider"]])
        key = S._resolve_provider_key(route["provider"])
        data = _limited(lambda: fn(key, prompt, route["model"], aspect, {}), IMAGE_CALL_S, "the image")
    if not data:
        raise RuntimeError("the image model returned nothing")
    tmp_out = out_path + ".tmp.png"
    with open(tmp_out, "wb") as f:
        f.write(data)
    # The library keeps samples small (512 square, 1024 wide for 16:9) and
    # PNG whatever the provider returned.
    if shutil.which("sips"):
        size = "1024" if aspect == "16:9" else "512"
        subprocess.run(["sips", "-s", "format", "png", "-Z", size, tmp_out], capture_output=True, timeout=60)
    os.replace(tmp_out, out_path)


def _image_job(fn) -> dict:
    jid = uuid.uuid4().hex[:12]
    ev = threading.Event()
    _IMAGE_JOBS[jid] = {"done": ev, "result": None, "at": time.time()}

    def work():
        try:
            _IMAGE_JOBS[jid]["result"] = fn()
        except Exception as e:
            _IMAGE_JOBS[jid]["result"] = {"ok": False, "error": str(e)[:400]}
        finally:
            ev.set()
    threading.Thread(target=work, daemon=True, name="caretaker-image-" + jid).start()
    return _image_wait(jid, IMAGE_WAIT_S)


def _image_wait(jid: str, wait: float) -> dict:
    job = _IMAGE_JOBS.get(jid)
    if not job:
        return {"ok": False, "error": "unknown image job"}
    if not job["done"].wait(timeout=max(0.0, min(wait, IMAGE_WAIT_S))):
        return {"ok": True, "pending": True, "job": jid,
                "next": "GET /__caretaker/image?job=%s&wait=100 until it is done" % jid}
    for k in [k for k, v in _IMAGE_JOBS.items() if v["done"].is_set() and time.time() - v["at"] > 3600]:
        _IMAGE_JOBS.pop(k, None)
    return job["result"]


def request_image(run_key: str, body: dict) -> dict:
    d, run = _run_counts(run_key)
    if not run:
        raise ValueError("unknown run key %r" % run_key)
    cap = int(d["config"]["muse"].get("maxImages") or 8)
    if run.get("job") == "backfill":
        # Reviewing a backfill, the manager may re-draw a few weak images.
        if int(run.get("regens") or 0) >= 3:
            raise ValueError("this review already re-drew 3 images (the cap): approve or drop the rest")
        _bump_run(run_key, "regens")
    elif int(run.get("images") or 0) >= cap:
        raise ValueError("this run already used its %d images (the cap)" % cap)
    pid = body.get("proposal") or ""
    prop = _load_prop(pid)
    if not prop or prop.get("status") not in ("draft", "pending"):
        raise ValueError("no draft or waiting proposal %r" % pid)
    src = (body.get("src") or "").strip()
    more = run.get("more") == pid
    img = next((i for i in prop.get("images") or [] if i.get("src") == src), None)
    if not img and src in ("", "new") and prop.get("kind") == "entry":
        _sample_room(prop, run, run_key)
        n = 1 + sum(1 for i in prop.get("images") or [] if "-take-" in (i.get("src") or ""))
        src = "%s-take-%d.png" % (prop.get("slug") or pid, n)
        reason = _undash(str(body.get("reason") or "A different take").strip())[:200]
        img = {"src": src, "reason": reason, "aspect": body.get("aspect") or "1:1", "kind": "take"}
        if more:
            img["new"] = True
        with _LOCK:
            fresh = _load_prop(pid) or prop
            fresh["images"] = (fresh.get("images") or []) + [img]
            _save_prop(fresh)
    if not img:
        raise ValueError("src must be \"new\" or one of %s" % ", ".join(i.get("src") or "" for i in prop.get("images") or []))
    if more and not img.get("new"):
        raise ValueError("this run only adds new takes (src \"new\")")
    if _media.is_video(src):
        raise ValueError("%s is a video: it cannot be drawn again as an image. Drop it if it fails" % src)
    prompt = body.get("prompt") or ""
    if not prompt and body.get("promptFile"):
        prompt = _read_scratch(body["promptFile"])
    prompt = prompt.strip()
    if len(prompt) < 40:
        raise ValueError("write a detailed image prompt (40+ characters)")
    aspect = body.get("aspect") or img.get("aspect") or "1:1"
    if aspect not in ("1:1", "3:2", "16:9", "2:3", "9:16"):
        aspect = img.get("aspect") or "1:1"
    _bump_run(run_key, "images")   # counted when asked, so retries can't dodge the cap
    out = os.path.join(_prop_dir(pid), src)

    def gen():
        _generate_png(prompt, aspect, out)
        with _LOCK:
            p = _load_prop(pid) or prop
            if not more:      # a take the user asked for lands on the find they are looking at
                _back_to_draft(p)
            for i in p.get("images") or []:
                if i["src"] == src:
                    i["prompt"] = prompt[:2000]
            _save_prop(p)
        return {"ok": True, "proposal": pid, "src": src}
    return _image_job(gen)


NO_VIDEO = "No video generation is set up: add a fal key in Settings > API keys."


def _max_videos(cfg: dict) -> int:
    v = (cfg or {}).get("maxVideos")
    try:
        return VIDEOS_PER_RUN if v is None else max(0, int(v))
    except Exception:
        return VIDEOS_PER_RUN


def _video_route():
    """How a video take gets made, or why it can't be: the Settings video
    default rendered from a prompt alone (an image-to-video pick becomes its
    text-to-video sibling), else the catalog's default text-to-video model.
    fal only: it is the one provider here that renders from text.
    Returns {"ok", "label", "provider", "model"} or {"ok": False, "reason"}."""
    if not S._resolve_provider_key("fal"):
        return {"ok": False, "reason": NO_VIDEO}
    ud = (S._default_providers_get() or {}).get("video") or {}
    prov, model = (ud.get("provider") or "").lower(), (ud.get("model") or "").strip()
    if prov and model:
        prov, model, _ = S._video_resolve_prompt_only(prov, model)
    if prov != "fal" or not model or "video-to-video" in model or S._video_model_is_i2v_only(prov, model):
        model = S._catalog_model_for("video-gen", "fal", "t2v")
    if not model:
        return {"ok": False, "reason": NO_VIDEO}
    return {"ok": True, "provider": "fal", "model": model, "label": "fal " + model}


def _generate_video(prompt: str, aspect: str, out_path: str) -> str:
    """Render one video take beside `out_path` (an .mp4 path), cut to a short
    silent clip with its poster. Returns the file's name as it is now."""
    route = _video_route()
    if not route["ok"]:
        raise RuntimeError(route["reason"])
    key, model, opts = S._resolve_provider_key("fal"), route["model"], {}
    # only the families whose duration vocabulary serve.py knows; the others keep their own default
    if any(k in model for k in ("veo3", "luma-dream-machine", "kling-video", "seedance", "happy-horse")):
        opts["duration"] = VIDEO_TAKE_S
    data = _limited(lambda: S._fal_generate_video(key, prompt, model, aspect, opts), VIDEO_CALL_S, "the video")
    ext = _media.sniff(data or b"")
    if ext not in _media.VIDEO_TYPES:
        raise RuntimeError("the video model returned no video")
    if len(data) > _media.MAX_VIDEO:
        raise RuntimeError("the video model returned a file that is too large")
    raw = os.path.splitext(out_path)[0] + ext
    with open(raw, "wb") as f:
        f.write(data)
    return _media.prepare_video(raw)["name"]


def request_video(run_key: str, body: dict) -> dict:
    """A generated video take for a draft about movement: `src` "new" only,
    one per draft (a "more" run may add its own), `maxVideos` per run."""
    d, run = _run_counts(run_key)
    if not run:
        raise ValueError("unknown run key %r" % run_key)
    if run.get("job") == "backfill":
        raise ValueError("video takes are made for a research run's own drafts")
    route = _video_route()
    if not route["ok"]:
        raise ValueError(route["reason"])
    cap = _max_videos(d["config"]["muse"])
    if cap <= 0:
        raise ValueError("video takes are off (videos per run is 0 in Capabilities > Caretaker)")
    if int(run.get("videos") or 0) >= cap:
        raise ValueError("this run already used its %d videos (the cap)" % cap)
    pid = body.get("proposal") or ""
    prop = _load_prop(pid)
    if not prop or prop.get("status") not in ("draft", "pending"):
        raise ValueError("no draft or waiting proposal %r" % pid)
    if prop.get("kind") != "entry" or prop.get("family") not in MOVING_FAMILIES:
        raise ValueError("video takes are only for %s drafts: give this one image takes" % " and ".join(
            FAMILIES[f]["label"] for f in MOVING_FAMILIES))
    if (body.get("src") or "new").strip() != "new":
        raise ValueError("a video take is always new (src \"new\"): a video is not drawn again")
    more = run.get("more") == pid
    made = lambda i: i.get("kind") != "capture" and _media.is_video(i.get("src"))  # noqa: E731
    if not more and any(made(i) for i in prop.get("images") or []):
        raise ValueError("this draft already has its generated video (one per draft)")
    _sample_room(prop, run, run_key)
    prompt = body.get("prompt") or ""
    if not prompt and body.get("promptFile"):
        prompt = _read_scratch(body["promptFile"])
    prompt = prompt.strip()
    if len(prompt) < 60:
        raise ValueError("write a detailed video prompt (60+ characters): what the frame shows, what moves, "
                         "how fast, how it starts and ends")
    aspect = body.get("aspect") if body.get("aspect") in ("16:9", "9:16") else "16:9"
    n = 1 + sum(1 for i in prop.get("images") or [] if "-take-" in (i.get("src") or ""))
    src = "%s-take-%d.mp4" % (prop.get("slug") or pid, n)
    reason = _undash(str(body.get("reason") or "A generated clip of the motion").strip())[:200]
    img = {"src": src, "reason": reason, "aspect": aspect, "kind": "take", "type": "video"}
    if more:
        img["new"] = True
    with _LOCK:
        fresh = _load_prop(pid) or prop
        fresh["images"] = (fresh.get("images") or []) + [img]
        _save_prop(fresh)
    _bump_run(run_key, "videos")   # counted when asked, so retries can't dodge the cap
    out = os.path.join(_prop_dir(pid), src)

    def gen():
        try:
            name = _generate_video(prompt, aspect, out)
        except Exception:
            with _LOCK:           # a clip that was never made leaves the draft
                p = _load_prop(pid) or prop
                p["images"] = [i for i in p.get("images") or [] if i.get("src") != src]
                _save_prop(p)
            raise
        with _LOCK:
            p = _load_prop(pid) or prop
            if not more:
                _back_to_draft(p)
            for i in p.get("images") or []:
                if i.get("src") == src:
                    i.update(src=name, prompt=prompt[:2000], model=route["model"])
            _save_prop(p)
        return {"ok": True, "proposal": pid, "src": name, "type": "video"}
    return _image_job(gen)


def _sample_key(img: dict) -> str:
    return img.get("src") or img.get("embed") or ""


def _moves(img: dict) -> bool:
    """A sample that plays on the board: a video, or an embedded post."""
    return img.get("type") in ("video", "embed")


def _needs_moving(prop: dict) -> bool:
    """A draft in a family about movement that has only stills so far."""
    return prop.get("family") in MOVING_FAMILIES and not any(_moves(i) for i in prop.get("images") or [])


NEEDS_MOVING = ("this draft is about movement and has only stills: add a video of it (`url` of the video file, "
                "or of a YouTube, Vimeo or X post)")


def _sample_room(prop: dict, run: dict, run_key: str) -> None:
    """A run may add samples to its own drafts (up to SAMPLES_FIRST), or, as
    a "more" run, up to MORE_TAKES to the one find it was started for."""
    n = len(prop.get("images") or [])
    if run.get("more"):
        if run["more"] != prop.get("id"):
            raise ValueError("this run is for %s only" % run["more"])
        if sum(int(run.get(k) or 0) for k in ("captures", "images", "videos")) >= MORE_TAKES:
            raise ValueError("this run already brought %d new samples (the cap)" % MORE_TAKES)
        if n >= SAMPLES_MAX:
            raise ValueError("this find already has %d samples (the cap)" % SAMPLES_MAX)
    else:
        if prop.get("runKey") != run_key:
            raise ValueError("that draft is not from this run")
        if n >= SAMPLES_FIRST:
            raise ValueError("this draft already has %d samples (the cap)" % SAMPLES_FIRST)


def add_media(run_key: str, body: dict) -> dict:
    """A real capture for a draft: a file from the worker's scratch dir (a
    screenshot, a downloaded picture or video), a picture or video link, or
    a YouTube, Vimeo or X post. Kept with the page it came from; a video is
    trimmed and gets its poster."""
    d, run = _run_counts(run_key)
    if not run:
        raise ValueError("unknown run key %r" % run_key)
    pid = str(body.get("proposal") or "")
    prop = _load_prop(pid)
    if not prop or prop.get("status") not in ("draft", "pending"):
        raise ValueError("no draft or waiting proposal %r" % pid)
    _sample_room(prop, run, run_key)
    source = str(body.get("source") or "").strip()
    if not re.match(r"^https?://\S+$", source):
        raise ValueError("source must be the page the capture came from (https://...)")
    caption = _undash(str(body.get("caption") or "").strip())[:300]
    if len(caption) < 8:
        raise ValueError("caption: say what it shows and who made it")
    url = str(body.get("url") or "").strip()
    folder = _prop_dir(pid)
    taken = {i.get("src") for i in prop.get("images") or []}
    n = next(k for k in range(1, 100) if not any(t and t.startswith("cap-%d." % k) for t in taken))
    item = {"reason": caption, "source": source[:500], "kind": "capture"}

    def same_bytes(img, data):
        path = os.path.join(folder, img.get("src") or "")
        try:
            if not img.get("src") or os.path.getsize(path) != len(data):
                return False
            with open(path, "rb") as f:
                return f.read() == data
        except OSError:
            return False

    doubles = []   # stills of the piece a moving sample now shows

    def still(data, moving=False):
        ext = _media.sniff(data)
        if ext not in _media.IMAGE_TYPES or len(data) > SAMPLE_MAX_BYTES:
            raise ValueError("a still must be a picture under %d MB" % (SAMPLE_MAX_BYTES // (1024 * 1024)))
        for i in prop.get("images") or []:
            if i.get("kind") != "capture" or not same_bytes(i, data):
                continue
            if moving and not _moves(i):
                doubles.append(i.get("src"))
            elif not moving and _moves(i):
                raise ValueError("that picture is the still of a post already on this draft: the post shows it "
                                 "moving, so no still is needed. Capture a different piece")
        name = "cap-%d%s" % (n, ext)
        with open(os.path.join(folder, name), "wb") as f:
            f.write(data)
        return name

    emb = _media.embed_of(url) if url else None
    if emb:
        item.update(type="embed", embed=emb["embed"], src="")
        if body.get("posterPath"):
            with open(_scratch_path(body["posterPath"]), "rb") as f:
                item["src"] = still(f.read(SAMPLE_MAX_BYTES + 1), moving=True)
        elif emb["thumb"]:
            try:
                item["src"] = still(S._taste._fetch(emb["thumb"])[0], moving=True)
            except Exception:
                pass
    else:
        if body.get("path"):
            with open(_scratch_path(body["path"]), "rb") as f:
                data = f.read(_media.MAX_VIDEO + 1)
        elif url:
            data = S._taste._fetch(url, _media.MAX_VIDEO)[0]
        else:
            raise ValueError("send `path` (a file in your scratch dir) or `url`")
        if len(data) > _media.MAX_VIDEO:
            raise ValueError("that file is too large")
        ext = _media.sniff(data)
        if not ext:
            raise ValueError("that is not a picture or a video (PNG, JPEG, WebP, GIF, MP4, WebM, MOV)")
        if ext in _media.VIDEO_TYPES:
            name = "cap-%d%s" % (n, ext)
            with open(os.path.join(folder, name), "wb") as f:
                f.write(data)
            out = _media.prepare_video(os.path.join(folder, name))
            item.update(type="video", src=out["name"])
            if not out["poster"] and body.get("posterPath"):
                with open(_scratch_path(body["posterPath"]), "rb") as f:
                    shot = f.read(SAMPLE_MAX_BYTES + 1)
                if _media.sniff(shot) == ".jpg":
                    with open(os.path.join(folder, _media.poster_name(out["name"])), "wb") as f:
                        f.write(shot)
        else:
            item.update(type="image", src=still(data))
    if run.get("more") == pid:
        item["new"] = True
    with _LOCK:
        fresh = _load_prop(pid) or prop
        kept = [i for i in fresh.get("images") or [] if i.get("src") not in doubles]
        fresh["images"] = kept + [item]
        _save_prop(fresh)
    for name in doubles:
        if os.path.isfile(os.path.join(folder, name)):
            os.remove(os.path.join(folder, name))
    _bump_run(run_key, "captures")
    out = {"ok": True, "proposal": pid, "sample": item}
    if doubles:
        out["replaced"] = doubles   # the still of the same piece: the post shows it moving
    if _needs_moving(fresh):
        out["next"] = NEEDS_MOVING
    return out


def set_sample(pid: str, body: dict) -> dict:
    """The user keeps (1) or drops (-1) one sample of a find, or clears it
    (0); the Caretaker's check removes a broken one (`drop`)."""
    key = str(body.get("sample") or "")
    with _LOCK:
        prop = _load_prop(pid)
        if not prop or prop.get("status") not in ("draft", "pending"):
            raise ValueError("no draft or waiting proposal %r" % pid)
        imgs = prop.get("images") or []
        img = next((i for i in imgs if _sample_key(i) == key), None)
        if not img:
            raise ValueError("no sample %r on %s" % (key, pid))
        if body.get("drop"):
            for name in (img.get("src"), _media.poster_name(img["src"]) if _media.is_video(img.get("src")) else ""):
                if name and os.path.isfile(os.path.join(_prop_dir(pid), name)):
                    os.remove(os.path.join(_prop_dir(pid), name))
            prop["images"] = [i for i in imgs if i is not img]
        else:
            pick = max(-1, min(1, int(body.get("pick") or 0)))
            img["pick"] = pick
            img.pop("new", None)
            _append_jsonl(_p("picks.jsonl"), {
                "at": time.time(), "id": pid, "sample": key, "family": prop.get("family"),
                "taste": prop.get("taste") or "mine", "kind": img.get("kind") or "take",
                "host": urllib.parse.urlparse(img.get("source") or "").netloc.replace("www.", "", 1), "pick": pick})
        _save_prop(prop)
    return {"ok": True, "id": pid, "images": prop["images"]}


def more_takes(pid: str) -> dict:
    """The user wants more like the samples they kept: a short Muse run for
    this one find brings up to MORE_TAKES new samples, straight onto it."""
    prop = _load_prop(pid)
    if not prop or prop.get("status") != "pending" or prop.get("kind") != "entry":
        raise ValueError("more takes are for a waiting catalog find")
    if not any((i.get("pick") or 0) > 0 for i in prop.get("images") or []):
        raise ValueError("keep at least one sample first")
    if len(prop.get("images") or []) >= SAMPLES_MAX:
        raise ValueError("this find already has %d samples; drop some first" % SAMPLES_MAX)
    runs = load()["state"]["runs"]
    if any(r.get("more") == pid and r.get("status") == "running" for r in runs.values()):
        raise ValueError("Muse is already finding more for this one")
    av = availability(fresh=True)["muse"]
    if not av["ok"]:
        raise ValueError(av["reason"])
    key = _run_record("muse", "more")
    with _LOCK:
        d = load()
        d["state"]["runs"][key]["more"] = pid
        save(d)
        fresh = _load_prop(pid) or prop
        fresh["moreRun"] = key
        _save_prop(fresh)
    try:
        _spawn_worker(key)
    except Exception as e:
        _finish_run(key, "failed", "Could not start Muse: %s" % e)
        raise ValueError("could not start Muse: %s" % e)
    return {"ok": True, "runKey": key}


def _keepers(prop: dict) -> list:
    """What accepting a find keeps: the samples kept, or, when none was
    marked, every sample not dropped."""
    have = [i for i in prop.get("images") or []
            if i.get("embed") or (i.get("src") and os.path.isfile(os.path.join(_prop_dir(prop["id"]), i["src"])))]
    kept = [i for i in have if (i.get("pick") or 0) > 0]
    return kept or [i for i in have if (i.get("pick") or 0) >= 0]


# ── accept / reject ────────────────────────────────────────────────────────

def _rebuild_indexes() -> str:
    script = os.path.join(S.INSTALL_ROOT, "scripts", "build-catalog-indexes.py")
    if not os.path.isfile(script):
        return "index script missing"
    r = subprocess.run([sys.executable, script], cwd=S.INSTALL_ROOT,
                       capture_output=True, text=True, timeout=240)
    return "" if r.returncode == 0 else (r.stderr or r.stdout or "index build failed")[-400:]


def _roster_line(prop: dict) -> str:
    line = (prop.get("roster") or {}).get("line") or ""
    line = line.strip()
    if not line.startswith("- "):
        line = "- " + line.lstrip("-* ")
    link = "./catalog/%s" % prop["file"]
    if link not in line:
        line += " → [`%s`](%s)" % (prop["file"], link)
    return line


def _roster_insert(prefix: str, group: str, line: str, file: str) -> str:
    path = os.path.join(S.INSTALL_ROOT, "PROTOTYPE.md")
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except Exception:
        return "PROTOTYPE.md missing"
    if "./catalog/%s" % file in text:
        return ""
    lines = text.split("\n")
    norm = lambda s: re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()
    at = None
    for i, l in enumerate(lines):
        m = re.match(r"^\*\*(.+?):?\*\*:?\s*$", l.strip())
        if m and norm(m.group(1)) == norm(group):
            j, last = i + 1, None
            while j < len(lines) and (lines[j].startswith("- ") or (not lines[j].strip() and last is None)):
                if lines[j].startswith("- "):
                    last = j
                j += 1
            at = (last + 1) if last is not None else i + 1
            break
    if at is None:
        hits = [i for i, l in enumerate(lines)
                if l.startswith("- ") and ("./catalog/%s-" % prefix) in l]
        if not hits:
            return "no roster section for %s" % prefix
        at = hits[-1] + 1
    lines.insert(at, line)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    os.replace(tmp, path)
    return ""


def _carry_marks(pid: str, new_id: str) -> None:
    """The user's marks on a waiting find follow it into the catalog."""
    try:
        S._taste.rename_card("p:" + pid, new_id)
    except Exception:
        pass


def accept(pid: str) -> dict:
    with _LOCK:
        prop = _load_prop(pid)
        if not prop or prop.get("status") != "pending":
            raise ValueError("no pending proposal %r" % pid)
        if prop.get("kind") == "finding":   # "Got it" files it as seen; a font is installed
            installed, notes = None, []
            if prop.get("font"):
                if S._font_slug(prop["font"].get("family")) in _installed_fonts():
                    notes.append("%s is already in your fonts, so nothing was added." % prop["font"].get("family"))
                else:
                    installed = _install_font(prop)
            prop.update(status="accepted", decidedAt=time.time())
            if installed:
                prop["installed"] = installed
            _save_prop(prop)
            if prop.get("font"):
                _carry_marks(pid, "f:" + S._font_slug(prop["font"].get("family")))
            return {"ok": True, "id": pid, "copied": [], "notes": notes, "installed": installed}
        lib, src_dir = _lib_dir(), _prop_dir(pid)
        keep = _p("accepted", "catalog")
        os.makedirs(keep, exist_ok=True)
        copied, notes = [], []
        if prop["kind"] == "entry":
            dest = os.path.join(lib, prop["file"])
            if os.path.exists(dest):
                raise ValueError("%s already exists in the library" % prop["file"])
            # Only the samples the user kept. Generated pictures sit beside
            # the entry; captures of other people's work go to
            # catalog/captured/ (kept out of the repo), each with the page it
            # came from, and so does a generated video (a heavy file).
            files, items, cap = [], [], "captured/%s" % os.path.splitext(prop["file"])[0]
            for i in _keepers(prop):
                it = {k: i[k] for k in IMAGE_KEYS if i.get(k)}
                if i.get("kind") != "capture" and not _media.is_video(i.get("src")):
                    files.append((i["src"], i["src"]))
                    it["src"] = i["src"]
                elif i.get("src"):
                    files.append((i["src"], cap + "/" + i["src"]))
                    it["src"] = "catalog/%s/%s" % (cap, i["src"])
                    poster = _media.poster_name(i["src"]) if _media.is_video(i["src"]) else ""
                    if poster and os.path.isfile(os.path.join(src_dir, poster)):
                        files.append((poster, cap + "/" + poster))
                        it["poster"] = "catalog/%s/%s" % (cap, poster)
                else:
                    continue      # an embed with no still stays a link on the find
                items.append(it)
            with open(os.path.join(src_dir, prop["file"]), encoding="utf-8") as f:
                md = _set_fm_images(f.read(), items)
            for folder in (lib, keep):
                with open(os.path.join(folder, prop["file"]), "w", encoding="utf-8") as f:
                    f.write(md)
            copied.append(prop["file"])
        else:
            files = [i["src"] for i in prop.get("images") or []
                     if os.path.isfile(os.path.join(src_dir, i["src"]))
                     and not os.path.exists(os.path.join(lib, i["src"]))]
            if not files:
                raise ValueError("no generated image to accept")
            files = [(n, n) for n in files]
        for name, rel in files:
            for folder in (lib, keep):
                os.makedirs(os.path.dirname(os.path.join(folder, rel)), exist_ok=True)
                shutil.copy2(os.path.join(src_dir, name), os.path.join(folder, rel))
            copied.append(rel)
        family = prop.get("family") or prop["file"].split("-", 1)[0]
        if prop["kind"] == "entry" and _catalog.indexed(family):
            err = _rebuild_indexes()
            if err:
                notes.append("index rebuild: " + err)
        if prop["kind"] == "entry" and FAMILIES.get(family, {}).get("roster") and prop.get("roster"):
            line = _roster_line(prop)
            err = _roster_insert(family, prop["roster"].get("group") or "", line, prop["file"])
            if err:
                notes.append("roster: " + err)
            else:
                _append_jsonl(_p("accepted", "roster.jsonl"),
                              {"prefix": family, "group": prop["roster"].get("group"),
                               "line": line, "file": prop["file"]})
        prop["status"] = "accepted"
        prop["decidedAt"] = time.time()
        prop["acceptedFiles"] = copied
        _save_prop(prop)
    if prop["kind"] == "entry":
        _carry_marks(pid, "e:" + os.path.splitext(prop["file"])[0])
    return {"ok": True, "id": pid, "copied": copied, "notes": notes}


def take_anyway(pid: str) -> dict:
    """The user overrules Caretaker (a draft it dropped or never decided) or
    changes their own mind (one they rejected): it goes into use now. Logged,
    so Caretaker sees where its bar was off."""
    with _LOCK:
        prop = _load_prop(pid)
        if not prop or prop.get("status") not in ("dropped", "draft", "rejected"):
            raise ValueError("nothing to take: %r is not dropped, unchecked or rejected" % pid)
        was = prop["status"]
        prop.update(status="pending", overriddenFrom=was, overriddenAt=time.time())
        if was != "rejected" and not (prop.get("review") or {}).get("note"):
            prop["review"] = {"note": "You took this over Caretaker's call.", "at": time.time()}
        _save_prop(prop)
    if was != "rejected":
        _append_jsonl(_p("overrides.jsonl"), {
            "at": time.time(), "kind": prop.get("kind"), "title": prop.get("title"), "job": prop.get("job"),
            "family": prop.get("family"), "was": was, "yourReason": prop.get("dropReason") or ""})
    return accept(pid)


def ask_again(pid: str, note: str) -> dict:
    """The user asks Caretaker to look again at a draft it dropped (or never
    decided), with what they think it missed. Its run goes back to Caretaker,
    who is woken to check it with the note and say what it decided."""
    note = _undash((note or "").strip())[:600]
    with _LOCK:
        prop = _load_prop(pid)
        if not prop or prop.get("status") not in ("dropped", "draft"):
            raise ValueError("only something Caretaker dropped or has not checked can be looked at again")
        if prop.get("status") == "dropped":
            prop["previousDrop"] = prop.get("dropReason") or ""
            prop.pop("dropReason", None)
            prop.pop("decidedAt", None)
        prop.update(status="draft", userNote=note or "(no note)", recheckAt=time.time())
        _save_prop(prop)
        d = load()
        r = d["state"]["runs"].get(prop.get("runKey") or "")
        if not r:
            raise ValueError("its run is gone")
        if r.get("status") not in ("running", "reviewing"):
            r.update(status="reviewing", wokenAt=None, round=2)   # a look again, not a send-back
        if r["key"] not in (d["state"].get("reviewQueue") or []) and r.get("status") == "reviewing" and not r.get("wokenAt"):
            d["state"]["reviewQueue"] = (d["state"].get("reviewQueue") or []) + [r["key"]]
        save(d)
    _try_reviews()
    return {"ok": True, "id": pid, "runKey": prop.get("runKey")}


# ── the user's own pins ────────────────────────────────────────────────────
# A picture the user pins to the catalog board gets a first look from the pin
# assessor (a shipped worker): a family, tags, the closest entries, a line.
# Pins wait a little so a burst of drops is one run.

PIN_ASSESSOR = "pin-assessor"
PIN_SETTLE_S = 120
PIN_BATCH = 12


def pins_added(ids: list) -> None:
    with _LOCK:
        d = load()
        q = [x for x in (d["state"].get("pinQueue") or []) if x not in ids] + list(ids)
        d["state"]["pinQueue"] = q[-60:]
        d["state"]["pinQueueAt"] = time.time()
        save(d)


def _try_pin_assess() -> None:
    d = load()
    q = d["state"].get("pinQueue") or []
    if not q or time.time() - float(d["state"].get("pinQueueAt") or 0) < PIN_SETTLE_S:
        return
    if not _member(PIN_ASSESSOR) or not availability()["muse"]["ok"]:
        return
    batch = q[:PIN_BATCH]
    focus = ("Look at these pins the user just added to their catalog board and assess each one:\n"
             + S._taste.pin_brief(batch))
    res = start_job(PIN_ASSESSOR, "pins", focus)
    if res.get("ok") or not res.get("busy"):
        with _LOCK:
            d = load()
            d["state"]["pinQueue"] = [x for x in (d["state"].get("pinQueue") or []) if x not in batch]
            save(d)


def save_assessment(run_key: str, body: dict) -> dict:
    r = load()["state"]["runs"].get(run_key)
    if not r or r.get("job") != PIN_ASSESSOR or r.get("status") != "running":
        raise ValueError("unknown or finished pin assessor run %r" % run_key)
    pin = str(body.get("pin") or "")
    if ("`%s`" % pin) not in (r.get("focus") or ""):
        raise ValueError("pin %r is not part of this run" % pin)
    return {"ok": True, "suggested": S._taste.set_suggested(pin, body)}


def promote_pin(card_id: str) -> dict:
    """The user wants one of their pins in the catalog: Muse drafts the entry
    from it (checked as a draft like any other), and it comes back as a New
    card the user adds."""
    if not card_id.startswith("o:"):
        return {"ok": False, "error": "only your own pins are turned into entries this way"}
    brief = S._taste.pin_brief([card_id])
    if not brief:
        return {"ok": False, "error": "no such pin"}
    focus = ("Draft ONE catalog entry from this pin the user saved. Their tags and notes say what they "
             "like about it; the pictures are references to describe, not sample images to reuse (draw "
             "fresh samples). Pick the family that fits, find the closest existing entries so the new one "
             "is genuinely different, and say in `why` what this pin adds.\n" + brief)
    res = start_job("muse", "pin", focus)
    if res.get("ok"):
        S._taste.set_proposal(card_id, res["runKey"])
    return res


def dismiss(pid: str) -> dict:
    """The user removed a waiting find from the board. Not a taste signal:
    it never reaches the rejection feed, it is only kept out of the next
    runs so it is not brought back. A find already turned down only leaves
    the board (`hidden`); its "no" stays in the Caretaker's memory."""
    with _LOCK:
        prop = _load_prop(pid)
        if prop and prop.get("status") == "rejected":
            prop["hidden"] = time.time()
            _save_prop(prop)
            return {"ok": True, "id": pid}
        if not prop or prop.get("status") != "pending":
            raise ValueError("no pending proposal %r" % pid)
        prop["status"] = "dismissed"
        prop["decidedAt"] = time.time()
        _save_prop(prop)
    _append_jsonl(_p("dismissed.jsonl"), {
        "at": time.time(), "id": pid, "kind": prop.get("kind"), "family": prop.get("family"),
        "taste": prop.get("taste") or "mine",
        "slug": prop.get("slug") or prop.get("target"), "title": prop.get("title")})
    return {"ok": True, "id": pid}


def undismiss(pid: str) -> dict:
    with _LOCK:
        prop = _load_prop(pid)
        if prop and prop.get("status") == "rejected" and prop.get("hidden"):
            prop.pop("hidden", None)
            _save_prop(prop)
            return {"ok": True, "id": pid}
        if not prop or prop.get("status") != "dismissed":
            raise ValueError("no removed proposal %r" % pid)
        prop["status"] = "pending"
        prop.pop("decidedAt", None)
        _save_prop(prop)
    return {"ok": True, "id": pid}


def reject(pid: str, reason: str) -> dict:
    with _LOCK:
        prop = _load_prop(pid)
        if not prop or prop.get("status") != "pending":
            raise ValueError("no pending proposal %r" % pid)
        prop["status"] = "rejected"
        prop["decidedAt"] = time.time()
        prop["reason"] = _undash((reason or "").strip())[:500]
        _save_prop(prop)
    _append_jsonl(_p("rejections.jsonl"), {
        "at": time.time(), "kind": prop.get("kind"), "slug": prop.get("slug") or prop.get("target"),
        "family": prop.get("family"), "title": prop.get("title"), "reason": prop["reason"],
        "taste": prop.get("taste") or "mine",
        "images": [i["src"] for i in prop.get("images") or []] if prop.get("kind") == "image" else None,
    })
    return {"ok": True, "id": pid}


def reinstall_accepted() -> None:
    """An app update swaps the install folder, which takes accepted entries
    with it. Put back anything the user accepted that is missing. Copies kept
    before the catalog rename sit in accepted/design-library/."""
    lib = _lib_dir()
    restored, reindex = [], False
    for keep in (_p("accepted", "catalog"), _p("accepted", "design-library")):
        if not os.path.isdir(keep):
            continue
        for folder, _dirs, names in os.walk(keep):     # captured media sit in captured/<slug>/
            for name in names:
                rel = os.path.relpath(os.path.join(folder, name), keep)
                if not os.path.exists(os.path.join(lib, rel)):
                    os.makedirs(os.path.dirname(os.path.join(lib, rel)), exist_ok=True)
                    shutil.copy2(os.path.join(folder, name), os.path.join(lib, rel))
                    restored.append(rel)
                    if folder == keep and name.endswith(".md") and _catalog.indexed(name.split("-", 1)[0]):
                        reindex = True
    if reindex:
        _rebuild_indexes()
    for row in _read_jsonl(_p("accepted", "roster.jsonl")):
        if row.get("file") and os.path.exists(os.path.join(lib, row["file"])):
            line = (row.get("line") or "").replace("./design-library/", "./catalog/")
            _roster_insert(row.get("prefix") or "", row.get("group") or "", line, row["file"])
    if restored:
        print("[caretaker] restored %d accepted catalog files after an update" % len(restored), flush=True)


# ── backfill ───────────────────────────────────────────────────────────────

_PROMPT_SYSTEM = (
    "You write ONE image-generation prompt for a catalog sample image. "
    "Read the library entry, then describe the image so it shows the entry's own "
    "visual signatures precisely: palette, materials, light, composition, typography "
    "treatment. A UI mockup shows a realistic app or web screen styled in the entry's "
    "look with short placeholder copy. An isolated motif shows the signature element "
    "alone on a plain ground. No brand names, no logos, no real people. Reply with the "
    "prompt only, 60 to 140 words, no preamble, no dashes other than hyphens.")


def _write_prompt(entry_text: str, src: str, reason: str, avoid: list) -> str:
    profile = S.model_routing.resolve("fast", runtime(), None, S._compact_config(), role="summary")
    ask = ("Image file: %s\nPurpose: %s\n%s\nLibrary entry:\n%s" % (
        src, reason or "sample image",
        ("The user rejected earlier images for this entry: %s\n" % "; ".join(avoid)) if avoid else "",
        entry_text[:9000]))
    out = S._tracked_helper_complete(None, profile, _PROMPT_SYSTEM, ask, tools="none",
                                     timeout=240, reasoning=profile.get("reasoning"))
    return _undash((out or "").strip().strip('"'))


def start_backfill(trigger: str) -> dict:
    av = availability(fresh=True)["backfill"]
    if not av["ok"]:
        return {"ok": False, "error": av["reason"], "unavailable": True}
    d = load()
    open_bf = [r for r in d["state"]["runs"].values()
               if r.get("job") == "backfill" and r.get("status") == "running"]
    if open_bf:
        return {"ok": False, "error": "an image backfill is already running"}
    key = _run_record("backfill", trigger)
    per = max(1, min(30, int(d["config"]["backfill"].get("perRun") or 6)))
    _start_backfill_thread(key, per)
    return {"ok": True, "runKey": key}


def _start_backfill_thread(key: str, per: int) -> None:
    threading.Thread(target=_backfill_work, args=(key, per), daemon=True,
                     name="caretaker-backfill").start()


# A backfill image whose draw failed this many times in a row is skipped
# until a week after its last failure, so one stubborn image cannot take a
# run's whole quota every day. Only the image call counts: a prompt writer
# that cannot run, or a sleep that cut the call off, is not the image's fault.
IMAGE_FAIL_SKIP = 2
IMAGE_FAIL_RETRY_S = 7 * 86400


def _image_skipped(rec, now: float) -> bool:
    return isinstance(rec, dict) and int(rec.get("n") or 0) >= IMAGE_FAIL_SKIP \
        and now - float(rec.get("at") or 0) < IMAGE_FAIL_RETRY_S


def _mark_image(ref: str, error: str = "") -> None:
    """Count a failed draw of backfill image `ref` (entry/src), or clear its
    count once it is drawn."""
    with _LOCK:
        d = load()
        fails = d["state"].setdefault("imageFails", {})
        if error:
            n = int((fails.get(ref) or {}).get("n") or 0) + 1
            fails[ref] = {"n": n, "at": time.time(), "error": _undash(error)[:200]}
        elif fails.pop(ref, None) is None:
            return
        save(d)


def _image_fails(missing_refs: set) -> dict:
    """The failure counts, without images no longer missing."""
    with _LOCK:
        d = load()
        fails = d["state"].get("imageFails") or {}
        kept = {k: v for k, v in fails.items() if k in missing_refs}
        if len(kept) != len(fails):
            d["state"]["imageFails"] = kept
            save(d)
    return kept


def _backfill_work(key: str, per: int) -> None:
    t0 = time.monotonic()      # awake time: a Mac asleep mid-run is not work
    pending = set()
    for p in list_proposals("draft") + list_proposals("pending"):
        if p.get("kind") == "image":
            pending.update("%s/%s" % (p.get("file"), i["src"]) for i in p.get("images") or [])
    avoid_by_entry = {}
    for row in _read_jsonl(_p("rejections.jsonl")):
        if row.get("kind") == "image" and row.get("reason"):
            avoid_by_entry.setdefault(row.get("slug"), []).append(row["reason"])
    missing = missing_images()
    fails = _image_fails({"%s/%s" % (m[0], m[1]) for m in missing})
    now = time.time()
    open_ = [m for m in missing if "%s/%s" % (m[0], m[1]) not in pending]
    skipped = [m for m in open_ if _image_skipped(fails.get("%s/%s" % (m[0], m[1])), now)]
    todo = [m for m in open_ if m not in skipped][:per]
    already = sum(len(p.get("images") or []) for p in list_proposals("draft", run=key))
    with _LOCK:
        d = load()
        if d["state"]["runs"].get(key):
            d["state"]["runs"][key]["planned"] = already + len(todo)
            save(d)
    by_entry = {}
    for entry, src, reason in todo:
        by_entry.setdefault(entry, []).append((src, reason))
    made, failed, stop, writer_fails = 0, [], "", 0
    for entry, imgs in by_entry.items():
        if stop:
            break
        try:
            with open(os.path.join(_lib_dir(), entry), encoding="utf-8") as f:
                text = f.read()
        except Exception as e:
            failed.append("%s: %s" % (entry, e))
            continue
        slug = entry[:-3]
        pid = slug + "-img-" + uuid.uuid4().hex[:4]
        prop = {"id": pid, "kind": "image", "runKey": key, "job": "backfill", "status": "draft",
                "createdAt": time.time(), "family": entry.split("-", 1)[0], "target": slug,
                "file": entry, "title": _title_of(text, slug),
                "summary": "Sample image%s this entry declares but never had." % ("s" if len(imgs) > 1 else ""),
                "images": []}
        os.makedirs(_prop_dir(pid), exist_ok=True)
        for src, reason in imgs:
            if stop:
                break
            aspect = "16:9" if entry.startswith(("shader-", "motion-")) else "1:1"
            try:
                prompt = _write_prompt(text, src, reason, avoid_by_entry.get(slug) or [])
                if len(prompt) < 40:
                    raise RuntimeError("it returned too little")
            except Exception as e:
                # The prompt writer is the agent CLI: when it fails, every
                # image after this one fails the same way.
                msg = _undash(str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__)[:200]
                failed.append("%s: the prompt writer failed: %s" % (src, msg))
                writer_fails += 1
                if _AUTH_FAIL_RX.search(msg):
                    _note_auth(msg)
                    stop = "%s could not sign in (%s)" % (RUNTIME_NAMES.get(runtime(), runtime()), msg)
                elif writer_fails >= 2:
                    stop = "the prompt writer (%s) failed twice in a row" % RUNTIME_NAMES.get(runtime(), runtime())
                continue
            writer_fails = 0
            for attempt in (1, 2):
                try:
                    _generate_png(prompt, aspect, os.path.join(_prop_dir(pid), src))
                except ImageCallSlept as e:
                    if attempt == 1:
                        continue   # the sleep's fault, not the image's: once more
                    failed.append("%s: %s" % (src, str(e)[:200]))
                except Exception as e:
                    failed.append("%s: %s" % (src, str(e)[:200]))
                    _mark_image("%s/%s" % (entry, src), str(e) or type(e).__name__)
                else:
                    prop["images"].append({"src": src, "reason": reason, "aspect": aspect, "prompt": prompt[:2000]})
                    made += 1
                    _bump_run(key, "images")
                    _mark_image("%s/%s" % (entry, src))
                break
        if prop["images"]:
            _save_prop(prop)
            _bump_run(key, "proposals")
        else:
            shutil.rmtree(_prop_dir(pid), ignore_errors=True)
    made += already   # images drawn before a daemon restart cut the run off
    summary = "Drew %d image%s for %d entr%s." % (
        made, "" if made == 1 else "s", len(by_entry), "y" if len(by_entry) == 1 else "ies")
    if not todo:
        summary = "Nothing to backfill: every declared sample image exists or is waiting for review."
        if skipped:
            summary = "Nothing to draw: the only images left are ones that keep failing."
    if stop:
        summary = "Stopped early: %s. %s" % (stop, summary)
    if skipped:
        summary += " Skipped %d image%s that failed %d times in a row; each is tried again a week after its " \
                   "last failure." % (len(skipped), "" if len(skipped) == 1 else "s", IMAGE_FAIL_SKIP)
    if failed:
        summary += " Failed: " + "; ".join(failed[:4])
    with _LOCK:
        d = load()
        r = d["state"]["runs"].get(key)
        if r:
            r["workSeconds"] = round(float(r.get("workSeconds") or 0) + time.monotonic() - t0)
            save(d)
    if not made:
        _finish_run(key, "failed" if failed or stop else "done", summary)
        return
    # Drafts are hidden until Caretaker has vetted them.
    with _LOCK:
        d = load()
        r = d["state"]["runs"].get(key)
        if r:
            r["status"], r["summary"] = "reviewing", summary
        d["state"]["reviewQueue"] = (d["state"].get("reviewQueue") or []) + [key]
        save(d)
    _try_reviews()


# ── contexts: the manager, the worker, the review packet ───────────────────

URL = "$TH_DAEMON_URL"
_WEEKDAYS = ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"]


def _schedule_line(cfg: dict) -> str:
    if not _scheduled(cfg):
        return "no schedule (runs only when the user asks)"
    if not cfg.get("enabled"):
        return "off (runs only when the user asks)"
    nxt = _next_slot(cfg, datetime.datetime.now())
    when = ("weekly on " + _WEEKDAYS[int(cfg.get("weekday") or 0)]) if cfg.get("cadence") == "weekly" else "daily"
    return "%s at %02d:00, next %s" % (when, int(cfg.get("hour") or 0), nxt.strftime("%a %b %d %H:%M"))


def _memory_blocks(for_worker: bool = False) -> list:
    """What carries over between fresh sessions, for the manager and workers."""
    brief = _brief().strip() or "(empty: the user has not given lasting direction yet)"
    rej = _read_jsonl(_p("rejections.jsonl"))[-30:]
    drops = _read_jsonl(_p("drops.jsonl"))[-20:]
    runs = _read_jsonl(_p("runs.jsonl"))[-4:]
    waiting = list_proposals("pending")
    out = ["## Taste brief (the user's lasting direction)\n%s\n" % brief]
    out.append("## The user rejected before (a no for a brand holds for that brand only)\n%s\n" % ("\n".join(
        "- %s (%s)%s: %s" % (r.get("slug") or "?", r.get("family") or r.get("kind") or "",
                             (" for brand `%s`" % r["taste"]) if r.get("taste") not in (None, "", "mine") else "",
                             r.get("reason") or "no reason given") for r in rej) or "(none)"))
    out.append("## %s dropped before (quality)\n%s\n" % ("Caretaker" if for_worker else "You", "\n".join(
        "- %s (%s): %s" % (r.get("slug") or "?", r.get("family") or r.get("kind") or "",
                           r.get("reason") or "") for r in drops) or "(none)"))
    overrides = _read_jsonl(_p("overrides.jsonl"))[-15:]
    if overrides:
        out.append("## The user took these after %s dropped them (the bar was off there)\n%s\n" % (
            "Caretaker" if for_worker else "you", "\n".join(
                "- %s (%s): %s" % (o.get("title") or "?", job_label(o.get("job") or ""),
                                   ("dropped as: " + o["yourReason"]) if o.get("yourReason") else "never decided")
                for o in overrides)))
    if not for_worker:
        out.append("## Recent runs\n%s\n" % ("\n".join(
            "- %s %s: %s" % (_when(r.get("at") or 0), r.get("job") or "",
                             (r.get("summary") or "").replace("\n", " ")[:500]) for r in runs) or "(none yet)"))
    out.append("## Waiting for the user (approved, do not repeat)\n%s\n" % ("\n".join(
        "- %s: %s" % (p.get("slug") or p.get("target"), p.get("title") or "") for p in waiting) or "(none)"))
    dismissed = _read_jsonl(_p("dismissed.jsonl"))[-20:]
    if dismissed:
        out.append("## The user removed these from the board (not a dislike, just not wanted: do not bring "
                   "them back)\n%s\n" % "\n".join("- %s (%s)" % (r.get("slug") or r.get("title") or "?",
                                                                r.get("family") or r.get("kind") or "")
                                                   for r in dismissed))
    picks = _picks_summary()
    if picks:
        out.append(picks)
    out.append(_taste_block())
    if for_worker:
        # parts the user cut out of references: the sharpest taste signal, and a picture each
        try:
            cut = S._taste.parts_brief()
        except Exception:
            cut = ""
        if cut:
            out.append("## Parts the user cut out of references (the rest of each reference was thrown away)\n"
                       "Read up to four of the LIKED pictures before you search, and look for references whose "
                       "whole carries what those parts have. Never bring back what a NOT part shows.\n%s\n" % cut)
    return out


def _picks_summary() -> str:
    """What the user keeps and drops among a find's samples (their latest
    pick per sample), by kind and by source site."""
    last = {}
    for r in _read_jsonl(_p("picks.jsonl"))[-600:]:
        last[(r.get("id"), r.get("sample"))] = r
    rows = [r for r in last.values() if r.get("pick")]
    if not rows:
        return ""

    def tally(key):
        t = {}
        for r in rows:
            k = key(r)
            if k:
                t.setdefault(k, [0, 0])[0 if r["pick"] > 0 else 1] += 1
        return t
    kinds = tally(lambda r: "Real captures" if r.get("kind") == "capture" else "Generated takes")
    hosts = sorted(tally(lambda r: r.get("host")).items(), key=lambda kv: -sum(kv[1]))[:8]
    out = ["## Samples the user kept and dropped (lean toward what they keep)"]
    out += ["- %s: kept %d, dropped %d" % (k, a[0], a[1]) for k, a in sorted(kinds.items())]
    out += ["- From %s: kept %d, dropped %d" % (k, a[0], a[1]) for k, a in hosts]
    return "\n".join(out) + "\n"


TASTE_BRAND_CHARS = 700        # each brand's digest in the Caretaker's context
TASTE_BLOCK_CHARS = 4000       # the user's own taste plus every brand


def _brand_order() -> list:
    """The user's brands, the most recently marked first."""
    try:
        slugs = S._taste.brand_slugs()
    except Exception:
        return []
    def touched(slug):
        d = os.path.join(S._taste._brand_dir(slug), "pins")
        return os.path.getmtime(d) if os.path.isdir(d) else 0
    return sorted(slugs, key=touched, reverse=True)


def _taste_block() -> str:
    """The user's own taste board and one short digest per brand they keep,
    as agents read them (scoped marks). Every run searches for each."""
    try:
        text = "#" + S._taste.digest().strip() + "\n"
    except Exception:
        return ""
    brands = _brand_order()
    if not brands:
        return text
    out = [text, "## Brands the user keeps (a separate taste each: search for these too, and tag each draft or "
                 "finding with the taste it is for)\n"]
    used = len(text)
    for slug in brands:
        try:
            d = S._taste.digest("", taste=slug, with_mine=False).strip()
        except Exception:
            continue
        part = "### Brand `%s`\n%s\n" % (slug, d[:TASTE_BRAND_CHARS])
        if used + len(part) > TASTE_BLOCK_CHARS:
            out.append("(%d more brands not shown)\n" % (len(brands) - brands.index(slug)))
            break
        out.append(part)
        used += len(part)
    return "\n".join(out)


def _taste_slug(body: dict) -> str:
    """The taste a draft or finding was found for: "mine" or one of the brands."""
    t = str(body.get("taste") or "mine").strip().lower()
    if t == "mine":
        return t
    try:
        if S._taste.brand_exists(t):
            return t
        names = S._taste.brand_slugs()
    except Exception:
        names = []
    raise ValueError("taste must be \"mine\" or one of the brands: %s" % (", ".join(names) or "(none)"))


def _taste_label(prop: dict) -> str:
    t = prop.get("taste") or "mine"
    if t == "mine":
        return ""
    try:
        return S._taste.load_brand(t).get("name") or t
    except Exception:
        return t


_MANAGER_ROLE = (
    "You are the Caretaker: the ONE agent the user talks to about Woven's background work. You are a "
    "MANAGER, not a worker. Your team does the work (research, downloads, drafts, images), each worker in "
    "the background as its own agent. You decide which worker a request belongs to and start it, check what "
    "it brings back, and present only what passes. The user never talks to a worker. A worker's results "
    "reach you as DRAFTS the user cannot see: you check every one, send weak ones back once, drop bad ones, "
    "and only what passes reaches the user as cards on the board (under Suggestions), where they add or "
    "turn them down.\n\n"
    "Never do a worker's job yourself. You have no web search and cannot edit files, on purpose: material "
    "you wrote into the chat could not be checked, kept or accepted.\n\n"
    "Why the bar is high: what passes goes into use. Library entries are the vocabulary every Woven build "
    "designs with, fonts land in the user's collection. A vague, duplicate or wrong item quietly degrades "
    "everything after it. Fewer, better.\n")

_MANAGER_RULES = (
    "## Hard rules\n"
    "- You act through the Caretaker endpoints (curl), Read (to check files) and WebFetch (to check a "
    "page). Never write files, the library or PROTOTYPE.md.\n"
    "{images}"
    "- A run can be sent back once. After that: approve or drop.\n"
    "- Never use em or en dashes. Hyphen, comma or colon instead.\n"
    "- The user reads your card and a few lines, not your transcript. Keep messages short.\n"
    "- The user's taste board (in your context: liked and disliked tags, cards and notes) is the strongest "
    "signal of what to look for. Steer workers toward what is liked, keep one exploratory find per run just "
    "outside it, and never bring back what is disliked, removed or dismissed. A mark scoped to one family "
    "holds for that family only.\n"
    "- The user also keeps brands, each a taste of its own (in your context under Brands). Every run searches "
    "for the user's own taste and for each brand, each near its own likes; every draft says which taste it is "
    "for. A brand's no never steers the user's own taste or another brand, and the other way round.\n")

# What a worker can deliver. Each kind has what Accept does with it (accept(),
# named by `button` on the user's card) and how the Caretaker checks it. A run is checked by the kinds its worker
# delivers plus the worker's own notes (check.md in its folder): nothing in
# the Caretaker's instructions is written for one particular worker.
DELIVERABLES = {
    "entry": {"label": "catalog entries", "button": "Add to catalog", "done": "Added to the catalog", "check": (
        "Library entries: Read each entry file, and the family exemplar once per family. It matches the "
        "exemplar's frontmatter keys and section order; it is genuinely new (not a rename of the closest "
        "existing entry, nor of anything waiting, rejected or dropped); it is specific enough for a build "
        "agent (concrete palette, type, materials, composition, references, not mood words); its sources "
        "are real and current (WebFetch one when unsure); an aesthetic or style carries a roster line in "
        "the same format as its PROTOTYPE.md neighbours. Its samples: each capture names the page it came "
        "from and shows real work that fits the entry; drop a broken, off-brief or duplicate sample with POST "
        "`{\"sample\": \"<its src, or embed link>\", \"drop\": true}` to `<URL>/__caretaker/proposals/<id>/samples` "
        "rather than sending the whole draft back, and keep at least 3. A sample the packet marks MOVES plays "
        "on the user's board (a video, or a post); the file listed is only its still. The user wants to see "
        "work move, so when a moving sample and a picture show the same piece, drop the picture, never the "
        "moving one. A draft the packet marks NO MOVING SAMPLE gets `revise` once, asking for a video or a "
        "post of the work, or a generated video take, unless the worker's report says none could be had. A "
        "generated video is checked by its still like any other; one that fails is dropped, never drawn "
        "again.")},
    "image": {"label": "sample images", "button": "Add image", "done": "Image added", "check": (
        "Images: dispatch the image checker ONCE with every sample path from the packet (a video's is its "
        "poster) and, per image, "
        "what must be true: it shows its entry's own visual signatures (name 3 or 4 from the entry), a UI "
        "mockup reads as a real screen in that style, an isolated motif sits alone on a plain ground, no "
        "garbled text, no logos, no watermark. Ask for PASS or FAIL per image with the reason. You may "
        "re-draw a failed image once with a better prompt yourself (POST `{\"proposal\": \"<id>\", \"src\": "
        "\"<src>\", \"prompt\": \"...\"}` to `<URL>/__caretaker/image?run=<RUN>`, at most 3 per check) and "
        "check it again.")},
    "font": {"label": "fonts", "button": "Add to my fonts", "done": "Added to your fonts", "check": (
        "Fonts: an approved font is installed into the user's fonts when they accept it. Open its licence "
        "URL yourself and drop it unless the licence is on the foundry's own site and allows free "
        "commercial and web use. Its files and styles in the packet must match what the finding says. Its "
        "pictures show the user why it is worth having: send every picture path to the image checker ONCE, "
        "with what must be true of each: it shows this typeface (describe its look from the finding) in real "
        "use, as its caption says, legible, not a different font and not an unrelated image. A finding whose "
        "pictures fail goes back to the worker for better ones; with none it cannot pass.")},
    "assessment": {"label": "pin assessments", "button": "", "done": "", "check": (
        "Pin assessments go straight to the user's board as suggestions the user may take one by one; "
        "you do not check them.")},
    "note": {"label": "notes", "button": "Got it", "done": "Seen", "check": (
        "Notes: true (check the evidence it names; open the file or page when unsure), useful to the user, "
        "specific (where, what, why it matters), and not a repeat of anything delivered before or marked "
        "not useful. Its pictures, if any, go to the image checker: each must show what its caption says.")},
}


def _decide_steps() -> str:
    return (
        "Decide each draft: POST `{\"verdict\": \"approve\"|\"revise\"|\"drop\", \"note\": \"...\"}` to "
        "`%s/__caretaker/proposals/<id>/review`.\n"
        "   - approve: the note is shown to the user on the card: one or two sentences on why it is worth "
        "their time.\n"
        "   - revise: the note says exactly what to fix.\n"
        "   - drop: the note is the reason; workers read it before their next run.\n" % URL)


def _finish_steps(key: str) -> str:
    return (
        "Finish: POST `{\"summary\": \"3 to 6 lines: what passed, what you dropped and why\"}` to "
        "`%s/__caretaker/report?run=%s`. Then write to the user: one line on what you found, then the card "
        "exactly as `<caretaker-review run=\"%s\"></caretaker-review>` (it shows what passed with your notes "
        "and the buttons to accept or reject), then at most one line on what you dropped. If nothing passed, "
        "say so plainly and leave the card out.\n" % (URL, key, key))


def _review_steps(key: str) -> str:
    """How the Caretaker checks one run, generated from what its worker
    delivers and the worker's own check notes."""
    run = load()["state"]["runs"].get(key) or {}
    m = _member(run.get("job") or "") or {"id": "", "name": job_label(run.get("job") or ""), "delivers": ["note"]}
    second = int(run.get("round") or 1) >= 2
    out = ["## This run: check what %s brought back%s\n" % (m["name"], " (its fixes)" if second else "")]
    if run.get("focus"):
        out.append("The user asked for it: \"%s\". Check the drafts against that too.\n" % run["focus"])
    if run.get("workerReport"):
        out.append("%s's report:\n> %s\n" % (m["name"], run["workerReport"][:3000].replace("\n", "\n> ")))
    if run.get("workerError"):
        out.append("%s's turn failed before it finished: %s. Check what it saved, and tell the user the run "
                   "was cut short and why.\n" % (m["name"], run["workerError"]))
    asked =[p for p in list_proposals("draft") if p.get("runKey") == key and p.get("userNote")]
    if asked:
        out.append("The user asked you to look again at %d draft%s (marked in the packet), with their note. Weigh it "
                   "seriously: you may have been wrong. Decide again, then say in your reply what you decided and why.\n"
                   % (len(asked), "" if len(asked) == 1 else "s"))
    if not run.get("proposals"):
        out.append("%s brought nothing back. Tell the user plainly, with its reason from the report, then POST "
                   "the summary to `%s/__caretaker/report?run=%s` (no card).\n" % (m["name"], URL, key))
        return "\n".join(out)
    checks = [DELIVERABLES[k]["check"].replace("<URL>", URL).replace("<RUN>", key)
              for k in m.get("delivers") or ["note"] if k in DELIVERABLES]
    own = _worker_check(m.get("id") or "")
    out.append("1. Fetch the review packet: `curl -sS \"%s/__caretaker/drafts?run=%s\"`.\n" % (URL, key))
    out.append("2. Check every draft:\n" + "".join("   - %s\n" % c for c in checks) +
               ("   - %s's own checks: %s\n" % (m["name"], own.strip()) if own.strip() else ""))
    out.append("3. " + _decide_steps())
    if m.get("runner") == "agent" and not second:
        out.append("4. If you gave any `revise` verdicts: POST to `%s/__caretaker/runs/%s/redo`. %s fixes them "
                   "in the background and you check them again when it is back. Tell the user in one line what "
                   "you sent back, and end your turn.\n5. No send-backs: %s" % (URL, key, m["name"],
                                                                                 _finish_steps(key)))
    else:
        out.append("4. %s%s" % ("This is the second check: no more send-backs, approve or drop. " if second
                                 else "%s cannot redo drafts: approve or drop. " % m["name"], _finish_steps(key)))
    return "\n".join(out)


def context_text(run_key: str, chat: bool = False) -> str:
    """The manager's context: a conversation with the user, or a run to check."""
    d = load()
    run = d["state"]["runs"].get(run_key) or {}
    out = ["# Caretaker: conversation\n" if chat else
           "# Caretaker run %s (%s)\n" % (run_key, job_label(run.get("job") or ""))]
    out.append(_MANAGER_ROLE)
    out.append(_team_block())
    waiting = len(list_proposals("pending"))
    out.append("%d approved item%s waiting for the user.\n" % (waiting, "" if waiting == 1 else "s"))
    out.append(_MANAGER_RULES.replace("{images}", _IMAGES_CLAUDE if runtime() == "claude" else _IMAGES_ARGV))
    route = _image_route()
    if not route["ok"]:
        out.append("## Sample images are OFF on this install\n%s Entries can pass without images; "
                   "say so in your summary.\n" % route["reason"])
    out.extend(_memory_blocks())
    if not chat:
        out.append(_review_steps(run_key))
        return "\n".join(out)
    out.append(_conversation_rules())
    out.append(_WORKER_RULES)
    return "\n".join(out)


def _conversation_rules() -> str:
    return (
        "## In a conversation: you route, your team works\n"
        "1. The user asks for something new (ideas, suggestions, research, finds, a casual \"suggest me ...\"): "
        "pick the team member whose purpose fits and start it: POST `{\"job\": \"<id>\", \"focus\": \"<what "
        "the user asked for, in their words>\"}` to `%s/__caretaker/run`. It works in the background. Tell the "
        "user in one line who you sent and what it will look for, then end your turn: you are woken to check "
        "its results when it is done, and you show them the card then. Never answer such a request yourself, "
        "not even from what you already know and not even when an earlier reply in this chat did: an answer "
        "you write cannot be checked, kept or accepted, and the worker is built to do it properly.\n"
        "2. Nothing on your team covers it: say so in one line. Building or changing a project belongs in that "
        "project's own chat; changing Woven itself is not your job. If it is work that could recur in the "
        "background, you may say a worker could be made for it if they ask; never draft one unasked.\n"
        "3. Questions about your team's work (what ran, what passed, what is waiting, schedules): answer from "
        "the notes above; `curl -sS \"%s/__caretaker/drafts?status=all&limit=20\"` lists recent items with "
        "your notes.\n"
        "4. They want something that is waiting changed (\"warmer palette\", \"a heavier weight\"): POST "
        "`{\"note\": \"<what they want>\"}` to `%s/__caretaker/proposals/<id>/rework`. Its worker redoes it in "
        "the background and you check it again.\n"
        "5. Lasting direction for the library (\"more 90s web\", \"no more lacquer\"): rewrite the whole taste "
        "brief, merged and curated, under %d characters: POST `{\"text\": \"...\"}` to `%s/__caretaker/brief`. "
        "Say what changed in one line.\n" % (URL, URL, URL, BRIEF_MAX, URL))


def _focus_brief(run: dict, what: str) -> str:
    """A run started from a conversation: the user's request, which steers this run."""
    focus = (run.get("focus") or "").strip()
    if not focus:
        return ""
    return ("## This run: the user asked for\n> %s\n\nDeliver %s that answer this request. Everything else in "
            "this brief still applies (format, limits, what to leave alone).\n" % (focus, what))


def _browsing_block(scratch: str) -> str:
    """How a worker uses the Woven browser this run, or that it has none."""
    if S._agent_browser.load_mode() != "woven":
        return ("## No signed-in browser this run\nResearch with WebSearch and WebFetch. Skip sources marked "
                "sign-in: a page behind a login is out of reach.\n")
    return (
        "## Browsing\n"
        "You have the Woven browser, a Chrome window the user signed into: the `mcp__reference_browser__*` "
        "tools. Use it for galleries and feeds WebFetch cannot see (pages built in the browser, sites behind a "
        "sign-in). It carries the user's own logins, so:\n"
        "- Open your own tab with `new_page` and work only there. When done, close only the tabs you opened, "
        "picked by address from a fresh `list_pages`, never by an id from an earlier list.\n"
        "- Only read: open pages, wait, read with `evaluate_script`, take screenshots. Never type, post, like, "
        "follow, comment, save, share, sign in or out, or accept anything. You have no click tool: move by "
        "`navigate_page` to links you read from the page.\n"
        "- Read lists with `evaluate_script`, not whole-page snapshots: return compact JSON per item (title, "
        "link, image src, video src, poster), at most 40 items. When a feed loads more as it scrolls, scroll with "
        "`window.scrollBy` in a script.\n"
        "- Save screenshots as files in `%s` (`take_screenshot` with `filePath`, and `uid` for one element), and "
        "look at only the few you need.\n"
        "- A sign-in page means the user is not signed in there: skip that site and say so in your report.\n" % scratch)


def _run_sources(run_key: str, fams) -> list:
    """This run's sources, picked once per run (the brief is fetched again on
    a fix or a resume): switched on, covering the run's families, least
    recently used first. A site behind a sign-in needs the Woven browser."""
    with _LOCK:
        d = load()
        run = d["state"]["runs"].get(run_key)
        by_id = {src["id"]: src for src in d["sources"]}
        if run is not None and isinstance(run.get("sources"), list):
            return [by_id[i] for i in run["sources"] if i in by_id]
        browser = S._agent_browser.load_mode() == "woven"
        want = set(fams)
        pool = [src for src in d["sources"] if src.get("on") and (browser or not src.get("signIn"))
                and any(want & set(SOURCE_AREAS[a]["families"]) for a in src["areas"])]
        use = d["state"]["sourceUse"]
        pool.sort(key=lambda src: use.get(src["id"]) or 0)
        pick, now = pool[:SOURCES_PER_RUN], time.time()
        for src in pick:
            use[src["id"]] = now
        if run is not None:
            run["sources"] = [src["id"] for src in pick]
        save(d)
        return pick


def _sources_block(picked) -> str:
    if not picked:
        return ""
    return ("## Sources this run\nStart from these sites, picked for this run's families (the others come "
            "round on later runs). Open each, read its newest work and follow what fits the families above. "
            "Use WebSearch to follow leads, and confirm each idea in two or more sources.\n" + "\n".join(
                "- %s: %s (%s)%s" % (src["label"], src["url"],
                                     ", ".join(SOURCE_AREAS[a]["label"] for a in src["areas"]),
                                     ", behind a sign-in: open it in the browser" if src.get("signIn") else "")
                for src in picked) + "\nIn your report, name the sources each draft came from.\n")


def worker_text(run_key: str) -> str:
    """The Muse worker's brief: what to research, the format, the endpoints,
    and any drafts the manager sent back."""
    d = load()
    run = d["state"]["runs"].get(run_key) or {}
    if _is_worker(run.get("job")):
        return custom_worker_text(run_key, run)
    if run.get("more"):
        return more_text(run_key, run)
    cfg = d["config"]["muse"]
    fams = [f for f in cfg.get("families") or [] if f in FAMILIES] or ["aesthetic"]
    per, imgs = int(cfg.get("perRun") or 5), int(cfg.get("maxImages") or 8)
    scratch = _scratch(run_key)
    os.makedirs(scratch, exist_ok=True)
    mine = [p for p in list_proposals("all", run=run_key) if p.get("status") in ("draft", "pending")]
    redo = [p for p in mine if p.get("status") == "draft" and p.get("revisionNote")
            and (p.get("revisedAt") or 0) < (p.get("revisionAt") or 0)]
    route = _image_route()
    out = ["# Muse brief, run %s\n" % run_key,
           "You are Muse, a research worker for the Caretaker, the agent that looks after Woven's design "
           "library. You never talk to the user: your final message is a report to the Caretaker. What you "
           "make are DRAFTS; the Caretaker vets each one (format, novelty, sources, images) before the user "
           "sees anything, and sends weak ones back to you once.\n",
           "The library (catalog/*.md, read by every build through docs/research/*.index.json and "
           "PROTOTYPE.md) is the vocabulary Woven's agents design with, so a draft must be new, specific and "
           "in the exact house format.\n",
           "## Hard rules\n"
           "- Never write to the library, PROTOTYPE.md or anything outside your scratch dir `%s`. Drafts and "
           "images go through the endpoints below.\n"
           "- At most %d drafts and %d images this run. The daemon refuses past the cap.\n"
           "- No duplicates: check every idea against the slug lists and the lists below; when close, read the "
           "closest existing file and skip or clearly differentiate, and name it in `closest`.\n"
           "- Ground each draft in real, current sources (2 or more links). Never invent a reference.\n"
           "- Read the family's exemplar before drafting and match it: frontmatter keys, sections, order.\n"
           "- Never use em or en dashes. Hyphen, comma or colon instead.\n" % (scratch, per, imgs)]
    out.append(_focus_brief(run, "drafts"))
    out.append(_browsing_block(scratch))
    if not route["ok"]:
        out.append("## Sample images are OFF on this install\n%s Skip the image step; drafts go without "
                   "images (their frontmatter still names the files) and say so in your report.\n" % route["reason"])
    if redo:
        out.append("## The Caretaker sent these back: fix ONLY these this time\n" + "\n".join(
            "- `%s` (%s): %s\n  Entry: %s" % (p["id"], p.get("slug") or p.get("target"), p["revisionNote"],
                                               os.path.join(_prop_dir(p["id"]), p.get("file") or ""))
            for p in redo) + "\n\nRevise the text by POSTing the changed fields (or `markdownFile`) to "
            "`%s/__caretaker/proposals/<id>/revise`; re-draw an image with the image endpoint below. Then "
            "report what you changed, per draft.\n" % URL)
    out.extend(_memory_blocks(for_worker=True))
    if mine:
        out.append("## Already drafted this run\n%s\n" % "\n".join(
            "- `%s` %s (%s)" % (p["id"], p.get("slug") or p.get("target"), p["status"]) for p in mine))
    out.append("## Families this run\n")
    for f in fams:
        meta = FAMILIES[f]
        images = ", ".join("`%s` (%s, %s)" % (t.format(slug="<slug>"), r.rstrip("."), a)
                           for t, r, a in meta["images"])
        out.append("### %s\nExemplar: `catalog/%s`. Slug prefix `%s-`. Images: %s. %s" % (
            meta["label"], meta["exemplar"], f, images, meta.get("note") or ""))
        if meta.get("roster"):
            out.append("Roster: give `roster.group` (one of: %s, or a new group name) and `roster.line` in the "
                       "same format as its neighbours in PROTOTYPE.md (`- **<id>** `[tags]` - one line.`)."
                       % ("; ".join(_roster_groups(f)) or "any"))
        if meta.get("indexed"):
            out.append("`pairsPrototypes` must list real slugs (aesthetic-*, recipe-*, style-*); the daemon checks.")
        rows = _library_slugs(f)
        out.append("Existing (%d):\n%s\n" % (len(rows), "\n".join("%s: %s" % r for r in rows)))
    out.append(_sources_block(_run_sources(run_key, fams)))
    brands = _brand_order()
    if brands:
        out.append("## Tastes this run\nSpread this run's drafts across the user's own taste and each brand "
                   "(%s), at least one draft per brand when the cap allows. A draft for a brand fits that brand's "
                   "taste (under Brands above) and need not fit the user's own. Put `\"taste\": \"mine\"` or the "
                   "brand's slug in each draft's JSON.\n" % ", ".join("`%s`" % b for b in brands))
    out.append(
        "## Procedure\n"
        "1. Research, starting from the sources above when there are any, with WebSearch, WebFetch and the browser when you "
        "have it: movements, revivals, studios, campaigns and tools from the "
        "last 12 to 18 months that the library lacks. Weigh the taste brief. Pick the %d strongest, most "
        "distinct ideas across the families above (fewer is fine; quality over count).\n"
        "2. For each idea: read the exemplar and the closest existing entry, write the full entry to "
        "`%s/<slug>.md` and its metadata to `%s/<slug>.json`:\n"
        "   `{\"family\": \"aesthetic\", \"taste\": \"mine\", \"slug\": \"aesthetic-<id>\", \"title\": \"...\", \"summary\": \"one "
        "line\", \"why\": \"one or two sentences: why now\", \"sources\": [{\"title\": \"...\", \"url\": "
        "\"https://...\"}], \"closest\": \"<existing slug>\", \"markdownFile\": \"%s/<slug>.md\", \"roster\": "
        "{\"group\": \"...\", \"line\": \"...\"}}`\n"
        "   then `curl -sS -X POST \"%s/__caretaker/proposals?run=%s\" -H 'Content-Type: application/json' "
        "-d @%s/<slug>.json`. The reply gives the draft `id` and its `images`.\n"
        "3. Samples: each draft shows the user 4 to %d samples side by side, to keep or drop one by one, so "
        "make them different from each other. Real work first: for each draft capture 2 to 4 pieces from "
        "the sources that show it best (the work's own picture or video file, a screenshot of it, or a "
        "YouTube, Vimeo or X post), then POST `{\"proposal\": \"<id>\", \"path\": \"%s/<file>\" or \"url\": "
        "\"<picture, video or post link>\", \"source\": \"<the page it came from>\", \"caption\": \"what it "
        "shows and who made it\"}` to `%s/__caretaker/media?run=%s`. For an X post, add `\"posterPath\"` "
        "(a screenshot of the post) so its card has a still.\n"
        "   Moving pictures: the user wants to see work move, not only stills. When a piece moves (an "
        "animation, a transition, a shader, a scroll or pointer effect, a film, a motion identity), capture "
        "it as a video: give `url` the page's own video file (in the browser, read each `video` element's "
        "`currentSrc` and its `source` children; else look for an .mp4 or .webm link in the page), or the "
        "YouTube, Vimeo or X post that shows it. A file up to %d MB is fine: the daemon cuts it to a short "
        "silent clip. A screenshot of a moving piece is the last choice, and never post both the still and "
        "the video of one piece. Give every draft at least one moving sample when a source has one; a "
        "draft in %s must have one. In your report, name each draft that has no moving sample and why.\n"
        "4. Generated takes fill the rest: draw each image the reply named, then, while a draft has fewer "
        "than 4 samples, add takes (`\"src\": \"new\"`) in clearly different directions (palette, "
        "composition, medium). Per image write a detailed prompt (palette, materials, light, composition, "
        "typography treatment; a UI mockup is a realistic screen with short placeholder copy; an isolated "
        "motif sits alone on a plain ground; no logos, no real people) to `%s/<src>.txt` and POST "
        "`{\"proposal\": \"<id>\", \"src\": \"<src>\", \"promptFile\": \"%s/<src>.txt\"}` to "
        "`%s/__caretaker/image?run=%s`. It answers when the image is done, or with `pending` and a job id: "
        "then `curl -sS \"%s/__caretaker/image?job=<id>&wait=100\"` until done.\n"
        "%s"
        "5. Report to the Caretaker (your final message, not to the user): one line per draft (id, slug, what "
        "it adds, its samples and the sources they came from, anything you are unsure about), and what you "
        "considered but skipped.\n" % (
            per, scratch, scratch, scratch, URL, run_key, scratch, SAMPLES_FIRST, scratch, URL, run_key,
            _media.MAX_VIDEO // (1024 * 1024), " or ".join(FAMILIES[f]["label"] for f in MOVING_FAMILIES),
            scratch, scratch, URL, run_key, URL, _video_take_step(run_key, scratch, cfg)))
    return "\n".join(out)


def _video_take_step(run_key: str, scratch: str, cfg: dict, only_for: str = "") -> str:
    """The brief's paragraph on generated video takes, or "" when they are
    off (no fal key, or videos per run set to 0). `only_for` names one find's
    family in a "more" run: nothing for a family that is not about movement."""
    cap = _max_videos(cfg)
    if cap <= 0 or not _video_route()["ok"] or (only_for and only_for not in MOVING_FAMILIES):
        return ""
    fams = " or ".join(FAMILIES[f]["label"] for f in MOVING_FAMILIES)
    who = ("This find may get one generated video" if only_for else
           "A draft in %s that still has no moving sample after step 3 gets one generated video" % fams)
    return ("   Video takes: %s (at most %d this run; each is a paid render of a few minutes, so never "
            "for a draft that already moves, and never for another family). Describe motion, not a "
            "picture: what the frame shows, what moves, in which direction and how fast, how it starts and "
            "ends, camera fixed, no people, no logos, no readable text. Write that to `%s/<slug>-video.txt` "
            "and POST `{\"proposal\": \"<id>\", \"src\": \"new\", \"promptFile\": "
            "\"%s/<slug>-video.txt\", \"reason\": \"what the clip shows\"}` to "
            "`%s/__caretaker/video?run=%s`. It answers `pending` with a job id: "
            "`curl -sS \"%s/__caretaker/video?job=<id>&wait=100\"` until done, up to 15 minutes. A clip that "
            "fails is not asked for again: say so in your report.\n" % (
                who, cap, scratch, scratch, URL, run_key, URL))


def more_text(run_key: str, run: dict) -> str:
    """The brief of a "more" run: up to MORE_TAKES new samples for one find,
    like the ones the user kept, unlike the ones they dropped."""
    pid = run.get("more") or ""
    prop = _load_prop(pid) or {}
    scratch = _scratch(run_key)
    os.makedirs(scratch, exist_ok=True)
    folder = _prop_dir(pid) if pid else ""

    def line(i):
        path = os.path.join(folder, _media.poster_name(i["src"]) if _media.is_video(i.get("src")) else i.get("src") or "")
        what = ("%s capture from %s" % (i.get("type") or "image", i.get("source"))) if i.get("kind") == "capture" \
            else "generated take"
        return "- %s: %s (%s)%s" % (i.get("reason") or "sample", path if i.get("src") else i.get("embed"), what,
                                   "" if not i.get("embed") else " embed " + i["embed"])
    imgs = prop.get("images") or []
    kept = [i for i in imgs if (i.get("pick") or 0) > 0]
    dropped = [i for i in imgs if (i.get("pick") or 0) < 0]
    note = {}
    try:
        note = S._taste.load_note("p:" + pid, S._taste.taste_name(prop.get("taste"))) or {}
    except Exception:
        pass
    boxes = ["- on %s: #%s %s%s" % (os.path.basename(r.get("img") or ""), r.get("tag") or "",
                                    {1: "(liked)", -1: "(not my taste)"}.get(r.get("pol") or 0, ""),
                                    (": " + r["note"]) if r.get("note") else "") for r in note.get("regions") or []]
    out = ["# Muse brief: more takes, run %s\n" % run_key,
           "You are Muse, a research worker for the Caretaker. The user is choosing samples for one waiting find "
           "and asked for more like the ones they kept. Add up to %d NEW samples that carry what they kept and "
           "avoid what they dropped. Do not change the entry text. Your final message is a short report to the "
           "Caretaker.\n" % MORE_TAKES,
           "## The find `%s`\n%s (%s). %s\n%s\nSources:\n%s\n" % (
               pid, prop.get("title"), prop.get("family"), prop.get("summary") or "", prop.get("why") or "",
               "\n".join("- %s %s" % (x.get("title"), x.get("url")) for x in prop.get("sources") or []) or "(none)"),
           "## Kept (more like these)\n%s\n" % ("\n".join(line(i) for i in kept) or "(none)"),
           "## Dropped (avoid)\n%s\n" % ("\n".join(line(i) for i in dropped) or "(none)"),
           "## Boxes and notes the user left on it\n%s\n%s\n" % ("\n".join(boxes) or "(no boxes)",
                                                                 (note.get("notes") or "").strip() or "(no notes)"),
           _browsing_block(scratch),
           "## How\n"
           "1. Look at the kept samples (Read the files) and say to yourself what they share: palette, "
           "composition, medium, motion, type.\n"
           "2. Real work first: find pieces like the keepers in the find's sources or close to them, and POST "
           "`{\"proposal\": \"%s\", \"path\" or \"url\", \"source\", \"caption\"}` to `%s/__caretaker/media?run=%s` "
           "(a picture, a video, or a YouTube, Vimeo or X post; for an X post add `\"posterPath\"`). A piece "
           "that moves goes in as its video or post, not as a still of it.\n"
           "3. Or a generated take that mixes what was kept (name in the prompt which quality comes from which "
           "kept sample): write the prompt to `%s/<n>.txt` and POST `{\"proposal\": \"%s\", \"src\": \"new\", "
           "\"promptFile\": \"%s/<n>.txt\"}` to `%s/__caretaker/image?run=%s`, then wait on the job as it says.\n"
           "%s"
           "4. Report: one line per new sample, and what it takes from which keeper.\n" % (
               pid, URL, run_key, scratch, pid, scratch, URL, run_key,
               _video_take_step(run_key, scratch, load()["config"]["muse"], only_for=prop.get("family") or "-"))]
    return "\n".join(out)


def drafts_text(run_key: str = "", ids=None, status: str = "draft", limit: int = 50) -> str:
    """The review packet: everything the manager needs to vet drafts, with
    absolute paths for its own Reads and the image checker."""
    if ids:
        props = [p for p in list_proposals("all") if p["id"] in ids]
    else:
        props = list_proposals(status, run=run_key)[:limit]
    if not props:
        return "No %s items%s.\n" % ("matching" if ids else status, (" for run %s" % run_key) if run_key else "")
    lib = _lib_dir()
    out = ["# %d item%s%s\n" % (len(props), "" if len(props) == 1 else "s", (" from run %s" % run_key) if run_key else "")]
    for p in props:
        if p.get("kind") == "finding":
            lines = ["## `%s` (finding from %s, %s)" % (p["id"], job_label(p.get("job") or ""), p.get("status")),
                     "Title: %s" % p.get("title")]
            for k, lab in (("summary", "Summary"), ("about", "About")):
                if p.get(k):
                    lines.append("%s: %s" % (lab, p[k]))
            for src in p.get("sources") or []:
                lines.append("Source: %s %s" % (src.get("title"), src.get("url")))
            lines.append("Body:\n" + _finding_body(p["id"]).strip())
            for img in p.get("images") or []:
                lines.append("Picture %s: %s (%s; from %s)" % (img["src"], os.path.join(_prop_dir(p["id"]), img["src"]),
                                                             img.get("reason"), img.get("source")))
            font = p.get("font")
            if font:
                faces = font.get("faces") or []
                lines.append("Font attached (installed into the user's fonts if they accept): %s, %d file%s (%s), "
                             "class %s, roles %s%s" % (
                                 font.get("family"), len(faces), "" if len(faces) == 1 else "s",
                                 ", ".join("%s %s" % (f.get("weight"), f.get("style")) for f in faces),
                                 font.get("cat") or "unset", ", ".join(font.get("roles") or []) or "unset",
                                 "; ALREADY INSTALLED" if font.get("installed") else ""))
                lines.append("Licence: %s %s" % (font.get("licence"), font.get("licenceUrl")))
                lines.append("Files: %s" % ", ".join(os.path.join(_prop_dir(p["id"]), f["file"]) for f in faces))
            if p.get("userNote"):
                lines.append("THE USER ASKED YOU TO LOOK AGAIN: %s%s" % (
                    p["userNote"], (" (you had dropped it: %s)" % p["previousDrop"]) if p.get("previousDrop") else ""))
            for k, lab in (("revisionNote", "Sent back once"), ("dropReason", "Dropped"), ("reason", "User's reason")):
                if p.get(k):
                    lines.append("%s: %s" % (lab, p[k]))
            if p.get("review"):
                lines.append("Your note: %s" % p["review"].get("note"))
            out.append("\n".join(lines) + "\n")
            continue
        fam = FAMILIES.get(p.get("family") or "", {})
        entry = (os.path.join(_prop_dir(p["id"]), p["file"]) if p.get("kind") == "entry"
                 else os.path.join(lib, p.get("file") or ""))
        lines = ["## `%s` (%s, %s, %s)" % (p["id"], p.get("family"), "new entry" if p.get("kind") == "entry"
                                           else "images for an existing entry", p.get("status")),
                 "Title: %s" % p.get("title"), "Entry file: %s" % entry]
        if p.get("summary"):
            lines.append("Summary: %s" % p["summary"])
        if p.get("kind") == "entry":
            lines.append("Exemplar: %s" % os.path.join(lib, fam.get("exemplar") or ""))
            if p.get("why"):
                lines.append("Why now (worker): %s" % p["why"])
            if p.get("closest"):
                cl = p["closest"]
                lines.append("Closest existing: %s (%s)" % (cl, os.path.join(lib, cl + ".md")))
            for src in p.get("sources") or []:
                lines.append("Source: %s %s" % (src.get("title"), src.get("url")))
            if p.get("roster"):
                lines.append("Roster: group %r, line %s" % (p["roster"].get("group"), p["roster"].get("line")))
        for img in p.get("images") or []:
            src = img.get("src") or ""
            path = os.path.join(_prop_dir(p["id"]), src) if src else ""
            look = _media.poster_name(path) if _media.is_video(src) else path
            kind = ("%s capture from %s" % (img.get("type") or "image", img.get("source"))
                    if img.get("kind") == "capture" else "generated take")
            if _moves(img):
                kind += "; MOVES: plays %s, this file is only its still" % (
                    img.get("embed") or "as a video on the board")
            lines.append("Sample %s: %s (%s; %s; %s)" % (
                src or img.get("embed"), look or img.get("embed"), img.get("reason") or "sample", kind,
                "ready" if img.get("embed") or (path and os.path.isfile(path)) else "NOT DRAWN"))
        if p.get("kind") == "entry" and p.get("status") == "draft" and _needs_moving(p):
            lines.append("NO MOVING SAMPLE: %s entries are about movement and this draft has only stills."
                         % fam.get("label", p.get("family")))
        if p.get("revisionNote"):
            lines.append("Sent back once: %s (%s)" % (p["revisionNote"],
                         "revised" if (p.get("revisedAt") or 0) > (p.get("revisionAt") or 0) else "not revised yet"))
        if p.get("review"):
            lines.append("Your note: %s" % p["review"].get("note"))
        if p.get("dropReason"):
            lines.append("Dropped: %s" % p["dropReason"])
        if p.get("reason"):
            lines.append("User's reject reason: %s" % p["reason"])
        out.append("\n".join(lines) + "\n")
    return "\n".join(out)


# ── custom workers: made by Caretaker, only when the user asks for one ─────
#
# A custom worker is data, not code: <root>/workers/<id>/worker.json (name,
# area, purpose, schedule, limits, the user's request) + brief.md (its
# instructions). One generic subagent (caretaker-worker) runs all of them by
# fetching its brief. Custom workers deliver FINDINGS: read-only notes the user
# looks at ("Got it" / "Not useful"); talking about them happens with Caretaker.
#
# Two hard rules the daemon enforces, not just the prompt:
#   - a worker is drafted only with `request` quoting the user's latest
#     message to Caretaker word for word (Caretaker never adds agents on its
#     own initiative);
#   - approving, removing or switching a worker, like Accept / Reject, only
#     counts from the page (a browser request), never from an agent.

WORKER_ID_OK = re.compile(r"^[a-z][a-z0-9-]{2,40}$")
RESERVED_JOBS = {"muse", "backfill", "chat", "work"}


# Workers that ship with Woven (editor/caretaker-workers/<id>/worker.json +
# brief.md): seeded into each workspace once, switched off like Muse and Image
# backfill until the user turns them on.
SHIPPED_WORKERS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "caretaker-workers")


def _worker_dir(wid: str) -> str:
    if not WORKER_ID_OK.match(wid or "") or wid in RESERVED_JOBS:
        raise ValueError("bad worker id")
    return _p("workers", wid)


def load_worker(wid: str):
    try:
        w = _read_json(os.path.join(_worker_dir(wid), "worker.json"), None)
    except ValueError:
        return None
    return w


def _worker_brief(wid: str) -> str:
    try:
        with open(os.path.join(_worker_dir(wid), "brief.md"), encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


def _save_worker(w: dict) -> None:
    _write_json(os.path.join(_worker_dir(w["id"]), "worker.json"), w)


def list_workers(statuses=("active", "draft")) -> list:
    out = []
    try:
        names = sorted(os.listdir(_p("workers")))
    except Exception:
        return out
    for wid in names:
        w = load_worker(wid)
        if w and w.get("status") in statuses:
            out.append(w)
    return out


def _is_worker(job: str) -> bool:
    return bool(job) and job not in RESERVED_JOBS and load_worker(job) is not None


WORKER_DELIVERS = ("note", "font", "assessment")   # what a worker made on request may deliver


def _delivers(w: dict) -> list:
    got = w.get("delivers")
    if not got and w.get("builtin"):
        got = (_read_json(os.path.join(SHIPPED_WORKERS, w.get("id") or "", "worker.json"), {}) or {}).get("delivers")
    return [k for k in (got or []) if k in WORKER_DELIVERS] or ["note"]


def team(statuses=("active",)) -> list:
    """Everyone on the team in one shape: id, name, area, purpose, delivers,
    runner (its own agent, or the daemon), schedule and status. The built-in
    pair first, then the workers in <root>/workers/."""
    d = load()
    out = []
    if "active" in statuses:
        for wid, meta in CORE_WORKERS.items():
            cfg = d["config"][wid]
            out.append(dict(meta, id=wid, core=True, builtin=True, status="active",
                            **{k: cfg.get(k) for k in ("enabled", "cadence", "weekday", "hour", "enabledAt")}))
    for w in list_workers(statuses):
        out.append(dict(w, delivers=_delivers(w), runner="agent", agent="caretaker-worker", core=False))
    return out


def job_label(job: str) -> str:
    if job in JOB_LABELS:
        return JOB_LABELS[job]
    w = load_worker(job) if job and job not in RESERVED_JOBS else None
    return (w or {}).get("name") or job


def _norm_words(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[‘’“”\"'`]", "", (s or "").lower())).strip()


def _latest_user_text() -> str:
    """The user's own latest message in the Caretaker thread (never one the
    daemon sent for them)."""
    st = _thread()[1]
    if st is None:
        return ""
    with st.lock:
        events = list(st.events)
    for ev in reversed(events):
        d = ev.get("data") if isinstance(ev.get("data"), dict) else {}
        if ev.get("type") == "user_message" and not d.get("auto"):
            return str(d.get("text") or "")
    return ""


def _from_page(h) -> bool:
    """A request the editor page made (a browser sends Origin / Referer); an
    agent's curl sends neither."""
    return bool(h.headers.get("Origin") or "/editor" in (h.headers.get("Referer") or ""))


def draft_worker(body: dict) -> dict:
    request = str(body.get("request") or "").strip()
    said = _norm_words(_latest_user_text())
    if len(_norm_words(request)) < 8 or _norm_words(request) not in said:
        raise ValueError("A worker is only made when the user asks for one in their latest message. "
                         "`request` must quote that message word for word.")
    name = _undash(str(body.get("name") or "").strip())[:60]
    if len(name) < 3:
        raise ValueError("give the worker a short name")
    wid = str(body.get("id") or "").strip().lower() or re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40]
    if not WORKER_ID_OK.match(wid) or wid in RESERVED_JOBS:
        raise ValueError("worker id must be lowercase letters, digits and hyphens, and not muse/backfill/chat/work")
    old = load_worker(wid)
    if old and old.get("status") == "active":
        raise ValueError("a worker %r already exists; ask the user before changing it" % wid)
    brief = _undash(str(body.get("brief") or "").strip())
    if len(brief) < 200:
        raise ValueError("write the worker's instructions in `brief` (200+ characters): what to look at, how to "
                         "judge it, what a finding must contain, what to leave alone")
    cadence = body.get("cadence") if body.get("cadence") in CADENCES else "none"
    delivers = [k for k in (body.get("delivers") or []) if k in WORKER_DELIVERS] or ["note"]
    w = {
        "id": wid, "name": name, "status": "draft", "enabled": False, "createdAt": time.time(),
        # approved with a schedule it starts running on it; with none, Run now only
        "area": _undash(str(body.get("area") or "Other").strip())[:40] or "Other",
        "purpose": _undash(str(body.get("purpose") or "").strip())[:200],
        "cadence": cadence, "weekday": max(0, min(6, int(body.get("weekday") or 0))),
        "hour": max(0, min(23, int(body.get("hour") or 9))),
        "maxFindings": max(1, min(10, int(body.get("maxFindings") or 5))), "delivers": delivers,
        "request": request[:600], "enabledAt": None, "lastRunAt": None,
    }
    os.makedirs(_worker_dir(wid), exist_ok=True)
    with open(os.path.join(_worker_dir(wid), "brief.md"), "w", encoding="utf-8") as f:
        f.write(brief[:12000] + "\n")
    check = _undash(str(body.get("check") or "").strip())
    if check:
        with open(os.path.join(_worker_dir(wid), "check.md"), "w", encoding="utf-8") as f:
            f.write(check[:4000] + "\n")
    _save_worker(w)
    return {"ok": True, "id": wid, "status": "draft",
            "card": "<caretaker-review worker=\"%s\"></caretaker-review>" % wid,
            "next": "Show the user that card in your reply; it runs only after they approve it."}


def _brief_hash(text: str) -> str:
    return hashlib.sha1((text or "").strip().encode("utf-8")).hexdigest()[:12]


def seed_workers() -> list:
    """Copy the workers that ship with Woven into this workspace, once each,
    switched OFF. A removed one stays removed (its folder is still there). A
    shipped worker whose instructions the user never changed picks up the
    improved instructions of a newer Woven."""
    seeded = []
    try:
        names = sorted(os.listdir(SHIPPED_WORKERS))
    except Exception:
        return seeded
    for wid in names:
        src = os.path.join(SHIPPED_WORKERS, wid)
        meta = _read_json(os.path.join(src, "worker.json"), None)
        try:
            with open(os.path.join(src, "brief.md"), encoding="utf-8") as f:
                brief = f.read()
        except Exception:
            brief = ""
        if not meta or len(brief.strip()) < 200 or not WORKER_ID_OK.match(wid) or wid in RESERVED_JOBS:
            continue
        h = _brief_hash(brief)
        with _LOCK:
            cur = load_worker(wid)
            if cur is None:
                w = {k: meta[k] for k in ("name", "area", "purpose", "delivers", "cadence", "weekday", "hour",
                                          "maxFindings") if k in meta}
                w.update(id=wid, status="active", enabled=False, builtin=True, shippedBrief=h, createdAt=time.time(),
                         request="Comes with Woven", enabledAt=None, lastRunAt=None)
                os.makedirs(_worker_dir(wid), exist_ok=True)
                with open(os.path.join(_worker_dir(wid), "brief.md"), "w", encoding="utf-8") as f:
                    f.write(brief.strip() + "\n")
                _save_worker(w)
                seeded.append(wid)
            elif cur.get("builtin") and cur.get("shippedBrief") != h and \
                    _brief_hash(_worker_brief(wid)) == cur.get("shippedBrief"):
                with open(os.path.join(_worker_dir(wid), "brief.md"), "w", encoding="utf-8") as f:
                    f.write(brief.strip() + "\n")
                cur.update({k: meta[k] for k in ("name", "area", "purpose", "delivers") if k in meta})
                cur["shippedBrief"] = h
                _save_worker(cur)
    return seeded


def decide_worker(wid: str, act: str) -> dict:
    with _LOCK:
        w = load_worker(wid)
        if not w:
            raise ValueError("no worker %r" % wid)
        if act == "approve":
            if w.get("status") != "draft":
                raise ValueError("only a draft can be approved")
            w.update(status="active", enabled=_scheduled(w), enabledAt=time.time(), approvedAt=time.time())
        elif act == "reject":
            if w.get("status") != "draft":
                raise ValueError("only a draft can be rejected")
            w.update(status="rejected", decidedAt=time.time())
        elif act == "remove":
            w.update(status="removed", enabled=False, removedAt=time.time())
        else:
            raise ValueError("unknown action")
        _save_worker(w)
    return {"ok": True, "id": wid, "status": w["status"]}


def config_worker(wid: str, patch: dict) -> dict:
    with _LOCK:
        w = load_worker(wid)
        if not w or w.get("status") != "active":
            raise ValueError("no active worker %r" % wid)
        if patch.get("cadence") in CADENCES and patch["cadence"] != w.get("cadence"):
            w["cadence"] = patch["cadence"]
            patch = dict(patch, enabled=_scheduled(w))   # picking a schedule turns it on; "none" off
        if "enabled" in patch:
            on = bool(patch["enabled"]) and _scheduled(w)
            if on and not w.get("enabled"):
                w["enabledAt"] = time.time()
            w["enabled"] = on
        for k, lo, hi in (("weekday", 0, 6), ("hour", 0, 23), ("maxFindings", 1, 10)):
            if k in patch:
                try:
                    w[k] = max(lo, min(hi, int(patch[k])))
                except Exception:
                    pass
        _save_worker(w)
    return {"ok": True, "worker": w}


def start_worker(wid: str, trigger: str, focus: str = "") -> dict:
    w = load_worker(wid)
    if not w or w.get("status") != "active":
        return {"ok": False, "error": "no active worker %r" % wid}
    return start_job(wid, trigger, focus)


def create_finding(run_key: str, body: dict) -> dict:
    d, run = _run_counts(run_key)
    if not run or not _is_worker(run.get("job")):
        raise ValueError("findings come from a custom worker's run; unknown run key %r" % run_key)
    w = load_worker(run["job"])
    cap = int(w.get("maxFindings") or 5)
    if int(run.get("proposals") or 0) >= cap:
        raise ValueError("this run already has %d findings (the cap)" % cap)
    title = _undash(str(body.get("title") or "").strip())[:140]
    text = body.get("body") or (_read_scratch(body["bodyFile"]) if body.get("bodyFile") else "")
    text = _undash(str(text).strip())
    if len(title) < 4 or len(text) < 40:
        raise ValueError("a finding needs a title and a body (40+ characters) saying what was found and why it matters")
    taste = _taste_slug(body)
    pid = "%s-f-%s" % (w["id"], uuid.uuid4().hex[:6])
    prop = {
        "id": pid, "kind": "finding", "runKey": run_key, "job": w["id"], "family": w["id"], "status": "draft",
        "taste": taste,
        "createdAt": time.time(), "title": title, "file": "finding.md",
        "summary": _undash(str(body.get("summary") or "").strip())[:400],
        "about": _undash(str(body.get("about") or "").strip())[:120],
        "sources": [{"title": _undash(str(s.get("title") or s.get("url")))[:160], "url": str(s.get("url"))[:500]}
                    for s in (body.get("sources") or []) if isinstance(s, dict) and s.get("url")][:8],
        "images": [],
    }
    font, copies = _font_spec(body["font"]) if body.get("font") else (None, [])
    images, shots = _samples_spec(body["images"]) if body.get("images") else ([], [])
    os.makedirs(_prop_dir(pid), exist_ok=True)
    with open(os.path.join(_prop_dir(pid), "finding.md"), "w", encoding="utf-8") as f:
        f.write(text[:20000] + "\n")
    if font:
        _copy_font(pid, copies)
        prop["font"] = font
    if images:
        _copy_samples(pid, shots)
        prop["images"] = images
    _save_prop(prop)
    _bump_run(run_key, "proposals")
    return {"ok": True, "id": pid, "status": "draft"}


def _finding_body(pid: str) -> str:
    try:
        with open(os.path.join(_prop_dir(pid), "finding.md"), encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


# A finding can carry a font (Font scout): the worker downloads a freely
# licensed family into its scratch dir and attaches the files, which are copied
# into the finding. Nothing reaches the user's collection until they press
# "Add to my fonts" on the card (accept), which installs it like an upload.
FONT_EXTS = (".woff2", ".woff", ".otf", ".ttf")
FONT_TYPES = {".woff2": "font/woff2", ".woff": "font/woff", ".otf": "font/otf", ".ttf": "font/ttf"}
_FONT_MAGIC = (b"wOF2", b"wOFF", b"OTTO", b"\x00\x01\x00\x00", b"true")
FONT_FAMILY_OK = re.compile(r"^[A-Za-z0-9 +\-_]{2,60}$")   # same names /__upload_font takes
FONT_MAX_FILES = 24
FONT_MAX_BYTES = 20 * 1024 * 1024


# Pictures a finding can show: for Font scout, the typeface in real use, so
# the user can see why it is worth having, not only its letters.
SAMPLE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
                ".gif": "image/gif"}
SAMPLE_MAX = 4
SAMPLE_MAX_BYTES = 8 * 1024 * 1024


def _is_image(head: bytes) -> bool:
    return (head.startswith(b"\x89PNG") or head.startswith(b"\xff\xd8\xff") or head.startswith(b"GIF8")
            or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"))


def _samples_spec(items):
    """Validate a finding's pictures; returns (images, [(source, name)])."""
    if not isinstance(items, list):
        raise ValueError("images: a list of {\"path\", \"caption\", \"source\"}")
    if len(items) > SAMPLE_MAX:
        raise ValueError("at most %d pictures; pick the ones that show it best" % SAMPLE_MAX)
    images, copies = [], []
    for i, it in enumerate(items):
        if not isinstance(it, dict):
            raise ValueError("images[%d] must be an object" % i)
        src = _scratch_path(it.get("path"))
        ext = os.path.splitext(src)[1].lower()
        base = os.path.basename(src)
        if ext not in SAMPLE_TYPES or not os.path.isfile(src):
            raise ValueError("%s: a picture must be .png, .jpg, .webp or .gif" % base)
        if os.path.getsize(src) > SAMPLE_MAX_BYTES:
            raise ValueError("%s is too big (8MB per picture)" % base)
        with open(src, "rb") as fh:
            if not _is_image(fh.read(12)):
                raise ValueError("%s is not an image" % base)
        caption = _undash(str(it.get("caption") or "").strip())[:200]
        source = str(it.get("source") or "").strip()[:500]
        if len(caption) < 8 or not re.match(r"^https?://", source):
            raise ValueError("each picture needs a `caption` (what it shows and who made it) and the `source` page "
                             "it came from")
        name = "sample-%d%s" % (i + 1, ".jpg" if ext == ".jpeg" else ext)
        images.append({"src": name, "reason": caption, "source": source})
        copies.append((src, name))
    return images, copies


def _copy_samples(pid: str, copies) -> None:
    d = _prop_dir(pid)
    for name in os.listdir(d):
        if name.startswith("sample-"):
            os.remove(os.path.join(d, name))
    for src, name in copies:
        shutil.copy2(src, os.path.join(d, name))


def _face_weight(v):
    """400, "700", or a variable range "100 900"."""
    if v in (None, ""):
        return 400
    m = re.match(r"^\s*(\d{1,4})(?:\s+(\d{1,4}))?\s*$", str(v))
    if not m or not all(1 <= int(x) <= 1000 for x in m.groups() if x):
        raise ValueError("font weight %r: a number 1-1000, or a range like \"100 900\" for a variable file" % v)
    return int(m.group(1)) if not m.group(2) else "%s %s" % (m.group(1), m.group(2))


def _font_spec(spec):
    """Validate a font attachment; returns (stored font, [(source, name)])."""
    if not isinstance(spec, dict):
        raise ValueError("font must be an object")
    family = re.sub(r"\s+", " ", _undash(str(spec.get("family") or "")).strip())
    if not FONT_FAMILY_OK.match(family):
        raise ValueError("font.family: the family name, 2-60 letters, digits, spaces, + - or _")
    licence = _undash(str(spec.get("licence") or spec.get("license") or "").strip())[:200]
    licence_url = str(spec.get("licenceUrl") or spec.get("licenseUrl") or "").strip()[:500]
    if not licence or not re.match(r"^https?://", licence_url):
        raise ValueError("font.licence (for example \"SIL Open Font License 1.1\") and font.licenceUrl "
                         "(the licence on the foundry's own site) are required")
    files = spec.get("files")
    if not isinstance(files, list) or not files:
        raise ValueError("font.files: a list of {\"path\", \"weight\", \"style\"}, one per file")
    if len(files) > FONT_MAX_FILES:
        raise ValueError("at most %d font files; pick the core styles" % FONT_MAX_FILES)
    faces, copies, seen, total = [], [], set(), 0
    for i, f in enumerate(files):
        if not isinstance(f, dict):
            raise ValueError("font.files[%d] must be an object" % i)
        src = _scratch_path(f.get("path"))
        ext = os.path.splitext(src)[1].lower()
        base = os.path.basename(src)
        if ext not in FONT_EXTS or not os.path.isfile(src):
            raise ValueError("%s: a font file must be .woff2, .woff, .otf or .ttf" % base)
        size = os.path.getsize(src)
        total += size
        if size > FONT_MAX_BYTES or total > 3 * FONT_MAX_BYTES:
            raise ValueError("%s: font files are too big (20MB per file, 60MB per family)" % base)
        with open(src, "rb") as fh:
            if fh.read(4) not in _FONT_MAGIC:
                raise ValueError("%s is not a font file" % base)
        weight = _face_weight(f.get("weight"))
        style = "italic" if str(f.get("style") or "").strip().lower() in ("italic", "oblique") else "normal"
        stretch = str(f.get("stretch") or "").strip()
        if not re.match(r"^\d{2,3}(\.\d+)?%$", stretch):
            stretch = ""
        key = (str(weight), style, stretch)
        if key in seen:
            raise ValueError("two files for the same style (%s %s%s)" % (weight, style, " " + stretch if stretch else ""))
        seen.add(key)
        name = "font-%d%s" % (i + 1, ext)
        face = {"file": name, "weight": weight, "style": style, "bytes": size}
        if stretch:
            face["stretch"] = stretch
        faces.append(face)
        copies.append((src, name))
    font = {"family": family, "licence": licence, "licenceUrl": licence_url,
            "cat": S._norm_cat(spec.get("cat")), "roles": S._norm_roles(spec.get("roles")),
            "note": _undash(str(spec.get("note") or "").strip())[:300], "faces": faces}
    return font, copies


def _copy_font(pid: str, copies) -> None:
    d = _prop_dir(pid)
    for name in os.listdir(d):
        if name.startswith("font-"):
            os.remove(os.path.join(d, name))
    for src, name in copies:
        shutil.copy2(src, os.path.join(d, name))


def _font_file_name(slug: str, face: dict) -> str:
    w = face.get("weight")
    tag = str(w).replace(" ", "-") if w not in (None, "") else "400"
    if face.get("stretch"):
        tag += "-w" + face["stretch"].rstrip("%")
    if face.get("style") == "italic":
        tag += "-i"
    return "%s--%s%s" % (slug, tag, os.path.splitext(face["file"])[1])


def _install_font(prop: dict) -> dict:
    """Accept on a finding with a font: copy it into the user's custom fonts,
    exactly as a multi-face upload is stored (fonts.json row + _fontface.css)."""
    font = prop["font"]
    fdir = S._global_fonts_dir()
    slug = S._font_slug(font["family"])
    manifest = S._read_fonts_manifest(fdir) if os.path.isdir(fdir) else {}
    if slug in manifest:
        raise ValueError("%s is already in your fonts" % font["family"])
    names = [(face, _font_file_name(slug, face)) for face in font["faces"]]
    for face, name in names:
        if not os.path.isfile(os.path.join(_prop_dir(prop["id"]), face["file"])):
            raise ValueError("the font files for %s are missing" % font["family"])
        if os.path.exists(os.path.join(fdir, name)):
            raise ValueError("%s is already in your fonts folder" % name)
    os.makedirs(fdir, exist_ok=True)
    done = []
    try:
        for face, name in names:
            shutil.copy2(os.path.join(_prop_dir(prop["id"]), face["file"]), os.path.join(fdir, name))
            done.append(name)
        row = {"family": font["family"], "faces": [
            dict({"file": name, "weight": face["weight"], "style": face["style"]},
                 **({"stretch": face["stretch"]} if face.get("stretch") else {})) for face, name in names]}
        note = font.get("note") or ""
        if font.get("licence"):
            note = (note + " " if note else "") + "Licence: %s." % font["licence"].rstrip(".")
        if note:
            row["note"] = note[:400]
        if font.get("roles"):
            row["roles"] = font["roles"]
        if font.get("cat"):
            row["cat"] = font["cat"]
        manifest[slug] = row
        tmp = os.path.join(fdir, "fonts.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2, sort_keys=True)
        os.replace(tmp, os.path.join(fdir, "fonts.json"))
    except Exception:
        for name in done:
            try:
                os.remove(os.path.join(fdir, name))
            except OSError:
                pass
        raise
    S._rebuild_fontface_css(fdir, manifest)
    return {"family": font["family"], "slug": slug, "files": [n for _, n in names]}


def custom_worker_text(run_key: str, run: dict) -> str:
    """The brief a custom worker fetches: its own instructions plus the output
    contract, what it already found, and what the user found not useful."""
    w = load_worker(run["job"]) or {}
    mine = [p for p in list_proposals("all", run=run_key) if p.get("status") in ("draft", "pending")]
    redo = [p for p in mine if p.get("status") == "draft" and p.get("revisionNote")
            and (p.get("revisedAt") or 0) < (p.get("revisionAt") or 0)]
    past = [r for r in _read_jsonl(_p("rejections.jsonl")) if r.get("family") == w.get("id")][-15:]
    drops = [r for r in _read_jsonl(_p("drops.jsonl")) if r.get("family") == w.get("id")][-15:]
    seen = [p for p in list_proposals("all") if p.get("job") == w.get("id")
            and p.get("status") in ("pending", "accepted")][-20:]
    noun = "assessments" if "assessment" in _delivers(w) else "findings"
    out = ["# %s brief, run %s\n" % (w.get("name"), run_key),
           "You are **%s**, a worker for the Caretaker, the agent that runs Woven's background work. You "
           "never talk to the user: your final message is a report to the Caretaker. What you deliver are "
           "FINDINGS: read-only notes the user reads. You never change anything: no edits to projects, the "
           "library, the editor or any file outside your scratch dir `%s`.\n" % (w.get("name"), _scratch(run_key)),
           "Purpose: %s\nWorkspace: `%s` (projects live here). Daemon: `$TH_DAEMON_URL` (GET endpoints such as "
           "`/__projects` help you look around).\n" % (w.get("purpose") or "(see instructions)",
                                                        S.WORKSPACE_DIR or S.INSTALL_ROOT),
           "## Your instructions (from the Caretaker, approved by the user)\n%s\n" % _worker_brief(w.get("id", "")).strip(),
           _focus_brief(run, noun),
           "## Rules\n- At most %d %s this run. Fewer is fine; a run with nothing worth saying "
           "reports that.\n- Only real, checked %s: say what you looked at and how you know. No guesses "
           "presented as facts.\n- Do not repeat anything below unless it changed.\n- Never use em or en dashes.\n"
           % (int(w.get("maxFindings") or 5), noun, noun),
           _browsing_block(_scratch(run_key))]
    if redo:
        out.append("## The Caretaker sent these back: fix ONLY these\n" + "\n".join(
            "- `%s` %s: %s" % (p["id"], p.get("title"), p["revisionNote"]) for p in redo) +
            "\nRevise with POST `{\"title\"?, \"summary\"?, \"body\"?, \"sources\"?}` to "
            "`%s/__caretaker/proposals/<id>/revise`, then report what you changed.\n" % URL)
    if seen:
        out.append("## Already delivered (do not repeat)\n" + "\n".join("- %s" % p.get("title") for p in seen) + "\n")
    wanted = [o for o in _read_jsonl(_p("overrides.jsonl")) if o.get("job") == w.get("id")][-10:]
    if wanted:
        out.append("## The user took these after Caretaker dropped them (more like these)\n" + "\n".join(
            "- %s%s" % (o.get("title") or "?", (" (dropped as: %s)" % o["yourReason"]) if o.get("yourReason") else "")
            for o in wanted) + "\n")
    if past or drops:
        out.append("## Not useful before\n" + "\n".join(
            "- %s: %s" % (r.get("title") or r.get("slug") or "?", r.get("reason") or "no reason given")
            for r in past + drops) + "\n")
    out.append(_taste_block())
    if "assessment" in _delivers(w):
        out[1] = out[1].replace("FINDINGS: read-only notes the user reads.",
                                "ASSESSMENTS of the pictures the user pinned: suggestions on their board.")
        out.append(_ASSESS_CONTRACT % {"url": URL, "run": run_key})
        return "\n".join(out)
    out.append(
        "## Delivering a finding\n`title` names it in a few words (a name, not a sentence; a font is its family "
        "name); the pitch goes in `summary`. Write the body (markdown: what you found, where, why it matters, evidence) to "
        "`%s/<n>.md`, then POST `{\"title\": \"...\", \"summary\": \"one line\", \"about\": \"project or area it "
        "concerns\", \"taste\": \"mine\", \"bodyFile\": \"%s/<n>.md\", \"sources\": [{\"title\": \"...\", \"url\": \"...\"}]}` to "
        "`%s/__caretaker/findings?run=%s`. `taste` is `mine` for the user's own taste, or a brand's slug when you "
        "found it for one of the user's brands (listed under Brands above, if any).\n\n"
        "## Pictures (when your instructions ask for them)\nAdd `\"images\": [{\"path\": \"%s/img/<file>.jpg\", "
        "\"caption\": \"what it shows and who made it\", \"source\": \"<the page it came from>\"}]` to the finding: "
        ".png, .jpg, .webp or .gif files in your scratch dir, at most %d, downloaded with `curl -sSL` from the page's own "
        "image. Real work only, never AI-generated or mocked-up pictures.\n\n"
        "%s"
        "## Finish\nReport to the Caretaker (your final message): one line "
        "per finding (id, what it is, how sure you are) and what you checked that was fine.\n"
        % (_scratch(run_key), _scratch(run_key), URL, run_key, _scratch(run_key), SAMPLE_MAX,
           _FONT_CONTRACT % (_scratch(run_key), FONT_MAX_FILES) if "font" in _delivers(w) else ""))
    return "\n".join(out)


_ASSESS_CONTRACT = (
    "## Delivering an assessment (one per pin listed in this run)\n"
    "Look at the pin's pictures (Read the files), then POST `{\"pin\": \"<pin id>\", \"family\": "
    "\"<one of: %s>\", \"tags\": [\"3 to 8 short lowercase words a designer would file it under\"], "
    "\"closest\": [\"<slugs of the 1 to 3 nearest catalog entries>\"], \"note\": \"one line: what it is and "
    "what makes it distinct\", \"title\": \"a short name for it\"}` to `%%(url)s/__caretaker/assessment?run=%%(run)s`. "
    "Find the closest entries with `curl -s $TH_DAEMON_URL/__catalog` (titles and summaries per family). "
    "Tags describe what is visible (palette, texture, era, layout, type), never praise. These are "
    "suggestions the user takes one by one, so prefer fewer, sharper tags.\n\n"
    "## Finish\nReport to the Caretaker (your final message): one line per pin (id, family, tags).\n"
    % ", ".join(f["prefix"] for f in _catalog.FAMILIES))


_FONT_CONTRACT = (
        "## Attaching a font\nAdd `\"font\": {\"family\": \"Exact Family Name\", "
        "\"licence\": \"SIL Open Font License 1.1\", \"licenceUrl\": \"<the licence on the foundry's own site>\", "
        "\"cat\": \"sans|serif|mono|condensed|serif-condensed|script\", \"roles\": [\"display\", \"text\"], "
        "\"note\": \"one line on how it reads\", \"files\": [{\"path\": \"%s/fonts/<file>.woff2\", \"weight\": 400, "
        "\"style\": \"normal\"}]}` to the finding. Files are .woff2, .woff, .otf or .ttf from your scratch dir, one "
        "per style (a variable file gives its range, `\"weight\": \"100 900\"`), at most %d. The daemon copies "
        "them into the finding; the user's fonts change only if they accept it.\n\n")


def _worker_check(wid: str) -> str:
    """A worker's own check notes (check.md), from its folder or as shipped."""
    if not wid or wid in RESERVED_JOBS or not WORKER_ID_OK.match(wid):
        return ""   # the built-in pair: their checks are their deliverables'
    for base in (_worker_dir(wid), os.path.join(SHIPPED_WORKERS, wid)):
        try:
            with open(os.path.join(base, "check.md"), encoding="utf-8") as f:
                return f.read()
        except Exception:
            continue
    return ""


def _team_block(live: bool = True) -> str:
    """The team as the Caretaker reads it. live=False is the version in its
    system prompt: who is on the team and what they do, without schedules or
    drafts, which change without changing the team."""
    lines = []
    for m in team(("active", "draft") if live else ("active",)):
        if m.get("status") == "draft":
            lines.append("- **%s** (`%s`, %s): drafted, waiting for the user's approval. %s" % (
                m["name"], m["id"], m.get("area"), m.get("purpose") or ""))
            continue
        kinds = ", ".join(DELIVERABLES[k]["label"] for k in m.get("delivers") or [] if k in DELIVERABLES)
        lines.append("- **%s** (`%s`, %s; delivers %s%s): %s" % (
            m["name"], m["id"], m.get("area"), kinds, "; " + _schedule_line(m) if live else "", m.get("purpose") or ""))
    return "## Your team\n" + "\n".join(lines) + "\n"


_WORKER_RULES = (
    "## New workers: ONLY when the user asks for a specific one\n"
    "Never create a new worker on your own initiative. Only when the user's latest message explicitly asks "
    "for a specific new agent (what it should look after), draft it:\n"
    "1. Ask at most one short question if something essential is missing (what to check, how often).\n"
    "2. POST to `%s/__caretaker/workers` with `{\"request\": \"<the user's words, quoted exactly from their "
    "latest message>\", \"name\": \"Short name\", \"area\": \"Prototypes | Research | Catalog | ...\", "
    "\"purpose\": \"one line\", \"delivers\": [\"note\"], \"cadence\": \"none|daily|weekly\", \"weekday\": 0, "
    "\"hour\": 9, \"maxFindings\": 5, \"brief\": \"its instructions: what to look at, how to judge it, what a "
    "finding must contain, what to leave alone\", \"check\": \"optional: what you should check in its results "
    "beyond the usual\"}`. `delivers` is `[\"note\"]` (read-only findings), or `[\"font\", \"note\"]` for a "
    "worker that brings fonts to install. The daemon refuses a draft whose `request` is not the user's own "
    "latest words.\n"
    "Leave `cadence` as \"none\" (runs only when the user asks) unless the user named a schedule.\n"
    "3. Put the card it returns (`<caretaker-review worker=\"<id>\"></caretaker-review>`) in your reply. The "
    "worker runs only after the user approves it on that card. You cannot approve, remove or switch workers; "
    "the user does that on the page.\n" % URL)

# The Caretaker's own thread is started by serve.py's system-thread path;
# spawn_profile() swaps that path's system-agent prompt (which may edit Woven)
# for this one and takes away the tools to do a worker's job.
CARETAKER_SYSTEM_PROMPT = (
    "# You are the Caretaker of this Woven install\n"
    "These rules and your team below are current; they win over anything earlier in this conversation. "
    "A message that names a run tells you what to fetch for it. For what is waiting, recent runs and the "
    "user's taste, fetch `curl -sS \"$TH_DAEMON_URL/__caretaker/context?chat=1\"`. You have no web search "
    "and cannot edit files, on purpose: you act through the Caretaker endpoints with curl, check files with "
    "Read and pages with WebFetch, and send images to the image checker.\n")

# The conversation is disposable: what lasts lives in the caretaker files
# (runs, waiting items, the taste brief, what the user rejected), never in
# the chat. So the Caretaker's session is retired (same thread on screen, a
# divider) whenever its rules or its team change, so earlier replies can never
# outvote them, and after a few idle hours, so a session never grows old.
FRESH_AFTER_IDLE_S = 3 * 3600


# One path on every runtime: the daemon's image checker (/__caretaker/look)
# judges each picture with the cheap typed image judge and only sends what it
# cannot decide to an agent. A `visual-verifier` subagent started directly
# would read every picture itself, with no cap on how often.
_IMAGES_ARGV = (
    "- Never look at an image yourself (images break your context cache), and never start a "
    "subagent for pictures. Image checks go to the daemon's image checker, which looks "
    "and returns text. Start it with `curl -sS -X POST \"%s/__caretaker/look\" -H "
    "'content-type: application/json' -d '{\"run\": \"<run key>\", \"paths\": [\"<absolute path>\", ...], "
    "\"question\": \"<what each picture must show>\"}'`, then `curl -sS \"%s/__caretaker/look?job=<job>&wait=50\"` "
    "until `done` is true and use its `verdict`. Send every picture of a draft in ONE check, never one by one, "
    "and never again for pictures you already have a verdict for: a picture or video that was checked and has "
    "not changed is answered from its stored verdict, never looked at twice (add `\"force\": true` only after "
    "the file itself was redrawn). A video, or the .poster.jpg beside it, is checked across 4 frames of the "
    "clip. A run gets %d checks that need a look. A line that says UNCHECKED means decide from the name or "
    "drop it.\n" % (URL, URL, LOOK_MAX_PER_RUN))
_IMAGES_CLAUDE = _IMAGES_ARGV


def manager_prompt(agent_id: str = "claude") -> str:
    """The Caretaker's system prompt, rebuilt from the current team every time
    its thread starts or resumes."""
    rules = _MANAGER_RULES.replace("{images}", _IMAGES_CLAUDE if agent_id == "claude" else _IMAGES_ARGV)
    return "\n".join([CARETAKER_SYSTEM_PROMPT, _MANAGER_ROLE, _team_block(live=False), rules,
                      _conversation_rules(), _WORKER_RULES])


def _manager_signature() -> str:
    # the CLI too: a new thread starts on another one, the rules differ
    return hashlib.sha1(argv_preamble(runtime()).encode("utf-8")).hexdigest()[:12]


# What the Caretaker's agents must not do, on any CLI (serve.py's restricted
# spawn; Claude gets the same through --disallowedTools): the manager neither
# edits, searches nor starts subagents, a worker starts no subagents, and none
# of them uses a CLI's own browser, computer use or image generation (research
# reads only in the Woven browser, pictures go through /__caretaker/image).
MANAGER_OFF = ("edit", "websearch", "subagents", "browser", "images")
WORKER_OFF = ("subagents", "browser", "images")

# Prefixed to the system prompt on codex, opencode and gemini, whose tools
# have other names than the ones the Caretaker's instructions use.
_ARGV_TOOLS_NOTE = (
    "## Your tools on this CLI\n"
    "These instructions name Claude Code's tools. Use your own: Bash or curl means your shell tool, Read "
    "your file reader, WebFetch and WebSearch your web tools when you have them, Write a file write in your "
    "scratch folder only. To look at a picture, open the file with your image tool (`view_image` on Codex) "
    "or file reader. MCP tool names (`mcp__<server>__<tool>`) may be spelled differently on this CLI: "
    "use the names your tool list shows. `$TH_DAEMON_URL` and the other `$TH_*` values are set in your "
    "shell. You have no subagents.\n")


def argv_preamble(agent_id: str) -> str:
    """The Caretaker's system prompt for codex, opencode or gemini, which take
    it in front of the prompt text (serve.py frames it)."""
    if agent_id == "claude":
        return manager_prompt("claude")
    return manager_prompt(agent_id) + "\n" + _ARGV_TOOLS_NOTE


def spawn_restrict(section: str):
    """serve.py's restricted spawn for the Caretaker's thread on codex,
    opencode or gemini: no MCP servers, nothing in MANAGER_OFF. None for any
    other thread."""
    if section != "caretaker":
        return None
    return {"id": "caretaker", "servers": {}, "off": list(MANAGER_OFF)}


def _refresh_manager() -> None:
    d = load()
    sig = _manager_signature()
    changed = d["state"].get("managerSignature") != sig
    st = _thread()[1]
    idle = st is not None and time.time() - float(getattr(st, "updated_at", 0) or 0) > FRESH_AFTER_IDLE_S
    if not changed and not idle:
        return
    if st is not None:
        if _handoff_busy(st):
            return   # next tick
        try:
            _fresh_session(st, "", "Caretaker updated" if changed else "New conversation")
        except Exception as e:
            print("[caretaker] could not start a fresh session: %s" % e, flush=True)
            return
    with _LOCK:
        d = load()
        d["state"]["managerSignature"] = sig
        d["state"].pop("managerVersion", None)
        # a cut-off conversation cannot be continued from a retired session
        d["state"]["resumeQueue"] = [k for k in (d["state"].get("resumeQueue") or []) if k != "chat"]
        save(d)


def spawn_profile(section: str, spawn_args: list):
    """serve.py calls this when it starts or resumes a system thread. Returns
    the Caretaker's system prompt (and removes its research and file tools
    from spawn_args) for the Caretaker's thread, None for any other thread."""
    if section != "caretaker":
        return None
    _deny(spawn_args, ("WebSearch", "Write", "Edit", "MultiEdit", "NotebookEdit"))
    return manager_prompt()


# ── what is happening right now ────────────────────────────────────────────

_TOOL_NEEDLES = (
    ("/__caretaker/worker", "Reading its brief"), ("/__caretaker/findings", "Saving a finding"),
    ("/__caretaker/runs/", "Sending drafts back"), ("/__caretaker/run", "Starting a worker"),
    ("/__caretaker/drafts", "Reading the review packet"), ("/__caretaker/look", "Checking the images"),
    ("/review", "Recording a verdict"), ("/__caretaker/report", "Writing the run summary"),
    ("/__caretaker/image", "Drawing an image"), ("/__caretaker/media", "Saving a capture"),
    ("/__caretaker/video", "Making a video"),
    ("/__caretaker/proposals", "Saving a draft"), ("/__caretaker/context", "Reading its run context"),
    ("/__caretaker/brief", "Updating the taste brief"))


def _tool_line(d) -> str:
    """One short line for a tool call the Caretaker is making. Tool names
    differ per CLI (Bash, exec, bash, run_shell_command...), so a shell call
    is recognised by the Caretaker endpoint it names."""
    if not d:
        return ""
    name, inp = d.get("name") or "", d.get("input") or {}
    low = name.lower()
    if not isinstance(inp, dict):
        inp = {"text": str(inp)}
    if low in ("websearch", "web_search", "google_web_search"):
        return "Searching: %s" % str(inp.get("query") or "")[:90]
    if low in ("webfetch", "web_fetch"):
        return "Reading %s" % (urllib.parse.urlparse(str(inp.get("url") or "")).netloc or "a page")
    if low in ("read", "read_file", "view_image"):
        path = inp.get("file_path") or inp.get("filePath") or inp.get("absolute_path") or inp.get("path")
        return "Reading %s" % os.path.basename(str(path or "a file"))
    if "reference_browser" in low:   # mcp__reference_browser__x, reference_browser_x, ...
        host = urllib.parse.urlparse(str(inp.get("url") or "")).netloc
        return "Browsing %s" % host if host else "Reading in the browser"
    blob = json.dumps(inp)
    for needle, line in _TOOL_NEEDLES:
        if needle in blob:
            return line
    if low in ("bash", "exec", "shell", "run_shell_command"):
        return "Running a command"
    return name


_RUN_KEY_RE = re.compile(r"\b(?:muse|backfill|work)-\d{8}-\d{4}-[0-9a-f]{4}\b")


def _turn_run_key(events) -> str:
    """The run the thread's latest turn is about: the last run key its message
    or its commands name."""
    start = max((i for i, ev in enumerate(events) if ev.get("type") == "user_message"), default=0)
    key = None
    for ev in events[start:]:
        d = ev.get("data") if isinstance(ev.get("data"), dict) else {}
        blob = d.get("text") if ev.get("type") == "user_message" else (
            json.dumps(d.get("input")) if d.get("type") == "tool_use" else "")
        for m in _RUN_KEY_RE.findall(blob or ""):
            key = m
    return key


def _last_tool(st):
    """The latest tool call of a thread's current turn (its own, not a subagent's)."""
    if st is None:
        return None
    with st.lock:
        events = list(st.events)
    start = max((i for i, ev in enumerate(events) if ev.get("type") == "user_message"), default=0)
    last = None
    for ev in events[start:]:
        d = ev.get("data") if isinstance(ev.get("data"), dict) else {}
        if ev.get("type") == "agent" and d.get("type") == "tool_use" and not d.get("sidechain") \
                and not d.get("parentToolUseId"):
            last = d
    return last


def _thread_phase(st):
    """What the Caretaker is doing this turn, from its live events."""
    if st is None or not _thread_busy(st):
        return None
    with st.lock:
        events = list(st.events)
    start = max((i for i, ev in enumerate(events) if ev.get("type") == "user_message"), default=0)
    checker = {}
    for ev in events[start:]:
        d = ev.get("data") if isinstance(ev.get("data"), dict) else {}
        if ev.get("type") != "agent" or d.get("sidechain") or d.get("parentToolUseId"):
            continue
        if d.get("type") == "tool_use" and d.get("name") in ("Task", "Agent"):
            checker[d.get("id")] = str((d.get("input") or {}).get("subagent_type") or "")
        elif d.get("type") == "tool_result":
            checker.pop(d.get("toolUseId"), None)
    key = _turn_run_key(events)
    # Claude starts the checker as a subagent; other CLIs ask the daemon for it
    if checker or _tool_line(_last_tool(st)) == "Checking the images":
        return {"phase": "Checking the images", "detail": "", "runKey": key}
    return {"phase": "Caretaker is checking" if key else "Caretaker is working",
            "detail": _tool_line(_last_tool(st)), "runKey": key}


def _typical_minutes(job: str, runs: dict):
    """How long this worker's own work usually takes (its last five runs),
    never counting the wait for the Caretaker to check it."""
    timed = sorted((r for r in runs.values() if r.get("job") == job and r.get("workSeconds")),
                   key=lambda r: r.get("startedAt") or 0)[-5:]
    spans = [r["workSeconds"] / 60.0 for r in timed if 0 < r["workSeconds"] < 4 * 3600]
    return max(1, round(sum(spans) / len(spans))) if spans else None


def live(d=None) -> dict:
    """The page's "Now" panel: every open run (a worker at work, waiting to be
    checked, being checked), how long, and how long that job usually takes;
    plus a conversation the user is having with the Caretaker."""
    d = d or load()
    runs = d["state"]["runs"]
    st = _thread()[1]
    phase = _thread_phase(st)
    queue = d["state"].get("reviewQueue") or []
    resuming = d["state"].get("resumeQueue") or []
    open_runs = sorted((r for r in runs.values() if r.get("status") in ("running", "reviewing")),
                       key=lambda r: r.get("startedAt") or 0, reverse=True)
    now, held = [], set()
    for r in open_runs:
        name = job_label(r["job"])
        item = {"key": r["key"], "job": r["job"], "title": name, "forUser": r.get("trigger") == "chat",
                "since": r.get("wokenAt") or r.get("workerStartedAt") or r.get("startedAt"),
                # the chat has something about a run only once Caretaker was handed it
                "inChat": bool(r.get("wokenAt")), "status": r.get("status"), "startedAt": r.get("startedAt"),
                # its worker's own chat, every round, for the user to look through
                "workerRuns": r.get("workerRuns") or ([r["workerRunId"]] if r.get("workerRunId") else []),
                "typical": _typical_minutes(r["job"], runs) if r.get("status") == "running" else None,
                "counts": {k: r.get(k) or 0 for k in ("proposals", "approved", "dropped", "images", "planned")}}
        if r["key"] in resuming:
            item.update(phase="Resuming after a daemon restart", detail="")
        elif r["job"] == "backfill" and r.get("status") == "running":
            item.update(phase="Drawing images", detail="%d of %d" % (r.get("images") or 0, r.get("planned") or 0))
        elif r.get("status") == "running" and r.get("workerRunId"):
            with S.RUNS_LOCK:
                wst = S.RUNS.get(r["workerRunId"])
            alive = wst is not None and not getattr(wst, "done", False) and not getattr(wst, "turn_done", False)
            item.update(phase="Fixing what Caretaker sent back" if int(r.get("round") or 1) >= 2 else "Working",
                        detail=_tool_line(_last_tool(wst)) if alive else "", live=alive)
        elif r.get("status") == "reviewing" and r["key"] in queue:
            n = len([p for p in list_proposals("draft") if p.get("runKey") == r["key"]])
            item.update(phase="Waiting for Caretaker to check it",
                        detail="%d draft%s%s" % (n, "" if n == 1 else "s",
                                                 ", after your conversation" if phase else ""))
        elif r.get("status") == "reviewing" and r.get("wokenAt"):
            held.add(r["key"])
            mine = bool(phase) and phase.get("runKey") == r["key"]
            item.update(phase=phase["phase"] if mine else "Caretaker is checking",
                        detail=phase["detail"] if mine else "", live=mine)
        else:
            item.update(phase="Finishing up", detail="")
        now.append(item)
    if phase and phase.get("runKey") not in held:
        now.insert(0, {"key": "", "job": "chat", "title": "Talking with you", "phase": phase["phase"],
                       "detail": phase["detail"], "live": True, "inChat": True, "since": None, "typical": None,
                       "counts": {}})
    return {"now": now, "managerBusy": bool(phase)}


# ── surviving a daemon restart ─────────────────────────────────────────────

RESUME_LIMIT = 2


def _turn_cut_off(st) -> bool:
    """The thread's last turn started but never finished (a restart killed
    it). A turn the user stopped, or one that ended, does not count."""
    with st.lock:
        events = list(st.events)
    start = max((i for i, ev in enumerate(events) if ev.get("type") == "user_message"), default=-1)
    if start < 0:
        return False
    for ev in events[start + 1:]:
        d = ev.get("data") if isinstance(ev.get("data"), dict) else {}
        if ev.get("type") == "agent" and d.get("type") == "status" and d.get("label") in ("done", "error") \
                and not d.get("sidechain"):
            return False
        if ev.get("type") == "agent" and d.get("type") == "compact":
            return False
        if ev.get("type") == "end" and d.get("stopReason") in ("user-stop", "compacted", "parked"):
            return False
    return True


def _boot_recover() -> None:
    """Run once when the daemon starts: pick up whatever a restart cut off.
    Backfill drawing restarts where it stopped (drawn images are kept); the
    run the Caretaker was on, or a conversation turn it was answering, is
    resumed in its thread as soon as the thread is free."""
    d = load()
    runs = d["state"]["runs"]
    tid, st = _thread()
    # A turn still running (the user wrote right after the restart) is live, not cut off;
    # the review the restart did cut off then resumes after it.
    busy = st is not None and _thread_busy(st)
    cut = st is not None and not busy and _turn_cut_off(st)
    queue = set(d["state"].get("reviewQueue") or [])
    resume, ended, respawn = [], [], []
    named = None
    if st is not None:
        with st.lock:
            named = _turn_run_key(list(st.events))
    woken = sorted((r for r in runs.values() if r.get("status") in ("running", "reviewing")
                    and r.get("wokenAt") and r["key"] not in queue), key=lambda r: r.get("wokenAt") or 0)
    if busy and woken:
        named = woken[-1]["key"]
    for r in woken:
        if (cut or busy) and r["key"] == named:
            resume.append(r["key"])      # the run the Caretaker was working on
        else:
            ended.append(r["key"])       # one it had already left
    for r in runs.values():
        if r.get("status") != "running" or r.get("wokenAt"):
            continue
        if time.time() - (r.get("startedAt") or 0) > 7200:
            ended.append(r["key"])       # too old to pick up again
            continue
        if r["job"] == "backfill":
            per = max(1, int(r.get("planned") or 0) - int(r.get("images") or 0)) if r.get("planned") else \
                max(1, int(d["config"]["backfill"].get("perRun") or 6))
            _note(r["key"], "resumes")
            _start_backfill_thread(r["key"], per)
            print("[caretaker] restart: backfill %s continues" % r["key"], flush=True)
        else:
            respawn.append(r["key"])     # its worker was cut off: it picks up from what it saved
    if cut and not any(k == named for k in resume):
        resume.append("chat")            # it was answering the user
    with _LOCK:
        d = load()
        d["state"]["resumeQueue"] = list(dict.fromkeys((d["state"].get("resumeQueue") or []) + resume))
        save(d)
    for k in ended:
        _finish_run(k, "ended", "")
    for k in respawn:
        if _note(k, "resumes") > RESUME_LIMIT:
            _finish_run(k, "failed", "Stopped: cut off by daemon restarts %d times." % RESUME_LIMIT)
            continue
        try:
            _spawn_worker(k, "resume")
            print("[caretaker] restart: %s picks up run %s" % (job_label(runs[k]["job"]), k), flush=True)
        except Exception as e:
            _finish_run(k, "failed", "Could not restart its worker: %s" % e)
    if resume:
        print("[caretaker] restart: will resume %s" % ", ".join(resume), flush=True)


def _note(key: str, field: str) -> int:
    with _LOCK:
        d = load()
        r = d["state"]["runs"].get(key)
        if not r:
            return 0
        r[field] = int(r.get(field) or 0) + 1
        save(d)
        return r[field]


_RESUME_TEXT = (
    "The daemon restarted while you were working{what}, so your last turn was cut off. Continue "
    "where you left off. Everything already saved survives the restart{packet}. Redo only what is "
    "not done yet.")


def _try_resumes() -> None:
    d = load()
    queue = list(d["state"].get("resumeQueue") or [])
    if not queue or _manager_busy() or not availability()["muse"]["ok"]:
        return
    key = queue[0]
    tid = _thread()[0]
    run = d["state"]["runs"].get(key)
    with _LOCK:
        d2 = load()
        d2["state"]["resumeQueue"] = [k for k in (d2["state"].get("resumeQueue") or []) if k != key]
        save(d2)
    if key != "chat" and not run:
        return
    if run and _note(key, "resumes") > RESUME_LIMIT:
        _finish_run(key, "failed", "Stopped: cut off by daemon restarts %d times." % RESUME_LIMIT)
        return
    if run and not run.get("wokenAt"):   # never handed over: its worker picks it up again
        if run.get("status") == "running" and run.get("job") != "backfill":
            try:
                _spawn_worker(key, "resume")
            except Exception as e:
                _finish_run(key, "failed", "Could not restart its worker: %s" % e)
        return
    what = (" on run `%s`" % key) if run else " on the user's request"
    packet = (": `curl -sS \"$TH_DAEMON_URL/__caretaker/drafts?run=%s\"` shows the drafts and verdicts so far, "
              "and a worker's brief lists what it already drafted" % key) if run else ""
    text = _RESUME_TEXT.format(what=what, packet=packet)
    if run:
        with _LOCK:
            d3 = load()
            if d3["state"]["runs"].get(key):
                d3["state"]["runs"][key]["wokenAt"] = time.time()
                save(d3)
    # Same session first, so the Caretaker keeps what it was thinking; a
    # fresh session from the run context if that session cannot be resumed.
    code, body = _self_post("/__run/%s/resume" % tid, {"text": text, "auto": "caretaker"}) if tid else (0, {})
    if not (200 <= code < 300) and run:
        _wake_manager(key, text + "\nFetch your run context first:\n`curl -sS \"$TH_DAEMON_URL/__caretaker/context?run=%s\"`" % key,
                      "Resumed after a restart, %s" % _when(time.time()))
    print("[caretaker] resumed %s (%s)" % (key, code), flush=True)


# ── status for the UI ──────────────────────────────────────────────────────

def status(lite: bool = False) -> dict:
    d = load()
    pending = list_proposals("pending")
    out = {"ok": True, "pending": len(pending),
           # per kind, for the places that show only theirs (Catalog, Custom fonts)
           "pendingByKind": {k: sum(1 for p in pending if p.get("deliverable") == k) for k in DELIVERABLES},
           "reviewRetries": review_retries()}
    if lite:
        out["working"] = any(r.get("status") in ("running", "reviewing") for r in d["state"]["runs"].values()) \
            or _manager_busy()
        return out
    now = datetime.datetime.now()
    jobs = {}
    for job, cfg in d["config"].items():
        js = d["state"]["jobs"].get(job) or {}
        running = next((r for r in d["state"]["runs"].values()
                        if r.get("job") == job and r.get("status") == "running"), None)
        # Shown "last run" counts every run of the job, including ones started
        # from chat (the schedule's own lastRunAt deliberately does not).
        last = max([float(js.get("lastRunAt") or 0)] + [float(r.get("startedAt") or 0)
                    for r in d["state"]["runs"].values() if r.get("job") == job]) or None
        jobs[job] = {**cfg, "label": JOB_LABELS[job], "lastRunAt": last,
                     "lastStatus": js.get("lastStatus"),
                     "nextRunAt": _next_slot(cfg, now).timestamp() if cfg.get("enabled") and _scheduled(cfg) else None,
                     "running": running}
    runs = sorted(d["state"]["runs"].values(), key=lambda r: r.get("startedAt") or 0, reverse=True)
    runs = [r for r in runs if r.get("trigger") != "chat" or r.get("proposals") or r.get("status") == "failed"][:10]
    out.update(live(d))
    out.update({
        "availability": availability(),
        "jobs": jobs, "threadRunId": _thread()[0], "runtime": runtime(), "runtimeName": RUNTIME_NAMES.get(runtime()),
        "brief": _brief(),
        "recentRuns": runs, "missingImages": len(missing_images()),
        "families": [{"id": k, "label": v["label"]} for k, v in FAMILIES.items()],
        "pendingByJob": {j: sum(1 for p in pending if p.get("job") == j) for j in DEFAULT_CONFIG},
        "workers": [dict(w, brief=_worker_brief(w["id"]),
                         nextRunAt=_next_slot(w, now).timestamp() if w.get("status") == "active" and w.get("enabled")
                         and _scheduled(w) else None,
                         lastRunAt=max([float(w.get("lastRunAt") or 0)] + [float(r.get("startedAt") or 0)
                                       for r in d["state"]["runs"].values() if r.get("job") == w["id"]]) or None,
                         running=next((r for r in d["state"]["runs"].values() if r.get("job") == w["id"]
                                       and r.get("status") in ("running", "reviewing")), None))
                    for w in list_workers(("active", "draft"))],
        "jobLabels": dict({r["job"]: job_label(r["job"]) for r in d["state"]["runs"].values()},
                          **{m["id"]: m["name"] for m in team(("active", "draft"))}),
        "team": [dict(m, delivering=[DELIVERABLES[k]["label"] for k in m.get("delivers") or [] if k in DELIVERABLES])
                 for m in team(("active", "draft"))],
        "sources": [dict(src, lastUsedAt=d["state"]["sourceUse"].get(src["id"])) for src in d["sources"]],
        "sourceAreas": [{"id": k, "label": v["label"], "families": v["families"]} for k, v in SOURCE_AREAS.items()],
    })
    return out


def set_config(body: dict) -> dict:
    with _LOCK:
        d = load()
        for job, patch in (body.get("jobs") or {}).items():
            if job not in DEFAULT_CONFIG or not isinstance(patch, dict):
                continue
            cur = d["config"][job]
            if patch.get("cadence") in CADENCES and patch["cadence"] != cur.get("cadence"):
                cur["cadence"] = patch["cadence"]
                patch = dict(patch, enabled=_scheduled(cur))   # picking a schedule turns it on; "none" off
            if "enabled" in patch:
                on = bool(patch["enabled"])
                if on and not _scheduled(cur):
                    raise ValueError("Pick a schedule first (settings). With no schedule it runs only when you press Run now.")
                if on and not cur.get("enabled"):
                    av = availability(fresh=True)[job]
                    if not av["ok"]:
                        raise ValueError(av["reason"])
                    cur["enabledAt"] = time.time()
                cur["enabled"] = on
            for k, lo, hi in (("weekday", 0, 6), ("hour", 0, 23), ("perRun", 1, 30), ("maxImages", 0, 60),
                              ("maxVideos", 0, 10)):
                if k in patch:
                    try:
                        cur[k] = max(lo, min(hi, int(patch[k])))
                    except Exception:
                        pass
            if job == "muse" and isinstance(patch.get("families"), list):
                fams = [f for f in patch["families"] if f in FAMILIES]
                if fams:
                    cur["families"] = fams
        if isinstance(body.get("sources"), list):
            rows, seen = [], set()
            for src in body["sources"][:SOURCES_MAX]:
                row = _source_row(src if isinstance(src, dict) else {})
                if row["id"] not in seen:
                    seen.add(row["id"])
                    rows.append(row)
            d["sources"] = rows
        save(d)
    return status()


# ── loop ───────────────────────────────────────────────────────────────────

def _tick() -> None:
    d = load()
    now = datetime.datetime.now()
    _refresh_manager()
    _reconcile_runs()
    _check_workers()
    _try_resumes()
    _try_reviews()
    _try_pin_assess()
    for m in team():
        jstate = (d["state"]["jobs"].get(m["id"]) or {}) if m.get("core") else {"lastRunAt": m.get("lastRunAt")}
        if not _due(m, jstate, now):
            continue
        if _build_busy():
            return   # a project thread is mid-turn: try again next tick
        av = availability(fresh=True)["backfill" if m["id"] == "backfill" else "muse"]
        if not av["ok"]:
            key = _run_record(m["id"], "scheduled")
            _finish_run(key, "skipped", av["reason"])
            if not m.get("core"):
                with _LOCK:
                    w = load_worker(m["id"])
                    if w:
                        w["lastRunAt"] = time.time()
                        _save_worker(w)
            continue
        res = start_job(m["id"], "scheduled")
        print("[caretaker] scheduled %s: %s" % (m["id"], res.get("runKey") or res.get("error")), flush=True)


def _loop() -> None:
    time.sleep(20)
    try:
        seeded = seed_workers()
        if seeded:
            print("[caretaker] added shipped workers (off): %s" % ", ".join(seeded), flush=True)
    except Exception as e:
        print("[caretaker] seeding workers failed: %s" % e, flush=True)
    try:
        reinstall_accepted()
    except Exception as e:
        print("[caretaker] reinstall failed: %s" % e, flush=True)
    try:
        _boot_recover()
    except Exception as e:
        print("[caretaker] restart recovery failed: %s" % e, flush=True)
    while True:
        try:
            _tick()
        except Exception as e:
            print("[caretaker] tick failed: %s" % e, flush=True)
        time.sleep(60)


def start() -> None:
    # Before the daemon takes any message: new rules must never meet the old
    # session (the loop's first tick is too late, the user can write first).
    try:
        _refresh_manager()
    except Exception as e:
        print("[caretaker] could not refresh the session at start: %s" % e, flush=True)
    threading.Thread(target=_loop, daemon=True, name="caretaker").start()


# ── HTTP ───────────────────────────────────────────────────────────────────

def _body(h) -> dict:
    try:
        n = int(h.headers.get("Content-Length", "0") or 0)
    except Exception:
        n = 0
    if n <= 0:
        return {}
    if n > 2 * 1024 * 1024:
        raise ValueError("body too large")
    return json.loads(h.rfile.read(n).decode("utf-8") or "{}")


def _q(qs, k):
    v = (qs or {}).get(k)
    return (v[0] if isinstance(v, list) else v) or ""


def _send(h, code, data: bytes, ctype: str) -> None:
    h.send_response(code)
    h.send_header("Content-Type", ctype)
    h.send_header("Content-Length", str(len(data)))
    h.send_header("Cache-Control", "no-store")
    h.end_headers()
    h.wfile.write(data)


def handle_get(h, path: str, qs):
    try:
        if path == "/__caretaker":
            return h._reply(200, status(lite=_q(qs, "lite") == "1"))
        if path == "/__caretaker/proposals":
            st = _q(qs, "status") or "pending"
            rows = list_proposals(st, run=_q(qs, "run"))
            if _q(qs, "run") and st == "all" and _q(qs, "audit") != "1":
                rows = [r for r in rows if r.get("status") != "draft"]   # drafts only in a run's audit view
            return h._reply(200, {"ok": True, "proposals": rows})
        text = lambda t, code=200: _send(h, code, t.encode("utf-8"), "text/plain; charset=utf-8")
        if path == "/__caretaker/context":
            key = _q(qs, "run")
            chat = _q(qs, "chat") == "1"
            if _q(qs, "fresh") == "1":
                return text("Runs are not done inside your reply any more. Start a worker with POST "
                            "{\"job\": \"<id>\", \"focus\": \"...\"} to $TH_DAEMON_URL/__caretaker/run.\n", 400)
            elif not chat and not load()["state"]["runs"].get(key):
                return text("unknown run key; use ?fresh=1 for a new one\n", 404)
            return text(context_text(key, chat=chat))
        if path == "/__caretaker/worker":
            key = _q(qs, "run")
            if not load()["state"]["runs"].get(key):
                return text("unknown run key: ask the Caretaker for the key it was given\n", 404)
            return text(worker_text(key))
        if path == "/__caretaker/workers":
            return h._reply(200, {"ok": True, "workers": [dict(w, brief=_worker_brief(w["id"]))
                                                          for w in list_workers(("active", "draft", "rejected"))]})
        m = re.match(r"^/__caretaker/workers/([a-z0-9-]+)$", path)
        if m:
            w = load_worker(m.group(1))
            if not w:
                return h._reply(404, {"error": "no such worker"})
            return h._reply(200, {"ok": True, "worker": dict(w, brief=_worker_brief(w["id"]))})
        if path == "/__caretaker/drafts":
            ids = [x for x in (_q(qs, "id") or "").split(",") if x]
            return text(drafts_text(_q(qs, "run"), ids=ids or None, status=_q(qs, "status") or "draft",
                                    limit=int(_q(qs, "limit") or 50)))
        if path in ("/__caretaker/image", "/__caretaker/video"):
            return h._reply(200, _image_wait(_q(qs, "job"), float(_q(qs, "wait") or 0)))
        if path == "/__caretaker/look":
            return h._reply(200, look_wait(_q(qs, "job"), float(_q(qs, "wait") or 0)))
        m = re.match(r"^/__caretaker/file/([a-z0-9-]+)/([^/]+)$", path)
        if m:
            name = urllib.parse.unquote(m.group(2))
            if "/" in name or name.startswith(".") or not re.search(r"\.(png|md|woff2|woff|otf|ttf|jpe?g|webp|gif|mp4|webm|mov)$", name):
                return h._reply(400, {"error": "bad file"})
            fp = os.path.join(_prop_dir(m.group(1)), name)
            if not os.path.isfile(fp):
                return h._reply(404, {"error": "not found"})
            if _media.is_video(name):
                return _media.send_file(h, fp)
            with open(fp, "rb") as f:
                data = f.read()
            ext = os.path.splitext(name)[1]
            return _send(h, 200, data, SAMPLE_TYPES.get(ext) or FONT_TYPES.get(ext)
                         or "text/markdown; charset=utf-8")
        return h._reply(404, {"error": "unknown caretaker endpoint"})
    except ValueError as e:
        return h._reply(400, {"error": str(e)})
    except Exception as e:
        return h._reply(500, {"error": "%s: %s" % (type(e).__name__, e)})


def handle_post(h, path: str, qs):
    try:
        body = _body(h)
        if path == "/__caretaker/config":
            return h._reply(200, set_config(body))
        if path == "/__caretaker/run":
            # Run now on the page, or the Caretaker starting a worker for what the user asked.
            job = _q(qs, "job") or body.get("job") or ""
            if job != "backfill" and not _member(job):
                return h._reply(400, {"error": "job must be one of the team: %s" % ", ".join(m["id"] for m in team())})
            page = _from_page(h)
            res = start_job(job, "manual" if page else "chat", "" if page else str(body.get("focus") or ""))
            return h._reply(200 if res.get("ok") else 409, res)
        m = re.match(r"^/__caretaker/runs/([a-z0-9-]+)/redo$", path)
        if m:
            return h._reply(200, redo_run(m.group(1)))
        if path == "/__caretaker/chat":
            rid, err = ensure_thread(intro=True)
            return h._reply(200 if rid else 500, {"ok": bool(rid), "threadRunId": rid, "error": err})
        if path == "/__caretaker/brief":
            return h._reply(200, {"ok": True, "brief": _set_brief(body.get("text") or "")})
        if path == "/__caretaker/proposals":
            return h._reply(200, create_proposal(_q(qs, "run"), body))
        if path == "/__caretaker/image":
            return h._reply(200, request_image(_q(qs, "run"), body))
        if path == "/__caretaker/video":
            return h._reply(200, request_video(_q(qs, "run"), body))
        if path == "/__caretaker/media":
            return h._reply(200, add_media(_q(qs, "run"), body))
        if path == "/__caretaker/look":
            return h._reply(200, start_look(body))
        if path == "/__caretaker/workers":
            return h._reply(200, draft_worker(body))
        m = re.match(r"^/__caretaker/workers/([a-z0-9-]+)/(approve|reject|remove|config)$", path)
        if m:
            if not _from_page(h):
                return h._reply(403, {"error": "only the user can approve, remove or change a worker, on the page"})
            if m.group(2) == "config":
                return h._reply(200, config_worker(m.group(1), body))
            return h._reply(200, decide_worker(m.group(1), m.group(2)))
        if path == "/__caretaker/findings":
            return h._reply(200, create_finding(_q(qs, "run"), body))
        if path == "/__caretaker/assessment":
            return h._reply(200, save_assessment(_q(qs, "run"), body))
        if path == "/__caretaker/promote":
            if not _from_page(h):
                return h._reply(403, {"error": "only the page can ask for this"})
            res = promote_pin(str(body.get("id") or ""))
            return h._reply(200 if res.get("ok") else 409, res)
        if path == "/__caretaker/report":
            key = _q(qs, "run")
            if not load()["state"]["runs"].get(key):
                return h._reply(400, {"error": "unknown run key"})
            _finish_run(key, "done", body.get("summary") or "")
            return h._reply(200, {"ok": True})
        m = re.match(r"^/__caretaker/proposals/([a-z0-9-]+)/samples$", path)
        if m:
            if "pick" in body and not _from_page(h):
                return h._reply(403, {"error": "only the user keeps or drops samples, on the page"})
            return h._reply(200, set_sample(m.group(1), body))
        m = re.match(r"^/__caretaker/proposals/([a-z0-9-]+)/more$", path)
        if m:
            if not _from_page(h):
                return h._reply(403, {"error": "the user asks for more, on the page"})
            return h._reply(200, more_takes(m.group(1)))
        m = re.match(r"^/__caretaker/proposals/([a-z0-9-]+)/(take|again)$", path)
        if m:
            if not _from_page(h):
                return h._reply(403, {"error": "only the user overrules Caretaker, on the page"})
            if m.group(2) == "take":
                return h._reply(200, take_anyway(m.group(1)))
            return h._reply(200, ask_again(m.group(1), body.get("note") or ""))
        m = re.match(r"^/__caretaker/proposals/([a-z0-9-]+)/(accept|reject|revise|review|rework)$", path)
        if m:
            pid, act = m.group(1), m.group(2)
            if act == "rework":
                return h._reply(200, rework_proposal(pid, body.get("note") or ""))
            if act in ("accept", "reject") and not _from_page(h):
                return h._reply(403, {"error": "only the user accepts or rejects, on the page"})
            if act == "accept":
                return h._reply(200, accept(pid))
            if act == "reject":
                return h._reply(200, reject(pid, body.get("reason") or ""))
            if act == "review":
                return h._reply(200, review_proposal(pid, body.get("verdict") or "", body.get("note") or ""))
            return h._reply(200, revise_proposal(pid, body))
        return h._reply(404, {"error": "unknown caretaker endpoint"})
    except ValueError as e:
        return h._reply(400, {"error": str(e)})
    except Exception as e:
        return h._reply(500, {"error": "%s: %s" % (type(e).__name__, e)})
