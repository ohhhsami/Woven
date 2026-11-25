"""blender_lane.py - run Blender headless, as a subprocess, on a fixed set of jobs.

Blender has no "lite" build, but the full program runs without a window:
`blender --background --python <script>`. This module finds a Blender, can
install the pinned official build into editor/tools/bin/, and runs one of the
operations in editor/tools/blender/ops.py:

    inspect   counts and size of a model
    optimize  weld + decimate + re-export a model as a smaller .glb
    render    PNG views of a model from several angles
    convert   re-save as .blend / .fbx / .obj / .stl / .usdz
    build     run a bpy script an agent wrote, export the scene as .glb

The daemon (serve.py) calls `run()` for the fixed operations; an agent calls
the CLI below from its shell, which is the only way to run `build` (a script
is code, so it never travels over the HTTP endpoint).

    python3 editor/blender_lane.py status
    python3 editor/blender_lane.py build model.py --out source/<p>/spline-imports/x.glb --preview /tmp/x
    python3 editor/blender_lane.py optimize in.glb --out out.glb --opt targetTriangles=20000
    python3 editor/blender_lane.py render in.glb --out /tmp/shots/x.png

Blender is a separate process with its own Python, so this file stays
Python 3.9-safe and imports nothing from Blender.
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request

EDITOR_DIR = os.path.dirname(os.path.abspath(__file__))
TOOLS_BIN_DIR = os.path.join(EDITOR_DIR, "tools", "bin")
OPS_SCRIPT = os.path.join(EDITOR_DIR, "tools", "blender", "ops.py")

# Oldest Blender the scripts are written for (glTF + modifier APIs used).
MIN_VERSION = (4, 2)

# The pinned official build, checksum-verified. Digests come from
# https://download.blender.org/release/Blender<major.minor>/blender-<v>.sha256
# `home` is the folder (inside tools/bin/) the build lands in; `exe` is the
# executable inside it. Blender 5 has no Intel macOS build.
PIN = {
    "version": "5.2.5",
    "targets": {
        ("darwin", "arm64"): {
            "url": "https://download.blender.org/release/Blender5.2/blender-5.2.5-macos-arm64.dmg",
            "sha256": "3703b832f5cb04c404a96bcb3da192b20e26a78d619abc46a6ac4578e76fbdf4",
            "bytes": 346321744, "archive": "dmg",
            "home": "Blender.app", "exe": "Contents/MacOS/Blender",
        },
        ("linux", "x64"): {
            "url": "https://download.blender.org/release/Blender5.2/blender-5.2.5-linux-x64.tar.xz",
            "sha256": "6a93f1316ea794dec3027129fbc05f48b368184be25a8f993dd0301a6020a204",
            "bytes": 384243164, "archive": "tar.xz",
            "home": "blender-5.2.5-linux-x64", "exe": "blender",
        },
        ("win", "x64"): {
            "url": "https://download.blender.org/release/Blender5.2/blender-5.2.5-windows-x64.zip",
            "sha256": "1fad54a676c3bb08fdcb5a2ae1eaaf02f8c492af02bd5ca292bcdbb28b6bb29a",
            "bytes": 405726688, "archive": "zip",
            "home": "blender-5.2.5-windows-x64", "exe": "blender.exe",
        },
    },
}

# Free disk the install asks for: the archive plus the unpacked program.
INSTALL_FREE_BYTES = 2500 * 1024 * 1024

# Per operation: the input and output file types it takes, and its time limit.
OPS = {
    "inspect":  {"input": (".glb", ".gltf", ".obj", ".stl", ".fbx", ".blend"), "output": (), "timeout": 180},
    "optimize": {"input": (".glb", ".gltf", ".obj", ".stl", ".fbx"), "output": (".glb",), "timeout": 600},
    "render":   {"input": (".glb", ".gltf", ".obj", ".stl", ".fbx", ".blend"), "output": (".png",), "timeout": 900},
    "convert":  {"input": (".glb", ".gltf", ".obj", ".stl", ".fbx", ".blend"),
                 "output": (".glb", ".blend", ".fbx", ".obj", ".stl", ".usdz"), "timeout": 600},
    "build":    {"input": (), "output": (".glb",), "timeout": 900},
}


# macOS only. Blender lists the audio devices at every start, even headless,
# and on some Macs that one call takes 20 to 35 seconds. No job here plays
# sound, so the launch runs with the audio service out of reach: the lookup
# fails at once and a start takes about a second. Rendering is not affected.
_NO_AUDIO_PROFILE = ('(version 1)(allow default)(deny mach-lookup '
                     '(global-name "com.apple.audio.audiohald") '
                     '(global-name "com.apple.audio.coreaudiod") '
                     '(global-name "com.apple.audio.AudioComponentRegistrar"))')
_SANDBOX_EXEC = "/usr/bin/sandbox-exec"
_launch_prefix_cache = None


def _launch_prefix():
    """["sandbox-exec", "-p", profile] where that works, else []. It does not
    work when this process is itself sandboxed, so it is tried once."""
    global _launch_prefix_cache
    if _launch_prefix_cache is None:
        prefix = []
        if sys.platform.startswith("darwin") and os.path.isfile(_SANDBOX_EXEC):
            try:
                ok = subprocess.run([_SANDBOX_EXEC, "-p", _NO_AUDIO_PROFILE, "/usr/bin/true"],
                                    capture_output=True, timeout=10).returncode == 0
            except Exception:
                ok = False
            if ok:
                prefix = [_SANDBOX_EXEC, "-p", _NO_AUDIO_PROFILE]
        _launch_prefix_cache = prefix
    return list(_launch_prefix_cache)


class BlenderError(Exception):
    """A failure the caller should show as-is (not found, bad job, run failed)."""


def platform_key():
    plat = sys.platform
    pkey = ("darwin" if plat.startswith("darwin") else "linux" if plat.startswith("linux")
            else "win" if plat.startswith("win") else "other")
    import platform as _pf
    m = (_pf.machine() or "").lower()
    akey = "arm64" if m in ("arm64", "aarch64") else "x64" if m in ("x86_64", "amd64", "x64") else "other"
    return (pkey, akey)


def pinned_target():
    return PIN["targets"].get(platform_key())


def _is_exe(path):
    return bool(path) and os.path.isfile(path) and os.access(path, os.X_OK)


def find_blender():
    """Path of a Blender executable, or None. Order: TH_BLENDER, our own
    tools/bin/ install, PATH, then the usual per-OS install places."""
    env = os.environ.get("TH_BLENDER")
    if _is_exe(env):
        return env
    candidates = []
    target = pinned_target()
    if target:
        candidates.append(os.path.join(TOOLS_BIN_DIR, target["home"], target["exe"]))
    candidates += sorted(glob.glob(os.path.join(TOOLS_BIN_DIR, "blender-*", "blender")), reverse=True)
    candidates += sorted(glob.glob(os.path.join(TOOLS_BIN_DIR, "blender-*", "blender.exe")), reverse=True)
    for cand in candidates:
        if _is_exe(cand):
            return cand
    on_path = shutil.which("blender")
    if on_path:
        return on_path
    system = [
        "/Applications/Blender.app/Contents/MacOS/Blender",
        os.path.expanduser("~/Applications/Blender.app/Contents/MacOS/Blender"),
        "/opt/homebrew/bin/blender", "/usr/local/bin/blender", "/usr/bin/blender", "/snap/bin/blender",
    ]
    for root in (os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432")):
        if root:
            system += sorted(glob.glob(os.path.join(root, "Blender Foundation", "Blender*", "blender.exe")),
                             reverse=True)
    for cand in system:
        if _is_exe(cand):
            return cand
    return None


def blender_version(path):
    """(major, minor, patch) from `blender --version`, or None."""
    try:
        r = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=30, check=False)
    except Exception:
        return None
    m = re.search(r"Blender\s+(\d+)\.(\d+)(?:\.(\d+))?", r.stdout or "")
    return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)) if m else None


def status():
    """What the Capabilities screen and the CLI show."""
    path = find_blender()
    version = blender_version(path) if path else None
    target = pinned_target()
    out = {
        "installed": bool(path and version),
        "path": path,
        "version": ".".join(str(n) for n in version) if version else None,
        "managed": bool(path and os.path.realpath(path).startswith(os.path.realpath(TOOLS_BIN_DIR) + os.sep)),
        "pinned": PIN["version"],
        "canInstall": bool(target),
        "downloadBytes": target["bytes"] if target else None,
    }
    if version and version[:2] < MIN_VERSION:
        out["tooOld"] = True
        out["installed"] = False
    return out


def _safe_members(names, dest):
    root = os.path.realpath(dest)
    for name in names:
        if not os.path.realpath(os.path.join(dest, name)).startswith(root + os.sep):
            raise BlenderError("archive entry escapes the install folder: " + name)


def install(log=None):
    """Download the pinned build, verify it, unpack it into tools/bin/.
    Returns the executable path. `log(str)` receives one line per step."""
    say = log or (lambda _line: None)
    target = pinned_target()
    if not target:
        raise BlenderError("No pinned Blender build for this machine (%s %s). Install Blender %d.%d or newer "
                           "yourself; it is found on PATH or in the usual install folder."
                           % (platform_key() + MIN_VERSION))
    os.makedirs(TOOLS_BIN_DIR, exist_ok=True)
    free = shutil.disk_usage(TOOLS_BIN_DIR).free
    if free < INSTALL_FREE_BYTES:
        raise BlenderError("Not enough free disk: Blender needs about %.1f GB, %.1f GB is free."
                           % (INSTALL_FREE_BYTES / 1e9, free / 1e9))
    home = os.path.join(TOOLS_BIN_DIR, target["home"])
    work = tempfile.mkdtemp(prefix=".blender-dl-", dir=TOOLS_BIN_DIR)
    try:
        archive = os.path.join(work, os.path.basename(target["url"]))
        say("downloading %s (%.0f MB)" % (target["url"], target["bytes"] / 1e6))
        digest = hashlib.sha256()
        req = urllib.request.Request(target["url"], headers={"User-Agent": "Woven-editor"})
        with urllib.request.urlopen(req, timeout=120) as resp, open(archive, "wb") as fh:
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
                fh.write(chunk)
        if digest.hexdigest() != target["sha256"]:
            raise BlenderError("sha256 mismatch: expected %s, got %s" % (target["sha256"], digest.hexdigest()))
        say("sha256 ok")
        staged = os.path.join(work, "unpacked")
        os.makedirs(staged)
        if target["archive"] == "dmg":
            mount = os.path.join(work, "mnt")
            os.makedirs(mount)
            r = subprocess.run(["hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen",
                                "-mountpoint", mount, archive], capture_output=True, text=True, timeout=300)
            if r.returncode != 0:
                raise BlenderError("could not open the disk image: " + (r.stderr or r.stdout).strip()[-400:])
            try:
                r = subprocess.run(["ditto", os.path.join(mount, "Blender.app"),
                                    os.path.join(staged, target["home"])],
                                   capture_output=True, text=True, timeout=900)
                if r.returncode != 0:
                    raise BlenderError("copy failed: " + (r.stderr or r.stdout).strip()[-400:])
            finally:
                subprocess.run(["hdiutil", "detach", mount, "-force"], capture_output=True, timeout=120)
        elif target["archive"] == "tar.xz":
            import tarfile
            with tarfile.open(archive, mode="r:xz") as tf:
                _safe_members(tf.getnames(), staged)
                tf.extractall(staged)
        elif target["archive"] == "zip":
            import zipfile
            with zipfile.ZipFile(archive) as zf:
                _safe_members(zf.namelist(), staged)
                zf.extractall(staged)
        else:
            raise BlenderError("unknown archive kind: " + target["archive"])
        unpacked = os.path.join(staged, target["home"])
        if not os.path.isfile(os.path.join(unpacked, target["exe"])):
            raise BlenderError("the archive did not hold " + target["home"] + "/" + target["exe"])
        if os.path.exists(home):
            shutil.rmtree(home)
        os.replace(unpacked, home)
        if sys.platform.startswith("darwin"):
            subprocess.run(["xattr", "-dr", "com.apple.quarantine", home], capture_output=True, timeout=120)
        exe = os.path.join(home, target["exe"])
        say("installed " + exe)
        return exe
    finally:
        shutil.rmtree(work, ignore_errors=True)


def run(op, input=None, output=None, options=None, script=None, timeout=None):
    """Run one operation. Paths are absolute files on this machine; the caller
    has already decided they are allowed. Returns
    {ok, op, outputs[], stats{}, blender, log} or raises BlenderError."""
    spec = OPS.get(op)
    if not spec:
        raise BlenderError("unknown operation %r (known: %s)" % (op, ", ".join(sorted(OPS))))
    if spec["input"]:
        if not input or not os.path.isfile(input):
            raise BlenderError("input file not found: %s" % (input,))
        if not input.lower().endswith(spec["input"]):
            raise BlenderError("%s cannot read %s" % (op, os.path.splitext(input)[1] or "this file"))
    if spec["output"]:
        if not output or not output.lower().endswith(spec["output"]):
            raise BlenderError("%s writes %s; got %s" % (op, " / ".join(spec["output"]), output))
    if op == "build" and not (script and os.path.isfile(script)):
        raise BlenderError("build needs a script file: %s" % (script,))
    exe = find_blender()
    if not exe:
        raise BlenderError("Blender is not installed. Turn it on in Capabilities, or install Blender %d.%d or newer."
                           % MIN_VERSION)
    with tempfile.TemporaryDirectory(prefix="woven-blender-") as work:
        result_path = os.path.join(work, "result.json")
        job_path = os.path.join(work, "job.json")
        with open(job_path, "w", encoding="utf-8") as fh:
            json.dump({"op": op, "input": input, "output": output, "script": script,
                       "options": options or {}, "result": result_path}, fh)
        # --factory-startup: ignore the user's own Blender preferences and
        # add-ons, so a run is the same on every machine.
        cmd = _launch_prefix() + [exe, "--background", "--factory-startup", "--python-exit-code", "1",
                                  "--python", OPS_SCRIPT, "--", job_path]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                               timeout=timeout or spec["timeout"], check=False)
        except subprocess.TimeoutExpired:
            raise BlenderError("%s did not finish in %d s" % (op, timeout or spec["timeout"]))
        log = ((r.stdout or "") + (r.stderr or "")).strip()
        if r.returncode != 0 or not os.path.isfile(result_path):
            raise BlenderError("%s failed in Blender:\n%s" % (op, _error_tail(log)))
        with open(result_path, "r", encoding="utf-8") as fh:
            result = json.load(fh)
    missing = [p for p in result.get("outputs", []) if not os.path.isfile(p)]
    if missing:
        raise BlenderError("%s reported files it did not write: %s" % (op, ", ".join(missing)))
    result.update({"ok": True, "op": op, "log": log[-1500:]})
    return result


def _error_tail(log):
    """The Python traceback when there is one, else the last lines."""
    at = log.rfind("Traceback (most recent call last)")
    tail = log[at:] if at >= 0 else log
    return tail[-2500:]


def _cli(argv):
    import argparse
    ap = argparse.ArgumentParser(
        prog="blender_lane.py", description="Run Blender headless on one job.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="options (--opt KEY=VALUE):\n"
               "  optimize  ratio=0.25 | targetTriangles=30000, weld=0.0001, maxTexture=1024, draco=true\n"
               "  render    size=768, engine=eevee|cycles, transparent=true, background=#ECECF1, samples=32,\n"
               "            views=[{\"name\":\"hero\",\"azimuth\":30,\"elevation\":20}]\n"
               "  build     size=640 (preview image size), background=#ECECF1 (preview backdrop)\n"
               "render:    --out shot.png writes shot-<view>.png per view.\n"
               "--preview: a path stem; writes <stem>-<view>.png. A rebuild replaces --out.\n"
               "views:     default front, right, back, left, top (three-quarter views).\n"
               "           azimuth 0 looks at the front (-Y side), 90 at the +X side.\n"
               "The result is JSON on stdout: outputs, stats, blender. Output folders are created.")
    ap.add_argument("op", choices=["status", "install"] + sorted(OPS))
    ap.add_argument("source", nargs="?", help="input model, or the bpy script for build")
    ap.add_argument("--out", help="output file")
    ap.add_argument("--preview", help="build: also render 5 views to <preview>-<view>.png")
    ap.add_argument("--opt", action="append", default=[], metavar="KEY=VALUE",
                    help="operation option; the value is read as JSON when it parses")
    ap.add_argument("--timeout", type=int)
    args = ap.parse_args(argv)
    try:
        if args.op == "status":
            print(json.dumps(status(), indent=2))
            return 0
        if args.op == "install":
            print(install(log=lambda line: print(line, flush=True)))
            return 0
        options = {}
        for pair in args.opt:
            key, _, raw = pair.partition("=")
            try:
                options[key] = json.loads(raw)
            except ValueError:
                options[key] = raw
        if args.preview:
            options["preview"] = os.path.abspath(args.preview)
        source = os.path.abspath(args.source) if args.source else None
        out = os.path.abspath(args.out) if args.out else None
        result = run(args.op, input=None if args.op == "build" else source, output=out, options=options,
                     script=source if args.op == "build" else None, timeout=args.timeout)
        result.pop("log", None)
        print(json.dumps(result, indent=2))
        return 0
    except BlenderError as error:
        print("blender: " + str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
