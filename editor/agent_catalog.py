"""Expose each Woven plugin agent once without changing its playbook or scope."""
import hashlib
import json
import os
from pathlib import Path
import re

FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---(?:\s|$)", re.S)
WOVEN_MODEL = re.compile(r"^woven-model:[ \t]*([^\r\n]*?)[ \t]*$", re.M)
# The one-line pointer an agent file opens with. The Read tool takes the
# variable literally, so a small model guesses a path, misses, and judges
# without its procedure (sample-portal, 2026-10-20: 6 of 73 Haiku checks).
PROCEDURE = re.compile(r"Read\s+`\$TH_PROTOCOL_ROOT/(docs/agents/[\w.-]+\.md)`\s+and\s+execute\s+it\s+verbatim\.")


def declared_model(text):
    """The model setting an agent file declares with `woven-model:`, or "".

    It takes the values of the model rows in Settings > Context and cost:
    `fast` (that runtime's economy preset), `inherit`, or an exact ID. Claude
    Code ignores the key; the daemon resolves it per spawn, so Settings stays
    the one place the model is chosen.
    """
    match = FRONTMATTER.match(text or "")
    value = WOVEN_MODEL.search(match.group(1)) if match else None
    return value.group(1).strip("\"'") if value else ""


TOOLS_LINE = re.compile(r"^tools:[ \t]*([^\r\n]*)$", re.M)


def declared_tools(text):
    """The tool names an agent file's `tools:` line lists, or None when the
    file has no such line (Claude Code then gives the agent every tool)."""
    match = FRONTMATTER.match(text or "")
    line = TOOLS_LINE.search(match.group(1)) if match else None
    if not line:
        return None
    return [t.strip() for t in line.group(1).split(",") if t.strip()]


def can_dispatch(text):
    """True when the agent may start subagents of its own.

    On Claude Code an agent without Task (or Agent) in its `tools:` line has
    no way to start a subagent. Other runtimes reach subagents over a shell
    command, so the daemon reads this same line to hold them to the contract.
    """
    tools = declared_tools(text)
    return tools is None or any(t in ("Task", "Agent", "*") for t in tools)


def report_only(text):
    """True when the agent's `tools:` line has no file-writing tool."""
    tools = declared_tools(text)
    return tools is not None and not any(
        t in ("Write", "Edit", "MultiEdit", "NotebookEdit", "*") for t in tools)


def model_settings(plugin_dir):
    """{agent file path relative to agents/: declared setting} for the plugin."""
    root = Path(plugin_dir or "") / "agents"
    out = {}
    if not plugin_dir or not root.is_dir():
        return out
    for path in sorted(root.rglob("*.md")):
        try:
            with path.open() as handle:
                setting = declared_model(handle.read(65536))
        except (OSError, UnicodeError):
            continue
        if setting:
            out[path.relative_to(root).as_posix()] = setting
    return out


def _with_model(text, model):
    match = FRONTMATTER.match(text)
    fields = re.sub(r"^model:[^\r\n]*(\r?\n|\Z)", "", match.group(1), flags=re.M).rstrip("\n")
    return text[:match.start(1)] + fields + "\nmodel: " + model + text[match.end(1):]


def _with_procedure(text, protocol_root):
    """The agent with the procedure its pointer names copied in, so there is
    nothing to find. Unchanged when there is no pointer or the file is
    unreadable."""
    match = PROCEDURE.search(text)
    if not match or not protocol_root:
        return text
    try:
        doc = (Path(protocol_root) / match.group(1)).read_text()
    except (OSError, UnicodeError):
        return text
    lead = ("Execute the procedure below verbatim: it is `%s`, copied in full at the end of these "
            "instructions, so do not look for that file." % match.group(1))
    return (text[:match.start()] + lead + text[match.end():]).rstrip("\n") + "\n\n---\n\n" + doc


def _place(dest, write):
    """Replace dest atomically, so a concurrent spawn never reads a gap."""
    temp = dest.with_name(".%s.%d.tmp" % (dest.name, os.getpid()))
    if temp.is_symlink() or temp.exists():
        temp.unlink()
    write(temp)
    os.replace(temp, dest)


def with_models(plugin_dir, models, cache_root, protocol_root=None):
    """The plugin as Claude should load it, with `model:` set on some agents.

    models maps an agent file (relative to agents/) to an exact model ID. Those
    agents become copies carrying that ID and, with protocol_root, the
    docs/agents procedure their first line points at; every other file is a
    plain copy of its source. Never a symlink: Claude Code does not load a symlinked agent
    file from a plugin, so the run would report that agent as not found. The
    copy lives under cache_root, keyed by the mapping, and is re-synced on
    every call, so playbook edits still reach the next spawn. With no models,
    or on any filesystem error, the plugin is returned as it is and the agents
    run on the thread's model.
    """
    source = Path(plugin_dir or "")
    if not models or not plugin_dir or not (source / "agents").is_dir():
        return plugin_dir
    key = hashlib.sha1(json.dumps([str(source.resolve()), models], sort_keys=True).encode()).hexdigest()[:12]
    root = Path(cache_root) / key
    try:
        (root / "agents").mkdir(parents=True, exist_ok=True)
        manifest = root / ".claude-plugin"
        if not manifest.is_symlink():
            _place(manifest, lambda t: t.symlink_to((source / ".claude-plugin").resolve(), target_is_directory=True))
        agents = (source / "agents").resolve()
        wanted = set()
        for path in sorted(agents.rglob("*.md")):
            rel = path.relative_to(agents).as_posix()
            dest = root / "agents" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            wanted.add(rel)
            body = path.read_text()
            if rel in models and FRONTMATTER.match(body):
                body = _with_procedure(_with_model(body, models[rel]), protocol_root)
            if dest.is_symlink() or not dest.exists() or dest.read_text() != body:
                _place(dest, lambda t, body=body: t.write_text(body))
        for path in sorted((root / "agents").rglob("*.md"), reverse=True):
            if path.relative_to(root / "agents").as_posix() not in wanted:
                path.unlink()
    except (OSError, UnicodeError, ValueError):
        return plugin_dir
    return str(root)


SIMPLE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")


def plugin_spawn_args(plugin_dir, hidden=()):
    """Keep plugin names callable and hide their bare aliases from the prompt.

    Claude discovers .claude/agents both from the project ancestry and from
    our plugin symlink. Agent(name) deny rules filter the duplicate bare names
    out of the model-visible catalog, including nested agents. Using these
    rules preserves project settings, hooks, auth, and unrelated custom agents.
    Only names from valid definitions in this plugin are filtered.

    `hidden` names plugin agents this spawn should not list at all (a
    project's switched-off orchestrator families); they are denied under the
    plugin's own `<plugin>:<name>` too. So are top-level docs with no
    frontmatter (ORCHESTRATORS.md), which Claude still loads from a plugin
    as an all-tools agent named after the file. The CLI's context report
    still counts denied agents; the request it sends does not carry them.
    """
    if not plugin_dir or not Path(plugin_dir).is_dir():
        return []
    root = Path(plugin_dir)
    args = ["--plugin-dir", str(root)]
    try:
        manifest = json.loads((root / ".claude-plugin/plugin.json").read_text())
        if not isinstance(manifest, dict) or not manifest.get("name"):
            return args
    except (OSError, ValueError):
        return args
    plugin = str(manifest["name"])

    names, docs = set(), set()
    for path in sorted((root / "agents").rglob("*.md")):
        try:
            with path.open() as handle:
                # Descriptions can exceed 2 KB; inspect the whole frontmatter.
                text = handle.read(65536)
        except (OSError, UnicodeError):
            continue
        frontmatter = FRONTMATTER.match(text)
        if not frontmatter:
            if path.parent == root / "agents" and SIMPLE_NAME.fullmatch(path.stem):
                docs.add(path.stem)
            continue
        fields = frontmatter.group(1)
        name = re.search(r"^name:[ \t]*([^\r\n]+)$", fields, re.M)
        description = re.search(r"^description:[ \t]*\S", fields, re.M)
        if not name or not description:
            continue
        value = name.group(1).strip()
        if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        # Reject rule syntax and namespaced names, which could deny the plugin
        # itself. The shipped agents all use these simple identifiers.
        if SIMPLE_NAME.fullmatch(value):
            names.add(value)
    rules = [f"Agent({name})" for name in sorted(names)]
    if SIMPLE_NAME.fullmatch(plugin):
        own = docs | (names & {str(h) for h in hidden or ()})
        rules += [f"Agent({plugin}:{name})" for name in sorted(own)]
    if rules:
        # '=' keeps the variadic flag from swallowing a trailing CLI prompt.
        args.append("--disallowedTools=" + ",".join(rules))
    return args
