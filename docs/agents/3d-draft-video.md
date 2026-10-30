# Editable 3D drafts for image and video generation

This is a shared production option for every orchestrator or drawer that plans,
commissions, or generates video, including video reached through another family.
Read this guide when composition, actor placement, background layout, camera
movement, or timing would benefit from a draft the user can manipulate.

## When to offer it

Offer **Editable 3D draft** alongside direct generation when the user wants to
control a shot, sketch a scene, try actor/background arrangements, or fix repeated
composition drift. Explain the concrete benefit for that shot: "You can move the
actors, arrange the background, and set the camera before generating the video."
It is optional for simple clips. Reuse the user's choice if already made; do not
ask again when the user has requested this chain or delegated the approach.

Local draft rendering uses no generation credits. AI refinement is a separate
paid step. Keep the family's existing concept and cost review requirements;
include the draft in that review rather than introducing a duplicate approval.
If the user wants to adjust it themselves, leave the populated chain ready and
return the composer node ID to the caller before paid generation. A leaf reports
that hand-off through its caller rather than silently continuing the chain.

## The chain

```text
3D editor / GLB or glTF asset / image or cutout
                         -> 3D composer -> draft MP4 -> Video generation -> final video
                                                        ^
                                                     prompt
```

- `spline-3d.out` publishes the native scene with its companion GLB snapshot.
  Use **Publish to composer** if that snapshot needs refreshing.
- `asset.out` can provide a saved GLB/glTF model or image. The composer's Import
  control also accepts local files; select glTF buffers and textures together.
- `composer-3d.in` accepts these assets. A connection makes an asset available in
  the Objects panel; it does not place an instance. Place each actor/background
  explicitly in the composition, or author its object entry in the canonical JSON.
- `composer-3d.out` is the rendered MP4. Its JSON document is editable source,
  not a generated video. It is not the `mm-composer` or its LIVE logic graph.
- The generation node is `kind: "skill", skill: "video-gen"`. Connect both
  `composer-3d.out` and `prompt.out` to its `in` port. The output goes to a video
  asset and then the original host surface. **Video from draft** is the canvas
  creation shortcut, not a separate node kind or skill ID.

Use `GET /__kinds/registry` for the current contracts. Append nodes through
`POST /__workflow/nodes/add?project=$TH_PROJECT_ID` with stable IDs and
`placement: "below"` or `"right"`. Reuse existing nodes on a repeat run, preserve
the user's edits, and never replace the full graph to add this chain. For example:

```json
{
  "placement": "below",
  "addNodes": [
    {"id":"draft_shot","kind":"composer-3d","branch":"main","title":"Arrange the shot","x":0,"y":0,"w":1080,"h":720},
    {"id":"p_shot","kind":"prompt","title":"Finish the shot","text":"Replace the actor proxies with the described subjects. Preserve their placement, camera movement, and timing. Apply the agreed appearance and lighting.","x":1120,"y":0,"w":320,"h":220},
    {"id":"s_shot","kind":"skill","skill":"video-gen","provider":"fal","model":"fal-ai/kling-video/o3/pro/video-to-video/edit","title":"Video from draft","x":1120,"y":270,"w":320,"h":260},
    {"id":"a_shot","kind":"asset","assetKind":"video","path":"source/main/assets/shot.mp4","x":1480,"y":270,"w":320,"h":240}
  ],
  "addEdges": [
    {"from":"draft_shot.out","to":"s_shot.in"},
    {"from":"p_shot.out","to":"s_shot.in"},
    {"from":"s_shot.out","to":"a_shot.in"}
  ]
}
```

The model in the example is currently integrated. Verify it is present in
`GET /__capabilities?project=$TH_PROJECT_ID` under `videoModels` with `v2v`, and
that its provider has a key before spending credits. Substitute project-specific
IDs, prototype paths, prompts, and scene content. Wire existing source assets
with `{ "from": "<asset-or-editor-id>.out", "to": "draft_shot.in" }`.

## Populate a useful draft

Read the composer's `edit` authoring schema, then save
`source/<prototype>/composer3d-<nodeId>.json`. Build one shot with named objects
such as Actor A, Actor B, Background, and Foreground. Use primitives as blocking
proxies, imported models for shape, and image planes for sketches or cutouts.
Flat images remain flat planes; this does not reconstruct hidden geometry or
automatically rig characters. Existing glTF animation clips can play on the
timeline. Keep a mapping from each proxy to the intended generated subject.

Set camera position, target, field of view, actor transforms, background, lights,
and keyframes. Preserve intended quiet zones and the approved composition.
Respect existing `sourceId` and `revision` fields on wired objects. Show the user
Scene for placement, Timeline for movement, and Render for the actual preview.
An empty composer card or a graph diagram alone is not a prepared draft.

Render in the Render tab so the host saves the JSON, publishes the MP4, and stamps
the node's `bakedPath`. Automation may call
`POST /__render_3d?project=$TH_PROJECT_ID` with `{document: <saved JSON>, output:
"source/<prototype>/video/composer3d-<nodeId>.mp4"}`. That endpoint renders bytes
only; do not assume it updates canvas node state. Use the returned file path as
an asset input when working without the mounted composer host.

Rendering needs Node.js, Playwright Chromium, and ffmpeg. The renderer supports
24 or 30 fps, up to 15 seconds and 1080p. For the current video-to-video adapter,
use 3-15 seconds and at least 720 pixels on both axes, for example 1280x720 or
720x1280. Direct uploads are limited to 11.5 MB; larger existing project assets
can be wired. Keep the draft available even if AI generation is unavailable.

## Carry the draft through every hand-off

Record `draftWorkflow` beside the asset brief in the visual plan or storyboard,
and copy it into every downstream envelope unchanged. These are planning fields,
not new top-level API request parameters:

```json
{
  "draftWorkflow": {
    "mode": "composer-3d",
    "composerNodeId": "draft_shot",
    "documentPath": "source/main/composer3d-draft_shot.json",
    "inputPath": "source/main/video/composer3d-draft_shot.mp4",
    "referenceFramePath": null,
    "reviewState": "awaiting-user",
    "preserve": ["Actor A on the right", "Background horizon", "Camera dolly and timing"],
    "appearanceBrief": "Replace the named proxies with the agreed subjects and materials"
  }
}
```

Set `reviewState` to `ready` only after the requested user adjustment/review is
complete or an existing delegation authorizes proceeding. A queued or missing
MP4 is not ready. After a scene edit, render again before generating from it;
keep the last successful draft until the replacement succeeds. A family that
already has concept plates keeps them as the appearance/composition contract.
The draft adds editable staging and motion; reconcile conflicts before spending.

For video refinement, pass the saved MP4 as `input_path` and explicitly select
the compatible `v2v` model. Do not pass the MP4 as an image reference or silently
fall back to a text-only or image-only model if video conditioning is unavailable.

```json
{
  "skill": "video-gen",
  "provider": "fal",
  "model": "fal-ai/kling-video/o3/pro/video-to-video/edit",
  "prompt": "<appearance brief and the composition/motion to preserve>",
  "input_path": "source/main/video/composer3d-draft_shot.mp4",
  "output": "source/main/assets/shot.mp4",
  "options": {"keep_audio": false}
}
```

Send this to `POST /__asset_generate?project=$TH_PROJECT_ID`. The adapter validates
the file and sends `video_url`. Do not overwrite the draft with generated output.
Use `options.scrub: true` when the existing family requires seekable video. The
draft guides generation; it does not guarantee exact geometry or actor identity.
Check the result against the agreed actor arrangement, background, camera, and
timing, then retain the editable chain for another pass if needed.

## Use the draft to visualize an image

When the still only needs 2D arrangement, use the lighter
[composition draft workflow](composition-draft-image.md) with layers and sketches
instead of requiring a video render. It includes the photography/illustration
enrichment hand-off and the explicit PNG input to the image generator.

For a still composition or image-to-video start frame, extract the chosen frame
from the rendered draft with ffmpeg into a project-local PNG. Record its path in
`referenceFramePath` and create an image asset node for it. Pass the actual PNG
as `input_path` to an image-edit or image-to-video model that supports it. The
composer currently exports video; do not invent a still-image output port.
Preserve the camera, actor placements, and background from that frame while
describing the desired finished appearance. This also works as a cheap visual
reference during concept-plate review.

See `editor/tools/composer3d/README.md` on the protocol mount for the editor's
controls and implementation limits. All authored scenes, assets, and plans stay
inside the active project; using this workflow does not authorize editor changes.
