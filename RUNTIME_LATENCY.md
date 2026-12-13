# Where Woven spends time before an answer

Woven had two avoidable costs on both runtimes. Every new build could receive the full family manuals. When typed judgment was enabled, chats and node runs could also wait for a separate model request to decide which manuals to omit. Codex has an additional synchronous thread handshake and its Woven planner bridge starts a separate worker. The local measurements below identify startup costs. Attributing a particular user's slow answer to generation, provider load or tool execution requires timing that run.

## Measurements

Measured on this Mac on December 13, 2026. The fixture was an empty temporary project, with available providers and tools discovered locally. Values are characters in Woven's capability instructions. The full column represents the previous complete preamble, including what a run received when the optional selector was off. A successful previous selection could already reduce it. Neither column includes native tool schemas, conversation history or a provider's own instructions.

| Run tier | Full | Compact default | Reduction |
| --- | ---: | ---: | ---: |
| Setup | 271,665 | 74,269 | 73% |
| Everyday chat | 79,670 | 48,873 | 39% |
| Scoped edit | 71,126 | 45,268 | 36% |
| Leaf node | 62,359 | 36,501 | 41% |

Run `python3 editor/tools/measure_preamble.py --compare` to reproduce the fixture, or append a project path to measure a bound design system. Across seven measured builds after a warm-up, median local assembly took 9.7 to 10.1 ms for the full text and 10.9 to 12.0 ms for compact. The savings come from fewer characters sent and skipping the selector. In an everyday chat, including Woven's runtime-specific wrapper gave 55,458 characters for Codex and 54,243 for Claude. Counts depend on enabled capabilities and the project. Repeating this measurement after integration changed each count by eight characters and left all four percentage reductions unchanged.

Five alternating launches per runtime measured native setup with a fresh shared temporary configuration, empty project, no configured MCP servers, and no model turn. The CLI versions were Codex 0.174.0 and Claude Code 2.1.339. Codex opened the app server, initialized it and started an ephemeral thread. Claude opened its bare stream-json process with session persistence disabled and acknowledged the initialize control request. API base URLs pointed to a closed loopback port. The initialize control exchange is a proxy for native readiness. A normal Woven session also carries tools, agents, hooks, model settings and project context.

| Local setup | First observation | Median of five |
| --- | ---: | ---: |
| Codex app server and ephemeral thread | 383.2 ms | 49.5 ms |
| Claude Code control initialization | 147.8 ms | 47.9 ms |

The first observation for each runtime includes initial filesystem and process effects. One first observation cannot establish a repeatable cold-start difference. Warm startup alone did not reproduce a multi-second gap. No inference request was sent. Time to first generated text, reasoning time, cached input, tokens per second and completion time were unmeasured in this benchmark.

## What changed and what to inspect on a slow run

1. **Prompt preparation.** New chats, normal node runs and HTTP planners select a local capability index. Live model and provider facts, enabled checks, the bound design system and approval rules retain their existing tier visibility. Indexed guides use the run-scoped capability endpoint. New-build chats can fetch just the roster and plan gate. A saved compact phase uses its own execution procedure. Existing threads retain the recorded selection when resumed. Set `WOVEN_PREAMBLE_MODE=legacy` on the daemon to select the old behavior for new runs. Auto mode and model selection can still invoke their own configured judges.
2. **Native startup.** Woven's Claude launcher returns after opening the subprocess. The default Codex launcher waits for app-server initialization and thread creation or resumption before it returns. It then streams new turns on this connection. Its hook trust probe runs when the managed hook configuration changes, and Woven caches its result. Comparing only the delay until the editor says “spawned” includes more native startup on Codex.
3. **Delegation.** For named Woven planners Claude can dispatch a plugin agent. The Codex chat instructions direct the same work through the local HTTP bridge, which resolves the agent, constructs its scoped instructions, launches a worker and streams its result. Repeated handoffs can compound this cost. Concurrent workers can overlap. Both fresh node and planner runs incur model work. The HTTP stream's 25-second timeout is an idle heartbeat and an event wakes the reader immediately.
4. **History, tools and provider time.** Fresh project chats now save five disjoint millisecond durations in the existing spawned status record in `editor/chat.jsonl`. The fields in `data.setupMs` cover routing and initial request handling, preamble selection and assembly, launch preparation, opening the runtime, and initial history and registration. The first field also includes runtime option construction before preamble assembly. Compare the spawned row's `ts` with the first main-thread text delta or tool use, then with the turn's terminal result. Reconstruct external tool waits from paired tool use and result events, taking account of overlaps. These timestamps measure what Woven received. For a fair live comparison match the project, task, model and effort settings within each runtime, enabled tools, cached history and child count. Compare cold and warm sessions separately.

See [prompt selection](editor/preamble_pick.py), [capability construction](editor/kinds/capabilities.py), [chat and planner launch](editor/serve.py), [the app-server driver](editor/runtime_drivers.py) and [the cached hook probe](editor/codex_hooks.py).
