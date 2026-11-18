"""model_policy.py - which model each part of Woven runs on.

Settings > Context and cost has one row per part (a kind of thread, a check
subagent, a background job). A row is one of three tiers:

  default  the thread's own model: the one the user picked for agents, or
           for a subagent the model of the thread that dispatched it
  economy  the runtime's economy preset (Settings > economy model)
  auto     a thread only: the typed judge reads the request when the thread
           starts and picks strong (the thread's own model), mid (the
           runtime's mid model) or light (the economy preset)

Every tier is per runtime (Claude, Codex, OpenCode, Gemini): the row picks
the tier, and the thread's runtime says which model that tier is.

The pick is made ONCE, when the thread or run starts. Switching model inside
a running thread throws its prompt cache away, so a mode switch later in the
thread keeps the model the thread started on. A model the user pinned in the
composer for that chat is never replaced.

Stdlib only, Python 3.9-safe.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, List, Optional

DEFAULT, ECONOMY, AUTO = "default", "economy", "auto"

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
_ALLOWED = {"thread": (DEFAULT, ECONOMY, AUTO), "surface": (DEFAULT, ECONOMY, AUTO),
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


# The Auto questions: one literal claim each about the work being asked for
# (docs/features/typed-judgment.md, Writing questions).
AUTO_QUESTIONS = {
    "needs_strong": {
        "type": "noul",
        "instructions": "The work being asked for needs careful reasoning: building something new, planning a change across several screens or flows, finding the cause of a bug, or weighing requirements that conflict.",
        "criteria": {
            "true": "It builds a new app, page or feature, plans or reworks a flow across screens, debugs something whose cause is unknown, or must reconcile rules that pull against each other.",
            "false": "It asks for a small change, a wording or style tweak, a lookup, a check, a summary or a short answer.",
        },
    },
    "simple": {
        "type": "noul",
        "instructions": "The work being asked for is small and plain: a short answer, a wording or style tweak, or one obvious change in one place.",
        "criteria": {
            "true": "One label, colour, size, spacing or text change, a question with a short answer, or a single fix whose place is named.",
            "false": "It touches several places, needs a plan, or its result is not obvious from the request.",
        },
    },
}


def _noul(a: Any) -> Optional[float]:
    if isinstance(a, (int, float)) and not isinstance(a, bool):
        return float(a)
    if isinstance(a, dict) and isinstance(a.get("noul"), (int, float)) and not isinstance(a.get("noul"), bool):
        return float(a["noul"])
    return None


def auto_tier(state: str, judge: Optional[Callable[..., Dict[str, Any]]]) -> Dict[str, Any]:
    """{"tier": strong|mid|light, "why", "judge"}. No judge, or no answer,
    is strong: Auto never makes a thread weaker on a guess."""
    if judge is None:
        return {"tier": "strong", "why": "no typed judge, so the thread's own model", "judge": None}
    try:
        r = judge(state, AUTO_QUESTIONS)
    except Exception as e:  # a failed judge keeps the strong model
        return {"tier": "strong", "why": "the judge did not answer (%s)" % type(e).__name__, "judge": None}
    answers = (r or {}).get("answers") if isinstance(r, dict) else None
    if not isinstance(answers, dict):
        return {"tier": "strong", "why": "the judge did not answer", "judge": None}
    name = r.get("provider")
    hard, simple = _noul(answers.get("needs_strong")), _noul(answers.get("simple"))
    if hard is None or simple is None:
        return {"tier": "strong", "why": "the judge left a question unanswered", "judge": name}
    if hard >= 0.5:
        return {"tier": "strong", "why": "it needs careful reasoning", "judge": name}
    if simple >= 0.5:
        return {"tier": "light", "why": "it is a small, plain request", "judge": name}
    return {"tier": "mid", "why": "it is routine work, neither tiny nor hard", "judge": name}


def pick(cfg: Optional[Dict[str, Any]], runtime: str, chain: List[str], state: str = "",
         judge: Optional[Callable[..., Dict[str, Any]]] = None) -> Dict[str, Any]:
    """The tier for a thread whose rows are `chain`, as
    {part, choice, tier, setting, why[, judge]}. `setting` is what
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
        return dict(out, tier="light", setting="fast", why="set to the economy model")
    if choice != AUTO:
        return dict(out, tier="strong", setting=None, why="set to the thread's own model")
    a = auto_tier(state, judge)
    out.update(tier=a["tier"], why="Auto: " + a["why"], judge=a.get("judge"))
    if a["tier"] == "light":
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
