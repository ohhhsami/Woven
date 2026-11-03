"""Pictures, videos and embeds on board cards and catalog entries.

What a file is (by its bytes), a video's trim and poster (ffmpeg when the
machine has it), the embed for a YouTube, Vimeo or X link, and sending a file
with byte ranges (a <video> seeks with Range requests).

A video `<name>.mp4` keeps its poster beside it as `<name>.poster.jpg`.
Videos are cut to CLIP_S seconds, at most CLIP_H pixels tall and silent: on
the board they loop silently while on screen, and the catalog stays light.
Without ffmpeg a video is kept as it came (under MAX_VIDEO) and has no poster.
"""
from __future__ import annotations  # keep annotations 3.9-safe (daemon runs system py)

import json
import os
import re
import shutil
import subprocess
import urllib.parse
import urllib.request

IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".webp": "image/webp", ".gif": "image/gif"}
VIDEO_TYPES = {".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime"}
MAX_VIDEO = 40 * 1024 * 1024
CLIP_S = 15
CLIP_H = 720
POSTER = ".poster.jpg"


def sniff(data: bytes) -> str:
    """The extension a file's bytes say it is (".png", ".mp4", ...), or ""."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if data[4:8] == b"ftyp":
        return ".mov" if data[8:12] == b"qt  " else ".mp4"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return ".webm"
    return ""


def is_video(name: str) -> bool:
    return os.path.splitext(str(name or "").split("?", 1)[0])[1].lower() in VIDEO_TYPES


def poster_name(name: str) -> str:
    """`clip.mp4` -> `clip.poster.jpg` (also inside a URL)."""
    base = str(name or "").split("?", 1)[0]
    return os.path.splitext(base)[0] + POSTER


def content_type(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    return IMAGE_TYPES.get(ext) or VIDEO_TYPES.get(ext) or "application/octet-stream"


def ffmpeg():
    for p in (shutil.which("ffmpeg"), "/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"):
        if p and os.path.isfile(p):
            return p
    return None


def prepare_video(path: str) -> dict:
    """Trim a video in place to a silent clip (as .mp4) and draw its poster.
    Returns {"name": its file name now, "poster": the poster's name or ""}."""
    folder, name = os.path.split(path)
    bin_ = ffmpeg()
    if not bin_:
        return {"name": name, "poster": ""}
    stem = os.path.splitext(name)[0]
    out = os.path.join(folder, stem + ".clip.mp4")
    try:
        subprocess.run([bin_, "-y", "-v", "error", "-i", path, "-t", str(CLIP_S), "-an",
                        "-vf", "scale=-2:'min(%d,ih)'" % CLIP_H, "-c:v", "libx264", "-preset", "veryfast",
                        "-crf", "26", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out],
                       check=True, timeout=180, stdin=subprocess.DEVNULL, capture_output=True)
        final = os.path.join(folder, stem + ".mp4")
        if path != final and os.path.exists(path):
            os.remove(path)
        os.replace(out, final)
        path, name = final, stem + ".mp4"
    except Exception:
        if os.path.exists(out):
            os.remove(out)
    poster = os.path.join(folder, stem + POSTER)
    try:
        subprocess.run([bin_, "-y", "-v", "error", "-ss", "0.3", "-i", path, "-frames:v", "1",
                        "-q:v", "3", poster], check=True, timeout=60, stdin=subprocess.DEVNULL, capture_output=True)
    except Exception:
        try:
            subprocess.run([bin_, "-y", "-v", "error", "-i", path, "-frames:v", "1", "-q:v", "3", poster],
                           check=True, timeout=60, stdin=subprocess.DEVNULL, capture_output=True)
        except Exception:
            pass
    return {"name": name, "poster": os.path.basename(poster) if os.path.isfile(poster) else ""}


# ── embeds ─────────────────────────────────────────────────────────────────

_YT = re.compile(r"^https?://(?:www\.|m\.)?(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|embed/)|youtu\.be/)"
                 r"([A-Za-z0-9_-]{11})")
_VIMEO = re.compile(r"^https?://(?:www\.)?vimeo\.com/(?:video/)?(\d{5,12})")
_X = re.compile(r"^https?://(?:www\.|mobile\.)?(?:x|twitter)\.com/[A-Za-z0-9_]{1,20}/status/(\d{5,25})")


def embed_of(url: str):
    """{provider, embed, thumb} for a YouTube, Vimeo or X post link, else None.
    `thumb` is a still to show on the card ("" when the provider has none)."""
    url = str(url or "").strip()
    m = _YT.match(url)
    if m:
        vid = m.group(1)
        return {"provider": "YouTube", "thumb": "https://i.ytimg.com/vi/%s/hqdefault.jpg" % vid,
                "embed": "https://www.youtube-nocookie.com/embed/%s?autoplay=1&mute=1&loop=1&playlist=%s" % (vid, vid)}
    m = _VIMEO.match(url)
    if m:
        thumb = ""
        try:
            with urllib.request.urlopen("https://vimeo.com/api/oembed.json?url=" + urllib.parse.quote(url, safe=""),
                                        timeout=10) as r:
                thumb = (json.loads(r.read(200000).decode("utf-8", "replace")) or {}).get("thumbnail_url") or ""
        except Exception:
            pass
        return {"provider": "Vimeo", "thumb": thumb,
                "embed": "https://player.vimeo.com/video/%s?autoplay=1&muted=1&loop=1" % m.group(1)}
    m = _X.match(url)
    if m:
        return {"provider": "X", "thumb": "",
                "embed": "https://platform.twitter.com/embed/Tweet.html?id=%s&dnt=true" % m.group(1)}
    return None


EMBED_HOSTS = ("https://www.youtube-nocookie.com/embed/", "https://player.vimeo.com/video/",
               "https://platform.twitter.com/embed/Tweet.html")


def safe_embed(url: str) -> str:
    """An embed URL only when it is one of ours (cards render it in an iframe)."""
    url = str(url or "")
    return url if url.startswith(EMBED_HOSTS) else ""


# ── sending with byte ranges ───────────────────────────────────────────────

def send_file(h, path: str, ctype: str = "", cache: str = "") -> None:
    """Send a file, honouring a single `Range: bytes=a-b` (206) so video
    seeks; streamed in chunks, never read whole."""
    size = os.path.getsize(path)
    start, end, status = 0, size - 1, 200
    m = re.match(r"^bytes=(\d*)-(\d*)$", (h.headers.get("Range") or "").strip())
    if m and size:
        a, b = m.group(1), m.group(2)
        if a:
            start, end = int(a), min(int(b), size - 1) if b else size - 1
        elif b:
            start, end = max(0, size - int(b)), size - 1
        if start > end or start >= size:
            h.send_response(416)
            h.send_header("Content-Range", "bytes */%d" % size)
            h.send_header("Content-Length", "0")
            h.end_headers()
            return
        status = 206
    h.send_response(status)
    h.send_header("Content-Type", ctype or content_type(path))
    h.send_header("Accept-Ranges", "bytes")
    h.send_header("Content-Length", str(end - start + 1))
    if status == 206:
        h.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
    if cache:
        h.send_header("Cache-Control", cache)
    h.end_headers()
    if getattr(h, "command", "GET") == "HEAD":
        return
    with open(path, "rb") as f:
        f.seek(start)
        left = end - start + 1
        while left > 0:
            chunk = f.read(min(256 * 1024, left))
            if not chunk:
                break
            try:
                h.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError):
                return
            left -= len(chunk)
