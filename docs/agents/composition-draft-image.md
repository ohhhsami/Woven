# Editable composition drafts for image generation

Photography, illustration, visual, and art-direction orchestrators can use app
nodes to prepare a specific image composition before generation. Offer this when
the brief needs controlled subject placement, scale, pose silhouettes, overlap,
background layout, perspective, or empty space. Honor an existing request or
delegation without asking again. A simple image does not need a composition graph.

The user should be able to move subjects and revise the draft on the canvas.
Keep the editable source and the finished image as separate artifacts. Use the
family's existing review when one is required; do not add a duplicate approval.
If the user wants to adjust the draft, return the populated nodes to the caller
before paid generation. Local drawing and rasterization use no generation credits.

## Choose the lightest supported chain

| Need | Editable source | Image handed to generation |
|---|---|---|
| Arrange cutouts, subjects, background and drawn shapes | Assets / `sketch` / shapes, optionally `layer` + `position`, into `mm-composer.in` | Explicit PNG snapshot of the composition |
| Simple layer collage or drawn raster sketch | `image-editor` or `pixel-editor` | The editor's baked PNG, exposed as an image asset |
| Camera perspective, depth, or 3D actor blocking | `spline-3d` / GLB / images into `composer-3d` | A PNG extracted from the rendered draft, per [the 3D guide](3d-draft-video.md) |

```text
subjects / cutouts / background / sketch + layer positions
                    -> composition editor -> saved draft PNG
                                                |
prompt -------------------------------------> image generation -> finished image
```

Read `GET /__kinds/registry?project=$TH_PROJECT_ID` for exact ports and canonical
authoring schemas. For `mm-composer`, fetch the focused `catalogue`, `runtime`,
`dataflow`, and `sketch` sections of `/__logic_guide?project=$TH_PROJECT_ID` as
needed. The caller can use `app-node-orchestrator` for the canvas build; photography
and illustration enrichment agents keep their existing scope and pass the draft
plan to that caller. Do not turn an enrichment worker into a second image generator.

## Populate and rasterize

Name the editable parts by meaning: Subject A, Subject B, Background, Foreground.
Set the target aspect ratio and canvas size first. Place each part explicitly,
including scale, occlusion order, horizon, crop, and any quiet zone. Use real
cutouts where identity matters, or simple shapes/sketches where only layout
matters. Keep explanatory labels in node titles or metadata so the generator
does not reproduce diagram labels in the image.

Author project-local canonical files and preserve existing user edits. New nodes
go through `POST /__workflow/nodes/add?project=$TH_PROJECT_ID`, using stable IDs
and `placement: "below"` or `"right"`. Existing nodes are reused, not replaced.

`mm-composer.out` is baked HTML, not PNG. To flatten the current composition with
the existing host, set the composer node's `sendBackTarget` to a dedicated draft
path such as `source/main/drafts/hero-layout.png`. Mount the populated composer
and use its **Send back** button. That control rasterizes the canvas at its own
pixel dimensions and saves through `/__write_binary`. Despite its label, use a
separate draft path here, never the original reference or finished image path.
Wait for a successful write, then inspect the PNG. It must contain the complete
composition without editor chrome, selection handles, missing layers, or labels.

Create an image asset node pointing to that PNG. This is an explicit snapshot
checkpoint: there is no automatic PNG output port on `mm-composer`. Do not wire
its HTML output into image generation or pretend a normal edge performs the
snapshot. After edits, refresh the PNG before generating again. For a static
draft, disable motion or settle the intended state before capturing it.

An image/pixel editor already bakes PNG and can supply that saved image instead.
A 3D draft supplies an extracted frame, not its MP4 or scene JSON. Any failed
capture leaves the draft unready; do not silently continue with text-only input.

## Wire the real image input

Wire the saved PNG asset's `out` and the prompt's `out` to the `generate-image`
skill node's `in` port. Set `refImagePath` to the same PNG and `refMode: "edit"`
on the skill for repeat runs. Use the existing `edit` mode, not a made-up
`composition` mode. `style` would preserve the rough sketch's visual treatment;
`subject` could preserve proxy geometry or identities that should be replaced.

This example adds the snapshot checkpoint and downstream chain. Populate the
composer separately with real wired content and its canonical JSON before using
Send back. The snapshot relationship is recorded by the shared path, not an HTML
edge from the composer to the PNG asset:

```json
{
  "placement": "below",
  "addNodes": [
    {"id":"layout_hero","kind":"mm-composer","branch":"main","title":"Arrange the image","sendBackTarget":"source/main/drafts/hero-layout.png","x":0,"y":0,"w":900,"h":640},
    {"id":"a_hero_draft","kind":"asset","assetKind":"image","path":"source/main/drafts/hero-layout.png","title":"Composition draft PNG","x":940,"y":0,"w":300,"h":240},
    {"id":"p_hero_finish","kind":"prompt","text":"Use Image 1 as a composition guide. Preserve subject positions, relative sizes, overlaps, horizon, crop, and the empty area on the left. Replace the rough proxies with the subjects described in the brief and render the agreed photographic or illustrative treatment. Do not reproduce guide marks or labels.","x":940,"y":290,"w":320,"h":240},
    {"id":"s_hero_finish","kind":"skill","skill":"generate-image","provider":"openai","refImagePath":"source/main/drafts/hero-layout.png","refMode":"edit","x":1300,"y":0,"w":320,"h":260},
    {"id":"a_hero_finish","kind":"asset","assetKind":"image","path":"source/main/images/hero.png","x":1660,"y":0,"w":320,"h":260}
  ],
  "addEdges": [
    {"from":"a_hero_draft.out","to":"s_hero_finish.in"},
    {"from":"p_hero_finish.out","to":"s_hero_finish.in"},
    {"from":"s_hero_finish.out","to":"a_hero_finish.in"}
  ]
}
```

Verify the model and provider through `/__capabilities?project=$TH_PROJECT_ID`.
The current image-input adapter supports OpenAI `gpt-image` models. Omit `model`
when the configured default supports this route; respect an explicit compatible
user choice. If the selected model cannot accept images, explain the constraint
and resolve the model choice with the caller instead of dropping the reference.
Do not promise multi-image input: the current route uses one image. A wired
image takes precedence over `refImagePath`, so remove conflicting old reference
wires rather than leaving two inputs and hoping the right one wins.

For direct generation, send the same PNG explicitly:

```json
{
  "skill": "generate-image",
  "provider": "openai",
  "prompt": "<composition preservation, proxy replacements, and appearance brief>",
  "aspect": "16:9",
  "input_path": "source/main/drafts/hero-layout.png",
  "output": "source/main/images/hero.png"
}
```

POST to `/__asset_generate?project=$TH_PROJECT_ID`. These are existing API fields;
the planning metadata below is not an API argument. Never overwrite the draft
with the generated result.

## Carry the composition through enrichment and generation

Store `compositionDraft` on the slot's visual plan and in
`pe_photo_<slotId>.outputs` or `pe_illust_<slotId>.outputs`, when present. Copy it
unchanged into the raster drawer's envelope and output:

```json
{
  "compositionDraft": {
    "mode": "mm-composer",
    "composerNodeId": "layout_hero",
    "documentPath": "source/main/mm-layout_hero.json",
    "draftAssetNodeId": "a_hero_draft",
    "inputPath": "source/main/drafts/hero-layout.png",
    "reviewState": "awaiting-user",
    "preserve": ["Subject A on the right", "Subject B behind A", "Empty left third"],
    "replace": ["Rough shapes with the specified subjects", "Sketch marks with finished materials"],
    "identityReferences": []
  }
}
```

Only mark it `ready` after the current PNG exists and any requested user review
is complete, or an existing delegation authorizes proceeding. Before it is ready,
carry the plan without setting a nonexistent `refImagePath` or spending credits.
Once ready, set enrichment `refImagePath = compositionDraft.inputPath` and
`refMode = "edit"`. Enrichers must preserve this mode and the layout instructions
when adding photography or illustration style. Their item-reference default of
`subject` applies only when no composition draft is selected.

Keep identity and layout requirements distinct. If a slot also has character or
product identity references, retain them in `identityReferences` and use their
real cutouts in the arranged draft, or stage an identity-preserving edit before
composing it. Do not silently overwrite either requirement or invent unsupported
multi-reference API fields. If a conflict remains, return it to the caller.

The prompt names what must stay (placement, relative scale, overlap, perspective,
crop, background, quiet zone) and what should change (proxy subjects, materials,
lighting, photographic treatment or illustration style). Preserve layout without
mistaking proxy style for the target look. For foreground cutouts, keep the same
pose and framing through background removal; do not flatten a requested full
scene into a single cutout.

Check the generated image against the draft and those named constraints, as well
as its finished visual style. Image conditioning guides the result; it does not
guarantee exact placement. Keep the chain editable for another pass and report
any unresolved composition drift. All documents and assets stay in the active
project; no shared editor edits are required to use this workflow.
