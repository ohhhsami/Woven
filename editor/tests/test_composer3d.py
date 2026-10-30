"""Scene bounds, project isolation, atomic renders and video-conditioned payloads."""
import ast
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

EDITOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EDITOR))
sys.path.insert(0, str(EDITOR / "tests"))
import render3d
import video_draft
import composer3d_fixture as fixture

DOC = {"v": 1, "duration": 3, "fps": 24, "width": 1280, "height": 720,
       "objects": [{"id": "box", "kind": "box"}]}


class ComposerTests(unittest.TestCase):
    def test_bounded_render_settings(self):
        self.assertEqual(render3d.validate_document(DOC, fixture.ROOT), DOC)
        for key, value in [("duration", 500), ("fps", 120), ("width", 9999), ("height", 721), ("duration", float("nan"))]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                render3d.validate_document({**DOC, key: value}, fixture.ROOT)

    def test_sources_cannot_escape_project(self):
        for src in ["/etc/passwd", "source/../../editor/app.js", "http://127.0.0.1:5731/source/other.glb", "source/missing.glb"]:
            doc = {**DOC, "objects": [{"id": "model", "kind": "model", "src": src}]}
            with self.subTest(src=src), self.assertRaises(ValueError):
                render3d.validate_document(doc, fixture.ROOT)

    def test_render_publishes_only_after_success(self):
        h = object.__new__(fixture.Fixture)
        h._reply = lambda status, body: (status, body)
        h.server = type("Server", (), {"server_address": ("127.0.0.1", 12345)})()
        output = "source/demo/video/composer3d-test.mp4"
        target = fixture.ROOT / output
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"previous-render")
        h._read_json_body = lambda **kw: {"document": DOC, "output": output}
        with patch("render3d.render", side_effect=RuntimeError("failed frame")):
            self.assertEqual(h._render_3d({"project": ["fixture"]})[0], 500)
        self.assertEqual(target.read_bytes(), b"previous-render")
        def produce(doc, staging, *args):
            Path(staging).write_bytes(b"new-render")
            return {"frames": 72}
        with patch("render3d.render", side_effect=produce):
            status, body = h._render_3d({"project": ["fixture"]})
        self.assertEqual(status, 200)
        self.assertEqual(body["frames"], 72)
        self.assertEqual(target.read_bytes(), b"new-render")
        self.assertEqual(h._render_3d({})[0], 400)
        h._read_json_body = lambda **kw: {"document": DOC, "output": "source/../editor/movie.mp4"}
        self.assertEqual(h._render_3d({"project": ["fixture"]})[0], 400)
        target.unlink()

    def test_draft_payload_uses_video_not_image_fields(self):
        body = video_draft.payload(video_draft.MODEL, "Make it cinematic", {"video_url": "data:video/mp4;base64,AAAA", "image_url": "wrong", "duration": 9, "fps": 24})
        self.assertEqual(set(body), {"prompt", "video_url", "keep_audio"})
        with self.assertRaises(ValueError):
            video_draft.payload("fal-ai/veo3.1", "prompt", {"video_url": "draft.mp4"})
        with self.assertRaises(ValueError):
            video_draft.payload(video_draft.MODEL, "prompt", {})

    def test_provider_dispatch_passes_entire_video(self):
        tree = ast.parse((EDITOR / "serve.py").read_text())
        method = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_fal_generate_video")
        calls = []
        ns = {"_fal_queue_request": lambda key, model, body, **kw: calls.append((model, body)) or {"video": {"url": "result"}},
              "_fal_extract_video_url": lambda result: result["video"]["url"], "_download_bytes": lambda url: b"video"}
        exec(compile(ast.Module(body=[method], type_ignores=[]), "video-renderer", "exec"), ns)
        output = ns["_fal_generate_video"]("fake-key", "Restyle @Video1", video_draft.MODEL, "16:9", {"video_url": "data:video/mp4;base64,AAAA"})
        self.assertEqual(output, b"video")
        self.assertEqual(calls[0][1]["video_url"], "data:video/mp4;base64,AAAA")
        self.assertNotIn("image_url", calls[0][1])

    def test_saved_draft_metadata_and_mime(self):
        path = fixture.ROOT / "source/demo/video/composer3d-shot.mp4"
        if not path.exists():
            self.skipTest("Run the browser render fixture first")
        uri = video_draft.file_uri(str(path))
        self.assertTrue(uri.startswith("data:video/mp4;base64,"))


if __name__ == "__main__":
    unittest.main()
