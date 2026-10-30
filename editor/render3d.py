"""Bounded, deterministic 3D draft rendering for project app nodes."""
import json
import math
import os
from pathlib import Path
import shutil
import signal
import subprocess
import threading

_RENDER_SLOT = threading.BoundedSemaphore(1)


def validate_document(document, project_root):
    if not isinstance(document, dict):
        raise ValueError("document must be a 3D composition")
    d = json.loads(json.dumps(document, allow_nan=False))
    def number(key, low, high):
        value = d.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError(f"{key} must be between {low} and {high}")
        return value
    number("duration", 1, 15)
    fps = number("fps", 24, 30)
    if fps not in (24, 30):
        raise ValueError("Frame rate must be 24 or 30")
    for key in ("width", "height"):
        value = number(key, 240, 1920)
        if value % 2:
            raise ValueError("Render dimensions must be even")
    if d["width"] * d["height"] > 1920 * 1080:
        raise ValueError("Render size is limited to 1080p")
    objects = d.get("objects")
    if not isinstance(objects, list) or len(objects) > 100:
        raise ValueError("A shot supports up to 100 objects")
    root = Path(project_root).resolve()
    seen = set()
    for obj in objects:
        if not isinstance(obj, dict) or obj.get("kind") not in ("model", "scene", "image", "box", "sphere"):
            raise ValueError("Unknown scene object")
        if not isinstance(obj.get("id"), str) or not obj["id"] or obj["id"] in seen:
            raise ValueError("Scene objects need unique IDs")
        seen.add(obj["id"])
        if obj["kind"] in ("box", "sphere"):
            continue
        source = obj.get("src", "")
        if not isinstance(source, str) or not source.startswith("source/"):
            raise ValueError("Import scene assets into the project before rendering")
        resolved = (root / source).resolve()
        if not resolved.is_relative_to(root / "source") or not resolved.is_file():
            raise ValueError("A scene asset is missing or outside this project")
    return d


def render(document, output_path, project_root, origin, project_id=""):
    """Render into a staging file; callers publish it under their history bracket."""
    d = validate_document(document, project_root)
    ffmpeg = shutil.which("ffmpeg")
    node = shutil.which("node")
    if not ffmpeg or not node:
        raise ValueError("3D video rendering needs Node.js and ffmpeg installed on this machine")
    if not _RENDER_SLOT.acquire(blocking=False):
        raise ValueError("Another 3D render is running. Try again when it finishes")
    try:
        script = Path(__file__).parent / "tools/composer3d/render.cjs"
        process = subprocess.Popen([node, str(script)], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        try:
            _, errors = process.communicate(input=json.dumps({
            "document": d, "origin": origin, "projectId": project_id,
            "output": str(output_path), "ffmpeg": ffmpeg,
            }), timeout=300)
        except subprocess.TimeoutExpired:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGTERM)
            else:
                process.kill()
            try:
                process.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                if os.name == "posix":
                    os.killpg(process.pid, signal.SIGKILL)
                else:
                    process.kill()
                process.communicate()
            raise RuntimeError("3D rendering exceeded five minutes. Try a shorter shot") from None
        if process.returncode:
            raise RuntimeError((errors or "3D render failed")[-1600:])
        if not os.path.isfile(output_path) or os.path.getsize(output_path) < 100:
            raise RuntimeError("The renderer did not produce a video")
        return {"frames": round(d["duration"] * d["fps"]), "fps": d["fps"],
                "width": d["width"], "height": d["height"], "size": os.path.getsize(output_path)}
    finally:
        _RENDER_SLOT.release()
