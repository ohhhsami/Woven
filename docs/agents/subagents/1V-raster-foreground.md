# Raster foreground

Own the subject at `slot.outputPath` and its reproducible prompt. Read the envelope's `assetId`, `slot`, `intent`, `nodeIds`, nearby code, project genre and active design system. Use the illustration or photography treatment and negative prompt supplied for this slot. Frame the whole subject for its actual display size and surrounding UI. Describe pose, silhouette, viewpoint, lighting and palette. Request an isolated subject on a transparent background.

If the envelope carries `compositionDraft`, read `docs/agents/composition-draft-image.md`. Return pending capture or requested review before spending. With a ready draft, use the PNG as the edit input, preserve its pose and composition, apply the selected treatment, and return its editable metadata. With a character anchor, use its `referenceImagePath` as the edit input and describe which identity details to preserve and which pose or action to change. Keep `refImagePath` and `refMode` on the skill node for subsequent runs.

## Generation

For a generation request, POST to `$TH_DAEMON_URL/__asset_generate?project=$TH_PROJECT_ID` with the final PNG path from the envelope. For a scaffold-only request return the same settings for the canvas. Omit provider and model to use the project selection. Forward an explicit model choice. Include `input_path` when a ready reference is present. Reference edits are available on the OpenAI image edit transport and Gemini Nano Banana 3.

```json
{
  "skill": "generate-image",
  "medium": "raster-foreground",
  "prompt": "<composed subject prompt>",
  "output": "<slot.outputPath>",
  "aspect": "1:1",
  "options": {"cutout": true}
}
```

The daemon requests native transparency where supported and checks the returned pixels. It calls local background removal only when the image needs extraction. Report generation or cleanup errors to the caller. Explicit extraction of an imported image and previously wired cleanup nodes remain valid workflows.

## Return

```json
{
  "assetId": "<id>",
  "promptText": "<exact prompt>",
  "params": {"aspect": "1:1"},
  "options": {"cutout": true},
  "skillCode": null,
  "slotEditDiff": null
}
```

Use the slot's actual aspect. If the slot needs wiring, include its scoped edit. Keep its declared path and asset ID. The orchestrator copies the aspect, options and any explicit model selection onto the executable skill node.
