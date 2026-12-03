"""Calibration of the typed judges' cut-offs, reviewed and approved by a person.

docs/features/judge-calibration.md. A typed judge answers with a score from
0 to 1 and each consumer reads that score against a cut-off. Judge health
(tools/qa/judge_health.py) checks the judge still answers known cases right;
this module tunes the cut-offs to the decisions the person marks.

Four groups, each with the cut-offs it owns:

  mode        Auto chat mode: the yes cut-off (auto_mode.THRESHOLD).
  model       Auto model: open, impact, big (model_policy.THINKING) and the
              Plan / Triage `simple` cut-off (model_policy.SIMPLE_AT).
  ds_check    The design-system check (ds_lint --jev, kinds ds_origin and
              ds_component): per judge, the confidence at which a verdict is
              acted on (high) and under which it goes to the agent (low).
  ds_compare  The design-system comparison (visual_qa.ds_pair_outcome):
              otherAt, sameAt, differsStep.

The decisions come from what Woven already keeps: the typed-judge answer log
(~/.test-harness/typed-judge-shadow.jsonl, kinds auto_mode, model_tier,
ds_origin, ds_component) and the saved Visual QA reports (compared pairs).
A mark copies the decision with its scores into the store, so a log that
rotates or a report that is pruned loses nothing already marked.

A proposal replays every marked decision with the cut-offs in use and with
each candidate on a coarse grid, and keeps the candidate that is right most
often (a wrong call costs two, an unsure one nothing), nearest the values in
use on a tie. Nothing changes until the person approves it; each approval
keeps the values it replaced, so Undo puts them back. trustPass is never
set here (only tools/qa/jev_calibrate.py writes it).

Store: ~/.test-harness/judge-calibration.json
  {"examples": {id: {group, ..., right, markedAt}},
   "approved": {group: {key: value}},
   "history":  [{at, group, action, values, previous, basis, undone?}]}

Stdlib only, Python 3.9-safe.
"""

import json
import os
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_QA = os.path.join(_HERE, "tools", "qa")
STORE_PATH = os.path.join(os.path.expanduser("~/.test-harness"), "judge-calibration.json")

GROUPS = ("mode", "model", "ds_check", "ds_compare")
GROUP_LABELS = {"mode": "Chat mode (Auto)", "model": "Model (Auto)",
                "ds_check": "Design-system check", "ds_compare": "Design-system compare"}
MIN_LABELS = 10          # marked decisions a group needs before a proposal
WRONG_COST = 2           # a wrong call counts this much against a right one
UNLABELLED_SHOWN = 40    # newest unmarked decisions listed per group
CHANGES_SHOWN = 40
HISTORY_KEEP = 60

MODE_OPTIONS = ["normal", "plan", "triage"]
TIER_OPTIONS = ["economy", "mid", "strong"]
COMPARE_OPTIONS = ["copy", "variant", "other"]
ORIGIN_OPTIONS = ["ds-copy", "new-ui", "layout"]
LOG_KINDS = {"mode": ("auto_mode",), "model": ("model_tier",), "ds_check": ("ds_origin", "ds_component")}

_GRID_CUT = [round(0.30 + 0.05 * i, 2) for i in range(9)]           # 0.30 .. 0.70
_GRID_MODEL = [round(0.30 + 0.05 * i, 2) for i in range(11)]        # 0.30 .. 0.80
_GRID_OTHER = [round(0.10 + 0.05 * i, 2) for i in range(8)]         # 0.10 .. 0.45
_GRID_SAME = [round(0.45 + 0.05 * i, 2) for i in range(9)]          # 0.45 .. 0.85
_GRID_DIFF = [round(0.20 + 0.05 * i, 2) for i in range(9)]          # 0.20 .. 0.60

_CACHE = {"path": None, "mtime": None, "data": {}}  # type: Dict[str, Any]


def _qa_module(name):
    # type: (str) -> Any
    if _QA not in sys.path:
        sys.path.insert(0, _QA)
    if _HERE not in sys.path:
        sys.path.insert(0, _HERE)
    import importlib
    return importlib.import_module(name)


# ── The store ──────────────────────────────────────────────────────────────

def load(path=None):
    # type: (Optional[str]) -> Dict[str, Any]
    """The store, cached on its modification time (the live classifiers read
    it on every decision)."""
    path = path or STORE_PATH
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return {}
    if _CACHE["path"] == path and _CACHE["mtime"] == mtime:
        return _CACHE["data"]
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    _CACHE.update(path=path, mtime=mtime, data=data)
    return data


def _save(data, path=None):
    # type: (Dict[str, Any], Optional[str]) -> None
    path = path or STORE_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)
    _CACHE.update(path=None, mtime=None, data={})


def _num(v):
    # type: (Any) -> Optional[float]
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def value(group, key, default):
    # type: (str, str, float) -> float
    """The approved value of one cut-off, else `default` (the shipped one)."""
    v = _num(((load().get("approved") or {}).get(group) or {}).get(key))
    return default if v is None else v


def band(provider, kind):
    # type: (str, str) -> Optional[Dict[str, float]]
    """The approved {low, high} of the design-system check for one judge, or
    None. Only kind ds_role (what ds_origin and ds_component are read with)."""
    if kind != "ds_role" or not provider:
        return None
    appr = (load().get("approved") or {}).get("ds_check") or {}
    out = {}
    for k in ("low", "high"):
        v = _num(appr.get("%s.%s" % (provider, k)))
        if v is not None:
            out[k] = v
    return out or None


# ── Cut-offs per group ─────────────────────────────────────────────────────

def _providers_seen(examples, rows):
    # type: (List[Dict[str, Any]], List[Dict[str, Any]]) -> List[str]
    seen = []  # type: List[str]
    for r in list(examples) + list(rows):
        p = r.get("provider")
        if p and p not in seen:
            seen.append(p)
    return seen


def shipped(group, providers=None):
    # type: (str, Optional[List[str]]) -> Dict[str, float]
    """The cut-offs the code ships with, before any approval."""
    if group == "mode":
        import auto_mode
        return {"cutoff": float(auto_mode.THRESHOLD)}
    if group == "model":
        import model_policy
        out = dict((k, float(at)) for k, at, _t, _w in model_policy.THINKING)
        out["simple"] = float(model_policy.SIMPLE_AT)
        return out
    if group == "ds_compare":
        vq = _qa_module("visual_qa")
        return {"otherAt": float(vq.DS_OTHER_AT), "sameAt": float(vq.DS_SAME_AT),
                "differsStep": float(vq.DS_DIFF_STEP)}
    if group == "ds_check":
        import typed_judge
        out = {}
        for p in providers or []:
            t = typed_judge.thresholds("ds_role", p, calibrated=False)
            out["%s.high" % p] = float(t["high"])
            out["%s.low" % p] = float(t["low"])
        return out
    raise ValueError("unknown group %s" % group)


def current(group, providers=None):
    # type: (str, Optional[List[str]]) -> Dict[str, float]
    """The cut-offs in use: the shipped ones with the approved ones over them."""
    out = shipped(group, providers)
    appr = (load().get("approved") or {}).get(group) or {}
    for k, v in appr.items():
        if _num(v) is not None and (k in out or group == "ds_check"):
            out[k] = float(v)
    return out


def key_labels(group, values):
    # type: (str, Dict[str, float]) -> List[Dict[str, str]]
    """What each cut-off does, in the order the page shows them."""
    if group == "mode":
        return [{"key": "cutoff", "label": "A yes is a score of at least"}]
    if group == "model":
        return [{"key": "open", "label": "Open (the solution is not written down): strong model at"},
                {"key": "impact", "label": "Impact (its effect must be worked out): strong model at"},
                {"key": "big", "label": "Big (a whole new page or flow): mid model at"},
                {"key": "simple", "label": "Plan and Triage, one small change: mid model at"}]
    if group == "ds_compare":
        return [{"key": "otherAt", "label": "Not this component: at or under this share of the way"},
                {"key": "sameAt", "label": "Same component: at or over this share of the way"},
                {"key": "differsStep", "label": "A style differs: over the same-pair score by"}]
    out = []
    for k in sorted(values):
        p, _, which = k.rpartition(".")
        out.append({"key": k, "label": "%s: %s" % (p, "acted on at confidence" if which == "high"
                                                  else "sent to the agent under")})
    return out


# ── Decisions ──────────────────────────────────────────────────────────────

def _read_log_kinds(kinds, paths=None):
    # type: (Tuple[str, ...], Optional[List[str]]) -> List[Dict[str, Any]]
    import typed_judge
    needles = ['"kind": "%s"' % k for k in kinds]
    rows = []  # type: List[Dict[str, Any]]
    for path in paths or [typed_judge.SHADOW_LOG_PATH + ".1", typed_judge.SHADOW_LOG_PATH]:
        try:
            with open(path, encoding="utf-8") as f:
                for raw in f:
                    if not any(n in raw for n in needles):
                        continue
                    try:
                        row = json.loads(raw)
                    except ValueError:
                        continue
                    if isinstance(row, dict) and row.get("kind") in kinds and row.get("id"):
                        rows.append(row)
        except OSError:
            continue
    return rows


def _clip(text, n):
    # type: (Any, int) -> str
    t = " ".join(str(text or "").split())
    return t if len(t) <= n else t[:n - 3].rstrip() + "..."


def _from_log(group, row):
    # type: (str, Dict[str, Any]) -> Optional[Dict[str, Any]]
    base = {"id": row["id"], "group": group, "ts": row.get("ts"), "provider": row.get("provider"),
            "project": row.get("project")}
    if group == "mode":
        if not isinstance(row.get("scores"), dict):
            return None
        return dict(base, what=_clip(row.get("subject"), 240), detail=row.get("subject"),
                    said=row.get("answer"), scores=row["scores"], prevMode=row.get("prevMode"),
                    options=list(MODE_OPTIONS),
                    context="Last turn ran in %s" % (row.get("prevMode") or "no mode yet"))
    if group == "model":
        if not isinstance(row.get("scores"), dict):
            return None
        import model_policy
        part = row.get("part") or "normal"
        qs = (model_policy.AUTO_PROFILES.get(part) or {}).get("questions") or {}
        return dict(base, what=_clip(row.get("subject"), 240), detail=row.get("subject"),
                    said=row.get("answer"), scores=row["scores"], part=part,
                    options=(list(TIER_OPTIONS) if "open" in qs else ["mid", "strong"]),
                    context="Settings row: %s" % part)
    if group == "ds_check":
        probs = row.get("probabilities") if isinstance(row.get("probabilities"), dict) else {}
        if row.get("kind") == "ds_origin":   # one fixed order, so each answer sits in the same place
            opts = ORIGIN_OPTIONS + sorted(k for k in probs if k not in ORIGIN_OPTIONS)
        else:
            opts = sorted(k for k in probs if k != "none-of-these") + ["none-of-these"]
        where = " ".join(x for x in (row.get("page"), row.get("source")) if x)
        q = ("Is this element a copy of a design-system component, new UI, or only layout?"
             if row.get("kind") == "ds_origin" else "Which design-system component is this element?")
        return dict(base, what=_clip(where, 240), detail=row.get("context"), said=row.get("answer"),
                    confidence=_num(row.get("confidence")), probabilities=probs, kind=row.get("kind"),
                    options=opts, context=q)
    return None


def _compare_rows(root=None):
    # type: (Optional[str]) -> List[Dict[str, Any]]
    """Every compared pair in the saved Visual QA reports, newest first."""
    import visual_report
    root = root or visual_report.REPORTS_DIR
    out = []  # type: List[Dict[str, Any]]
    try:
        ids = sorted((d for d in os.listdir(root) if visual_report.ID_RE.match(d)), reverse=True)
    except OSError:
        return out
    for rid in ids:
        data = visual_report.load(rid, root)
        block = (data or {}).get("typedChecks") or {}
        calls = dict((c.get("n"), c) for c in block.get("calls") or [] if isinstance(c, dict))
        for r in block.get("checks") or []:
            known = r.get("known") if isinstance(r, dict) else None
            if (not isinstance(r, dict) or r.get("role") != "compare" or r.get("status") != "answered"
                    or not isinstance(known, dict) or not known.get("same") or not known.get("other")):
                continue
            scores = dict(r.get("dims") or {}, gate=r.get("gate"))
            images = [{"report": rid, "file": im.get("file"), "label": im.get("label")}
                      for im in (calls.get(r.get("call")) or {}).get("images") or [] if im.get("file")]
            out.append({"id": "%s:%s" % (rid, r.get("id")), "group": "ds_compare",
                        "ts": (data or {}).get("created"), "provider": block.get("provider"),
                        "project": (data or {}).get("project"),
                        "what": _clip("%s beside %s" % (r.get("selector") or "an element", r.get("x") or ""), 240),
                        "detail": None, "said": r.get("outcome"), "scores": scores,
                        "known": {"same": known.get("same"), "other": known.get("other")},
                        "images": images, "options": list(COMPARE_OPTIONS),
                        "context": "Is the element (B) a copy of the component (A), a variant of it, "
                                   "or another component?"})
    return out


def _live(group):
    # type: (str) -> List[Dict[str, Any]]
    """The group's decisions as Woven logged them, newest first, one per
    distinct case (the same request or element asked again keeps the newest)."""
    if group == "ds_compare":
        return _compare_rows()
    rows = [d for d in (_from_log(group, r) for r in _read_log_kinds(LOG_KINDS[group])) if d]
    rows.sort(key=lambda d: d.get("ts") or "", reverse=True)
    seen, out = set(), []
    for d in rows:
        sig = (d.get("project"), d.get("what"), d.get("prevMode"), d.get("part"), d.get("kind"))
        if sig in seen:
            continue
        seen.add(sig)
        out.append(d)
    return out


def _cli_labels(group):
    # type: (str) -> Dict[str, Any]
    """Labels given with jev_calibrate.py --label for the DS check's log rows."""
    if group != "ds_check":
        return {}
    try:
        import typed_judge
        return typed_judge.load_labels()
    except Exception:
        return {}


def examples(group, data=None):
    # type: (str, Optional[Dict[str, Any]]) -> List[Dict[str, Any]]
    data = data if data is not None else load()
    return [dict(e, id=k) for k, e in (data.get("examples") or {}).items()
            if isinstance(e, dict) and e.get("group") == group and e.get("right") is not None]


def decisions(group):
    # type: (str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]
    """(marked, unmarked): every marked decision, and the newest unmarked ones."""
    marked = examples(group)
    have = set(e["id"] for e in marked)
    labels = _cli_labels(group)
    live = _live(group)
    for d in live:
        if d["id"] not in have and d["id"] in labels and labels[d["id"]] in d.get("options", []):
            marked.append(dict(d, right=labels[d["id"]], markedWith="jev_calibrate"))
            have.add(d["id"])
    unmarked = [d for d in live if d["id"] not in have]
    marked.sort(key=lambda d: d.get("markedAt") or d.get("ts") or "", reverse=True)
    return marked, unmarked


def mark(group, did, right):
    # type: (str, str, Any) -> Dict[str, Any]
    """Record the right answer for one decision (right None clears it).
    Raises ValueError for an unknown group, decision or answer."""
    if group not in GROUPS:
        raise ValueError("group is one of %s" % ", ".join(GROUPS))
    data = dict(load())
    ex = dict(data.get("examples") or {})
    if right is None:
        ex.pop(did, None)
        data["examples"] = ex
        _save(data)
        if group == "ds_check":
            _drop_cli_label(did)
        return {"id": did, "right": None}
    found = ex.get(did) if (ex.get(did) or {}).get("group") == group else None
    if found is None:
        found = next((d for d in _live(group) if d["id"] == did), None)
    if found is None:
        raise ValueError("no such decision in %s" % group)
    if right not in (found.get("options") or []):
        raise ValueError("the answer is one of %s" % ", ".join(found.get("options") or []))
    snap = dict((k, v) for k, v in found.items() if k not in ("id", "markedWith"))
    snap.update(right=right, markedAt=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    ex[did] = snap
    data["examples"] = ex
    _save(data)
    if group == "ds_check":
        try:
            import typed_judge
            typed_judge.save_labels({did: right})
        except Exception:
            pass
    return dict(snap, id=did)


def _drop_cli_label(did):
    # type: (str) -> None
    try:
        import typed_judge
        labels = typed_judge.load_labels()
        if did in labels:
            labels.pop(did)
            tmp = typed_judge.LABELS_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(labels, f, indent=1, sort_keys=True)
            os.replace(tmp, typed_judge.LABELS_PATH)
    except Exception:
        pass


# ── Replay ─────────────────────────────────────────────────────────────────

def outcome(group, d, values):
    # type: (str, Dict[str, Any], Dict[str, float]) -> Optional[str]
    """What the decision would be with `values`; None = not decided (sent to
    the agent, or the judge cannot tell)."""
    if group == "mode":
        import auto_mode
        scores = dict((k, v) for k, v in (d.get("scores") or {}).items() if _num(v) is not None)
        return auto_mode.decide(scores, d.get("prevMode"), cut=values["cutoff"])[0]
    if group == "model":
        import model_policy
        scores = dict((k, float(v)) for k, v in (d.get("scores") or {}).items() if _num(v) is not None)
        return model_policy.tier_from_scores(d.get("part") or "normal", scores, cuts=values)[0]
    if group == "ds_compare":
        vq = _qa_module("visual_qa")
        known = d.get("known") or {}
        o = vq.ds_pair_outcome(d.get("scores") or {}, known.get("same"), known.get("other"), consts=values)
        return o["outcome"] if o["outcome"] in COMPARE_OPTIONS else None
    if group == "ds_check":
        high = values.get("%s.high" % (d.get("provider") or ""))
        conf = _num(d.get("confidence"))
        if high is None or conf is None or conf < high:
            return None
        return d.get("said")
    raise ValueError("unknown group %s" % group)


def tally(group, marked, values):
    # type: (str, List[Dict[str, Any]], Dict[str, float]) -> Dict[str, int]
    t = {"right": 0, "wrong": 0, "unsure": 0}
    for d in marked:
        o = outcome(group, d, values)
        t["unsure" if o is None else "right" if o == d["right"] else "wrong"] += 1
    return t


def _score(t):
    # type: (Dict[str, int]) -> int
    return t["right"] - WRONG_COST * t["wrong"]


def _distance(a, b):
    # type: (Dict[str, float], Dict[str, float]) -> float
    return sum(abs(a.get(k, 0.0) - b.get(k, 0.0)) for k in set(a) | set(b))


def _best(group, marked, cur, candidates):
    # type: (str, List[Dict[str, Any]], Dict[str, float], List[Dict[str, float]]) -> Dict[str, float]
    best, key = dict(cur), (_score(tally(group, marked, cur)), 0.0)
    for c in candidates:
        cand = dict(cur, **c)
        k = (_score(tally(group, marked, cand)), -_distance(cand, cur))
        if k > key:
            best, key = cand, k
    return best


def _fit(group, marked, cur):
    # type: (str, List[Dict[str, Any]], Dict[str, float]) -> Dict[str, float]
    if group == "mode":
        return _best(group, marked, cur, [{"cutoff": c} for c in _GRID_CUT])
    if group == "model":
        import model_policy
        thinking = [d for d in marked if "open" in ((model_policy.AUTO_PROFILES.get(d.get("part") or "normal")
                                                     or {}).get("questions") or {"open": 1})]
        simple = [d for d in marked if d not in thinking]
        g = _GRID_MODEL
        out = _best(group, thinking, cur, [{"open": a, "impact": b, "big": c} for a in g for b in g for c in g])
        return _best(group, simple, out, [{"simple": s} for s in g])
    if group == "ds_compare":
        return _best(group, marked, cur, [{"otherAt": o, "sameAt": s, "differsStep": d}
                                          for o in _GRID_OTHER for s in _GRID_SAME for d in _GRID_DIFF
                                          if o < s])
    if group == "ds_check":
        # Per judge, the lowest floor whose acted-on verdicts reach the
        # precision jev_calibrate.py asks of ds_role; none = keep it.
        jc = _qa_module("jev_calibrate")
        target = jc.DEFAULT_TARGETS.get("ds_role", 0.95)
        out = dict(cur)
        for p in sorted(set(d.get("provider") for d in marked if d.get("provider"))):
            mine = [d for d in marked if d.get("provider") == p]
            for floor in jc._GRID:
                acted = [d for d in mine if (_num(d.get("confidence")) or 0.0) >= floor]
                if acted and sum(1 for d in acted if d.get("said") == d["right"]) / float(len(acted)) >= target:
                    out["%s.high" % p] = floor
                    out["%s.low" % p] = round(max(0.3, floor - 0.2), 2)
                    break
        return out
    raise ValueError("unknown group %s" % group)


def proposal(group):
    # type: (str) -> Dict[str, Any]
    """The review of one group: the marked and unmarked decisions, the
    cut-offs in use, a proposal (or why there is none), before and after on
    the marked decisions, and the decisions the proposal would change."""
    if group not in GROUPS:
        raise ValueError("group is one of %s" % ", ".join(GROUPS))
    marked, unmarked = decisions(group)
    providers = _providers_seen(marked, unmarked) if group == "ds_check" else None
    cur = current(group, providers)
    out = {"group": group, "label": GROUP_LABELS[group], "minLabels": MIN_LABELS,
           "shipped": shipped(group, providers), "current": cur, "keys": key_labels(group, cur),
           "labelled": len(marked), "proposed": None, "reason": None,
           "before": tally(group, marked, cur), "after": None, "changes": [], "changedUnmarked": 0,
           "approvedAt": None}
    for h in reversed(load().get("history") or []):
        if h.get("group") == group and h.get("action") == "approve" and not h.get("undone"):
            out["approvedAt"] = h.get("at")
            break
    for d in marked:
        d["now"] = outcome(group, d, cur)
    for d in unmarked:
        d["now"] = outcome(group, d, cur)
    out["marked"] = marked
    out["unmarked"] = unmarked[:UNLABELLED_SHOWN]
    out["unmarkedTotal"] = len(unmarked)
    if len(marked) < MIN_LABELS:
        out["reason"] = "Mark %d more decision%s to get a proposal (%d of %d)." % (
            MIN_LABELS - len(marked), "" if MIN_LABELS - len(marked) == 1 else "s", len(marked), MIN_LABELS)
        return out
    prop = _fit(group, marked, cur)
    after = tally(group, marked, prop)
    # The DS check fits a precision floor (jev_calibrate.py), not the score.
    worse = group != "ds_check" and _score(after) <= _score(out["before"])
    if _distance(prop, cur) < 1e-9 or worse:
        out["reason"] = "The cut-offs in use already get the most of your marked decisions right."
        return out
    out.update(proposed=prop, after=after)
    for d in marked + unmarked:
        a = outcome(group, d, prop)
        if a == d["now"]:
            continue
        if "right" not in d:
            out["changedUnmarked"] += 1
            continue
        if len(out["changes"]) < CHANGES_SHOWN:
            out["changes"].append({"id": d["id"], "what": d.get("what"), "right": d.get("right"),
                                   "before": d["now"], "after": a})
    return out


def overview():
    # type: () -> Dict[str, Any]
    """One line per group for the Capabilities page."""
    out = []
    for g in GROUPS:
        try:
            p = proposal(g)
            out.append({"group": g, "label": p["label"], "labelled": p["labelled"],
                        "unmarked": p["unmarkedTotal"], "minLabels": MIN_LABELS,
                        "current": p["current"], "shipped": p["shipped"], "keys": p["keys"],
                        "proposal": p["proposed"] is not None, "reason": p["reason"],
                        "before": p["before"], "approvedAt": p["approvedAt"]})
        except Exception as e:
            out.append({"group": g, "label": GROUP_LABELS[g], "error": "%s: %s" % (type(e).__name__, e)})
    return {"groups": out, "history": list(reversed(load().get("history") or []))[:20]}


# ── Approve and undo ───────────────────────────────────────────────────────

def _set_approved(data, group, values, shipped_values):
    # type: (Dict[str, Any], str, Dict[str, float], Dict[str, float]) -> None
    appr = dict(data.get("approved") or {})
    own = dict((k, v) for k, v in values.items() if abs(v - shipped_values.get(k, -1.0)) > 1e-9)
    if own:
        appr[group] = own
    else:
        appr.pop(group, None)
    data["approved"] = appr


def approve(group, values):
    # type: (str, Dict[str, Any]) -> Dict[str, Any]
    """Put the reviewed proposal in use. `values` must be the proposal the
    person saw; a proposal that changed since (a new mark) is refused."""
    p = proposal(group)
    prop = p["proposed"]
    if not prop:
        raise ValueError(p["reason"] or "there is no proposal to approve")
    sent = dict((k, _num(v)) for k, v in (values or {}).items())
    if set(sent) != set(prop) or any(sent[k] is None or abs(sent[k] - prop[k]) > 1e-9 for k in prop):
        raise ValueError("the proposal changed since you reviewed it: review it again")
    data = dict(load())
    _set_approved(data, group, prop, p["shipped"])
    hist = list(data.get("history") or [])
    hist.append({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "group": group,
                 "action": "approve", "values": prop, "previous": p["current"],
                 "basis": {"labelled": p["labelled"], "before": p["before"], "after": p["after"]}})
    data["history"] = hist[-HISTORY_KEEP:]
    _save(data)
    return proposal(group)


def undo(group):
    # type: (str) -> Dict[str, Any]
    """Put back the values the latest approval in use replaced."""
    data = dict(load())
    hist = [dict(h) for h in data.get("history") or []]
    idx = next((i for i in range(len(hist) - 1, -1, -1) if hist[i].get("group") == group
                and hist[i].get("action") == "approve" and not hist[i].get("undone")), None)
    if idx is None:
        raise ValueError("nothing to undo in %s" % GROUP_LABELS.get(group, group))
    prev = dict((k, float(v)) for k, v in (hist[idx].get("previous") or {}).items() if _num(v) is not None)
    marked, unmarked = decisions(group)
    providers = _providers_seen(marked, unmarked) if group == "ds_check" else None
    now = current(group, providers)
    _set_approved(data, group, prev, shipped(group, providers))
    hist[idx]["undone"] = True
    hist.append({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "group": group,
                 "action": "undo", "values": prev, "previous": now})
    data["history"] = hist[-HISTORY_KEEP:]
    _save(data)
    return proposal(group)
