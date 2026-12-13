"""Exercise canvas asset request contracts with generated local image fixtures."""
import base64
from contextlib import ExitStack, nullcontext
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import serve


def png(alpha=255, transparent_edge=False):
    image = Image.new("RGBA", (32, 32), (141, 90, 12, alpha))
    if transparent_edge:
        image.paste((0, 0, 0, 0), (0, 0, 8, 32))
    buf = BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


class ImageRequests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.mock("resolve_project_root", return_value=str(self.root))
        self.mock("_resolve_provider_key", return_value="fixture")
        self.mock("_default_providers_get", return_value={"image": {"provider": "nanobanana", "model": "gemini-nano-banana-3"}})
        self.mock("_history_scope_bracket", return_value=nullcontext())
        self.mock("_judge_config", return_value={})
        self.mock("_failover_ladder", side_effect=lambda skill, p, m, k, need: [(p, m, k)])
        self.http = self.mock("_json_post")
        self.remove = self.mock("_local_rembg_bytes", return_value=png(transparent_edge=True))
        self.output = self.root / "source/main/subject.png"
        self.output.parent.mkdir(parents=True)
        self.source = self.output.with_name("reference.png")
        self.source.write_bytes(png())

    def mock(self, name, **kwargs):
        return self.stack.enter_context(patch.object(serve, name, **kwargs))

    def request(self, **fields):
        body = {"skill": "generate-image", "prompt": "a figure", "output": "source/main/subject.png",
                "medium": "raster-foreground", "options": {"cutout": True}, **fields}
        raw = json.dumps(body).encode()
        handler = Mock(headers={"Content-Length": str(len(raw))}, rfile=BytesIO(raw))
        serve.H._asset_generate(handler, {"project": ["demo"]})
        return handler._reply.call_args.args

    def gemini_response(self, image):
        self.http.return_value = {"steps": [
            {"type": "user_input", "content": [{"type": "image", "data": "IGNORED="}]},
            {"type": "model_output", "content": [{"type": "image", "data": base64.b64encode(image).decode()}]},
        ]}

    def test_configured_gemini_edits_with_native_alpha(self):
        image = png(transparent_edge=True)
        self.gemini_response(image)
        code, result = self.request(input_path="source/main/reference.png", aspect="3:2")
        self.assertEqual((code, result["model"]), (200, "gemini-nano-banana-3"))
        url, headers, body = self.http.call_args.args
        self.assertTrue(url.endswith("/v1beta/interactions"))
        self.assertEqual(headers["Api-Revision"], "2026-05-20")
        self.assertEqual(body["response_format"], {"type": "image", "aspect_ratio": "3:2", "background": "transparent", "mime_type": "image/png"})
        self.assertEqual(base64.b64decode(body["input"][0]["data"]), self.source.read_bytes())
        self.assertEqual(self.output.read_bytes(), image)
        self.remove.assert_not_called()

    def test_fallback_verifies_before_overwriting(self):
        opaque = png()
        self.gemini_response(opaque)
        self.assertEqual(self.request()[0], 200)
        self.remove.assert_called_once_with(opaque)
        previous = self.output.read_bytes()
        self.remove.return_value = png(alpha=0)
        self.assertEqual(self.request()[0], 500)
        self.assertEqual(self.output.read_bytes(), previous)

    def test_ordinary_generation_and_explicit_import_cleanup(self):
        self.gemini_response(png())
        self.assertEqual(self.request(options={})[0], 200)
        self.assertNotIn("background", self.http.call_args.args[2]["response_format"])
        self.remove.assert_not_called()
        fields = dict(skill="rembg", provider="local", model="u2net", options={}, input_path="source/main/reference.png")
        self.assertEqual(self.request(**fields)[0], 200)
        self.remove.assert_called_once_with(self.source.read_bytes(), "u2net")

    def test_unsupported_reference_mask_and_codec_are_rejected(self):
        uri = "data:image/png;base64," + base64.b64encode(png()).decode()
        for fields in [
            {"provider": "fal", "model": "fal-ai/flux/schnell", "input_data_uri": uri},
            {"mask_data_uri": uri, "input_data_uri": uri},
            {"options": {"background": "transparent", "output_format": "webp"}},
            {"output": "source/main/subject.jpg"},
        ]:
            with self.subTest(fields=list(fields)):
                self.assertEqual(self.request(**fields)[0], 400)
        self.http.assert_not_called()

    def test_openai_mask_and_alpha_reach_edit_transport(self):
        edit = self.mock("_openai_edit_image", return_value=png(transparent_edge=True))
        uri = "data:image/png;base64," + base64.b64encode(png()).decode()
        self.assertEqual(self.request(provider="openai", model="gpt-image-2.6-flare",
                                      input_data_uri=uri, mask_data_uri=uri)[0], 200)
        self.assertEqual(edit.call_args.args[-1], {"background": "transparent", "output_format": "png"})
        self.assertEqual(edit.call_args.kwargs["mask_bytes"], png())
        self.remove.assert_not_called()

    def test_openai_wire_format_for_generate_and_edit(self):
        encoded = base64.b64encode(png(transparent_edge=True)).decode()
        response = json.dumps({"data": [{"b64_json": encoded}]}).encode()
        with patch.object(serve.urllib.request, "urlopen", side_effect=lambda *a, **kw: BytesIO(response)) as http:
            params = {"provider": "openai", "model": "gpt-image-2.5-flare"}
            self.assertEqual(self.request(**params)[0], 200)
            req = http.call_args.args[0]
            data = json.loads(req.data)
            self.assertEqual(data["background"], "transparent")
            self.assertEqual(data["output_format"], "png")
            self.assertEqual(self.request(input_path="source/main/reference.png", **params)[0], 200)
            req = http.call_args.args[0]
            self.assertTrue(req.full_url.endswith("/images/edits"))
            self.assertIn(b'name="background"\r\n\r\ntransparent', req.data)
            self.assertIn(b'name="output_format"\r\n\r\npng', req.data)
            self.assertIn(self.source.read_bytes(), req.data)

    def test_legacy_gemini_reference_failure_never_retries_as_prompt_only(self):
        self.http.side_effect = HTTPError("u", 404, "unavailable", {}, BytesIO(b"{}"))
        opts = {"input_extra": {"type": "image", "mime_type": "image/png", "data": "base64"}}
        code, result = self.request(provider="nanobanana", model="gemini-3-pro-image", options=opts)
        self.assertEqual(code, 502)
        self.assertEqual(self.http.call_count, 1)
        self.assertFalse(self.output.exists())

    def test_preview_retry_only_on_unsupported_alpha(self):
        def reject(msg):
            return HTTPError("u", 400, "bad request", {}, BytesIO(msg.encode()))
        generate = self.mock("_openai_generate_image", side_effect=[reject("transparent background not supported"), png()])
        fields = {"provider": "openai", "model": "gpt-image-2"}
        self.assertEqual(self.request(**fields)[0], 200)
        self.assertEqual(generate.call_args_list[1].args[-1], {})
        self.remove.assert_called_once_with(png())
        generate.reset_mock(side_effect=True)
        generate.side_effect = reject("unsupported prompt")
        self.assertEqual(self.request(**fields)[0], 502)
        self.assertEqual(generate.call_count, 1)

    def test_nine_slice_keeps_native_alpha_and_writes_sidecar(self):
        self.gemini_response(png(transparent_edge=True))
        self.assertEqual(self.request(skill="slice9-frame", options={})[0], 200)
        self.remove.assert_not_called()
        self.assertTrue(self.output.with_suffix(".slice9.json").is_file())

    def test_headless_sprite_uses_one_cutout_request_and_packs_frames(self):
        handler = Mock()
        def render(path, body, project_id, timeout):
            self.assertEqual(path, "/__asset_generate")
            self.assertEqual(body["input_path"], "source/main/reference.png")
            self.assertEqual(body["options"], {"cutout": True})
            target = self.root / body["output"]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(png(transparent_edge=True))
        handler._self_api_post.side_effect = render
        node = {"source": "source/main/reference.png", "frameCount": 2}
        out = serve.H._animated_sprite_run(handler, str(self.root), {}, node, "hero")
        self.assertEqual(handler._self_api_post.call_count, 1)
        self.assertEqual(out["frames"], 2)
        self.assertTrue((self.root / out["atlas"]).is_file())
        with Image.open(self.root / out["sheet"]) as strip:
            self.assertEqual(strip.size, (512, 256))

if __name__ == "__main__":
    unittest.main()
