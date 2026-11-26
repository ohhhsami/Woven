"""Screen capture - a screenshot taken anywhere on the Mac lands in the chat.

macOS's own Ctrl+Shift+Cmd+4 copies a screen region (or, with Space, a
window) to the clipboard and writes no file. While a chat composer has the
capture toggle on, the daemon runs a small JXA watcher (osascript) over the
general pasteboard. Each new picture that is ONLY a picture - no HTML or file
URL riding along, so an image copied out of a web page or a design tool, or a
file copied in Finder, is left alone - is written as PNG into a private temp
dir, read here, deleted, and held in memory until one editor tab claims it
into a project's attachments/ (claim is exactly-once, so two open tabs never
both attach it).

The watcher runs only while someone is listening: every feed poll renews a
lease, and the keeper thread stops the watcher once no poll has been seen for
LEASE_S. The watcher also exits by itself when the heartbeat file the keeper
touches goes stale, so a killed daemon never leaves an osascript loop reading
the clipboard. Nothing in this module runs until the first poll.
"""

import hashlib
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid

LEASE_S = 40          # watcher stops this long after the last poll ends
HOLD_S = 120          # an unclaimed picture is dropped after this
HOLD_MAX = 6          # at most this many unclaimed pictures in memory
MAX_BYTES = 16 * 1024 * 1024
BEAT_S = 5            # keeper tick: heartbeat touch + expiry + lease check
RETRY_S = 15          # after a watcher that died at once, wait before retrying
RECENT_MAX = 32       # pictures remembered so a re-copy of one is not a new capture
BOOT = uuid.uuid4().hex[:8]   # seq restarts at 0 with the daemon; clients reset on a new boot

# The watcher. argv[0] is the private temp dir, argv[1] an optional pasteboard
# NAME (tests use a named one so they never touch the user's clipboard). It
# prints one PNG path per line on stdout. changeCount is read every 250ms and
# costs nothing; data is only read when the count moved and the item is a
# picture. Exits when <dir>/alive is missing or older than 20s.
_WATCH_JS = r"""
ObjC.import('AppKit');
function run(argv) {
  var dir = argv[0];
  var pb = argv[1] ? $.NSPasteboard.pasteboardWithName(argv[1]) : $.NSPasteboard.generalPasteboard;
  var fm = $.NSFileManager.defaultManager;
  var out = $.NSFileHandle.fileHandleWithStandardOutput;
  var beat = dir + '/alive';
  var SKIP = ['public.html', 'Apple HTML pasteboard type', 'public.file-url', 'public.url'];
  var last = pb.changeCount;
  for (;;) {
    delay(0.25);
    var attrs = fm.attributesOfItemAtPathError(beat, null);
    if (attrs.isNil() || attrs.fileModificationDate.timeIntervalSinceNow < -20) {
      fm.removeItemAtPathError(dir, null);
      return;
    }
    var c = pb.changeCount;
    if (c === last) continue;
    last = c;
    var types = ObjC.deepUnwrap(pb.types) || [];
    if (types.some(function (t) { return SKIP.indexOf(t) >= 0; })) continue;
    var data = null;
    if (types.indexOf('public.png') >= 0) {
      data = pb.dataForType('public.png');
      if (data.isNil()) data = null;
    }
    if (!data && types.indexOf('public.tiff') >= 0) {
      var rep = $.NSBitmapImageRep.imageRepWithData(pb.dataForType('public.tiff'));
      if (!rep.isNil()) {
        data = rep.representationUsingTypeProperties(4, $.NSDictionary.dictionary);  // 4 = PNG
        if (data.isNil()) data = null;
      }
    }
    if (!data) continue;
    var path = dir + '/cap-' + c + '.png';
    if (!data.writeToFileAtomically(path, true)) continue;
    out.writeData($(path + '\n').dataUsingEncoding($.NSUTF8StringEncoding));
  }
}
"""

_lock = threading.Condition()
_state = {
    "proc": None, "dir": None, "started": 0.0, "error": "",
    "polls": 0, "last_poll": 0.0, "seq": 0, "keeper": None,
    "pasteboard": "",   # tests only: watch a named pasteboard
    "recent": [],       # sha256 of the last RECENT_MAX pictures taken, kept across watcher restarts
}
_held = []   # [{id, seq, at, raw}], oldest first


def supported():
    return sys.platform == "darwin"


def _touch(path):
    try:
        with open(path, "a"):
            os.utime(path, None)
    except OSError:
        pass


def _reader(proc, d):
    for line in iter(proc.stdout.readline, b""):
        path = line.decode("utf-8", "replace").strip()
        if not path.startswith(d + os.sep):
            continue
        try:
            with open(path, "rb") as f:
                raw = f.read(MAX_BYTES + 1)
        except OSError:
            continue
        finally:
            try: os.remove(path)
            except OSError: pass
        if not raw or len(raw) > MAX_BYTES:
            continue
        digest = hashlib.sha256(raw).hexdigest()
        with _lock:
            # The clipboard can be rewritten with a picture already taken,
            # with no new screenshot (seen each time the user switched back
            # to the editor window): the change count moves, the bytes do
            # not. That is not a capture.
            if digest in _state["recent"]:
                continue
            _state["recent"] = (_state["recent"] + [digest])[-RECENT_MAX:]
            _state["seq"] += 1
            _held.append({"id": uuid.uuid4().hex[:12], "seq": _state["seq"],
                          "at": time.time(), "raw": raw})
            del _held[:-HOLD_MAX]
            _lock.notify_all()
    try:
        proc.stdout.close()   # EOF: the watcher is gone; free the pipe now, not at GC
    except Exception:
        pass
    # Exited: keep its last stderr line so the poll can say why.
    err = ""
    try:
        with open(os.path.join(d, "err.log"), "r", errors="replace") as f:
            lines = [l.strip() for l in f.read().splitlines() if l.strip()]
        err = lines[-1] if lines else ""
    except OSError:
        pass
    with _lock:
        if _state["proc"] is proc:
            _state["proc"] = None
            if proc.wait() != 0 or time.time() - _state["started"] < 3:
                _state["error"] = err or "the clipboard watcher stopped"
            _drop_dir()
        _lock.notify_all()


def _drop_dir():
    d = _state["dir"]
    _state["dir"] = None
    if d:
        shutil.rmtree(d, ignore_errors=True)


def _start_locked():
    if _state["proc"] is not None and _state["proc"].poll() is None:
        return
    if _state["error"] and time.time() - _state["started"] < RETRY_S:
        return
    _drop_dir()
    d = tempfile.mkdtemp(prefix="woven-capture-")
    script = os.path.join(d, "watch.js")
    with open(script, "w") as f:
        f.write(_WATCH_JS)
    _touch(os.path.join(d, "alive"))
    argv = ["osascript", "-l", "JavaScript", script, d]
    if _state["pasteboard"]:
        argv.append(_state["pasteboard"])
    try:
        with open(os.path.join(d, "err.log"), "wb") as err:
            proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=err)
    except OSError as e:
        shutil.rmtree(d, ignore_errors=True)
        _state["error"] = "osascript could not start: %s" % e
        _state["started"] = time.time()
        return
    _state.update(proc=proc, dir=d, started=time.time(), error="")
    threading.Thread(target=_reader, args=(proc, d), daemon=True,
                     name="screen-capture-reader").start()
    if _state["keeper"] is None:
        _state["keeper"] = threading.Thread(target=_keeper, daemon=True,
                                            name="screen-capture-keeper")
        _state["keeper"].start()


def _stop_locked():
    proc = _state["proc"]
    _state["proc"] = None
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=2)
        except Exception:
            try: proc.kill()
            except Exception: pass
    _drop_dir()
    del _held[:]
    _lock.notify_all()


def _keeper():
    while True:
        time.sleep(BEAT_S)
        with _lock:
            now = time.time()
            _held[:] = [h for h in _held if now - h["at"] < HOLD_S]
            running = _state["proc"] is not None
            if running and _state["polls"] == 0 and now - _state["last_poll"] > LEASE_S:
                _stop_locked()
                running = False
            if running and _state["dir"]:
                _touch(os.path.join(_state["dir"], "alive"))


def _public(h):
    return {"id": h["id"], "seq": h["seq"], "at": h["at"], "size": len(h["raw"])}


def poll(since, wait):
    """Long-poll the feed: the unclaimed pictures newer than `since`,
    waiting up to `wait` seconds for one. Starts the watcher when needed and
    holds the lease for as long as the poll is open."""
    with _lock:
        _state["polls"] += 1
        _state["last_poll"] = time.time()
        try:
            _start_locked()
            deadline = time.time() + max(0.0, min(wait, 30.0))
            while True:
                fresh = [_public(h) for h in _held if h["seq"] > since]
                left = deadline - time.time()
                if fresh or left <= 0 or (_state["proc"] is None and _state["error"]):
                    break
                _lock.wait(left)
            return {"ok": True, "boot": BOOT, "seq": _state["seq"], "captures": fresh,
                    "watching": _state["proc"] is not None, "error": _state["error"]}
        finally:
            _state["polls"] -= 1
            _state["last_poll"] = time.time()


def claim(cid):
    """The picture's PNG bytes, once. None when it was already claimed or
    has expired."""
    with _lock:
        for i, h in enumerate(_held):
            if h["id"] == cid:
                del _held[i]
                return h["raw"]
    return None


def stop():
    """Stop reading the clipboard now and drop anything held (the toggle was
    turned off, or the daemon is shutting down)."""
    with _lock:
        _stop_locked()
        _state["error"] = ""


# The shortcut the user has for "Copy picture of selected area to the
# clipboard" (System Settings > Keyboard > Keyboard Shortcuts > Screenshots),
# as Mac glyphs, so the composer names the keys that actually work. Hotkey 31
# in com.apple.symbolichotkeys; no entry means the default, Ctrl+Shift+Cmd+4.
# parameters = (character code or 65535, virtual key code, modifier flags).
DEFAULT_SHORTCUT = "\u2303\u21e7\u23184"
_MODS = ((1 << 18, "\u2303"), (1 << 19, "\u2325"), (1 << 17, "\u21e7"), (1 << 20, "\u2318"))
_KEYCODES = {
    18: "1", 19: "2", 20: "3", 21: "4", 23: "5", 22: "6", 26: "7", 28: "8", 25: "9", 29: "0",
    49: "Space", 36: "Return", 48: "Tab", 53: "Esc",
    122: "F1", 120: "F2", 99: "F3", 118: "F4", 96: "F5", 97: "F6",
    98: "F7", 100: "F8", 101: "F9", 109: "F10", 103: "F11", 111: "F12",
}
_shortcut_cache = {"at": 0.0, "value": DEFAULT_SHORTCUT}


def shortcut_label(entry):
    """Glyphs for one symbolichotkeys entry; "" when it is turned off."""
    if not isinstance(entry, dict):
        return DEFAULT_SHORTCUT
    if not entry.get("enabled", True):
        return ""
    try:
        ch, code, mods = list((entry.get("value") or {}).get("parameters") or [])[:3]
        ch, code, mods = int(ch), int(code), int(mods)
    except (TypeError, ValueError):
        return DEFAULT_SHORTCUT
    key = _KEYCODES.get(code) or (chr(ch).upper() if 32 < ch < 127 else "")
    if not key:
        return DEFAULT_SHORTCUT
    return "".join(g for bit, g in _MODS if mods & bit) + key


def shortcut():
    """The current copy-selected-area shortcut, re-read at most every 5s.
    `defaults` reads through cfprefsd, so a change just made in System
    Settings shows here before it is flushed to the plist on disk."""
    now = time.time()
    if now - _shortcut_cache["at"] < 5:
        return _shortcut_cache["value"]
    value = DEFAULT_SHORTCUT
    try:
        r = subprocess.run(["defaults", "export", "com.apple.symbolichotkeys", "-"],
                           capture_output=True, timeout=3, check=False)
        if r.returncode == 0 and r.stdout:
            keys = plistlib.loads(r.stdout).get("AppleSymbolicHotKeys") or {}
            value = shortcut_label(keys.get("31"))
    except Exception:
        pass
    _shortcut_cache.update(at=now, value=value)
    return value
