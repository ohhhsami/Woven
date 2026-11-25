# Blender lane

Woven can run Blender without a window, as a subprocess, to model real geometry by script, shrink heavy meshes, render stills and re-save models in other formats. It is optional: nothing fails when Blender is absent. The 3D editor node is the main customer.

## The pieces

- `editor/blender_lane.py` finds a Blender, installs the pinned build, and runs one job. It never imports Blender; Blender is its own process with its own Python, so this file stays Python 3.9-safe. It is also a CLI, which is how agents use it.
- `editor/tools/blender/ops.py` is the one script Blender runs. The job file names the operation.
- `editor/tools/blender/woven_bpy.py` holds the helpers those operations (and agent-written scripts) share: reset, import, export, counts, framing and the preview renders, plus `material` and `smooth` for build scripts.
- `POST /__blender/run` in `editor/serve.py` exposes the fixed operations to the editor.

## Operations

| Operation | Reads | Writes | Options |
|---|---|---|---|
| `inspect` | .glb .gltf .obj .stl .fbx .blend | nothing | none |
| `optimize` | .glb .gltf .obj .stl .fbx | .glb | `ratio` or `targetTriangles`, `weld` (metres), `maxTexture` (px), `draco` |
| `render` | same as inspect | `<stem>-<view>.png` per view | `views` [{name, azimuth, elevation}] (default: front, right, back, left, top), `size`, `engine` (eevee or cycles), `transparent`, `background`, `samples` |
| `convert` | same as inspect | .glb .blend .fbx .obj .stl .usdz | none |
| `build` | a bpy script | .glb | `preview` (path stem for the five default views), `size` |

Every run returns `{ok, op, outputs[], stats{}, blender}`. `stats` holds objects, meshes, vertices, triangles, materials, images, animations, armatures and size in metres. `optimize` also returns `before`.

`draco` is off by default and should stay off for models that go to the 3D editor node: its loader does not decode Draco.

## How a job runs

`blender --background --factory-startup --python-exit-code 1 --python ops.py -- <job.json>`.

- `--factory-startup` ignores the user's own Blender preferences and add-ons, so a run is the same on every machine.
- The job is a JSON file; the script writes a result JSON. A non-zero exit, a missing result, or a reported output that is not on disk is a failure, and the error carries the Python traceback.
- On macOS the launch goes through `sandbox-exec` with one rule: the audio service is out of reach. Blender lists audio devices at every start, even headless, and on some Macs that call takes 20 to 35 seconds. With the rule a start takes about a second. If `sandbox-exec` cannot be used (the caller is itself sandboxed), the launch runs without it.
- Preview and `render` images use the Standard view transform, so material colours appear as authored.

## Finding and installing Blender

Search order: the `TH_BLENDER` environment variable, the managed install in `editor/tools/bin/`, `PATH`, then the usual install folders per OS. Any Blender 4.2 or newer works; an older one reports as not installed.

The managed install is the pinned official build in `PIN` (version, URL, sha256 and size per platform), downloaded from download.blender.org, checksum-verified, and unpacked into `editor/tools/bin/` (gitignored, never mirrored). It needs about 2.5 GB free while installing and about 1 GB after. It shows as "Blender" in Settings, Things to install, and goes through `/__local_status` and `/__local_install` like the other local tools. To move to a new release, replace the version, URLs, digests and sizes in `PIN`; the digests are published next to each release as `blender-<version>.sha256`. Blender 5 has no Intel macOS build, so that platform uses an existing install or none.

## The endpoint

`POST /__blender/run?project=<id>` with `{op, input, output?, options?}`.

- `op` is `inspect`, `optimize`, `render` or `convert`. `build` is refused: a script is code, so it only runs from an agent's own shell.
- `input` and `output` are project paths under `source/`. Anything that resolves outside the project's `source/` folder is refused.
- Blender writes into a staging folder beside the output; files are moved into place only after the run succeeds, inside a history entry, so a failed run publishes nothing and a successful one can be undone.
- Errors: 400 for a bad request, 422 when Blender fails or is not installed (the body carries the reason).

## With the 3D editor node

The node keeps two files per scene: `source/<prototype>/spline-<id>.scene.json` (the editable scene) and `source/<prototype>/spline-<id>.glb` (what its exporter last published).

- **Blender to node.** A model built or shrunk by Blender is a `.glb` under `source/<prototype>/spline-imports/`, registered on the node's `imports`. The node loads it upright (Blender's +Z up becomes the node's +Y up), each Blender object arrives as its own selectable part, and Principled BSDF materials carry over. The node's authoring contract offers this as a way to make its registered-model form (see Where agents learn about it): an agent wired to the node writes a bpy script, runs `blender_lane.py build <script> --out ... --preview ...`, has a visual-verifier look at the five preview images (front, right, back, left, top), and fixes the script until the model reads from every angle.
- **Node to Blender.** The node's published `.glb` is a valid input for every operation: `convert` to `.blend` hands the scene to someone working in Blender, `render` gives stills, `inspect` gives counts. The node's toon, matcap, normal and fresnel looks do not survive the export; Blender receives plain PBR materials.

A build script starts from an empty scene and can lean on the helpers:

```python
import bpy, woven_bpy as wb
wb.reset()
# model in metres, +Z up, one named object per part
obj.data.materials.append(wb.material("glaze", (0.02, 0.2, 0.2), roughness=0.2))
wb.smooth(obj)                      # round surfaces smooth, edges over 30 degrees stay hard
```

The runner exports the scene when the script ends. A file already at the output path is the previous build and is replaced; only a file the script itself wrote during the run is kept as its own export. The script is the editable source of the mesh, so it is kept beside the `.glb` as `<name>.build.py`.

## Where agents learn about it

An agent hears about Blender only on a machine that has it, and only when the work is 3D.

- **Local tools.** `_local_tool_availability()` in `editor/kinds/capabilities.py` reports `blender` (file checks, no subprocess). It feeds `localTools.blender` in `GET /__capabilities` and the preamble's local tool list, where the Blender line appears only when it is installed.
- **Preamble block.** "Blender-built 3D models" in the App capabilities section is added only when Blender is installed, and rides behind the `three_d` question like the other 3D blocks (`editor/kinds/preamble_checklist.py`). Without Blender the preamble does not mention it at all.
- **3D editor node contract.** The Blender route is `_SPLINE_BLENDER_AUTHORING`, attached through `authoringIf: {"blender": ...}` on the node's `in` and `edit` ports. `_authoring_text` in `editor/kinds/io_resolve.py` appends an `authoringIf` add-on only when its tool is installed; otherwise the contract is unchanged. Any accept entry can use the same key for another optional tool.
- **3D reference.** `editor/kinds/3D_CAPABILITIES.md` section 1.6 holds the script rules and when to choose Blender over a generated mesh. The `3d`, `s3d-subsystem-author` and `visual-orchestrator` agent files each carry one sentence that points at it, conditional on `localTools.blender`.

## Tests

`editor/tests/test_blender_lane.py`: job checks and the endpoint's path rules against a stand-in executable, the installed-only rules for the preamble and the node contract, plus one real build, shrink and convert that runs only when a Blender is installed.
