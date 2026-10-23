#!/usr/bin/env python3
"""ds-check-on-write.py - PostToolUse hook for design systems.

COMPONENT design systems (design-systems/<id>/meta.json kind == "component"):

  1. A project page (source/**.html) was written or edited
       -> run editor/tools/ds/ds_check.py on it. Errors go back to the agent in
          the same turn ({"decision": "block", "reason": ...}); warnings ride as
          additionalContext. Clean pages say nothing.
  2. A DS source file (components/ patterns/ shells/ tokens/ foundations/
     themes/ services/ icons/ or meta.json) was written or edited
       -> rebuild build/ (build_ds.py) so every page picks the change up, and
          report the DS's errors the same way.

DOCUMENT design systems (DESIGN.md + styles.css + gallery.html), via
editor/tools/ds/ds_paste.py:

  3. A page was written or edited -> expand its <ds-paste> markers into the
     snippets' exact markup, then check pasted instances (edited classes or
     structure = errors) and hand-written copies of components (warnings).
  4. gallery.html was written or edited -> rebuild design-systems/<id>/paste/.

Spec: docs/features/component-ds-format.md, and ds_paste.py's docstring.
Registered in serve.py:_ensure_harness_settings (matcher Write|Edit|MultiEdit).
The chat's "Checks" dropdown can drop the DS gate for one thread: serve.py
stamps TH_DS_GUARD=0 on that spawn and the checks stay silent. Marker
expansion still runs then, because it is how a page is built, not a check.

NOTE: must stay a real script file reading the payload from stdin (a bash
heredoc replaces stdin and the hook would fail open). Fails open on any error:
a broken checker must never brick a session.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(os.path.dirname(HERE)), "editor", "tools", "ds")
DS_SOURCE_DIRS = ("components", "patterns", "shells", "tokens", "foundations", "themes", "services", "icons")
LIMIT = 25


def emit(errors_text, warns_text, what):
    if errors_text:
        print(json.dumps({"decision": "block",
                          "reason": "ds_check: " + what + " breaks the component design system rules. Fix these before continuing:\n" + errors_text}))
    elif warns_text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                 "additionalContext": "ds_check warnings for " + what + ":\n" + warns_text}}))


def ds_dir_of(path):
    """design-systems/<id>/ root containing `path`, or None."""
    parts = path.replace(os.sep, "/").split("/")
    if "design-systems" not in parts:
        return None, None
    i = len(parts) - 1 - parts[::-1].index("design-systems")
    if i + 2 > len(parts) - 1:
        return None, None
    root = "/".join(parts[:i + 2])
    sub = parts[i + 2] if len(parts) > i + 2 else ""
    return root, sub


def edit_regions(payload, src):
    """Spans of an Edit's new text in the file as it is now; None for a Write (the whole page)."""
    ti = payload.get("tool_input") or {}
    news = [ti.get("new_string")] if "new_string" in ti else [e.get("new_string") for e in ti.get("edits") or []]
    if not news:
        return None
    spans = []
    for s in news:
        i = src.find(s) if s else -1
        if i >= 0:
            spans.append((i, i + len(s)))
    return spans


def document_page(payload, path, ds_dir, guard_off):
    """Expand <ds-paste> markers on a document-DS page, then check it."""
    try:
        import ds_paste
        store = ds_paste.ensure_snippets(ds_dir)
    except Exception:
        return
    if not store or not store.items:
        return
    root = ds_paste.find_project_root(path) or os.path.dirname(path)
    rel = os.path.relpath(path, root)
    try:
        count, findings = ds_paste.expand_file(path, store)
        if not guard_off:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                src = f.read()
            failed = set(x.line for x in findings)
            findings += [x for x in ds_paste.check_file(path, store, regions=edit_regions(payload, src))
                         if not (x.line in failed and x.msg.startswith("unexpanded"))]
    except Exception:
        return
    note = ("ds_paste expanded " + str(count) + " <ds-paste> marker(s) in " + rel +
            "; the file changed on disk, so Read it again before editing it.\n") if count else ""
    errs = [x.fmt(root) for x in findings if x.level == "error"][:LIMIT]
    warns = [x.fmt(root) for x in findings if x.level == "warn"][:LIMIT]
    if errs:
        print(json.dumps({"decision": "block",
                          "reason": note + "ds_paste: " + rel + " has design-system errors. Fix these before continuing:\n" + "\n".join(errs) +
                          ("\n" + "\n".join(warns) if warns else "")}))
    elif note or warns:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                 "additionalContext": note + ("ds_paste warnings for " + rel + ":\n" + "\n".join(warns) if warns else "")}}))


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return
    guard_off = (os.environ.get("TH_DS_GUARD") or "").strip() == "0"
    ti = payload.get("tool_input") or {}
    path = ti.get("file_path") or ti.get("path") or ""
    if not path:
        return
    if not os.path.isabs(path):
        path = os.path.join(payload.get("cwd") or os.getcwd(), path)
    path = os.path.normpath(path)
    if not os.path.isfile(path):
        return
    sys.path.insert(0, TOOLS)
    try:
        import ds_check
        import build_ds
    except Exception:
        return

    ds_root, sub = ds_dir_of(path)
    if ds_root:
        if not ds_check.is_component_ds(ds_root):
            # a document DS's gallery changed: its paste snippets follow
            if os.path.basename(path) == "gallery.html" and sub == "gallery.html":
                try:
                    import ds_paste
                    store = ds_paste.build_snippets(ds_root)
                    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext":
                                      "ds_paste rebuilt " + str(len(store.items)) + " paste snippets in " +
                                      os.path.relpath(store.md_path, os.path.dirname(os.path.dirname(ds_root))) + "."}}))
                except Exception:
                    pass
            return
        # a DS source edit: rebuild + report the DS's own problems
        if guard_off or sub == "build" or sub == "_legacy" or not (sub in DS_SOURCE_DIRS or os.path.basename(path) == "meta.json"):
            return
        try:
            ds, wrote = build_ds.build(ds_root)
        except Exception:
            return
        if ds is None:
            return
        errs = [f for f in ds.findings if f.level == "error"]
        warns = [f for f in ds.findings if f.level == "warn"]
        base = os.path.dirname(os.path.dirname(ds_root))
        what = "design system '" + ds.id + "' (rebuilt build/)"
        emit(ds_check.format_text(ds, errs, root=base, limit=LIMIT, ds_note=False) if errs else "",
             ds_check.format_text(ds, warns, root=base, limit=LIMIT, ds_note=False) if warns else "", what)
        return

    norm = path.replace(os.sep, "/")
    if not norm.lower().endswith((".html", ".htm")) or "/source/" not in norm:
        return
    try:
        page_ds = ds_check.resolve_ds_dir(path)
    except Exception:
        return
    if not page_ds:
        return
    if not ds_check.is_component_ds(page_ds):
        document_page(payload, path, page_ds, guard_off)
        return
    if guard_off:
        return
    try:
        ds, findings = ds_check.run(ds_dir=page_ds, pages=[path])
    except Exception:
        return
    if ds is None:
        return
    errs = [f for f in findings if f.level == "error"]
    warns = [f for f in findings if f.level == "warn"]
    root = ds_check.find_project_root(path) or os.path.dirname(path)
    emit(ds_check.format_text(ds, errs, root=root, limit=LIMIT) if errs else "",
         ds_check.format_text(ds, warns, root=root, limit=LIMIT) if warns else "",
         os.path.relpath(path, root))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
