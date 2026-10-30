"""Validation and provider payload for video-conditioned generation."""
import base64
import json
import os
import shutil
import subprocess

MODEL = "fal-ai/kling-video/o3/pro/video-to-video/edit"


def file_uri(path):
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".mp4", ".mov"):
        raise ValueError("Draft input must be an MP4 or MOV video")
    if os.path.getsize(path) > 200 * 1024 * 1024:
        raise ValueError("Draft input must be smaller than 200 MB")
    probe = shutil.which("ffprobe")
    if not probe:
        raise ValueError("Install ffmpeg to validate the input video")
    result = subprocess.run([probe, "-v", "error", "-show_streams", "-show_format", "-of", "json", path], capture_output=True, text=True, timeout=20)
    if result.returncode:
        raise ValueError("The draft video could not be read")
    metadata = json.loads(result.stdout)
    stream = next((s for s in metadata.get("streams", []) if s.get("codec_type") == "video"), None)
    duration = float(metadata.get("format", {}).get("duration", 0))
    if not stream or not 3 <= duration <= 15.05:
        raise ValueError("Video generation needs a draft between 3 and 15 seconds")
    if min(stream.get("width", 0), stream.get("height", 0)) < 720 or max(stream.get("width", 0), stream.get("height", 0)) > 3840:
        raise ValueError("Video generation needs a draft with dimensions between 720 and 3840 pixels")
    mime = "video/mp4" if ext == ".mp4" else "video/quicktime"
    with open(path, "rb") as source:
        return "data:" + mime + ";base64," + base64.b64encode(source.read()).decode("ascii")


def payload(model, prompt, options):
    if model != MODEL:
        raise ValueError("Choose Kling O3 Edit Video to generate from a draft video")
    source = options.get("video_url")
    if not isinstance(source, str) or not source:
        raise ValueError("Connect a rendered draft video to this video generation node")
    body = {"prompt": prompt, "video_url": source, "keep_audio": bool(options.get("keep_audio", False))}
    if options.get("image_urls"):
        refs = options["image_urls"]
        if not isinstance(refs, list) or len(refs) > 4 or not all(isinstance(u, str) for u in refs):
            raise ValueError("Use up to four appearance reference images")
        body["image_urls"] = refs
    return body
