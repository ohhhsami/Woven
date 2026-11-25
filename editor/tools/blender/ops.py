"""ops.py - the fixed operations editor/blender_lane.py runs in headless Blender.

One entry script for every operation; the job file names which one:

    inspect   read a model, report its counts and size
    optimize  weld, decimate and re-export a model as a smaller .glb
    render    render a model from several angles to PNG
    convert   re-save a model in another format (.blend, .fbx, .obj, .stl, .usdz)
    build     run an agent-authored bpy script, then export the scene as .glb

Job file (JSON): {op, input?, output?, script?, options{}, result}.
"""

import os
import runpy
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
import woven_bpy as wb  # noqa: E402


def _load():
    wb.reset()
    wb.import_model(wb.job()["input"])


def op_inspect():
    _load()


def op_optimize():
    _load()
    before = wb.stats()
    wb.note("before", before)
    target = wb.opt("targetTriangles")
    ratio = wb.opt("ratio")
    if ratio is None and target and before["triangles"] > target:
        ratio = float(target) / before["triangles"]
    weld = float(wb.opt("weld", 0.0001))
    for obj in wb.meshes():
        bpy.context.view_layer.objects.active = obj
        if weld > 0:
            mod = obj.modifiers.new("wb_weld", "WELD")
            mod.merge_threshold = weld
        if ratio is not None and 0 < float(ratio) < 1:
            mod = obj.modifiers.new("wb_decimate", "DECIMATE")
            mod.ratio = float(ratio)
    max_tex = wb.opt("maxTexture")
    if max_tex:
        for image in bpy.data.images:
            w, h = image.size
            if w and h and max(w, h) > int(max_tex):
                scale = float(max_tex) / max(w, h)
                image.scale(max(1, int(w * scale)), max(1, int(h * scale)))
    # export_apply bakes the modifiers into the exported mesh.
    wb.export_glb(wb.job()["output"], draco=bool(wb.opt("draco", False)))
    # Re-read what was written so the reported counts are the file's, not the scene's.
    wb.reset()
    wb.import_model(wb.job()["output"])


def op_render():
    _load()
    stem = os.path.splitext(wb.job()["output"])[0]
    wb.render_views(stem, views=wb.opt("views"), size=wb.opt("size", 768),
                    engine=wb.opt("engine", "eevee"), transparent=wb.opt("transparent", False),
                    background=wb.opt("background", "#ECECF1"), samples=wb.opt("samples", 32))


def op_convert():
    _load()
    wb.export_model(wb.job()["output"])


def op_build():
    wb.reset()
    script = wb.job()["script"]
    output = wb.job()["output"]
    # A file already at the output path is the PREVIOUS build. Only a file the
    # script wrote during this run counts as its own export.
    before = os.stat(output).st_mtime_ns if os.path.isfile(output) else None
    sys.path.insert(0, os.path.dirname(os.path.abspath(script)))
    runpy.run_path(script, run_name="__main__")
    wrote = os.path.isfile(output) and os.stat(output).st_mtime_ns != before
    if wrote:
        wb.add_output(output)
    else:
        if not wb.meshes():
            raise SystemExit("build: the script left no mesh in the scene and wrote no output")
        wb.export_glb(output)
    preview = wb.opt("preview")
    if preview:
        wb.render_views(preview, size=wb.opt("size", 640), background=wb.opt("background", "#ECECF1"))


OPS = {"inspect": op_inspect, "optimize": op_optimize, "render": op_render,
       "convert": op_convert, "build": op_build}


def main():
    name = wb.job().get("op")
    if name not in OPS:
        raise SystemExit("unknown op: %r" % (name,))
    OPS[name]()
    wb.finish()


main()
