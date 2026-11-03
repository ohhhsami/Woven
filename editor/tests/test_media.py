"""Videos and embeds on the board: what a file is, a video's trim and poster,
embed links, byte-range sending, video and embed pins, and removing a find
the user already turned down."""
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_taste import PNG_1x1, Workspace, serve, taste  # noqa: E402

import media  # noqa: E402

FFMPEG = media.ffmpeg()


def tiny_video(path, seconds=2):
    subprocess.run([FFMPEG, "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=10",
                    "-f", "lavfi", "-i", "sine=frequency=440", "-t", str(seconds), "-shortest",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", path], check=True)


class FakeHandler:
    def __init__(self, headers=None, body=b"", command="GET"):
        self.headers = dict(headers or {})
        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self.command = command
        self.status, self.sent = None, {}

    def send_response(self, code):
        self.status = code

    def send_header(self, k, v):
        self.sent[k] = v

    def end_headers(self):
        pass

    def _reply(self, code, obj):
        self.status, self.reply = code, obj


class MediaTests(unittest.TestCase):
    def test_sniff_by_bytes(self):
        self.assertEqual(media.sniff(PNG_1x1), ".png")
        self.assertEqual(media.sniff(b"\x00\x00\x00\x18ftypisom" + b"\0" * 8), ".mp4")
        self.assertEqual(media.sniff(b"\x00\x00\x00\x14ftypqt  " + b"\0" * 8), ".mov")
        self.assertEqual(media.sniff(b"\x1a\x45\xdf\xa3" + b"\0" * 8), ".webm")
        self.assertEqual(media.sniff(b"<html>"), "")
        self.assertTrue(media.is_video("/catalog/captured/x/clip.mp4?v=1"))
        self.assertEqual(media.poster_name("/__taste/file/o--1/video-1.mp4"), "/__taste/file/o--1/video-1.poster.jpg")

    def test_embeds(self):
        yt = media.embed_of("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10")
        self.assertEqual(yt["provider"], "YouTube")
        self.assertTrue(yt["embed"].startswith("https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ"))
        self.assertIn("i.ytimg.com", yt["thumb"])
        self.assertEqual(media.embed_of("https://youtu.be/dQw4w9WgXcQ")["provider"], "YouTube")
        x = media.embed_of("https://x.com/someone/status/1234567890123")
        self.assertIn("Tweet.html?id=1234567890123", x["embed"])
        self.assertIsNone(media.embed_of("https://example.com/watch?v=1"))
        self.assertEqual(media.safe_embed("https://evil.example/embed"), "", "only our players render")

    def test_range_requests(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "clip.mp4")
            Path(p).write_bytes(bytes(range(256)) * 4)
            h = FakeHandler({"Range": "bytes=10-19"})
            media.send_file(h, p)
            self.assertEqual(h.status, 206)
            self.assertEqual(h.sent["Content-Range"], "bytes 10-19/1024")
            self.assertEqual(h.wfile.getvalue(), bytes(range(10, 20)))
            self.assertEqual(h.sent["Content-Type"], "video/mp4")
            h = FakeHandler({"Range": "bytes=-4"})
            media.send_file(h, p)
            self.assertEqual(h.wfile.getvalue(), bytes(range(252, 256)))
            h = FakeHandler()
            media.send_file(h, p)
            self.assertEqual((h.status, h.sent["Accept-Ranges"], len(h.wfile.getvalue())), (200, "bytes", 1024))
            h = FakeHandler({"Range": "bytes=5000-"})
            media.send_file(h, p)
            self.assertEqual(h.status, 416)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    @unittest.skipUnless(FFMPEG, "ffmpeg not installed")
    def test_video_is_trimmed_silent_with_a_poster(self):
        d = tempfile.mkdtemp()
        try:
            src = os.path.join(d, "video-1.mov")
            tiny_video(src.replace(".mov", ".tmp.mp4"), seconds=3)
            os.replace(src.replace(".mov", ".tmp.mp4"), src)
            with patch.object(media, "CLIP_S", 1):
                out = media.prepare_video(src)
            self.assertEqual(out, {"name": "video-1.mp4", "poster": "video-1.poster.jpg"})
            self.assertFalse(os.path.exists(src), "the original is replaced")
            probe = subprocess.run([FFMPEG.replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries",
                                    "stream=codec_type:format=duration", "-of", "json", os.path.join(d, "video-1.mp4")],
                                   capture_output=True, text=True).stdout
            info = json.loads(probe)
            self.assertEqual([s["codec_type"] for s in info["streams"]], ["video"], "silent")
            self.assertLessEqual(float(info["format"]["duration"]), 1.3)
            self.assertEqual(media.sniff(Path(d, "video-1.poster.jpg").read_bytes()), ".jpg")
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_without_ffmpeg_the_video_is_kept(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "video-1.webm")
            Path(p).write_bytes(b"\x1a\x45\xdf\xa3" + b"\0" * 64)
            with patch.object(media, "ffmpeg", return_value=None):
                self.assertEqual(media.prepare_video(p), {"name": "video-1.webm", "poster": ""})
            self.assertTrue(os.path.exists(p))
        finally:
            shutil.rmtree(d, ignore_errors=True)


class PinTests(Workspace):
    def setUp(self):
        super().setUp()
        p = patch.object(serve._caretaker, "pins_added", create=True)
        p.start()
        self.patches.append(p)

    @unittest.skipUnless(FFMPEG, "ffmpeg not installed")
    def test_a_dropped_video_is_a_video_pin(self):
        d = tempfile.mkdtemp()
        try:
            v = os.path.join(d, "clip.mp4")
            tiny_video(v)
            data = Path(v).read_bytes()
        finally:
            shutil.rmtree(d, ignore_errors=True)
        h = FakeHandler({"Content-Length": str(len(data))}, data)
        item = taste.create_own_file(h, {"name": ["Studio reel.mp4"], "taste": ["mine"]})["item"]
        self.assertEqual(item["title"], "Studio reel")
        m = item["images"][0]
        self.assertEqual((m["type"], m["exists"]), ("video", True))
        self.assertTrue(m["poster"].endswith("video-1.poster.jpg") and m["thumb"])
        self.assertEqual((m["w"], m["h"]), (320, 180), "size from the poster")
        board_item = next(i for i in taste.board()["items"] if i["id"] == item["id"])
        self.assertEqual(len(board_item["images"]), 1, "the poster is not a second picture")
        self.assertTrue(taste.thumb(m["src"], 240).endswith(".jpg"), "a video's thumbnail is its poster")

    def test_files_that_are_not_media_are_refused(self):
        h = FakeHandler({"Content-Length": "6"}, b"<html>")
        with self.assertRaises(ValueError):
            taste.create_own_file(h, {"name": ["x.mp4"]})

    def test_a_youtube_link_is_an_embed_pin(self):
        with patch.object(taste, "_fetch", return_value=(PNG_1x1, "image/png")) as f:
            item = taste.create_own({"url": "https://youtu.be/dQw4w9WgXcQ"})["item"]
        f.assert_called_once()
        m = item["images"][0]
        self.assertEqual(m["type"], "embed")
        self.assertTrue(m["embed"].startswith("https://www.youtube-nocookie.com/embed/"))
        self.assertTrue(m["thumb"], "its still shows on the card")
        self.assertEqual(item["title"], "YouTube post")
        with patch.object(taste, "_fetch", side_effect=AssertionError("X has no public still")):
            x = taste.create_own({"url": "https://x.com/someone/status/1234567890123"})["item"]
        self.assertEqual((x["images"][0]["type"], x["images"][0]["src"]), ("embed", ""))


class RemoveTurnedDownTests(Workspace):
    def test_a_turned_down_find_leaves_the_board_and_comes_back(self):
        ck = serve._caretaker
        d = self.work / ".caretaker" / "proposals" / "aesthetic-sample-no"
        d.mkdir(parents=True)
        (d / "proposal.json").write_text(json.dumps({
            "id": "aesthetic-sample-no", "kind": "entry", "family": "aesthetic", "status": "rejected",
            "title": "Sample no", "slug": "aesthetic-sample-no", "images": [], "createdAt": 1, "decidedAt": 2}))
        ids = lambda: [i["id"] for i in taste.board()["items"]]  # noqa: E731
        self.assertIn("p:aesthetic-sample-no", ids())
        self.assertEqual(taste.remove_cards(["p:aesthetic-sample-no"])["removed"], ["p:aesthetic-sample-no"])
        self.assertNotIn("p:aesthetic-sample-no", ids())
        self.assertIn("p:aesthetic-sample-no", [r["id"] for r in taste.board()["removed"]])
        self.assertEqual(ck._load_prop("aesthetic-sample-no")["status"], "rejected", "the no stays")
        taste.restore_cards(["p:aesthetic-sample-no"])
        self.assertIn("p:aesthetic-sample-no", ids())


if __name__ == "__main__":
    unittest.main()
