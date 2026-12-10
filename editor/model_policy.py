"""model_policy.py - which model each part of Woven runs on.

Settings > Context and cost has one row per part (a kind of thread, a check
subagent, a background job). A row is one of these tiers:

  default  the thread's own model: the one the user picked for agents, or
           for a subagent the model of the thread that dispatched it
  mid      a thread only: the runtime's mid model (else the thread's own)
  economy  the runtime's economy preset (Settings > economy model)
  auto     a thread only: when the thread starts, the typed judge reads the
           work (the request, or a plan's build brief) and picks strong (the
           thread's own model), mid (the runtime's mid model) or economy from
           how much thinking the work needs: none is economy

Every tier is per runtime (Claude, Codex, OpenCode, Gemini): the row picks
the tier, and the thread's runtime says which model that tier is.

The pick is made ONCE, when the thread or run starts. Switching model inside
a running thread throws its prompt cache away, so a mode switch later in the
thread keeps the model the thread started on. A model the user pinned in the
composer for that chat is never replaced.

Stdlib only, Python 3.9-safe.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

DEFAULT, MID, ECONOMY, AUTO = "default", "mid", "economy", "auto"

# One row per part, in the order Settings shows them. `kind`:
#   thread   a thread or run the daemon starts: default / economy / auto
#   surface  where a chat starts: default means "follow the mode rows"
#   agent    a subagent dispatched from a thread (its model is fixed when the
#            thread starts, so no auto): default / economy
#   helper   a short daemon-side job: default / economy
PARTS: List[Dict[str, Any]] = [
    {"id": "normal", "group": "Threads", "label": "Normal", "kind": "thread", "default": DEFAULT},
    {"id": "plan", "group": "Threads", "label": "Plan", "kind": "thread", "default": DEFAULT},
    {"id": "triage", "group": "Threads", "label": "Triage", "kind": "thread", "default": DEFAULT},
    {"id": "split", "group": "Threads", "label": "Running a plan", "kind": "thread", "default": DEFAULT},
    {"id": "check", "group": "Threads", "label": "Plan check", "kind": "thread", "default": DEFAULT},
    {"id": "preview", "group": "Started from", "label": "Preview", "kind": "surface", "default": DEFAULT},
    {"id": "canvas", "group": "Started from", "label": "Canvas", "kind": "surface", "default": DEFAULT},
    {"id": "visual-qa", "group": "Checks", "label": "Visual QA", "kind": "agent", "agents": ["visual-qa"], "default": ECONOMY},
    {"id": "ds-compare", "group": "Checks", "label": "DS compare", "kind": "agent", "agents": ["ds-compare"], "default": ECONOMY},
    {"id": "visual-verifier", "group": "Checks", "label": "Visual verifier", "kind": "agent", "agents": ["visual-verifier"], "default": DEFAULT},
    {"id": "ds-guardian", "group": "Checks", "label": "DS guardian", "kind": "agent", "agents": ["ds-guardian"], "default": DEFAULT},
    {"id": "lenses", "group": "Checks", "label": "Quality reviewers",
     "kind": "agent", "agents": ["craft-lens", "aesthetic-lens", "concept-lens", "experience-reviewer"], "default": DEFAULT},
    {"id": "nodes", "group": "Other", "label": "Canvas nodes", "kind": "thread", "default": DEFAULT},
    {"id": "caretaker", "group": "Other", "label": "Caretaker", "kind": "thread", "default": DEFAULT},
    {"id": "personas", "group": "Other", "label": "Persona tests", "kind": "helper", "default": ECONOMY},
    # Keeps its own settings key (read by contract_writer.py; an orchestrator
    # card can override it): "fast" is Economy, "inherit" the orchestrator's
    # model, anything else an exact model the row shows by name. The summary
    # model has its own row on the Context tab.
    {"id": "writer", "group": "Other", "label": "Contract and brief writer", "kind": "helper", "default": ECONOMY, "configKey": "contractWriterModel"},
]
_BY_ID = {p["id"]: p for p in PARTS}
_ALLOWED = {"thread": (DEFAULT, MID, ECONOMY, AUTO), "surface": (DEFAULT, MID, ECONOMY, AUTO),
            "agent": (DEFAULT, ECONOMY), "helper": (DEFAULT, ECONOMY)}
MODE_PARTS = ("normal", "plan", "triage")
SURFACES = ("preview", "canvas")

# The mid tier per runtime, used only by Auto. Empty = not set: a mid pick
# then runs on the thread's own model.
MID_DEFAULTS = {"claude": "claude-sonnet-5-5", "codex": "", "opencode": "", "gemini": "flash"}


def allowed(part_id: str) -> tuple:
    p = _BY_ID.get(part_id)
    return _ALLOWED[p["kind"]] if p else ()


def validate_policy(value: Any) -> Dict[str, str]:
    """A {part: tier} patch, or ValueError."""
    if not isinstance(value, dict):
        raise ValueError("modelPolicy must be an object of part: tier")
    for k, v in value.items():
        if _BY_ID.get(k, {}).get("configKey"):
            raise ValueError("modelPolicy: %r is saved as %s" % (k, _BY_ID[k]["configKey"]))
        if v not in allowed(k):
            raise ValueError("modelPolicy: %r cannot be %r" % (k, v))
    return dict(value)


def validate_mid(value: Any, valid_model: Callable[[Any], bool], runtimes: Iterable[str]) -> Dict[str, str]:
    """A {runtime: model id or ""} patch, or ValueError."""
    runtimes = set(runtimes)
    if not isinstance(value, dict) or any(k not in runtimes or not (v == "" or valid_model(v)) for k, v in value.items()):
        raise ValueError("midModels must map runtimes to exact model IDs (or \"\" for not set)")
    return dict(value)


def policy(cfg: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """Every part's tier: the saved row, else the part's default."""
    cfg = cfg or {}
    saved = cfg.get("modelPolicy") or {}
    out = {}
    for p in PARTS:
        if p.get("configKey"):
            v = cfg.get(p["configKey"])
            out[p["id"]] = ECONOMY if v in (None, "", "fast") else DEFAULT if v == "inherit" else v
        else:
            out[p["id"]] = saved.get(p["id"]) if saved.get(p["id"]) in _ALLOWED[p["kind"]] else p["default"]
    return out


def parts_for_ui() -> List[Dict[str, Any]]:
    return [dict(p, choices=list(_ALLOWED[p["kind"]])) for p in PARTS]


def thread_chain(kind: str = "chat", mode: Optional[str] = None, surface: Optional[str] = None) -> List[str]:
    """The rows that decide a thread's tier, most specific first: a split or
    plan-check thread, a node run and the Caretaker have their own row; a chat
    reads where it started (when that row is not left on default), then its
    first message's mode."""
    if kind in ("split", "check", "nodes", "caretaker"):
        return [kind]
    chain = [surface] if surface in SURFACES else []
    return chain + [mode if mode in MODE_PARTS else "normal"]


# Auto. What decides the tier is how much THINKING the work needs: a card
# added to a page with its place, parts and behaviour written down is
# drawing, and the economy model draws it. Each question is one
# literal claim (docs/features/typed-judgment.md, Writing questions); the
# boundary cases sit in its criteria.
_SIMPLE = {
    "type": "noul",
    "instructions": "The text asks for one small change in one named place, or for a short answer.",
    "criteria": {
        "true": "One label, colour, size, spacing or text change, one element added or removed in a named place, or a question with a short answer.",
        "false": "It touches several places, adds data or behaviour, or its result is not obvious from the text.",
    },
}
# Work that needs no thinking runs on the economy model, whatever its size
# in lines: it is drawing what is written down. Only thinking moves a thread
# up, one question per reason. `open`: the solution is not in the text.
# `impact`: the change reaches parts the text does not list, or a part is
# unknown, so its effect must be worked out. Either one is the strong model.
# `big`: a whole new page, flow or app that is otherwise written down, which
# has to be held together: the mid model.
_IMPACT = {
    "type": "noul",
    "instructions": "The change can affect parts of the app that the text does not list.",
    "criteria": {
        "true": "It changes a rule, calculation, status, data shape, shared component or navigation that other screens or steps use, and the text does not name every place that must follow; or it says some part is unknown or still to be found out.",
        "false": "The change stays inside the places the text names, or the text lists each place that must change and what changes there.",
    },
}
_BIG = {
    "type": "noul",
    "instructions": "The work builds a whole new app, a whole new page, or a flow across several screens.",
    "criteria": {
        "true": "A new app or prototype, a new page with its own content and behaviour, or a new or reworked flow that spans several screens.",
        "false": "It adds or changes a section, card, field, table, column, control or text on pages that exist, or removes something.",
    },
}
REQUEST_QUESTIONS = {
    "open": {
        "type": "noul",
        "instructions": "The request leaves the main decisions of the work to the agent.",
        "criteria": {
            "true": "It gives a goal without saying what to build, asks to find the cause of a problem, asks to analyse, review, compare, research or plan, or holds rules that pull against each other.",
            "false": "It names what to add, change or remove and where, or it asks for a lookup or a short answer.",
        },
    },
    "impact": _IMPACT,
    "big": _BIG,
}
BRIEF_QUESTIONS = {
    "open": {
        "type": "noul",
        "instructions": "The brief leaves a design or logic decision for the builder to make.",
        "criteria": {
            "true": "It tells the builder to decide, design, investigate, find the cause of something or choose between options, or it gives a goal without saying what to build.",
            "false": "It names the files or screens, the elements to add or change and how they behave. Being told to look up how existing code does something and follow it is not a decision.",
        },
    },
    "impact": _IMPACT,
    "big": _BIG,
}
# (question, the answer it takes, the tier it gives, why), strongest first.
# Impact needs a clear yes: a brief that lists the files it touches reads as
# "maybe" (about 0.5) to the judge.
THINKING = (("open", 0.5, "strong", "the solution is not written down"),
            ("impact", 0.6, "strong", "its effect on other parts must be worked out"),
            ("big", 0.5, "mid", "it is a whole new page or flow to hold together"))

SIMPLE_AT = 0.5   # plan and triage: a yes to `simple` gives the mid model


def thinking() -> tuple:
    """THINKING with the cut-offs approved in Capabilities, Typed judges,
    Calibration (judge_calibration.py), else the shipped ones."""
    try:
        import judge_calibration
        return tuple((k, float(judge_calibration.value("model", k, at)), tier, why)
                     for k, at, tier, why in THINKING)
    except Exception:
        return THINKING


def simple_cutoff() -> float:
    try:
        import judge_calibration
        return float(judge_calibration.value("model", "simple", SIMPLE_AT))
    except Exception:
        return SIMPLE_AT


def cutoffs() -> Dict[str, float]:
    """Every Auto model cut-off in use, by question id."""
    out = dict((k, float(at)) for k, at, _t, _w in thinking())
    out["simple"] = simple_cutoff()
    return out


# How Auto decides per part. `what` tells the judge what the text is.
# Planning and analysing are thinking by nature, so they run on the strong
# model (the plan is what the build threads draw from) and ask only whether
# the request is one small change, which the mid model plans. `fixed` is a part whose text is a
# daemon template or a pointer to a brief: there is nothing for a judge to read.
_REQUEST = {"what": "This is a request a user typed to an agent that builds app prototypes.",
            "label": "Request", "questions": REQUEST_QUESTIONS}
AUTO_PROFILES: Dict[str, Dict[str, Any]] = {
    "normal": _REQUEST,
    "preview": _REQUEST,
    "canvas": _REQUEST,
    "plan": {"what": "This is a request a user typed to an agent that plans a change to an app prototype before anything is built.",
             "label": "Request", "questions": {"simple": _SIMPLE}, "strong_why": "planning runs on the strong model"},
    "triage": {"what": "This is a request a user typed to an agent that analyses an app prototype and reports, changing nothing.",
               "label": "Request", "questions": {"simple": _SIMPLE}, "strong_why": "analysing runs on the strong model"},
    "split": {"what": "This is a build brief. A planner wrote it from a plan the user approved, and the agent that receives it builds it.",
              "label": "Brief", "questions": BRIEF_QUESTIONS},
    "nodes": {"what": "This is the task of one node on a canvas (research, a strategy board, a persona test or a custom agent step), with the content wired into it.",
              "label": "Task", "questions": REQUEST_QUESTIONS},
    "check": {"fixed": "mid", "why": "a plan check holds what was built against the written plan"},
    "caretaker": {"fixed": "mid", "why": "a Caretaker worker follows a written brief"},
}

def work_text(text: str) -> str:
    """The work in its own words, out of a composed first message: the
    editor's <chat-target> scope note goes, and a <pointed-targets> block
    keeps only the notes the user wrote on its points."""
    t = re.sub(r"<chat-target\b.*?</chat-target>\s*", "", text or "", flags=re.S)

    def notes(m):
        found = re.findall(r'^\s*my note: "(.*)"\s*$', m.group(0), flags=re.M)
        return "".join("Note on a pointed element: %s\n" % n for n in found)
    return re.sub(r"<pointed-targets\b.*?</pointed-targets>\s*", notes, t, flags=re.S).strip()


def _noul(a: Any) -> Optional[float]:
    if isinstance(a, (int, float)) and not isinstance(a, bool):
        return float(a)
    if isinstance(a, dict) and isinstance(a.get("noul"), (int, float)) and not isinstance(a.get("noul"), bool):
        return float(a["noul"])
    return None


def auto_state(part: str, text: str) -> str:
    """What the judge reads for a part: what the text is, then the text."""
    prof = AUTO_PROFILES.get(part) or _REQUEST
    return "%s\n\n%s: %s" % (prof.get("what", _REQUEST["what"]), prof.get("label", "Request"), (text or "").strip())


def auto_tier(text: str, judge: Optional[Callable[..., Dict[str, Any]]], part: str = "normal") -> Dict[str, Any]:
    """{"tier": strong|mid|economy, "why", "judge"}. No judge, or no answer,
    is strong: Auto never makes a thread weaker on a guess."""
    prof = AUTO_PROFILES.get(part) or _REQUEST
    if prof.get("fixed"):
        return {"tier": prof["fixed"], "why": prof["why"], "judge": None}
    if judge is None:
        return {"tier": "strong", "why": "no typed judge, so the thread's own model", "judge": None}
    try:
        r = judge(auto_state(part, text), prof["questions"])
    except Exception as e:  # a failed judge keeps the strong model
        return {"tier": "strong", "why": "the judge did not answer (%s)" % type(e).__name__, "judge": None}
    answers = (r or {}).get("answers") if isinstance(r, dict) else None
    if not isinstance(answers, dict):
        return {"tier": "strong", "why": "the judge did not answer", "judge": None}
    name = r.get("provider")
    qs = prof["questions"]
    got = {k: _noul(answers.get(k)) for k in qs}
    if any(v is None for v in got.values()):
        return {"tier": "strong", "why": "the judge left a question unanswered", "judge": name}
    tier, why = tier_from_scores(part, got)
    return {"tier": tier, "why": why, "judge": name, "scores": got, "part": part}


def tier_from_scores(part: str, got: Dict[str, float],
                     cuts: Optional[Dict[str, float]] = None) -> Tuple[str, str]:
    """(tier, why) for a part's judged scores. `cuts`: cut-offs by question id
    (default: cutoffs()); calibration replays past scores with other values."""
    prof = AUTO_PROFILES.get(part) or _REQUEST
    cuts = cuts or cutoffs()
    if "open" not in (prof.get("questions") or {}):   # planning, analysing: thinking by nature
        if (got.get("simple") or 0.0) >= cuts.get("simple", SIMPLE_AT):
            return "mid", "it is one small change, so the mid model handles it"
        return "strong", prof.get("strong_why") or "it needs the strong model"
    hits = [(tier, why) for k, at, tier, why in THINKING if (got.get(k) or 0.0) >= cuts.get(k, at)]
    if not hits:
        return "economy", "what to do is written down, with nothing to work out"
    tier = "strong" if any(t == "strong" for t, _ in hits) else "mid"
    return tier, " and ".join(w for t, w in hits if t == tier)


def pick(cfg: Optional[Dict[str, Any]], runtime: str, chain: List[str], text: str = "",
         judge: Optional[Callable[..., Dict[str, Any]]] = None) -> Dict[str, Any]:
    """The tier for a thread whose rows are `chain`, as
    {part, choice, tier, setting, why[, judge]}. `text` is the work in its
    own words (the request, the brief, the node's task). `setting` is what
    model_routing.resolve takes: None (keep the thread's own model), "fast"
    (the economy preset) or the runtime's mid model id."""
    pol = policy(cfg)
    part = chain[-1] if chain else "normal"
    for p in chain:
        if _BY_ID.get(p, {}).get("kind") == "surface" and pol.get(p) == DEFAULT:
            continue
        part = p
        break
    choice = pol.get(part, DEFAULT)
    out = {"part": part, "choice": choice}
    if choice == ECONOMY:
        return dict(out, tier="economy", setting="fast", why="set to the economy model")
    if choice == MID:
        mid = ((cfg or {}).get("midModels") or {}).get(runtime) or ""
        if mid:
            return dict(out, tier="mid", setting=mid, why="set to the mid model")
        return dict(out, tier="strong", setting=None, why="set to the mid model, but no mid model is set for " + runtime)
    if choice != AUTO:
        return dict(out, tier="strong", setting=None, why="set to the thread's own model")
    # A surface row on Auto judges the way the thread's mode row would.
    a = auto_tier(text, judge, chain[-1] if part in SURFACES and chain else part)
    out.update(tier=a["tier"], why="Auto: " + a["why"], judge=a.get("judge"))
    if a.get("scores"):
        out.update(scores=a["scores"], autoPart=a.get("part"))
    if a["tier"] == "economy":
        return dict(out, setting="fast")
    if a["tier"] == "mid":
        mid = ((cfg or {}).get("midModels") or {}).get(runtime) or ""
        if mid:
            return dict(out, setting=mid)
        return dict(out, tier="strong", setting=None, why=out["why"] + "; no mid model is set for " + runtime)
    return dict(out, setting=None)


def agent_settings(cfg: Optional[Dict[str, Any]], declared: Dict[str, str]) -> Dict[str, str]:
    """The model settings the agents plugin copy carries: what each agent file
    declares (`woven-model:`), with every Checks row applied over it. Keys are
    agent file paths relative to agents/ (as agent_catalog.model_settings)."""
    pol = policy(cfg)
    out = dict(declared)
    stems = {rel.rsplit("/", 1)[-1][:-3]: rel for rel in declared if rel.endswith(".md")}
    for row in PARTS:
        if row["kind"] != "agent":
            continue
        for name in row["agents"]:
            rel = stems.get(name, name + ".md")
            if pol[row["id"]] == ECONOMY:
                out[rel] = "fast"
            else:
                out.pop(rel, None)
    return out


def agent_setting(cfg: Optional[Dict[str, Any]], name: str, declared: str = "") -> str:
    """One subagent's model setting for a dispatch that is not a Claude Task
    (the codex / opencode / gemini planner bridge): its row, else what its
    file declares."""
    name = (name or "").replace("woven:", "")
    for row in PARTS:
        if row["kind"] == "agent" and name in row["agents"]:
            return "fast" if policy(cfg)[row["id"]] == ECONOMY else ""
    return declared or ""


def helper_uses_economy(cfg: Optional[Dict[str, Any]], part_id: str) -> bool:
    return policy(cfg).get(part_id) == ECONOMY
