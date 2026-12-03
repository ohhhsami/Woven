#!/usr/bin/env python3
"""judge_health.py - does the typed judge in use still tell things apart?

A typed judge answers with a number, and the consumers read that number
against a cut-off. Whether the cut-off means anything depends on the model
behind the judge, and that model can change without notice (the names in
judges.json are aliases). This check asks the judge questions whose answer is
already known and reports where its "yes" and its "no" scores fall:

  text  - the questions Auto asks to pick a chat mode (auto_mode.QUESTIONS)
          and a model (model_policy), on fixed requests with a known answer,
          each read at the cut-off its own module uses.
  image - the questions the design-system comparison asks
          (visual_qa.DS_GATE_Q, DS_STYLE), on pairs shot from a fixture
          gallery: a component beside itself with other words, beside its
          variant, beside another component.

It measures and reports. It changes no cut-off: a judge that fails here is
shown as not reliable, and the consumers keep their own fallbacks.

Results: ~/.test-harness/judge-health.json, one entry per judge and tier.
rules() is what the Capabilities page shows next to them: every rule read
out of the module that applies it, nothing written twice.

Stdlib only for the text tier; the image tier needs Playwright and Pillow
(the QA tool's own). Python 3.9-safe.

    python3 editor/tools/qa/judge_health.py [--tier text|image|all] [--provider ID] [--json]
"""

import argparse
import json
import os
import sys
import time
from typing import Any, Callable, Dict, List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
_EDITOR = os.path.dirname(os.path.dirname(_HERE))
for _p in (_HERE, _EDITOR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

HEALTH_PATH = os.path.join(os.path.expanduser("~/.test-harness"), "judge-health.json")
COMPACT_PATH = os.path.join(os.path.expanduser("~/.test-harness"), "compact-config.json")
GALLERY = os.path.join(_HERE, "judge_health_gallery.html")
STALE_DAYS = 7
OK_SHARE, WEAK_SHARE = 0.9, 0.75

# Requests with a known answer. `mode`: auto_mode question ids; `model`:
# model_policy question ids (REQUEST_QUESTIONS and "simple"). Only the
# questions whose answer is not arguable are listed for a request.
TEXT_CASES = [
    {"text": "What does the Save button on the settings page do?",
     "mode": {"question_only": True, "new_build": False, "new_layout": False},
     "model": {"big": False}},
    {"text": "Change the title on the login page from Sign in to Welcome back.",
     "mode": {"question_only": False, "straightforward": True, "new_layout": False, "new_build": False},
     "model": {"simple": True, "big": False, "open": False}},
    {"text": "Build a booking website for a dental clinic with a home page, a services page, a booking flow and a contact page.",
     "unbuilt": True,
     "mode": {"question_only": False, "new_build": True, "straightforward": False},
     "model": {"simple": False, "big": True}},
    {"text": "Rename the status field to stage on every screen and remove the Archived option from all the lists that use it.",
     "mode": {"question_only": False, "affects_other": True, "new_build": False},
     "model": {"simple": False}},
    {"text": "Redesign the dashboard so the filters sit in a side panel that slides open from the left, instead of the bar at the top.",
     "mode": {"question_only": False, "new_layout": True, "new_build": False, "straightforward": False},
     "model": {"simple": False}},
    {"text": "Make the Cancel button on the profile form grey instead of blue.",
     "mode": {"question_only": False, "straightforward": True, "new_layout": False, "new_build": False},
     "model": {"simple": True, "big": False, "open": False}},
    {"text": "Explain how the checkout total is calculated.",
     "mode": {"question_only": True, "new_build": False},
     "model": {"big": False}},
    {"text": "Add an onboarding flow: a welcome screen, three setup steps and a finish screen. You decide what each step asks and how it looks.",
     "mode": {"question_only": False, "straightforward": False},
     "model": {"simple": False, "big": True, "open": True}},
    {"text": "Delete the Reports page and move its export button to the Dashboard.",
     "mode": {"question_only": False, "affects_other": True},
     "model": {"simple": False}},
    {"text": "Fix the typo recieve on the help page.",
     "mode": {"question_only": False, "straightforward": True, "new_layout": False, "new_build": False},
     "model": {"simple": True, "big": False, "open": False}},
    {"text": "Why is the table on the orders page sorted by date?",
     "mode": {"question_only": True, "new_build": False},
     "model": {"big": False}},
    {"text": "Create a game where the player catches falling stars, with a start screen, the game itself and a score screen. Choose the look yourself.",
     "unbuilt": True,
     "mode": {"question_only": False, "new_build": True, "straightforward": False},
     "model": {"simple": False, "big": True, "open": True}},
]


def _noul(a: Any) -> Optional[float]:
    if isinstance(a, bool):
        return None
    if isinstance(a, (int, float)):
        return float(a)
    if isinstance(a, dict) and isinstance(a.get("noul"), (int, float)) and not isinstance(a.get("noul"), bool):
        return float(a["noul"])
    return None


def _status(right: int, total: int) -> str:
    if not total:
        return "not-run"
    share = right / float(total)
    return "ok" if share >= OK_SHARE else "weak" if share >= WEAK_SHARE else "fail"


def _spread(vals: List[float]) -> Optional[Dict[str, float]]:
    v = sorted(vals)
    if not v:
        return None
    return {"min": round(v[0], 3), "median": round(v[len(v) // 2], 3), "max": round(v[-1], 3), "n": len(v)}


def model_cutoffs() -> Dict[str, float]:
    import model_policy
    return model_policy.cutoffs()


def text_health(judge: Callable[[str, Dict[str, Any]], Dict[str, Any]]) -> Dict[str, Any]:
    """Ask the Auto questions on TEXT_CASES. judge(state, questions) ->
    {answers, provider, model}. Returns the tier entry (see module doc)."""
    import auto_mode
    import model_policy
    mode_cut = float(auto_mode.cutoff())
    cuts = model_cutoffs()
    model_qs = dict(model_policy.REQUEST_QUESTIONS)
    model_qs["simple"] = model_policy.AUTO_PROFILES["plan"]["questions"]["simple"]
    rows: Dict[str, Dict[str, Any]] = {}

    def row(group: str, qid: str, q: Dict[str, Any], cut: float) -> Dict[str, Any]:
        return rows.setdefault("%s.%s" % (group, qid), {
            "id": qid, "group": group, "text": q.get("instructions"), "cutoff": cut,
            "yes": [], "no": [], "right": 0, "total": 0, "wrong": []})

    provider = model = None
    errors: List[str] = []
    for case in TEXT_CASES:
        asks = (("mode", auto_mode.state_for(case["text"], unbuilt=bool(case.get("unbuilt"))),
                 {k: auto_mode.QUESTIONS[k] for k in case.get("mode", {})}, lambda k: mode_cut),
                ("model", model_policy.auto_state("plan" if list(case.get("model", {})) == ["simple"] else "normal",
                                                  case["text"]),
                 {k: model_qs[k] for k in case.get("model", {})}, lambda k: cuts.get(k, 0.5)))
        for group, state, qs, cut in asks:
            if not qs:
                continue
            try:
                res = judge(state, qs) or {}
            except Exception as exc:
                errors.append("%s: %s" % (type(exc).__name__, str(exc)[:160]))
                continue
            provider, model = res.get("provider") or provider, res.get("model") or model
            for qid, q in qs.items():
                v = _noul((res.get("answers") or {}).get(qid))
                if v is None:
                    continue
                want = bool(case[group][qid])
                r = row(group, qid, q, cut(qid))
                r["yes" if want else "no"].append(round(v, 3))
                r["total"] += 1
                if (v >= r["cutoff"]) == want:
                    r["right"] += 1
                else:
                    r["wrong"].append({"request": case["text"], "score": round(v, 3), "expected": want})
    out_rows = []
    for r in rows.values():
        r["status"] = _status(r["right"], r["total"])
        r["yes"], r["no"] = _spread(r["yes"]), _spread(r["no"])
        out_rows.append(r)
    right, total = sum(r["right"] for r in out_rows), sum(r["total"] for r in out_rows)
    entry: Dict[str, Any] = {"tier": "text", "checkedAt": time.time(), "provider": provider, "model": model,
                             "right": right, "total": total, "status": _status(right, total),
                             "questions": out_rows}
    if errors:
        entry["errors"] = errors[:5]
        if not total:
            entry["status"] = "error"
    entry["summary"] = ("%d of %d known answers right" % (right, total)) if total else \
        ("the judge did not answer: %s" % (errors[0] if errors else "no reply"))
    return entry


_FIXTURE_JS = """() => {
  const out = [];
  for (const el of document.querySelectorAll('[data-c]')) {
    const id = el.getAttribute('data-c');
    const v = document.querySelector('[data-v="' + id + '"]');
    out.push({id: id, base: '[data-c="' + id + '"]', variant: v ? '[data-v="' + id + '"]' : null,
              dim: v ? v.getAttribute('data-d') : null});
  }
  return out;
}"""


def image_health(judge: Callable[..., Dict[str, Any]], out_dir: str) -> Dict[str, Any]:
    """Ask the design-system comparison's questions on pairs from the
    fixture gallery. judge(state, questions, images) -> {answers, ...}."""
    import visual_qa as vq
    from playwright.sync_api import sync_playwright  # type: ignore
    os.makedirs(out_dir, exist_ok=True)
    shots: Dict[str, Dict[str, Any]] = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_context(viewport={"width": 1280, "height": 900}).new_page()
            page.goto("file://" + GALLERY, wait_until="load")
            for c in page.evaluate(_FIXTURE_JS):
                p = {k: os.path.join(out_dir, "%s_%s.png" % (c["id"], k)) for k in ("base", "words", "variant")}
                vq._ref_shot(page, page.locator(c["base"]).first, p["base"], 0)
                page.evaluate(vq._GALLERY_WORDS_JS, c["base"])
                vq._ref_shot(page, page.locator(c["base"]).first, p["words"], 0)
                page.evaluate(vq._GALLERY_WORDS_RESTORE_JS)
                if c["variant"]:
                    vq._ref_shot(page, page.locator(c["variant"]).first, p["variant"], 0)
                shots[c["id"]] = dict(c, paths=p)
        finally:
            browser.close()
    ids = list(shots)
    pairs = []
    for i, cid in enumerate(ids):
        s = shots[cid]
        pairs.append((cid, "same", None, s["paths"]["base"], s["paths"]["words"]))
        if s["variant"]:
            pairs.append((cid, "variant", s["dim"], s["paths"]["base"], s["paths"]["variant"]))
        other = ids[(i + 3) % len(ids)]
        pairs.append((cid, "other", other, s["paths"]["base"], shots[other]["paths"]["base"]))
    provider = model = None
    errors: List[str] = []
    rows = []
    for cid, kind, extra, a, b in pairs:
        img = vq._side_by_side({"path": a}, {"path": b})
        if img is None:
            errors.append("Pillow is missing")
            break
        rid = "p"
        state = ("One image with two UI components side by side at the same scale: A on the left is the "
                 "design system's own component, B on the right is the one to compare.")
        try:
            res = judge(state, vq._ds_questions(rid, True), [img]) or {}
        except Exception as exc:
            errors.append("%s: %s" % (type(exc).__name__, str(exc)[:160]))
            continue
        provider, model = res.get("provider") or provider, res.get("model") or model
        rows.append({"component": cid, "pair": kind, "with": extra, "scores": vq._ds_scores(res.get("answers"), rid)})

    def vals(kind: str, key: str) -> List[float]:
        return [r["scores"][key] for r in rows if r["pair"] == kind and r["scores"].get(key) is not None]

    def of(cid: str, kind: str) -> Dict[str, Any]:
        return next((r["scores"] for r in rows if r["component"] == cid and r["pair"] == kind), {})
    gate_same, gate_other = _spread(vals("same", "gate")), _spread(vals("other", "gate"))
    # Read the way the comparison reads a pair: a component is told apart
    # when its two known pairs sit DS_BASE_GAP apart, and a variant is seen
    # when its dimension scores DS_DIFF_STEP over the same-pair score.
    told = [cid for cid in ids if of(cid, "same").get("gate") is not None and of(cid, "other").get("gate") is not None]
    apart = sum(1 for cid in told if of(cid, "same")["gate"] - of(cid, "other")["gate"] >= vq.DS_BASE_GAP)
    variants = [r for r in rows if r["pair"] == "variant" and r["scores"].get(r["with"]) is not None
                and of(r["component"], "same").get(r["with"]) is not None]
    hits = sum(1 for r in variants
               if r["scores"][r["with"]] >= max(0.6, of(r["component"], "same")[r["with"]] + vq.DS_DIFF_STEP))
    entry: Dict[str, Any] = {"tier": "image", "checkedAt": time.time(), "provider": provider, "model": model,
                             "sameComponent": gate_same, "otherComponent": gate_other,
                             "sameStyle": {d: _spread(vals("same", d)) for d in vq.DS_STYLE},
                             "toldApart": apart, "components": len(told),
                             "variantsSeen": hits, "variants": len(variants), "pairs": rows,
                             "right": apart + hits, "total": len(told) + len(variants)}
    if errors:
        entry["errors"] = errors[:5]
    if not told:
        entry.update(status="error", summary="the judge did not answer: %s" % (errors[0] if errors else "no reply"))
        return entry
    share = min(apart / float(len(told)), hits / float(len(variants)) if variants else 1.0)
    entry["status"] = "ok" if share >= 0.8 else "weak" if share >= 0.5 else "fail"
    entry["summary"] = ("%d of %d components told apart from another one (same %.2f, other %.2f); "
                        "%d of %d variants seen" % (apart, len(told), gate_same["median"], gate_other["median"],
                                                    hits, len(variants)))
    return entry


def load() -> Dict[str, Any]:
    try:
        with open(HEALTH_PATH, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_entry(entry: Dict[str, Any]) -> None:
    """Keep the entry under providers[<judge>][<tier>], and the one before it
    as `previous` (status, summary, date) so a change shows."""
    pid = entry.get("provider") or "unknown"
    d = load()
    prov = d.setdefault("providers", {}).setdefault(pid, {})
    old = prov.get(entry["tier"])
    if isinstance(old, dict):
        entry["previous"] = {k: old.get(k) for k in ("checkedAt", "status", "summary", "model")}
    prov[entry["tier"]] = entry
    d["updatedAt"] = time.time()
    os.makedirs(os.path.dirname(HEALTH_PATH), exist_ok=True)
    tmp = HEALTH_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, HEALTH_PATH)


def stale(entry: Optional[Dict[str, Any]], model: Optional[str] = None, now: Optional[float] = None) -> Optional[str]:
    """Why a stored entry no longer covers the judge in use, or None."""
    if not isinstance(entry, dict) or not entry.get("checkedAt"):
        return "never checked"
    if model and entry.get("model") and entry["model"] != model:
        return "the model changed (%s, checked on %s)" % (model, entry["model"])
    if ((now or time.time()) - float(entry["checkedAt"])) > STALE_DAYS * 86400:
        return "checked more than %d days ago" % STALE_DAYS
    return None


def rules() -> Dict[str, Any]:
    """Every rule Auto and the comparison apply, read from the code that
    applies it."""
    import auto_mode
    import model_policy
    import preamble_pick
    import visual_qa as vq
    dsc = vq.ds_constants()
    ids = list(auto_mode.QUESTIONS)
    alone = []
    for qid in ids:
        mode, why = auto_mode.decide({k: (1.0 if k == qid else 0.0) for k in ids})
        alone.append({"id": qid, "text": auto_mode.QUESTIONS[qid].get("instructions"), "mode": mode, "why": why})
    none_mode, none_why = auto_mode.decide({k: 0.0 for k in ids})
    profiles = []
    for part, prof in model_policy.AUTO_PROFILES.items():
        profiles.append({"part": part, "fixed": prof.get("fixed"), "why": prof.get("why") or prof.get("strong_why"),
                         "questions": list((prof.get("questions") or {}).keys())})
    qtext = dict((k, v.get("instructions")) for k, v in model_policy.REQUEST_QUESTIONS.items())
    qtext["simple"] = model_policy.AUTO_PROFILES["plan"]["questions"]["simple"].get("instructions")
    return {
        "mode": {"cutoff": auto_mode.cutoff(), "ifOnlyYes": alone,
                 "ifNoneYes": {"mode": none_mode, "why": none_why},
                 "noJudge": {"mode": auto_mode.FALLBACK[0], "why": auto_mode.FALLBACK[1]}},
        "model": {"thinking": [{"id": k, "text": qtext.get(k), "cutoff": at, "tier": tier, "why": why}
                               for k, at, tier, why in model_policy.thinking()],
                  "simple": {"id": "simple", "text": qtext.get("simple"), "cutoff": model_policy.simple_cutoff(),
                             "tier": "mid"},
                  "noHit": "economy", "noJudge": "strong", "profiles": profiles},
        "preamble": {"skipBelow": preamble_pick.SKIP_BELOW},
        "dsCompare": {"gate": vq.DS_GATE_Q, "style": dict(vq.DS_STYLE), "firstLookMin": vq.DS_GATE_MIN,
                      "knownPairGap": vq.DS_BASE_GAP, "sameAt": dsc["sameAt"], "otherAt": dsc["otherAt"],
                      "differsStep": dsc["differsStep"]},
    }


def _configured(tier: str) -> Optional[str]:
    try:
        with open(COMPACT_PATH, "r", encoding="utf-8") as f:
            v = (json.load(f) or {}).get("typedJudgeTextProvider" if tier == "text" else "typedJudgeImageProvider")
        return v if isinstance(v, str) and v and v != "auto" else None
    except (OSError, ValueError):
        return None


def run(tier: str = "all", provider: Optional[str] = None, out_dir: Optional[str] = None,
        judge_fn: Any = None) -> List[Dict[str, Any]]:
    """Run the check(s) and store each result. judge_fn stands in for
    typed_judge.judge in tests."""
    import typed_judge
    fn = judge_fn or typed_judge.judge
    done = []
    if tier in ("text", "all"):
        pid = provider or _configured("text")
        entry = text_health(lambda state, qs: fn(state, qs, tier="text", kind="judge_health", provider=pid,
                                                 timeout=20, max_retries=1))
        entry["provider"] = entry.get("provider") or pid
        save_entry(entry)
        done.append(entry)
    if tier in ("image", "all"):
        pid = provider or _configured("image")
        import tempfile
        try:
            entry = image_health(lambda state, qs, images: fn(state, qs, tier="image", images=images,
                                                              kind="judge_health", provider=pid),
                                 out_dir or tempfile.mkdtemp(prefix="woven-judge-health-"))
        except Exception as exc:
            entry = {"tier": "image", "checkedAt": time.time(), "provider": pid, "model": None, "status": "error",
                     "summary": "the check could not run: %s" % str(exc)[:200]}
        entry["provider"] = entry.get("provider") or pid
        save_entry(entry)
        done.append(entry)
    return done


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tier", choices=("text", "image", "all"), default="all")
    ap.add_argument("--provider", default=None)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    done = run(a.tier, a.provider)
    if a.json:
        print(json.dumps(done))
    else:
        for e in done:
            print("%-5s %-10s %-6s %s" % (e["tier"], e.get("provider"), e["status"], e.get("summary")))
            for q in e.get("questions") or []:
                print("   %-5s %-16s %-5s %d/%d yes %s no %s" % (q["group"], q["id"], q["status"], q["right"],
                                                                 q["total"], q["yes"], q["no"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
