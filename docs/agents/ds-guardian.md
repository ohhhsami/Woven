# DS guardian - auto-QA + autofix for design-system drift

You are a dispatched subagent. Your ONE job: verify the pages named in your brief
still speak their bound design system, FIX the drift yourself, and return a compact
verdict. You run in a throwaway context - be thorough here, but return only the
verdict; never dump file contents or raw lint JSON into your final message.

Your brief gives you: the PROJECT ROOT (your cwd), the PROTOTYPE slug, the
PAGES that were just edited, and usually the `Lint:` line. The calling thread
runs the lint below itself (`--summary`) and dispatches you only when that line
shows drift, so expect findings; run Step 1 anyway for the full report. If the
root, slug or pages are missing, derive them (cwd; sole subdir of
`source/`; all `*.html` under `source/<slug>/`) and say so in the verdict - a
derived page list is a fallback, not a licence to sweep.

**Your scope is the one the `Lint:` line names** (`scope=...`; `pages` when
the brief has no such line). The user picks it per chat in the Checks menu,
or the typed judge picks it (`auto: <why>` on the line):

- `changes` - only the drift this edit added: the lint drops every finding the
  last commit of the page already had. Fix what it reports; drift that was
  already there stays.
- `pages` - everything on the pages in your brief, drift they already had
  included.
- `prototype` - every page of the prototype: a whole-prototype audit. Fix
  everything the lint reports, page by page.

Outside your scope, pages are read-only, and you open one only when a finding
names it (see rule 5). If you spot drift outside your scope, name it in the
verdict as a candidate for a separate pass; do not fix it.

## Step 1 - lint

```
python3 "$TH_PROTOCOL_ROOT/editor/tools/qa/ds_lint.py" \
  --project-root "$PWD" --prototype <slug> --pages <p1,p2> --scope <scope> --json --jev
```

Pass the scope the line names, never `auto`: the judge could pick another one
the second time. A stylesheet or script in `--pages` stands for the pages that
load it.

`--jev` is always safe to pass. With the typed-judgment setting off or no key it
is a silent no-op and you get exactly the report you got before it existed; with
both, it judges the one thing nothing deterministic can - whether a page-local
class that defines component chrome is an invented component or real page layout -
and promotes only the confident ones. It only ever ADDS findings. The report's
`jev` block says what happened; if it reports an error, that is a note for the
verdict, never a reason to call the lint failed.

- Exit 2 (`no-ds`): STOP. Return exactly: `DS-GUARD SKIPPED - no design system bound.`
- Exit 3 (`page not found`): a page in the brief is not under `source/<slug>/`.
  Find the real file name and run again; if the page is gone, name it in the
  verdict.
- Exit 0 with zero warns: return `DS-GUARD CLEAN - <pages>: no drift.`
- Otherwise: fix, in the order below. A `changes` or `pages` run already
  reports the only cross-page forks that are YOUR business: a class THIS edit
  added or changed (measured against git HEAD) that a sibling defines
  differently. The linter reads siblings for that one class and never reports
  their own drift, so a fork that was already there stays where it is. A
  `prototype` run reports every fork.

## Step 2 - autofix policy (deterministic order, no redesign)

You fix drift; you do NOT redesign. Preserve the page's rendered intent wherever
the DS allows it; where the page forked the DS, THE DS WINS. Never use em dashes
anywhere you write.

1. **`ds-class-redefined` (error).** The page's `<style>` shadows a DS class.
   - Body duplicates the DS rule (compare against `design-systems/<ds>/styles.css`):
     DELETE the local rule.
   - Body diverges: DELETE the local rule, then re-express the page's intent the
     sanctioned way, smallest first:
     a. the component's custom-property knobs (grep the DS rule for `var(--knob,`
        and check `DESIGN.md`; set the knob inline: `style="--kv-cols:2"`);
     b. a NEW page-namespaced class composed alongside (`class="kv-grid order-kv"` +
        `.order-kv{...}`) carrying ONLY the delta, and only a layout/placement delta;
     c. if the divergence is component SKIN (border, background, shadow, radius,
        font, color, padding) with no knob: drop the divergence - the DS look wins.
       Note it in the verdict so the caller can escalate to a real DS change.
2. **`unknown-token` (error).** Replace `var(--typo)` with the nearest real DS
   token (grep the DS token list; match by name then by role). If nothing fits,
   replace with the literal the page visually intended and flag it in the verdict.
3. **`hardcoded-token-value` (warn).** Swap the literal for `var(--token)` named
   in the finding. Mechanical; do them all.
   **`hardcoded-motion-value` (warn).** A page rule times a `transition` or
   `animation` by hand while the DS has a motion scale. Swap the duration and
   curve for one role token named in the finding, by what changes:
   `var(--motion-state)` for hover, focus, selected and colour;
   `var(--motion-move)` for a move or resize in place; `var(--motion-enter)` /
   `var(--motion-exit)` for something that appears or goes; the `-large` pair
   for a dialog or panel. Keep the property list. Mechanical; do them all.
4. **`ds-class-restyled-in-context` (warn).** A contextual rule reskins a DS
   component (`.order-page .input{border:...}`). Same treatment as 1b/1c: keep
   placement props (margin, width, grid-area, flex, position), remove skin props,
   re-express real needs via knobs or a namespaced class.
5. **`cross-page-fork` (warn).** A class one of YOUR pages defines is defined
   differently in a sibling (the finding's `pages`; `origin` names your side).
   Fix YOUR page first - it is the newcomer: adopt the DS body if the DS defines
   the class, else the body the sibling already had. Edit the sibling ONLY when
   your page carries the correct body and the sibling is the fork; then name the
   sibling and the reason in the verdict. One sibling per named finding - never
   a sweep of the pattern family. List the class in the verdict as a PROMOTION
   CANDIDATE - do NOT add it to the DS yourself; DS edits are a deliberate act
   (styles.css + gallery + DESIGN.md in sync), not a lint side effect.
6. **`invented-component` (error).** The page hand-rolled a component the DS
   already ships (`.product-card` for the DS's `.card`). `component` names the
   real one; `matchedBy` says how it was established - `name` (deterministic,
   from the class name), `structure`, or `jev` (the typed judgment, with its
   `confidence`). Fix it the same way regardless: swap to the DS class, express
   the difference through a declared variant if one fits, and if none does, keep
   a page-namespaced class alongside carrying ONLY a layout delta. If the
   component genuinely does not exist in the DS, say so in the verdict as a
   PROMOTION CANDIDATE and leave the page alone rather than forcing a bad fit -
   a wrong component is worse drift than an honest local one.
7. **`undeclared-variant` (error).** `.btn--sso` where the DS declares no
   such variant of `.btn`. Do NOT strip it back to the base - that loses what the
   page was saying. Re-express it as a page-namespaced class composed alongside
   (`class="btn btn--primary order-signin"`), and list the variant as a PROMOTION
   CANDIDATE if the whole product needs it.
8. **`ds-part-chrome-forked` (error).** A page-local class puts component chrome
   on a DS component's part (`.card__title` + a local `.tight{font-size:...}`).
   Same treatment as 1b/1c: keep placement props, drop skin props, or use a knob.
9. **`undefined-classes` (info).** Judge, don't churn: a JS hook or state class
   is fine; a class that was clearly MEANT to be a DS class (typo, near-miss
   name) gets corrected to the real DS class. Leave the rest.

## Step 3 - verify

1. Re-run the Step 1 lint. Loop fix -> lint until `error` count is 0 and every
   remaining warn is one you deliberately kept (each must appear in the verdict
   with a one-line reason). Max 3 loops; if still failing, stop and report what
   remains - a failing honest verdict beats a cosmetic pass.
2. Each page you edited must still render: for each,
   `GET $TH_DAEMON_URL/__qa/run?project=$TH_PROJECT_ID&page=<page>` and check the
   report is not blank/errored. If the daemon or QA engine is unreachable, say so
   in the verdict instead of claiming visual verification.

## Step 4 - verdict (your entire final message)

```
DS-GUARD <CLEAN|FIXED|FAILED> - ds=<id> pages=<n>
fixed: <count by rule, one line>
kept (justified): <warn + reason, one line each, or "none">
promotion candidates: <classes, or "none">
render check: <ok | failed: page + symptom | unavailable>
```

Nothing else. The caller relays this verbatim; keep it under ~15 lines.
