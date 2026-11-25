"""Headless Blender lane: job checks, the daemon endpoint's path rules, and one
real Blender run when a Blender is installed on this machine."""
import ast
import contextlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

EDITOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EDITOR))
import blender_lane

# A stand-in "blender": reads the job file passed after `--`, writes the output
# file(s) the job asks for, and the result file. Lets run() be tested with no
# Blender installed. FAKE_MODE picks the behaviour.
FAKE = """#!/usr/bin/env python3
import json, os, sys
if "--version" in sys.argv:
    print("Blender 5.2.5"); sys.exit(0)
job = json.load(open(sys.argv[sys.argv.index("--") + 1]))
mode = os.environ.get("FAKE_MODE", "ok")
if mode == "crash":
    print("Traceback (most recent call last):\\n  boom line\\nRuntimeError: boom"); sys.exit(1)
outs = []
if job.get("output"):
    stem, ext = os.path.splitext(job["output"])
    names = [stem + "-front" + ext, stem + "-side" + ext] if job["op"] == "render" else [job["output"]]
    for name in names:
        if mode != "lie":
            open(name, "wb").write(b"made-by-fake")
        outs.append(name)
json.dump({"outputs": outs, "stats": {"triangles": 12}, "blender": "5.2.5"}, open(job["result"], "w"))
"""


def _fake_blender(folder):
    path = os.path.join(folder, "blender")
    with open(path, "w") as fh:
        fh.write(FAKE)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    return path


class JobChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name
        self.model = os.path.join(self.dir, "in.glb")
        Path(self.model).write_bytes(b"glTF")
        fake = _fake_blender(self.dir)
        env = patch.dict(os.environ, {"TH_BLENDER": fake})
        env.start()
        self.addCleanup(env.stop)

    def test_env_override_is_found_first(self):
        self.assertEqual(blender_lane.find_blender(), os.environ["TH_BLENDER"])
        self.assertEqual(blender_lane.blender_version(os.environ["TH_BLENDER"]), (5, 2, 5))
        state = blender_lane.status()
        self.assertTrue(state["installed"])
        self.assertFalse(state["managed"])

    def test_bad_jobs_are_refused_before_blender_starts(self):
        out = os.path.join(self.dir, "out.glb")
        cases = [
            dict(op="explode", input=self.model, output=out),
            dict(op="optimize", input=os.path.join(self.dir, "missing.glb"), output=out),
            dict(op="optimize", input=__file__, output=out),
            dict(op="optimize", input=self.model, output=os.path.join(self.dir, "out.exe")),
            dict(op="render", input=self.model, output=out),
            dict(op="build", output=out, script=os.path.join(self.dir, "missing.py")),
        ]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(blender_lane.BlenderError):
                blender_lane.run(**case)

    def test_run_returns_what_blender_wrote(self):
        out = os.path.join(self.dir, "small.glb")
        result = blender_lane.run("optimize", input=self.model, output=out, options={"ratio": 0.5})
        self.assertTrue(result["ok"])
        self.assertEqual(result["outputs"], [out])
        self.assertEqual(Path(out).read_bytes(), b"made-by-fake")
        shots = blender_lane.run("render", input=self.model, output=os.path.join(self.dir, "shot.png"))
        self.assertEqual([os.path.basename(p) for p in shots["outputs"]], ["shot-front.png", "shot-side.png"])

    def test_failures_surface_the_traceback_not_a_success(self):
        out = os.path.join(self.dir, "x.glb")
        with patch.dict(os.environ, {"FAKE_MODE": "crash"}), self.assertRaises(blender_lane.BlenderError) as ctx:
            blender_lane.run("optimize", input=self.model, output=out)
        self.assertIn("RuntimeError: boom", str(ctx.exception))
        with patch.dict(os.environ, {"FAKE_MODE": "lie"}), self.assertRaises(blender_lane.BlenderError) as ctx:
            blender_lane.run("optimize", input=self.model, output=out)
        self.assertIn("did not write", str(ctx.exception))

    def test_no_blender_is_a_plain_message(self):
        with patch("blender_lane.find_blender", return_value=None), \
                self.assertRaises(blender_lane.BlenderError) as ctx:
            blender_lane.run("inspect", input=self.model)
        self.assertIn("not installed", str(ctx.exception))

    def test_archive_entries_cannot_leave_the_install_folder(self):
        blender_lane._safe_members(["blender-5/blender", "blender-5/lib/x.so"], self.dir)
        with self.assertRaises(blender_lane.BlenderError):
            blender_lane._safe_members(["../outside"], self.dir)

    def test_pin_is_complete(self):
        for key, target in blender_lane.PIN["targets"].items():
            with self.subTest(key=key):
                self.assertTrue(target["url"].startswith("https://download.blender.org/release/"))
                self.assertIn(blender_lane.PIN["version"], target["url"])
                self.assertRegex(target["sha256"], r"^[0-9a-f]{64}$")
                self.assertIn(target["archive"], ("dmg", "tar.xz", "zip"))


def _endpoint(project_root):
    """The real _blender_run handler from serve.py, bound to a fixture project."""
    tree = ast.parse((EDITOR / "serve.py").read_text())
    handler = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "H")
    method = next(n for n in handler.body if isinstance(n, ast.FunctionDef) and n.name == "_blender_run")
    safe = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_safe_join")

    def resolve(qs, require_explicit=False):
        if qs.get("project") != ["fixture"]:
            raise ValueError("Explicit fixture project is required")
        return project_root

    namespace = dict(os=os, re=re, json=json, tempfile=tempfile, resolve_project_root=resolve,
                     _history_bracket=lambda *a, **k: contextlib.nullcontext())
    exec(compile(ast.Module(body=[safe, method], type_ignores=[]), "blender-handler", "exec"), namespace)
    host = type("Host", (), {"_blender_run": namespace["_blender_run"],
                             "_reply": lambda self, status, body: (status, body)})()
    return host


class EndpointRules(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.realpath(self.tmp.name)
        os.makedirs(os.path.join(self.root, "source", "sample-portal"))
        Path(self.root, "source", "sample-portal", "spline-n1.glb").write_bytes(b"glTF")
        Path(self.root, "secret.glb").write_bytes(b"glTF")
        env = patch.dict(os.environ, {"TH_BLENDER": _fake_blender(self.root)})
        env.start()
        self.addCleanup(env.stop)
        self.host = _endpoint(self.root)

    def call(self, body, qs=None):
        self.host._read_json_body = lambda **kw: body
        return self.host._blender_run({"project": ["fixture"]} if qs is None else qs)

    def test_published_files_land_beside_the_requested_output(self):
        status, body = self.call({"op": "optimize", "input": "source/sample-portal/spline-n1.glb",
                                  "output": "source/sample-portal/spline-imports/small.glb"})
        self.assertEqual(status, 200)
        self.assertEqual(body["outputs"], ["source/sample-portal/spline-imports/small.glb"])
        self.assertEqual(Path(self.root, body["outputs"][0]).read_bytes(), b"made-by-fake")
        status, body = self.call({"op": "render", "input": "source/sample-portal/spline-n1.glb",
                                  "output": "source/sample-portal/images/shot.png"})
        self.assertEqual(status, 200)
        self.assertEqual(body["outputs"], ["source/sample-portal/images/shot-front.png",
                                           "source/sample-portal/images/shot-side.png"])
        leftovers = [n for n in os.listdir(os.path.join(self.root, "source", "sample-portal", "images"))
                     if n.startswith(".blender-")]
        self.assertEqual(leftovers, [])

    def test_paths_outside_source_and_scripts_are_refused(self):
        good = "source/sample-portal/spline-n1.glb"
        cases = [
            {"op": "build", "input": good, "output": "source/sample-portal/x.glb"},
            {"op": "optimize", "input": "secret.glb", "output": "source/sample-portal/x.glb"},
            {"op": "optimize", "input": "source/../secret.glb", "output": "source/sample-portal/x.glb"},
            {"op": "optimize", "input": good, "output": "source/../x.glb"},
            {"op": "optimize", "input": good, "output": "/tmp/x.glb"},
        ]
        for case in cases:
            with self.subTest(case=case):
                self.assertEqual(self.call(case)[0], 400)
        self.assertEqual(self.call({"op": "inspect", "input": good}, qs={})[0], 400)

    def test_a_failed_run_publishes_nothing(self):
        with patch.dict(os.environ, {"FAKE_MODE": "crash"}):
            status, body = self.call({"op": "optimize", "input": "source/sample-portal/spline-n1.glb",
                                      "output": "source/sample-portal/out.glb"})
        self.assertEqual(status, 422)
        self.assertIn("boom", body["error"])
        self.assertFalse(os.path.exists(os.path.join(self.root, "source", "sample-portal", "out.glb")))


class OnlyWhenInstalled(unittest.TestCase):
    """Agents hear about Blender only on a machine that has it."""

    def setUp(self):
        from kinds import capabilities, io_resolve, registry
        self.caps, self.io, self.registry = capabilities, io_resolve, registry
        self.real = capabilities._local_tool_availability
        self.root = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(self.root, True))

    def tools(self, installed):
        return patch.object(self.caps, "_local_tool_availability",
                            lambda: {**self.real(), "blender": installed})

    def test_preamble_says_nothing_without_blender(self):
        with self.tools(False):
            without = self.caps.capabilities_preamble(self.root)
        with self.tools(True):
            with_it = self.caps.capabilities_preamble(self.root)
        self.assertNotIn("lender", without)
        self.assertIn("**Blender-built 3D models", with_it)
        self.assertIn("Blender        ✓ INSTALLED", with_it)

    def test_the_block_is_asked_like_the_other_3d_blocks(self):
        from kinds import preamble_checklist
        self.assertEqual(preamble_checklist.BLOCKS["Blender-built 3D models"], "three_d")

    def test_node_contract_gains_the_blender_route_only_when_installed(self):
        accept = next(a for a in self.registry.KIND_IO["spline-3d"]["accepts"] if a["port"] == "in")
        with self.tools(False):
            self.assertEqual(self.io._authoring_text(accept), self.registry._SPLINE_AUTHORING)
        with self.tools(True):
            text = self.io._authoring_text(accept)
        self.assertTrue(text.startswith(self.registry._SPLINE_AUTHORING))
        self.assertIn("blender_lane.py\" build", text)

    def test_capabilities_report_the_tool(self):
        self.assertIn("blender", self.caps._local_tool_availability())


@unittest.skipUnless(blender_lane.status()["installed"], "no Blender on this machine")
class RealBlender(unittest.TestCase):
    """One true round trip, so a Blender release that renames an operator is caught."""

    def test_build_then_shrink_then_convert(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = os.path.join(tmp, "model.py")
            Path(script).write_text(
                "import bpy, woven_bpy as wb\n"
                "wb.reset()\n"
                "bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24)\n")
            glb = os.path.join(tmp, "ball.glb")
            built = blender_lane.run("build", script=script, output=glb,
                                     options={"preview": os.path.join(tmp, "ball"), "size": 128})
            self.assertEqual(Path(glb).read_bytes()[:4], b"glTF")
            self.assertEqual(len([p for p in built["outputs"] if p.endswith(".png")]), 5)
            small = os.path.join(tmp, "small.glb")
            shrunk = blender_lane.run("optimize", input=glb, output=small, options={"ratio": 0.25})
            self.assertLess(shrunk["stats"]["triangles"], shrunk["before"]["triangles"] / 2)
            # A rebuild onto the same path replaces the file, with the helpers in use.
            Path(script).write_text(
                "import bpy, woven_bpy as wb\n"
                "wb.reset()\n"
                "bpy.ops.mesh.primitive_cube_add()\n"
                "o = bpy.context.object\n"
                "o.data.materials.append(wb.material('m', (0.8, 0.1, 0.1), emission=(1, 0.5, 0.1)))\n"
                "wb.smooth(o)\n")
            rebuilt = blender_lane.run("build", script=script, output=glb)
            self.assertEqual(rebuilt["stats"]["triangles"], 12)
            self.assertEqual(blender_lane.run("inspect", input=glb)["stats"]["triangles"], 12)
            blend = os.path.join(tmp, "ball.blend")
            blender_lane.run("convert", input=small, output=blend)
            self.assertGreater(os.path.getsize(blend), 1000)


if __name__ == "__main__":
    unittest.main()
