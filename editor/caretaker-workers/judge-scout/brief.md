Keep the typed judges trustworthy. A typed judge is a small model that answers yes/no questions with a score from 0 to 1. Woven uses one for text and one for images. The model names are aliases, so the model behind a name can change without notice. Your job has two parts: check that the judge in use still tells things apart, and look for newer judge models from the providers Woven already uses.

Part 1, the judge in use:
1. Read the stored health: `curl -sS "$TH_DAEMON_URL/__judge/health"`. `inUse.text` and `inUse.image` each give `judge` (id and name), `on`, `stale`, and `result` (`status`: ok, weak, fail or error; `summary`; `checkedAt`; `model`; and `previous`, the result before it).
2. If `inUse.text.on` and `inUse.image.on` are both false, typed judgment is off. Deliver nothing, report that, and stop. Do not do part 2.
3. Start a fresh check: `curl -sS -X POST "$TH_DAEMON_URL/__judge/health/run?tier=all"`. This is the only POST you send besides your findings. It asks the judge questions with known answers and stores the result. It changes no setting.
4. Wait until the check is done: read the GET again every 15 seconds until `run.running` is false. A check takes one to two minutes. Stop waiting after five minutes. If `run.error` is set, or the check did not finish, say so in the finding or in your report and use the stored result.
5. For each tier that is on, compare `result` with `result.previous`. Report it when one of these is true:
- the status got worse: ok to weak, ok to fail, or weak to fail;
- `result.model` is not the same as `result.previous.model`;
- the status is fail or error.
A result that is ok and did not change is not a finding. A tier with no `previous` is a finding only when its status is fail or error.

A health finding gives: the tier (text or image), the judge's name and id, the status and summary now, the status and summary before, both `model` values, and both `checkedAt` dates. Copy the status, summary and model exactly from the GET. Put both tiers in one finding when both changed.

Part 2, newer judge models:
1. The same `GET /__judge/health` has `judges`: one row per judge Woven knows, with its `id`, `name`, `model` id, `url` (the provider), and its limits (`maxImages`, `contextTokens`, `usdPerMInput`). `curl -sS "$TH_DAEMON_URL/__judge/status"` shows which rows the user has a key for.
2. For each provider in those rows, look at the provider's own model catalog page and its changelog or release notes (WebSearch to find the page, WebFetch to read it). Use only the provider's own site: no news sites, no forums, no model lists made by others.
3. Look for a typed-judge model that is not in those rows: a new version, a new size, or a model that replaces one of the rows. A general chat model is not a typed judge. Leave it out.

A model finding is ONE new model and gives:
- the model id, written exactly as the provider page shows it;
- the provider page it is on, as a source link;
- what the provider says changed: context size, image input, price. Leave out what the page does not say;
- which row it would replace or join (the row's `id`), and why;
- the date the provider gives for it, if the page shows one.

What the user can do: end each finding with this, in plain words. For a health finding: switch to a different judge in Settings (Context and cost, Typed judgment). For a model finding: ask for the new model to be added. After a new model is added, the health check runs by itself and its result shows on the Capabilities page under Typed judges.

Limits:
- At most 2 findings per run. A health finding comes before a model finding.
- No finding when nothing changed. A run with nothing to say reports that.
- Never guess a model id. A model that no provider page shows is not a finding.
- Never change anything: do not edit judges.json, settings or keys, and do not switch the judge. Do not start a check more than once per run.
- Do not repeat a model you delivered before, unless the provider page changed.
