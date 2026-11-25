# 3D capabilities - render sources, texture policy, advanced effects

Shared contract for every drawer that renders real 3D. Read by: the shared
scene-3d render layer (`scene-3d-orchestrator`, `s3d-research-technique`,
`s3d-subsystem-author`, `s3d-runtime-composer` - the WebGPU/TSL escalation in
§1.4 is theirs first; every family's 3D scene routes through it, including
`hero-3d-orchestrator`), the generic `3d` drawer, and the research drawers that
commit the fields in §4 (`sim-research-technique`, `game-builder`,
`im-research-technique`, `s3d-research-technique`). The "3D must feel 3D"
contract (capabilities.py HARD CHECK D) applies to
EVERYTHING in this file - a textured, particle-dusted scene that is static and
flat-lit still fails.

## 1. Render sources

Research commits ONE `renderSource`; the scene drawer obeys it.

### 1.1 `three.js` (default)

The standing default. Pinned CDN import (r163+), `InstancedMesh`/`BatchedMesh`
above ~500 entities, pixelRatio capped at 2, fov ~50°. The shared renderer
rules live in `s3d-research-technique.md` §2 (renderer config) - this file only
adds what's NEW (textures §2, effects §3).

### 1.2 `spline` - designed scenes via the Spline runtime

**When:** the brief calls for a DESIGNED 3D register - product-page hero
objects, soft-3D UI scenes, character vignettes with hand-tuned materials -
AND a Spline scene source exists. Spline scenes are authored in the Spline
editor (spline.design); they arrive with their own materials, lighting,
physics, and events already art-directed.

**The gate (hard):** agents cannot synthesize `.splinecode` from text. A scene
source must exist as one of:
- a user-provided public scene URL (`https://prod.spline.design/<id>/scene.splinecode`),
- a `.splinecode` file the user exported into the project
  (`source/<branch>/spline/<name>.splinecode`),
- a glTF/GLB the user exported from Spline → load with three.js `GLTFLoader`
  instead (you keep three.js as the renderSource; Spline is then the asset
  pipeline, not the runtime).

If none exists and the user requested a Spline scene, surface a
`<decision-request>` asking for a scene URL/export - do NOT silently fake it.
Fall back to `three.js` when the user declines.

**How:**

```js
import { Application } from 'https://unpkg.com/@splinetool/runtime@1.9.48/build/runtime.js';

const canvas = document.getElementById('scene-<id>');
const spline = new Application(canvas);
await spline.load('<sceneUrl or ./spline/<name>.splinecode>');

// Drive the scene from sim/game/mapping state - the runtime API is the bridge:
const hero = spline.findObjectByName('Hero');     // position / rotation / scale are writable
spline.setVariable('score', state.score);          // Spline variables wired in the editor
spline.emitEvent('mouseDown', 'Hero');             // trigger authored Spline events
```

**Rules:**
- ONE Spline scene per page - the runtime is heavier than a hand-rolled
  three.js scene; loading two tanks mobile.
- The loop still owns time: drive Spline objects from `onFrame(state, alpha)`
  exactly like an InstancedMesh - don't fork a second animation clock.
- The "3D must feel 3D" contract is verified the same way (look-around /
  self-motion / light response) - Spline's authored orbit + events usually
  satisfy it, but VERIFY with the §1.0 preview self-checks; an exported scene
  with a locked camera fails like any other.
- Spline scenes ignore `texturePolicy` (§2) - materials are authored upstream.
  Effects (§3) may still layer on top via a transparent three.js canvas only
  at `rich`/`showcase` budget; prefer Spline-native particles authored in the
  scene.

### 1.3 `three.js + generated glTF` - Meshy text-to-3D

**When:** the brief needs a SPECIFIC hero mesh (a katana, a sneaker, a
low-poly fox) that primitives can't reach, AND the Meshy provider is wired
(`TH_MESHY_API_KEY` registered - verify via `GET /__capabilities`). Meshy
returns a textured PBR `.glb`.

- Commission via the `meshy` skill trio (visual-orchestrator co-dispatch, same
  shape as a raster asset; output `source/<branch>/<family>/<id>/models/<name>.glb`).
- Load with `GLTFLoader`; keep hero meshes ≤30k tris; reuse one mesh via
  `InstancedMesh` when the brief wants a field of them.
- If Meshy is NOT wired: build the hero from three.js primitives/CSG +
  §2 textures. Do not block the whole piece on a missing provider.
- A Meshy mesh over the 30k budget shrinks with headless Blender when it is
  installed (§1.6): `blender_lane.py optimize <in.glb> --out <out.glb> --opt targetTriangles=30000`.

### 1.4 `three.js-webgpu` - WebGPURenderer + TSL (the high-fidelity escalation)

**When:** material quality IS the message - refractive / dispersion glass,
chrome luxe, polished-floor product heroes, the "how is this running in a
browser" tier. Use a single three.js scene with a WebGL2 fallback, TSL node materials,
HDR lighting, compressed meshes and textures, and a reflective floor. Escalate
here from §1.1 when the piece is a hero-3d / `showcase` scene AND the lead
material needs physically-correct reflection/refraction under IBL. This is NOT
the default - plain `three.js` (§1.1) stays the standing pick for sim / game /
everyday 3D; it carries a bundle + an async-init cost you only pay back when the
materials are the spectacle.

**What it is:** the SAME three.js, swapping `WebGLRenderer` for
`WebGPURenderer` (`three/webgpu`), which **auto-falls-back to WebGL2** when
`navigator.gpu` is absent. Shaders are authored in **TSL (Three Shading
Language)** node materials (`three/tsl`) - one shader graph compiles to BOTH
WGSL (WebGPU) and GLSL (WebGL2), so you write the material once and it runs on
every device. This is the only renderer path where you do NOT hand-fork a
backend; do not pair raw GLSL `ShaderMaterial` with it.

**Rendering techniques**
- **HDR/EXR environment map** for image-based lighting → `HDRLoader` /
  `EXRLoader` + `PMREMGenerator`. This IS the reflections; metals and glass are
  invisible without it. (§1.1's `RoomEnvironment` is the no-asset fallback.)
- **Draco-compressed glTF** hero meshes → `GLTFLoader` + `DRACOLoader` (decoder
  from the pinned CDN). ~20× smaller payload than raw `.glb`.
- **KTX2 / Basis** GPU-compressed textures → `KTX2Loader`; loads to VRAM
  already compressed. Reach for it above a couple of 2K maps.
- **Reflective floor** → `Reflector` (mirror) or a roughness-mapped ground plane
  catching the IBL. The polished-ground reflection is most of why these scenes
  read as "rendered, not real-time." ONE reflector max - it re-renders the scene
  (§3.2 cost), never on mobile.
- **`InstancedMesh`** for any repeated geometry; **GSAP `ScrollTrigger`** for
  scroll-driven camera/material choreography (the binding lives in the
  interaction drawer, not here).

**Import pins** (importmap - bump in lockstep across `three`, `three/tsl`,
`three/addons/`):

```json
{ "three": "https://cdn.jsdelivr.net/npm/three@0.178.0/build/three.webgpu.js",
  "three/tsl": "https://cdn.jsdelivr.net/npm/three@0.178.0/build/three.tsl.js",
  "three/addons/": "https://cdn.jsdelivr.net/npm/three@0.178.0/examples/jsm/" }
```
```js
import * as THREE from 'three';
import { uniform, float, mix, /* … */ } from 'three/tsl';
const renderer = new THREE.WebGPURenderer({ antialias: true, alpha: true });
await renderer.init();          // WebGPU init is ASYNC - gate the first frame on it
```

**Rules / gates:**
- `renderer.init()` is **async** - the loading veil holds until it resolves;
  never start the loop before init (this is why the runtime composer owns the
  veil for WebGPU pieces).
- Post-processing uses the **TSL post stack** (`three/addons/tsl/display/…`,
  the `PostProcessing` node), NOT pmndrs `postprocessing` (WebGL-only). At
  `rich`/`showcase` budget only (§3.6 / §4).
- **Perf fallback adds one rung above §1.1's:** WebGPU→WebGL2 is automatic; if
  even WebGL2 + the post stack misses the fps floor, drop the reflector first,
  then the post stack, then DPR. §4 lens-gating thresholds are unchanged.
- The "3D must feel 3D" contract (§1.0) is verified identically - a WebGPU scene
  that is static and flat-lit still fails. The renderer never earns the pass;
  the light story + ambient motion do.

### 1.5 `gaussian-splat` - captured/generated radiance fields via Spark

A **Gaussian splat** is a captured or AI-generated radiance field (`.spz` / `.ply`)
rendered as a `SplatMesh`, not built geometry. It is the **capture-realism**
alternative to procedural building (§1.1-1.4): when the goal is an inhabitable
PLACE at a fidelity procedural geometry can't reach, generate the world as a
splat and render it. This is a **render route a subsystem can take** (a fourth
alongside `3d` / `particle-gl` / `shader`), NOT an exclusive mode - so a scene
can be **fully-splat**, **fully-procedural**, or **hybrid** (splat + procedural
subsystems in the same scene). See `docs/research/immersive-world-study.md`
(capture/splat register) for when to pick it.

**Where splats come from:**
- **World Labs Marble** (`text-to-world` / `image-to-world`, provider `worldlabs`,
  `TH_WORLDLABS_API_KEY`) → an explorable WORLD `.spz` **+ a collider `.glb`** +
  a `.world.json` manifest (see capabilities.py). The collider is the key to
  interaction (below). Async ~5min.
- **fal `image-to-ply`** (`tripo3d/triposplat`) → an **object** splat `.ply` (no
  collider). Good for a splat *object* placed in a scene, not a whole world.
- A user-supplied `.spz` / `.ply` asset.

**Render lib: Spark** (`@sparkjsdev/spark`) - World Labs' own drop-in three.js
splat renderer (native `.spz`, first-person + orbit nav, and - critically -
correct **depth compositing between a `SplatMesh` and normal three.js meshes**).
Pin it in the importmap alongside `three`:
```
"@sparkjsdev/spark": "https://esm.sh/@sparkjsdev/spark?external=three"
```
Add a `SparkRenderer` to the scene once, then `SplatMesh` objects render through
the shared `renderer.render(scene, camera)` like any mesh. (mkkellogg's Splat Lab
viewer stays for standalone `.ply/.splat/.ksplat`; Spark is the route for `.spz`
and for splat↔mesh scenes.)

**The combination rule (why splats compose with normal 3D):** load the Marble
**collider `.glb`** (`<name>.collider.glb`) as an INVISIBLE mesh
(`material.visible = false`, or a depth-only material) at the splat's transform.
It gives the splat real geometry for: **raycasting** (click/hover the world),
**physics/collision** (a character or prop rests on the splat floor), and
**occlusion** (a procedural object correctly goes behind splat geometry). So the
canonical hybrid is: `SplatMesh` (the look) + its invisible collider (the
interaction) + procedural `3d`/`particle-gl` subsystems (the dynamic, relightable,
animated parts) all under the shared renderer/camera.

**Pillar bookkeeping (immersive-world-study §3):** a splat **bakes** P1 (light
transport), P2 (surface detail), P3 (nothing-bare), P4 (distance) into the
capture - that is the whole appeal, instant realism. The runtime must still
supply **P6 motion** (camera navigation + any procedural motion layered on top)
and, in a hybrid, **coherence**: match `toneMapping`/exposure/white-balance so
procedural meshes sit believably inside the splat (the AR-compositing problem).

**Limits (state them, don't hide them):** splats are **static** and **not
relightable** (lighting is frozen at capture - a procedural light won't relight
the splat; put dynamic-lit content in procedural subsystems). `.spz` files are
large (budget the loading veil; ~200-500k splats is the mobile ceiling). DOM/UI
sits over the canvas with the usual z / pointer-events rules (§1.0 contract).
No-WebGL / reduced-motion fallback: the `.world.json` thumbnail or pano as a
static poster.

### 1.6 `three.js + Blender-built glTF` - a mesh modelled by script

**When:** the brief needs a SPECIFIC modelled object that is geometric rather
than organic (a product, a vessel, furniture, a tool, a logo or lettering in
depth, an architectural piece) and that would read as stacked boxes and
cylinders if assembled from three.js primitives. three.js can lathe, extrude
and sweep; what it cannot do cheaply is bevel edges, subdivide to a smooth
form, cut booleans, or make separate parts meet cleanly. Those are one
modifier each in Blender.
It costs no provider credit, the result is deterministic, and the script stays
editable. Prefer §1.3 (Meshy) for organic, sculpted or painted subjects
(creatures, characters, food): a script will not sculpt those well, and a
generated mesh arrives with baked textures.

**The gate:** headless Blender must be installed. Check `localTools.blender`
in `GET /__capabilities`, the "Blender" line of the preamble's local tool list,
or `python3 "$TH_PROTOCOL_ROOT/editor/blender_lane.py" status`. If it is not
installed, build from primitives/CSG or use §1.3; never tell the user to
install it.

**How:**

```bash
cd source/<branch>/<family>/<id>/models      # or source/<branch>/models when the piece has no folder
python3 "$TH_PROTOCOL_ROOT/editor/blender_lane.py" build <name>.build.py \
  --out <name>.glb --preview "${TMPDIR:-/tmp}/<name>"
```

```python
import bpy, woven_bpy as wb
wb.reset()                                   # empty scene
# ...model with plain bpy / bmesh, one named object per part...
steel = wb.material("steel", (0.55, 0.56, 0.58), roughness=0.35, metallic=1.0)
for obj in bpy.context.scene.objects:
    obj.data.materials.append(steel)
    wb.smooth(obj)                           # round surfaces smooth, edges over 30 degrees stay hard
```

**Rules:**
- `woven_bpy` helpers: `wb.reset()`, `wb.material(name, (r, g, b), roughness,
  metallic, emission=None, emission_strength=1.0)` and `wb.smooth(obj, angle=30)`.
  Model with plain `bpy` / `bmesh`; there are no modelling helpers.
- The script is the editable source of the mesh: keep it beside the `.glb` as
  `<name>.build.py`. A rebuild replaces the `.glb` and the previews.
- +Z is up and the front faces -Y in Blender; the exporter converts to three.js
  axes, so the model arrives upright facing +Z. Build in metres at real size
  for a scene (scale in three.js); a 3D editor node fits its imports itself.
- One named object per part you may want to move, hide or animate.
- Every part gets a `wb.material`. Flat colours are enough; colours are LINEAR
  (darken a colour picked by eye). Emission survives the export. For textured
  surfaces assign §2 maps in three.js after loading.
- Call `wb.smooth(obj)` on each part, or the mesh arrives faceted. Modifiers
  are applied on export. The runner exports the scene when the script ends.
- `--preview` writes `<name>-front.png`, `-right`, `-back`, `-left`, `-top`:
  three-quarter views from each side and from above, not straight-on
  elevations. Have a visual-verifier subagent look at all five and fix the
  script until every part meets its neighbour and the model reads from each
  side. A model nobody looked at is not done. Previews go to the system temp
  folder, never under `source/`.
- Triangle budget: the one your slot or research commits; where none is set,
  the §1.3 ceiling (hero meshes ≤30k tris). `optimize` shrinks a mesh to a target.
- Like any `.glb` (§1.3), it loads only from a served page, not from `file://`.
- A subject close to the pale preview backdrop (light metal, white ceramic)
  reads better with `--opt background=#3A3D44`.
- Leave `draco` off unless the scene wires a `DRACOLoader`.

**Other jobs, same tool:** `optimize` (shrink any `.glb`), `render` (PNG views
of a model), `convert` (`.blend` / `.fbx` / `.obj` / `.stl` / `.usdz`),
`inspect` (counts and size). Options: `blender_lane.py --help`. Reference:
`docs/features/blender-lane.md`.

A research drawer that commits the scene (§4) writes it as
`renderSource: three.js+gltf`, with the model list naming each mesh and
`blender` as its source.

## 2. Texture policy - "if the style permits, the object gets a texture"

Untextured default-gray `MeshStandardMaterial` on a hero object is the 3D
equivalent of Tabler-default icons next to an in-vibe hero - an
**aesthetic-lens block** whenever `texturePolicy != none-flat`. Research
commits ONE policy from this table; the scene drawer implements it.

| `texturePolicy` | When (style register) | Implementation |
|---|---|---|
| `none-flat` | flat-design, outline/wireframe, de-stijl, bauhaus-pure, vector-* - flat color IS the style | Solid `MeshStandardMaterial` colors from the project tokens. Untextured is CORRECT here. |
| `matcap-stylized` | claymorphism, kawaii, corporate-memphis, soft-3D | `MeshMatcapMaterial` (one matcap raster sets the whole light response) or solid colors + strong AO. Cheap, reads instantly as "clay". |
| `painted-plates` | painterly, cottagecore, dark-academia, storybook | Hand-painted-register albedo maps (generated, §2.1) on key surfaces; rough ≥0.8, no metalness. |
| `pbr-generated` | skeuomorph, frutiger-aero, product-render, realistic material-bearing | Albedo + roughness (+ normal when budget allows) per key material, generated §2.1 or from a Meshy glb's baked set. |
| `pixel-lowres` | PS1 / N64 / pixel-* aesthetics | 64-256px textures, `NearestFilter`, no mipmap blur. The crunch is the style. |

### 2.1 Generated textures - the visual-orchestrator co-dispatch

When the policy needs raster maps and an image generator is wired, commission
each texture exactly like any other asset:

```
Task(subagent_type: "visual-orchestrator",
     description: "Tileable texture for <family>:<id>",
     prompt: "Seamless tileable texture: <material - e.g. 'mossy cobblestone,
       hand-painted storybook register'>. Inherit styleCue verbatim: <styleCue>.
       FLAT top-down, even diffuse lighting, no shadows, no vignette, no
       perspective, exact square. Output:
       source/<branch>/<family>/<id>/textures/<name>.png")
```

The tileable contract (flat / even light / no vignette / square) is
load-bearing - a vignetted texture shows seams on every repeat. Power-of-two
sizes (512 or 1024).

Apply:

```js
const tex = new THREE.TextureLoader().load('./textures/<name>.png');
tex.colorSpace = THREE.SRGBColorSpace;            // albedo only - NOT normal/roughness
tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
tex.repeat.set(ru, rv);
tex.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
const mat = new THREE.MeshStandardMaterial({ map: tex, roughness: 0.85 });
```

### 2.2 Procedural fallback (no image-gen wired)

Never ship gray defaults because the generator is missing. Build a
`CanvasTexture` procedurally - noise grain, stripes, gradients, checker -
toned with the project palette. 20 lines of canvas2D beats an untextured
hero. (`pixel-lowres` policies are often BETTER served procedurally.)

### 2.3 Generated mesh - keep the baked PBR map set

The §2.1 example above textures a hand-built primitive, so it assigns albedo
ONLY. A mesh that came from `3d-gen` (Meshy 5 / fal Rodin / Hunyuan3D) is
different: the `.glb` already ships a FULL PBR material - albedo + normal +
roughness + metalness (and often AO) baked into the glTF. `GLTFLoader` wires
all of those onto the model's `MeshStandardMaterial` for you. The mistake is
re-flattening it:

```js
const gltf = await new GLTFLoader().loadAsync('./models/<name>.glb');
scene.add(gltf.scene);
// DON'T do this - it throws away normal/roughness/metalness and the mesh goes plastic:
//   gltf.scene.traverse(o => { if (o.isMesh) o.material = new THREE.MeshBasicMaterial({color}); });
// The loaded material is already PBR. Just make sure the scene has an env map
// so metalness/roughness have something to reflect:
scene.environment = pmremGenerator.fromScene(new RoomEnvironment(), 0.04).texture;
```

If you author a material by hand to MATCH a generated mesh (e.g. you re-mesh
but want the same surface), assign every map the generator produced, not just
the colour:

```js
const mat = new THREE.MeshStandardMaterial({
  map:          albedo,    // tex.colorSpace = THREE.SRGBColorSpace (albedo ONLY)
  normalMap:    normal,    // stays linear - do NOT set SRGB on data maps
  roughnessMap: rough,     // linear; scalar `roughness` multiplies it
  metalnessMap: metal,     // linear; scalar `metalness` multiplies it
  aoMap:        ao,        // needs a 2nd UV set (geometry.attributes.uv2)
});
```

Rigged + animated character meshes (`meshy/text-to-3d-anim`,
`meshy/image-to-3d-anim`) ship a skinned `.glb` with `gltf.animations` -
drive them with `const mixer = new THREE.AnimationMixer(gltf.scene);
mixer.clipAction(gltf.animations[0]).play();` and `mixer.update(dt)` each frame.

## 3. Advanced effects catalog

Effects are budget-gated (§4) and style-gated - an effect ships only when the
brief's style register earns it AND the committed `effectsBudget` permits it.

### 3.1 Particle effects (dust, sparks, snow, rain, fireflies, magic)

- **`THREE.Points` + custom `ShaderMaterial`** - per-particle attributes
  (seed, phase, size), motion computed in the vertex shader from a `uTime`
  uniform. Zero per-frame JS cost; this is the default.
  Budgets: ≤50k points desktop, ≤8k mobile.
- **`InstancedMesh` particles** - when particles need real 3D shape (petals,
  shards, embers with depth). ≤10k desktop, ≤2k mobile.
- Never allocate in the rAF body - pre-allocate buffers, recycle via a ring
  index. Spawn = rewinding a dead particle's attributes.
- For 2D contexts (HUD bursts, screen-space confetti) co-dispatch the existing
  `particle-2d` / `particle-gl` drawers instead of hand-rolling.

### 3.2 Water simulation

| Register | Technique | Cost |
|---|---|---|
| Calm reflective (pond, marble lobby pool) | `Water2` / `Reflector` from `three/examples/jsm/objects/` + two scrolling normal maps | A reflector re-renders the scene - roughly halves fps. ONE reflective surface max; never on mobile. |
| Stylized ocean / lake | Plane (64×64+ segments) + 2-4 summed **Gerstner waves** in the vertex shader + fresnel tint in the fragment | Cheap. The default water. |
| Toon / flat-shaded water | Scrolling voronoi-foam bands + banded fresnel, `MeshToonMaterial`-adjacent | Cheapest. Right for stylized registers. |

Match the register to the brief: glassy `Water2` under a cottagecore rowboat
is an aesthetic-lens block - the WATER must wear the style too.

### 3.3 Hair / fur / strand dynamics (honest scope)

Real groom simulation is out of scope - do not attempt film-style hair. What
ships well:

- **Verlet strand chains** - each strand = 4-8 segments integrated on CPU with
  distance constraints, root pinned to the mesh. ≤300 strands. Right for:
  grass tufts, ribbons, tentacles, kelp, banner tassels, a character's few
  hero hair locks reacting to motion/wind.
- **Shell fur** - 16-32 instanced expanded copies of the base mesh with an
  alpha-noise cutoff per shell. Reads as plush/moss/peach-fuzz. GPU-cheap;
  no dynamics (add vertex-shader wind sway).
- **Static cards + wind sway** - hair/foliage cards with a vertex-shader
  `sin(uTime + worldPos)` sway. The budget option.

### 3.4 Cloth (flags, banners, curtains, capes)

- **Verlet grid** - N×M particle grid (≤32×32) with structural + shear
  constraints, pinned edge, wind as a noise-driven force. CPU, one cloth per
  scene at this fidelity.
- **Vertex-shader sway** for non-interactive cloth - same trick as foliage.

### 3.5 Smoke / fire / atmosphere

- Billboarded sprite particles (§3.1) with procedural noise erosion in the
  fragment shader, additive blending for fire, normal blending for smoke.
- Fog: `THREE.FogExp2` is nearly free and adds more depth than any particle -
  reach for it FIRST when the brief says "atmosphere".
- True ray-marched volumetrics: `showcase` budget, desktop only, one volume.

### 3.6 Post-processing

`EffectComposer` (`UnrealBloomPass`, vignette, chromatic aberration) only at
`rich`/`showcase` budgets. Desktop ≤2 passes, mobile ≤1 (bloom OR vignette,
not both). Honour the style: bloom on a flat-design register is a block.

## 4. The contract - research commits, drawers obey, lenses verify

When paradigm/output is 3D, research.md MUST carry three extra committed
fields (the scene drawer does not improvise them):

```markdown
## Committed 3D extras
- renderSource:  three.js | three.js-webgpu | spline | three.js+gltf | hybrid   (+ scene URL / model list if not pure three.js, each mesh marked meshy or blender; §1.4 if webgpu)
- texturePolicy: none-flat | matcap-stylized | painted-plates | pbr-generated | pixel-lowres
- effectsBudget: none | ambient | rich | showcase   (+ which §3 effects, named)
```

`three.js-webgpu` (§1.4) is reserved for `effectsBudget: rich`/`showcase`
material-bearing heroes - it almost always pairs with `texturePolicy:
pbr-generated` (or a Meshy/Draco glb's baked PBR set) under an HDR environment.
Committing it on an `ambient`/`none-flat` piece is a research error: the
async-init + bundle cost buys nothing a flat-lit `three.js` scene wouldn't.

| `effectsBudget` | Permits |
|---|---|
| `none` | Lighting + fog only. |
| `ambient` | ONE §3.1 particle system ≤2k points (motes, drift) + fog. |
| `rich` | Particles ≤20k + ONE of {water, cloth, strand/fur} + ≤2 post passes. |
| `showcase` | Desktop-first everything; a named mobile demotion plan is REQUIRED (which effects drop, which budgets halve). |

- **prefers-reduced-motion:** halve effect intensity, quarter particle counts,
  freeze camera micro-motion. The scene still LIVES (per the living-world
  contract) - never zero it out.
- **Lens gating:** craft - fps 60 target / warn 45 / block 30, dispose
  hygiene, no rAF allocation; aesthetic - textures + effects wear the
  committed style (water reads as the BRIEF's water); concept - effects serve
  `successFeel`, not confetti for its own sake.
