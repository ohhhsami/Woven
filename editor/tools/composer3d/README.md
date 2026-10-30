# 3D composer

The `composer-3d` app node accepts 3D editor output, GLB/glTF models, and flat
images. It saves a shot document and renders an MP4 for downstream video generation.

Orchestrators can offer this as an editable staging step before generation. See
[the shared agent workflow](../../../docs/agents/3d-draft-video.md) for canvas
wiring, user review, downstream hand-offs, and extracting image references.

## Using the node

1. Add **3D composer** from the app-node library.
2. Connect a 3D editor or asset to its input. Click the linked asset in the
   Objects panel to place an instance. Use Import for local models or images.
3. Arrange objects in Scene. **Frame object** fits the orbit view to a selection;
   **Use this view** sets the shot camera. Camera position, target, and field of
   view are editable in the inspector.
4. In Timeline, select an object or Camera, add a key at the start, move the
   playhead, and adjust the pose. Once a track has keys, subsequent pose edits
   create or replace a key at the playhead. Imported model clips play on the
   same clock. Smooth, Linear, and Hold interpolation are available.
5. In Render, click **Render MP4**. The video is saved in the project and becomes
   the node's output. A video asset card is created if the output is unwired.
6. Connect that output and a prompt to a Video generation node. The model picker
   selects **Kling O3 Edit Video** when a draft video is connected.

The 3D editor publishes a GLB snapshot on initialization and scene edits. Its
**Publish to composer** button can refresh the snapshot explicitly. The existing
native scene output remains available, with the snapshot path stored alongside it.
Native scenes containing imported or baked geometry restore their published
snapshot as a group, retaining geometry and embedded animation clips.

## Files and runtime

- Canonical document: `source/<prototype>/composer3d-<id>.json`.
- Imported files: `source/<prototype>/composer3d-<id>-assets/`.
- Rendered video: `source/<prototype>/video/composer3d-<id>.mp4`.
- The host owns saves and imports through the existing driven-tool bridge.
- `POST /__render_3d?project=<id>` renders an immutable document snapshot using
  Playwright and ffmpeg. Files are published atomically after encoding succeeds.
- `window.__composer3d.render(seconds)` evaluates camera, transforms, and glTF
  animation at an explicit time. Preview and export use the same evaluator.

Rendering requires Node.js, Playwright Chromium, and ffmpeg. The existing
`editor/tools` package supplies Playwright. Missing dependencies return an error
to the Render panel. Rendering is limited to one job at a time, 15 seconds,
24 or 30 fps, and at most 1920 x 1080 pixels. It performs no paid generation.

Direct file import supports files below 11.5 MB through the existing binary-save
endpoint. Larger existing project assets can be connected as nodes. For a glTF
file with external buffers or textures, select those files together; the importer
packs them into a GLB. Flat images remain planes with transparency.

Video generation uses a configured fal key and the
[Kling O3 Edit Video API](https://fal.ai/models/fal-ai/kling-video/o3/pro/video-to-video/edit/api).
Local input files are validated before dispatch: MP4/MOV, 3-15 seconds, dimensions
720-3840 pixels, and at most 200 MB. The adapter sends `video_url`, never
`image_url`, and restricts fallback models to video-conditioned generation.
Appearance-reference URLs are also accepted through `options.image_urls`.

## Verification

Run from the repository root:

```sh
node editor/tests/test-composer3d-model.mjs
node editor/tests/test-composer3d.browser.cjs
python3 editor/tests/test_composer3d.py
python3 -m editor.kinds.test_io_contract
```

The browser test uses an isolated fixture project and the production node host,
write handlers, renderer, and generation dispatcher. It exports a real MP4 and
checks frame count, size, playback, imports, native rigged models, keyframes,
undo/redo, and model selection. The generation request is intercepted, so this
test does not spend API credits. Generated evidence stays in the ignored
`editor/tests/.composer3d-output/` folder.
