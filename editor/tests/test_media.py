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


class SamplesTests(Workspace):
    """Several takes per find: captures with their page, generated takes,
    the user's keep or drop, "more like my keepers", and accepting only the
    keepers (captures into catalog/captured/, out of the repo)."""

    def setUp(self):
        super().setUp()
        self.ck = serve._caretaker
        self.scratch = Path(tempfile.mkdtemp(prefix="woven-muse-test-"))
        self.key = self.ck._run_record("muse", "test")
        self.pid = "material-sample-glow-ab12"
        d = self.work / ".caretaker" / "proposals" / self.pid
        d.mkdir(parents=True)
        md = ("---\ntitle: Sample glow\nimages:\n  - src: material-sample-glow.png\n    reason: the material\n---\n\n"
              "# Sample glow\n\n" + "A soft glowing material. " * 12 + "\n")
        (d / "material-sample-glow.md").write_text(md)
        (d / "material-sample-glow.png").write_bytes(PNG_1x1)
        (d / "proposal.json").write_text(json.dumps({
            "id": self.pid, "kind": "entry", "runKey": self.key, "job": "muse", "status": "draft", "taste": "mine",
            "family": "material", "slug": "material-sample-glow", "file": "material-sample-glow.md", "title": "Sample glow",
            "createdAt": 1, "images": [{"src": "material-sample-glow.png", "reason": "the material", "aspect": "1:1",
                                        "kind": "take"}]}))
        self.dir = d

    def tearDown(self):
        shutil.rmtree(self.scratch, ignore_errors=True)
        super().tearDown()

    def shot(self, name="shot.png", data=PNG_1x1):
        p = self.scratch / name
        p.write_bytes(data)
        return str(p)

    def test_captures_keep_their_page_and_the_caps_hold(self):
        add = lambda **kw: self.ck.add_media(self.key, dict({"proposal": self.pid, "path": self.shot(),  # noqa: E731
                                                              "source": "https://studio.example/work",
                                                              "caption": "A glowing panel by Studio Sample"}, **kw))
        s = add()["sample"]
        self.assertEqual((s["src"], s["type"], s["kind"], s["source"]), ("cap-1.png", "image", "capture",
                                                                         "https://studio.example/work"))
        for bad in ({"source": "studio.example"}, {"caption": "glow"}, {"path": self.shot("x.txt", b"<html>")}):
            with self.assertRaises(ValueError):
                add(**bad)
        with self.assertRaises(ValueError):
            self.ck.add_media(self.ck._run_record("muse", "other"), {"proposal": self.pid, "path": self.shot(),
                              "source": "https://a.example", "caption": "someone else's draft"})
        with patch.object(serve._taste, "_fetch", return_value=(PNG_1x1 + b"thumb", "image/png")):
            e = add(path=None, url="https://youtu.be/dQw4w9WgXcQ")["sample"]
        self.assertEqual((e["type"], e["src"]), ("embed", "cap-2.png"))
        self.assertTrue(e["embed"].startswith("https://www.youtube-nocookie.com/"))
        for _ in range(self.ck.SAMPLES_FIRST - 3):
            add()
        with self.assertRaises(ValueError):
            add()
        listed = next(p for p in self.ck.list_proposals("draft") if p["id"] == self.pid)
        self.assertTrue(all(i["exists"] for i in listed["images"]))
        packet = self.ck.drafts_text(ids=[self.pid])
        self.assertIn("image capture from https://studio.example/work", packet)
        self.assertIn("generated take", packet)

    def test_a_post_replaces_the_still_of_the_same_piece(self):
        base = {"proposal": self.pid, "source": "https://studio.example/work"}
        self.ck.add_media(self.key, dict(base, path=self.shot(), caption="A still of the glow transition"))
        r = self.ck.add_media(self.key, dict(base, url="https://x.com/sample/status/1234567890123",
                                             posterPath=self.shot("post.png"),
                                             caption="The glow transition, playing, in the studio's post"))
        self.assertEqual(r.get("replaced"), ["cap-1.png"], "the post shows the piece moving: its still goes")
        self.assertFalse((self.dir / "cap-1.png").exists())
        kept = [(i.get("type") or "take", i["src"]) for i in self.ck._load_prop(self.pid)["images"]]
        self.assertEqual(kept, [("take", "material-sample-glow.png"), ("embed", "cap-2.png")])
        with self.assertRaises(ValueError, msg="the still of a post already on the draft is refused"):
            self.ck.add_media(self.key, dict(base, path=self.shot(), caption="The same still once more"))
        other = self.ck.add_media(self.key, dict(base, path=self.shot("other.png", PNG_1x1 + b"another piece"),
                                                 caption="A different glowing panel"))
        self.assertEqual(other["sample"]["type"], "image")

    def test_a_draft_about_movement_asks_for_a_moving_sample(self):
        base = {"proposal": self.pid, "source": "https://studio.example/work"}
        still = dict(base, path=self.shot(), caption="A still of the glow transition")
        self.assertNotIn("next", self.ck.add_media(self.key, still), "a material draft may be stills only")
        self.assertNotIn("NO MOVING SAMPLE", self.ck.drafts_text(ids=[self.pid]))
        prop = self.ck._load_prop(self.pid)
        prop.update(family="motion", images=prop["images"][:1])
        self.ck._save_prop(prop)
        (self.dir / "cap-1.png").unlink()
        self.assertIn("only stills", self.ck.add_media(self.key, still)["next"])
        self.assertIn("NO MOVING SAMPLE", self.ck.drafts_text(ids=[self.pid]))
        r = self.ck.add_media(self.key, dict(base, url="https://x.com/sample/status/1234567890123",
                                             caption="The glow transition, playing, in the studio's post"))
        self.assertNotIn("next", r)
        packet = self.ck.drafts_text(ids=[self.pid])
        self.assertNotIn("NO MOVING SAMPLE", packet)
        self.assertIn("MOVES: plays https://platform.twitter.com/embed/", packet)
        check = self.ck.DELIVERABLES["entry"]["check"]
        self.assertIn("drop the picture, never the moving one", check)
        self.assertIn("NO MOVING SAMPLE gets `revise` once", check)

    def test_the_card_of_a_find_leads_with_what_moves(self):
        self._pending_with([
            {"src": "material-sample-glow.png", "reason": "the material", "kind": "take", "pick": 0},
            {"src": "", "reason": "the reel", "kind": "capture", "type": "embed", "pick": 0,
             "source": "https://studio.example/reel", "embed": "https://player.vimeo.com/video/123456?autoplay=1"}])
        card = {i["id"]: i for i in serve._taste.board()["items"]}["p:" + self.pid]
        self.assertEqual([m["type"] for m in card["images"]], ["embed", "image"])
        self.ck.set_sample(self.pid, {"sample": "material-sample-glow.png", "pick": 1})
        card = {i["id"]: i for i in serve._taste.board()["items"]}["p:" + self.pid]
        self.assertEqual([m["type"] for m in card["images"]], ["image", "embed"], "a keeper still leads")

    def _as_motion(self):
        prop = self.ck._load_prop(self.pid)
        prop["family"] = "motion"
        self.ck._save_prop(prop)

    def _video(self, **kw):
        body = dict({"proposal": self.pid, "src": "new", "reason": "The glow sweeping across the panel",
                     "prompt": "A dark glass panel fills the frame. A soft band of teal light sweeps slowly from "
                               "left to right across it and fades out at the right edge. Camera fixed."}, **kw)
        return self.ck.request_video(self.key, body)

    def test_a_generated_video_take(self):
        made = []

        def fake_video(prompt, aspect, out):
            made.append((aspect, out))
            Path(out).write_bytes(b"\x00\x00\x00\x18ftypisom" + b"\0" * 64)
            Path(media.poster_name(out)).write_bytes(PNG_1x1)
            return os.path.basename(out)
        route = {"ok": True, "provider": "fal", "model": "sample/clip", "label": "fal sample/clip"}
        with patch.object(self.ck, "_video_route", return_value=route), \
                patch.object(self.ck, "_generate_video", fake_video):
            with self.assertRaises(ValueError, msg="a material draft gets image takes only"):
                self._video()
            self._as_motion()
            self.assertIn("NO MOVING SAMPLE", self.ck.drafts_text(ids=[self.pid]))
            with self.assertRaises(ValueError, msg="a prompt that says nothing about the motion"):
                self._video(prompt="a glowing panel")
            r = self._video()
            self.assertEqual((r.get("ok"), r.get("src"), r.get("type")), (True, "material-sample-glow-take-1.mp4", "video"), r)
            self.assertEqual(made[0][0], "16:9")
            take = self.ck._load_prop(self.pid)["images"][-1]
            self.assertEqual((take["kind"], take["type"], take["model"]), ("take", "video", "sample/clip"))
            packet = self.ck.drafts_text(ids=[self.pid])
            self.assertNotIn("NO MOVING SAMPLE", packet)
            self.assertIn("generated take; MOVES: plays as a video on the board", packet)
            self.assertIn(str(self.dir / "material-sample-glow-take-1.poster.jpg"), packet, "checked by its still")
            with self.assertRaises(ValueError, msg="one generated video per draft"):
                self._video()
            with self.assertRaises(ValueError, msg="a video is never drawn again as a picture"):
                self.ck.request_image(self.key, {"proposal": self.pid, "src": "material-sample-glow-take-1.mp4",
                                                 "prompt": "A dark smoky glowing material, deep teal light, close up."})
            card = {i["id"]: i for i in serve._taste.board()["items"]}
            self.ck._save_prop(dict(self.ck._load_prop(self.pid), status="pending"))
            card = {i["id"]: i for i in serve._taste.board()["items"]}["p:" + self.pid]
            self.assertEqual((card["images"][0]["type"], card["images"][0]["kind"]), ("video", "take"),
                             "the card leads with the clip")
            self.ck.accept(self.pid)
        cap = self.install / "catalog" / "captured" / "material-sample-glow"
        self.assertTrue((cap / "material-sample-glow-take-1.mp4").is_file(), "a generated video stays out of the repo")
        self.assertTrue((cap / "material-sample-glow-take-1.poster.jpg").is_file())
        self.assertTrue((self.install / "catalog" / "material-sample-glow.png").is_file(), "a picture sits by the entry")
        fm, _ = self.ck._frontmatter((self.install / "catalog" / "material-sample-glow.md").read_text())
        clip = self.ck._fm_images(fm)[-1]
        self.assertEqual((clip["type"], clip["poster"]),
                         ("video", "catalog/captured/material-sample-glow/material-sample-glow-take-1.poster.jpg"))

    def test_video_takes_hold_their_cap_and_a_failed_one_leaves_no_trace(self):
        self._as_motion()
        route = {"ok": True, "provider": "fal", "model": "sample/clip", "label": "fal sample/clip"}

        def broken(prompt, aspect, out):
            raise RuntimeError("the video model returned no video")
        with patch.object(self.ck, "_video_route", return_value={"ok": False, "reason": self.ck.NO_VIDEO}):
            with self.assertRaises(ValueError, msg="no fal key"):
                self._video()
            self.assertNotIn("Video takes", self.ck.worker_text(self.key))
        with patch.object(self.ck, "_video_route", return_value=route), \
                patch.object(self.ck, "_generate_video", broken):
            brief = self.ck.worker_text(self.key)
            self.assertIn("Video takes: A draft in Motion scenes or Shaders", brief)
            self.assertIn("at most 2 this run", brief)
            self.assertIn("/__caretaker/video?run=" + self.key, brief)
            for _ in range(2):
                r = self._video()
                self.assertEqual(r.get("ok"), False, r)
                self.assertEqual(len(self.ck._load_prop(self.pid)["images"]), 1, "the clip that failed is gone")
            with self.assertRaises(ValueError, msg="the run's cap counts what was asked for"):
                self._video()
            self.ck.set_config({"jobs": {"muse": {"maxVideos": 0}}})
            self.assertNotIn("Video takes", self.ck.worker_text(self.key))
            self.assertEqual(self.ck.load()["config"]["muse"]["maxVideos"], 0)

    def test_the_video_route_renders_from_a_prompt_alone(self):
        key = patch.object(serve, "_resolve_provider_key", lambda p: "k" if p == "fal" else "")
        for picked, want in (({}, "fal-ai/veo3.1"),
                             ({"video": {"provider": "fal", "model": "fal-ai/kling-video/v2.6/pro/image-to-video"}},
                              "fal-ai/kling-video/v2.5-turbo/pro/text-to-video"),
                             ({"video": {"provider": "higgsfield", "model": "dop-turbo"}}, "fal-ai/veo3.1"),
                             ({"video": {"provider": "fal", "model": "fal-ai/luma-dream-machine/ray-2"}},
                              "fal-ai/luma-dream-machine/ray-2")):
            with key, patch.object(serve, "_default_providers_get", return_value=picked):
                self.assertEqual(self.ck._video_route().get("model"), want, picked)
        with patch.object(serve, "_resolve_provider_key", return_value=""):
            self.assertEqual(self.ck._video_route(), {"ok": False, "reason": self.ck.NO_VIDEO})

    def test_new_text_keeps_the_samples_added_since(self):
        self.ck.add_media(self.key, {"proposal": self.pid, "path": self.shot(), "source": "https://studio.example/work",
                                     "caption": "A glowing panel by Studio Sample"})
        self.ck.add_media(self.key, {"proposal": self.pid, "url": "https://x.com/sample/status/1234567890123",
                                     "source": "https://studio.example/work",
                                     "caption": "The glow transition, playing, in the studio's post"})
        md = (self.dir / "material-sample-glow.md").read_text().replace("A soft glowing", "A soft, warm glowing")
        self.ck.revise_proposal(self.pid, {"markdown": md})
        imgs = self.ck._load_prop(self.pid)["images"]
        self.assertEqual([(i.get("kind"), i.get("type") or "image", i["src"]) for i in imgs],
                         [("take", "image", "material-sample-glow.png"), ("capture", "image", "cap-1.png"),
                          ("capture", "embed", "")])

    @unittest.skipUnless(FFMPEG, "ffmpeg not installed")
    def test_a_captured_video_gets_its_poster(self):
        v = self.scratch / "reel.mp4"
        tiny_video(str(v))
        s = self.ck.add_media(self.key, {"proposal": self.pid, "path": str(v), "source": "https://studio.example/reel",
                                         "caption": "The studio's material reel"})["sample"]
        self.assertEqual((s["type"], s["src"]), ("video", "cap-1.mp4"))
        self.assertTrue((self.dir / "cap-1.poster.jpg").is_file())

    def test_new_takes_and_picks(self):
        def fake_png(prompt, aspect, out):
            Path(out).write_bytes(PNG_1x1)
        with patch.object(self.ck, "_generate_png", fake_png):
            r = self.ck.request_image(self.key, {"proposal": self.pid, "src": "new", "reason": "A darker take",
                                                 "prompt": "A dark smoky glowing material, deep teal light, close up, studio."})
        self.assertTrue(r.get("ok"), r)
        prop = self.ck._load_prop(self.pid)
        self.assertEqual([i["src"] for i in prop["images"]], ["material-sample-glow.png", "material-sample-glow-take-1.png"])
        self.ck.set_sample(self.pid, {"sample": "material-sample-glow-take-1.png", "pick": 1})
        self.ck.set_sample(self.pid, {"sample": "material-sample-glow.png", "pick": -1})
        self.assertIn("Generated takes: kept 1, dropped 1", "".join(self.ck._memory_blocks()))
        self.ck.set_sample(self.pid, {"sample": "material-sample-glow.png", "drop": True})
        self.assertFalse((self.dir / "material-sample-glow.png").exists(), "a dropped sample's file goes")
        with self.assertRaises(ValueError):
            self.ck.set_sample(self.pid, {"sample": "nope.png", "pick": 1})

    def _pending_with(self, images):
        prop = self.ck._load_prop(self.pid)
        prop.update(status="pending", images=images)
        self.ck._save_prop(prop)

    @unittest.skipUnless(FFMPEG, "ffmpeg not installed")
    def test_accept_keeps_only_keepers_and_captures_go_to_captured(self):
        v = self.scratch / "reel.mp4"
        tiny_video(str(v))
        self.ck.add_media(self.key, {"proposal": self.pid, "path": str(v), "source": "https://studio.example/reel",
                                     "caption": "The studio's material reel"})
        prop = self.ck._load_prop(self.pid)
        self._pending_with([dict(i, pick=1 if i["src"] == "cap-1.mp4" else -1) for i in prop["images"]])
        board = {i["id"]: i for i in serve._taste.board()["items"]}["p:" + self.pid]
        self.assertEqual([m["key"] for m in board["images"]], ["cap-1.mp4", "material-sample-glow.png"], "keepers lead")
        self.assertEqual((board["images"][0]["pick"], board["images"][0]["kind"]), (1, "capture"))
        self.ck.accept(self.pid)
        lib = self.install / "catalog"
        self.assertFalse((lib / "material-sample-glow.png").exists(), "a dropped take is not added")
        cap = lib / "captured" / "material-sample-glow"
        self.assertTrue((cap / "cap-1.mp4").is_file() and (cap / "cap-1.poster.jpg").is_file())
        fm, _ = self.ck._frontmatter((lib / "material-sample-glow.md").read_text())
        imgs = self.ck._fm_images(fm)
        self.assertEqual(imgs, [{"src": "catalog/captured/material-sample-glow/cap-1.mp4", "reason": "The studio's material reel",
                                 "type": "video", "poster": "catalog/captured/material-sample-glow/cap-1.poster.jpg",
                                 "source": "https://studio.example/reel"}])
        entry = next(i for i in serve._taste.board()["items"] if i["id"] == "e:material-sample-glow")
        self.assertEqual((entry["images"][0]["type"], entry["images"][0]["source"]), ("video", "https://studio.example/reel"))
        self.assertTrue(entry["images"][0]["thumb"], "the poster is its still")
        shutil.rmtree(lib / "captured")
        self.ck.reinstall_accepted()
        self.assertTrue((cap / "cap-1.mp4").is_file(), "restored after an app update")

    def test_more_like_my_keepers(self):
        self._pending_with([{"src": "material-sample-glow.png", "reason": "the material", "kind": "take", "pick": 0}])
        with self.assertRaises(ValueError):
            self.ck.more_takes(self.pid)
        self._pending_with([{"src": "material-sample-glow.png", "reason": "the material", "kind": "take", "pick": 1}])
        with patch.object(self.ck, "_spawn_worker", return_value="rid"), \
                patch.object(self.ck, "availability", return_value={"muse": {"ok": True}}):
            key = self.ck.more_takes(self.pid)["runKey"]
            with self.assertRaises(ValueError):
                self.ck.more_takes(self.pid)
        self.assertEqual(self.ck._load_prop(self.pid)["moreRun"], key)
        brief = self.ck.worker_text(key)
        self.assertIn("more takes", brief)
        self.assertIn("## Kept (more like these)", brief)
        self.assertIn(str(self.dir / "material-sample-glow.png"), brief)
        for _ in range(self.ck.MORE_TAKES):
            s = self.ck.add_media(key, {"proposal": self.pid, "path": self.shot(), "source": "https://a.example/x",
                                        "caption": "Another glowing panel"})["sample"]
            self.assertTrue(s["new"])
        with self.assertRaises(ValueError):
            self.ck.add_media(key, {"proposal": self.pid, "path": self.shot(), "source": "https://a.example/x",
                                    "caption": "One too many glowing panels"})
        self.assertEqual(self.ck._load_prop(self.pid)["status"], "pending", "the find stays on the board")
