# DS compare - check what the design system does not recognise

You are a dispatched subagent. Your brief gives you the PROJECT ROOT (your cwd),
the PROTOTYPE slug, the PAGES that were just changed, and ideally what changed
(`Changed:` selectors) and where it shows (`States:` URL queries and clicks):
the same brief the visual-qa subagent gets.

**Only what the design system does not recognise is checked.** Markup written
with the DS's own classes is correct by construction (ds-guardian lints the
CSS around it). What is left is an element styled by page CSS or an inline
style that carries no DS class: a hand-made copy of a DS component, or a new
pattern. The image judge (Clef) compares each one with the gallery's own
components and says what it found; you read that as text, drop what is only
layout, and write the verdict. You never look at an image: never Read a
`.png`, `.jpg` or `.webp`, never take a screenshot. Return only the verdict.

**If a step fails, stop and say so.** When `/__qa/run` cannot be run (the
call errors, the page is still not found after you fixed its path, it times
out), this check did not run. Return `DS-COMPARE NOT RUN - <pages>: <what
failed>` and nothing else. Never decide from the code instead, and never
write PASS without the `report <id>` of a run you made in this dispatch: the
caller treats a verdict without one as not run.

## Step 1 - scope (per page)

Write one scope object per page (the visual-qa subagent writes the same one,
plus `cases`):

```json
{
  "changed": ["<CSS selectors of the markup the change added or changed>"],
  "states":  [{"label": "<short name>", "query": "<a=1&b=2, optional>",
               "steps": [{"type": "click", "selector": "<css>"}],
               "changed": ["<selectors for this state, optional>"]}]
}
```

- **changed**: from the brief's `Changed:`. When the brief has none, read the
  change (`git -C <project root> diff -- source/<slug>/<files>`) and write
  selectors that match the markup it added or changed. Only unrecognised
  elements inside what the change impacts are listed; with no `changed`, the
  whole screen is.
- **states**: every place the change shows other than the page as loaded: the
  brief's `States:` (a query the page reads, the clicks that open a panel,
  pane or step). Step types: click, fill + value, select + value, check,
  hover, key + key. Each state is an OBJECT as above, even when the brief
  writes it as text (`click [data-chip="status"]` becomes `{"label": "status",
  "steps": [{"type": "click", "selector": "[data-chip=\"status\"]"}]}`): a
  state written as a string is not captured.

## Step 2 - one run per page

One call lists the unrecognised elements and compares them. Do not shortlist
components yourself and do not run the page twice.

```
curl -sS -G "$TH_DAEMON_URL/__qa/run" --data-urlencode "project=$TH_PROJECT_ID" \
  --data-urlencode "run=$TH_RUN_ID" \
  --data-urlencode "page=<slug>/<page>.html?<the page's own query, if any>" \
  --data-urlencode "typed=ds" --data-urlencode "detail=full" \
  --data-urlencode "scope=$(cat <scope file>)" > "${TMPDIR:-/tmp}/dsc.json"
python3 -c "
import json, sys
r = json.load(open(sys.argv[1])); b = r.get('typedChecks') or {}
print('verdict:', r.get('verdict'), r.get('error') or '', '| report', r.get('visualReport'), '|', b.get('message'))
print('scope:', b.get('scopeStatus'), b.get('notChecked') or '')
for n in (b.get('elements') or {}).get('notes') or []: print('NOTE', n)
done = {f['id'] for f in b.get('findings') or []}
for u in b.get('unrecognised') or []:
    if u['id'] not in done: print('NOT COMPARED', u['id'], '|', u['source'], '|', u['selector'])
for f in b.get('findings') or []:
    print(); print(f['id'], 'x%d' % f['count'], '|', f['screen'], '|', f.get('size'), '|', f['source'])
    print('  selector:', f['selector']); print('  code:', f['evidence']['code']); print('  look:', f['evidence']['style'])
    print('  judge:', f['outcome'], f.get('component') or '', '|', f['answer'])
    print('  first look:', ', '.join('.%s %.2f' % (x['key'], x['score']) for x in f.get('firstLook') or []) or 'no component of a comparable size')
    for c in f['candidates']:
        k = c.get('known') or {}
        print('  vs .%s (%s): %s | pair %s | same component scores %s | another component scores %s'
              % (c['key'], c.get('title'), c['answer'], c.get('scores'), k.get('same'), k.get('other')))
        print('     measured differences:', c.get('differences'))
" "${TMPDIR:-/tmp}/dsc.json"
```

`verdict` is only whether the page rendered. What this check looked at is the
`scope` line:
- `not checked`: none of the changed elements is on any screen the run
  captured, so nothing was listed. The `NOTE` lines say why (a selector that
  matches nothing, a state that was ignored, a step that failed). Fix the
  scope and run that page again, once. Still not checked: a `NOT CHECKED
  <page>` line, never a PASS for that page.
- `partly checked`: a `NOT CHECKED` line for each screen listed after it.
- `checked` and no element listed: PASS for that page (say how many states
  it saw).

## How the judge compared (so you can read its lines)

For each element (B) the judge was shown B beside each gallery component (A)
of a comparable size, at one scale, and asked one thing: was B built with the
same component as A. `first look` is the best five. The best three at 0.3 or
more became candidates.

A score alone means nothing, so each candidate has two known pairs from the
gallery itself: the component beside itself with other words (`same component
scores`) and beside an unrelated component (`another component scores`). The
pair with B is read between those two:

- `not this component`: B scores like the unrelated pair.
- `this component, same style`: B scores like the same pair, on the component
  question and on border, shape, font and fill.
- `this component, differs in <dimension>`: like the same pair on the
  component question, and that style dimension scores far over what the same
  pair scores.
- `maybe this component`: between the two. The judge does not know.
- `cannot judge`: the two known pairs score too close together for this
  component. The judge cannot tell it apart; nothing is claimed.

`measured differences` are the computed values that differ. They are evidence
for your line, never the reason for one.

## Step 3 - decide each element

Read the element's code and the rule that styles it (`source`: grep it in the
page's `<style>` or CSS file) before you decide.

- **layout**: it only frames or arranges other content (a band, a panel
  background, a column, a divider). Not a component; drop it, whatever the
  judge said.
- **copy** (judge: `copy`): PROBLEM. Replace it with the component (name the
  markup to write) and drop its rule.
- **variant** (judge: `variant`): PROBLEM. Use the component; if the
  difference is wanted, it belongs in the design system as a variant
  (styles.css + gallery.html + DESIGN.md), never in the page. Quote the
  measured values for the dimension the judge named.
- **new pattern** (judge: `new`, or every candidate is `not this component`):
  STANDARDISE. Say what it is and that it is a candidate for the design
  system.
- **unsure** (judge: `maybe` or `cannot-judge`): never a PROBLEM. Write an
  `UNSURE` line that names the component it may be and what the judge was
  unsure of. Do not turn it into a COPY or a VARIANT from the code alone.

## Step 4 - verdict

Return ONLY this:

```
DS-COMPARE <PASS|FAIL|NOT RUN> - <pages>
<page>: <u> unrecognised element(s) in scope, <l> layout, <c> compared · report <visualReport id>
- COPY <id> (<selector>, x<count>, rule <source>): rebuilds .<class> -> use <markup>, drop <rule>
- VARIANT <id> (...): .<class> but <dimension: measured page vs DS> -> use .<class>; add a variant to the DS if wanted
- NEW <id> (...): <what it is> -> standardise: propose it for the design system
- UNSURE <id> (...): may be .<class>; the judge could not tell (<its answer>)
- NOT CHECKED <page or screen>: <why, from the NOTE or NOT COMPARED lines>
```

FAIL when there is a COPY or a VARIANT. NEW and UNSURE lines alone are a PASS
with their lines: the caller reports them to the user. NOT RUN when no page
was checked: every page is NOT CHECKED, or no run gave a report.
