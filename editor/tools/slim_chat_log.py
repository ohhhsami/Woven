#!/usr/bin/env python3
"""Drop a subagent's image bytes from a Caretaker chat log written before the
daemon stopped keeping them (see editor/chat_images.py for the rule). Only
<workspace>/.system-chats/caretaker*.jsonl: normal Woven chats keep every image.

    python3 editor/tools/slim_chat_log.py <log.jsonl>           # report only
    python3 editor/tools/slim_chat_log.py <log.jsonl> --write   # + <log.jsonl>.slim
    python3 editor/tools/slim_chat_log.py <log.jsonl> --swap    # + swap it in

The report and --write never change the log. --write puts the slim copy next
to it as <log>.jsonl.slim (not *.jsonl, so the daemon never reads it as a chat
log). --swap keeps the log as <log>.jsonl.pre-slim and moves the slim copy
in its place; the original stays until you delete it. Swap while the thread
is idle (best: daemon stopped): it refuses if the log grew during the pass.
"""
import argparse
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_HERE))

import chat_images  # noqa: E402

MB = 1024 * 1024


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("log")
    ap.add_argument("--write", action="store_true", help="write <log>.slim next to the log")
    ap.add_argument("--swap", action="store_true", help="write, then swap the slim copy in")
    a = ap.parse_args(argv)
    src = os.path.abspath(a.log)
    if not chat_images.is_caretaker_log(src):
        sys.exit(f"{src} is not a Caretaker log (.system-chats/{'|'.join(chat_images.CARETAKER_SECTIONS)}.jsonl):"
                 " normal chats keep their images")
    slim, kept = src + ".slim", src + ".pre-slim"
    if a.swap and os.path.exists(kept):
        sys.exit(f"{kept} already exists: delete or move it first")
    before = os.stat(src)
    write = a.write or a.swap
    st = chat_images.slim_log(src, slim if write else None)
    print(f"{src}\n  {st['lines']} lines, {st['srcBytes'] / MB:.1f} MB")
    print(f"  {st['slimmed']} subagent tool results carry {st['images']} images")
    print(f"  slim: {st['dstBytes'] / MB:.1f} MB ({(st['srcBytes'] - st['dstBytes']) / MB:.1f} MB less)")
    if not write:
        return 0
    print(f"  wrote {slim}")
    if not a.swap:
        return 0
    if not st["slimmed"]:
        os.remove(slim)
        print("  nothing to drop: log left as it was")
        return 0
    now = os.stat(src)
    if (now.st_size, now.st_mtime_ns, now.st_ino) != (before.st_size, before.st_mtime_ns, before.st_ino):
        sys.exit("  the log changed during the pass (a run is writing to it): not swapped, try again when idle")
    # A second name keeps the original; the replace is atomic, so the log
    # path never goes missing under a reader or a late append.
    os.link(src, kept)
    os.replace(slim, src)
    print(f"  swapped in; the original is kept as {kept}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
