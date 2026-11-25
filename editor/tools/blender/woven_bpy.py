"""woven_bpy.py - helpers for scripts that run INSIDE headless Blender.

Blender runs these scripts with its own Python (`blender --background
--python <script> -- <job.json>`), started by editor/blender_lane.py. A script
imports this module (the runner puts this folder on sys.path), reads its job,
does the work with `bpy`, and reports through `finish()`.

An agent-authored build script uses the same helpers:

    import bpy, woven_bpy as wb
    wb.reset()
    ...build the model with bpy...
    obj.data.materials.append(wb.material("glaze", (0.02, 0.2, 0.2), roughness=0.2))
    wb.smooth(obj)

Units are metres, +Z is up inside Blender; the glTF exporter converts to the
+Y-up convention three.js reads, so a model built upright here is upright in
the 3D node.
"""

import json
import math
import os
import sys

import bpy
from mathutils import Vector

_JOB = None
_RESULT = {"outputs": [], "stats": {}}


def job():
    """The job dict the runner passed after `--` (a JSON file path)."""
    global _JOB
    if _JOB is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
        if not argv:
            raise SystemExit("woven_bpy: no job file passed after --")
        with open(argv[0], "r", encoding="utf-8") as fh:
            _JOB = json.load(fh)
    return _JOB


def opt(key, default=None):
    return (job().get("options") or {}).get(key, default)


def reset():
    """Empty scene: no default cube, camera or light."""
    bpy.ops.wm.read_factory_settings(use_empty=True)


def material(name, color, roughness=0.5, metallic=0.0, emission=None, emission_strength=1.0):
    """A Principled BSDF material. `color` and `emission` are LINEAR (r, g, b)
    in 0..1. Assign it with `obj.data.materials.append(m)`."""
    mat = bpy.data.materials.new(name)
    try:
        mat.use_nodes = True
    except Exception:
        pass
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")

    def put(names, value):
        for key in names:
            if key in bsdf.inputs:
                bsdf.inputs[key].default_value = value
                return

    put(["Base Color"], (color[0], color[1], color[2], 1.0))
    put(["Roughness"], float(roughness))
    put(["Metallic"], float(metallic))
    if emission is not None:
        put(["Emission Color", "Emission"], (emission[0], emission[1], emission[2], 1.0))
        put(["Emission Strength"], float(emission_strength))
    return mat


def smooth(obj, angle=30.0):
    """Smooth shading that keeps edges sharper than `angle` degrees hard, so
    curved surfaces are round and bevels, caps and creases stay crisp."""
    mesh = obj.data
    for poly in mesh.polygons:
        poly.use_smooth = True
    try:
        mesh.set_sharp_from_angle(angle=math.radians(angle))
    except Exception:
        pass


def _enable(addon):
    try:
        import addon_utils
        addon_utils.enable(addon, default_set=False)
    except Exception:
        pass


def import_model(path):
    """Import a mesh file by extension. Returns the objects it added."""
    before = set(bpy.data.objects)
    ext = os.path.splitext(path)[1].lower()
    if ext in (".glb", ".gltf"):
        _enable("io_scene_gltf2")
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=path)
    elif ext == ".stl":
        bpy.ops.wm.stl_import(filepath=path)
    elif ext == ".fbx":
        _enable("io_scene_fbx")
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext == ".blend":
        bpy.ops.wm.open_mainfile(filepath=path)
        return list(bpy.data.objects)
    else:
        raise SystemExit("woven_bpy: cannot import " + ext)
    return [o for o in bpy.data.objects if o not in before]


def export_glb(path, draco=False, animations=True):
    """Write the whole scene as one binary glTF and record it as an output."""
    _enable("io_scene_gltf2")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    kwargs = dict(filepath=path, export_format="GLB", export_apply=True,
                  export_animations=bool(animations), export_cameras=False,
                  export_lights=False, export_yup=True)
    if draco:
        kwargs["export_draco_mesh_compression_enable"] = True
    try:
        bpy.ops.export_scene.gltf(**kwargs)
    except TypeError:
        # An option this Blender does not know: fall back to the core set.
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLB")
    add_output(path)


def export_model(path):
    """Export by extension: .glb, .blend, .fbx, .obj, .stl, .usdz/.usdc."""
    ext = os.path.splitext(path)[1].lower()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if ext == ".glb":
        return export_glb(path)
    if ext == ".blend":
        # Keep textures inside the file so it opens complete on any machine.
        try:
            bpy.ops.file.pack_all()
        except Exception:
            pass
        bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
    elif ext == ".fbx":
        _enable("io_scene_fbx")
        bpy.ops.export_scene.fbx(filepath=path, path_mode="COPY", embed_textures=True)
    elif ext == ".obj":
        bpy.ops.wm.obj_export(filepath=path)
    elif ext == ".stl":
        bpy.ops.wm.stl_export(filepath=path)
    elif ext in (".usdz", ".usdc", ".usd"):
        bpy.ops.wm.usd_export(filepath=path)
    else:
        raise SystemExit("woven_bpy: cannot export " + ext)
    add_output(path)


def meshes():
    return [o for o in bpy.context.scene.objects if o.type == "MESH"]


def stats():
    """Counts a caller can compare before and after an operation."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    verts = tris = 0
    for obj in meshes():
        mesh = obj.evaluated_get(depsgraph).to_mesh()
        mesh.calc_loop_triangles()
        verts += len(mesh.vertices)
        tris += len(mesh.loop_triangles)
        obj.evaluated_get(depsgraph).to_mesh_clear()
    lo, hi = bounds()
    return {
        "objects": len(bpy.context.scene.objects),
        "meshes": len(meshes()),
        "vertices": verts,
        "triangles": tris,
        "materials": len([m for m in bpy.data.materials if m.users]),
        "images": len([i for i in bpy.data.images if i.users and i.size[0]]),
        "animations": len(bpy.data.actions),
        "armatures": len([o for o in bpy.context.scene.objects if o.type == "ARMATURE"]),
        "size": [round(hi[i] - lo[i], 4) for i in range(3)],
    }


def bounds():
    """World-space min and max corner over every mesh (zeros when empty)."""
    lo = Vector((math.inf, math.inf, math.inf))
    hi = Vector((-math.inf, -math.inf, -math.inf))
    found = False
    for obj in meshes():
        for corner in obj.bound_box:
            world = obj.matrix_world @ Vector(corner)
            lo = Vector([min(lo[i], world[i]) for i in range(3)])
            hi = Vector([max(hi[i], world[i]) for i in range(3)])
            found = True
    if not found:
        return Vector((0, 0, 0)), Vector((0, 0, 0))
    return lo, hi


def _set_engine(scene, want):
    """Pick the render engine by intent; the EEVEE id changed across versions."""
    order = (["CYCLES"] if want == "cycles"
             else ["BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "CYCLES"])
    for engine in order:
        try:
            scene.render.engine = engine
            return engine
        except TypeError:
            continue
    return scene.render.engine


def render_views(out_stem, views=None, size=768, engine="eevee", transparent=False,
                 background="#ECECF1", samples=32):
    """Render the scene from several angles to `<out_stem>-<name>.png`.

    Adds its own camera, three lights and world colour, frames the model from
    its bounds, and removes what it added afterwards. `views` is a list of
    {"name", "azimuth", "elevation"} in degrees (azimuth 0 looks at the front,
    the -Y side; 90 at the +X side). The default is five views, each turned a
    little so depth reads: front, right, back, left, top.
    """
    scene = bpy.context.scene
    views = views or [
        {"name": "front", "azimuth": 20, "elevation": 15},
        {"name": "right", "azimuth": 110, "elevation": 15},
        {"name": "back", "azimuth": 200, "elevation": 15},
        {"name": "left", "azimuth": 290, "elevation": 15},
        {"name": "top", "azimuth": 30, "elevation": 62},
    ]
    lo, hi = bounds()
    centre = (lo + hi) / 2
    radius = max((hi - lo).length / 2, 0.01)

    cam_data = bpy.data.cameras.new("wb_cam")
    cam_data.lens = 50
    cam = bpy.data.objects.new("wb_cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    added = [cam]
    for name, energy, az, el in (("key", 2.6, 40, 50), ("fill", 0.8, -70, 20), ("rim", 1.4, 170, 35)):
        light_data = bpy.data.lights.new("wb_" + name, "SUN")
        light_data.energy = energy
        light = bpy.data.objects.new("wb_" + name, light_data)
        scene.collection.objects.link(light)
        light.rotation_euler = (math.radians(90 - el), 0, math.radians(az))
        added.append(light)

    world = bpy.data.worlds.new("wb_world")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        h = background.lstrip("#")
        rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)] if len(h) == 6 else [0.9, 0.9, 0.93]
        bg.inputs[0].default_value = (rgb[0] ** 2.2, rgb[1] ** 2.2, rgb[2] ** 2.2, 1)
        bg.inputs[1].default_value = 0.7
    old_world, scene.world = scene.world, world

    used = _set_engine(scene, engine)
    # "Standard" keeps material colours as authored; the default (AgX) is a
    # film look that washes saturated colours out, which misleads a checker.
    try:
        scene.view_settings.view_transform = "Standard"
    except TypeError:
        pass
    if used == "CYCLES":
        scene.cycles.samples = int(samples)
        scene.cycles.use_denoising = True
    scene.render.resolution_x = scene.render.resolution_y = int(size)
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = bool(transparent)
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA" if transparent else "RGB"

    # Distance that fits the bounding sphere in the (square) field of view.
    fov = 2 * math.atan(cam_data.sensor_width / (2 * cam_data.lens))
    dist = radius / math.sin(fov / 2) * 1.08
    cam_data.clip_start = max(dist / 1000, 0.001)
    cam_data.clip_end = dist * 20

    os.makedirs(os.path.dirname(os.path.abspath(out_stem)), exist_ok=True)
    for view in views:
        az, el = math.radians(view.get("azimuth", 0)), math.radians(view.get("elevation", 15))
        offset = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))) * dist
        cam.location = centre + offset
        cam.rotation_euler = (centre - cam.location).to_track_quat("-Z", "Y").to_euler()
        path = "%s-%s.png" % (out_stem, view.get("name", "view"))
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        add_output(path)

    scene.world = old_world
    for obj in added:
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.worlds.remove(world)
    _RESULT["engine"] = used
    return used


def add_output(path):
    if path not in _RESULT["outputs"]:
        _RESULT["outputs"].append(path)


def note(key, value):
    _RESULT[key] = value


def finish():
    """Write the result file the runner reads. Call once, last."""
    _RESULT.setdefault("stats", {})
    if not _RESULT["stats"]:
        _RESULT["stats"] = stats()
    _RESULT["blender"] = bpy.app.version_string
    result_path = job().get("result")
    if result_path:
        with open(result_path, "w", encoding="utf-8") as fh:
            json.dump(_RESULT, fh)
