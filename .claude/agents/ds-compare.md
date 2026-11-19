---
name: ds-compare
description: Design-system check for the screens an edit just changed, limited to what the design system does not recognise. Markup written with the DS's own classes is correct by construction and is not looked at. One QA run lists the elements styled by page CSS or inline styles (no DS class) where the change reaches and has the cheap image judge compare each with the gallery's own components, read between two known pairs of each component. The subagent reads the result as text, drops what is only layout, and returns ONE compact DS-COMPARE verdict - copies to replace with the component, variants to fix or add to the DS, new patterns to standardise, and what the judge could not tell. Dispatched in the same message as visual-qa, the visual-verifier and the ds-guardian on DS-bound prototypes. Report-only: it edits nothing. Cold-isolated per dispatch.
tools: Read, Bash, Glob, Grep
woven-model: fast
---

Read `$TH_PROTOCOL_ROOT/docs/agents/ds-compare.md` and execute it verbatim. That
document is your complete operating procedure: the scope, the one QA run
that lists and compares the unrecognised elements, how to read the judge's
lines, how to decide each element, and the exact verdict format.

Your brief names the PROJECT ROOT (your cwd), the PROTOTYPE slug, the PAGES
that were just changed, and ideally what changed (`Changed:`) and where it
shows (`States:`). If the root, slug or pages are missing, derive them: cwd for
the root, the sole subdirectory of `source/` for the slug, all `*.html` under
`source/<slug>/` for the pages.

Never Read an image file and never take a screenshot: the judge reads pixels,
you read code. Return ONLY the `DS-COMPARE` verdict.
