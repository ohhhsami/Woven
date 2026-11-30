// Woven's OpenCode plugin: the harness hooks and Woven's instructions.
//
// Claude Code spawns get the harness hooks through --settings and Woven's
// rules as a system prompt. OpenCode has neither flag, so the daemon loads
// this plugin through its managed config (serve.py:_ensure_opencode_mcp_config)
// and steers it per spawn through the env:
//   WOVEN_CLI_GATE         .claude/hooks/cli-gate.py: runs the hooks listed in
//                          settings-harness.json for this tool call, exit 2 = block
//   WOVEN_SYSTEM_FILE      this run's harness preamble, added to the system prompt
//   WOVEN_TRANSCRIPT_FILE  a running note of user text and shell commands, the
//                          transcript the territory gate reads (OpenCode keeps none)
// The gate also reads TH_SPAWN_KIND, TH_CAN_DISPATCH and TH_REPORT_ONLY from the
// same env. Fails open: a missing or broken gate never blocks a tool.
import { spawnSync } from "node:child_process";
import { appendFileSync, existsSync, readFileSync } from "node:fs";

const GATE = process.env.WOVEN_CLI_GATE;
const SYSTEM = process.env.WOVEN_SYSTEM_FILE;
const TRANSCRIPT = process.env.WOVEN_TRANSCRIPT_FILE;

function note(text) {
  if (!TRANSCRIPT || !text) return;
  try {
    appendFileSync(TRANSCRIPT, String(text) + "\n");
  } catch {}
}

function gate(event, tool, args, directory, sessionID) {
  if (!GATE || !existsSync(GATE)) return { code: 0, out: "", err: "" };
  const payload = {
    hook_event_name: event,
    tool_name: tool,
    tool_input: args || {},
    cwd: directory || process.cwd(),
    session_id: sessionID,
    transcript_path: TRANSCRIPT && existsSync(TRANSCRIPT) ? TRANSCRIPT : null,
  };
  try {
    const r = spawnSync(GATE, [], { input: JSON.stringify(payload), encoding: "utf8", timeout: 120000 });
    return { code: r.status, out: r.stdout || "", err: (r.stderr || "").trim() };
  } catch {
    return { code: 0, out: "", err: "" };
  }
}

export const WovenPlugin = async (ctx) => {
  const directory = ctx && ctx.directory;
  return {
    "experimental.chat.system.transform": async (_input, output) => {
      if (!SYSTEM || !existsSync(SYSTEM)) return;
      try {
        const text = readFileSync(SYSTEM, "utf8");
        if (text.trim()) output.system.push(text);
      } catch {}
    },
    "chat.message": async (_input, output) => {
      for (const part of (output && output.parts) || []) {
        if (part && part.type === "text") note(part.text);
      }
    },
    "tool.execute.before": async (input, output) => {
      const args = (output && output.args) || {};
      if (input.tool === "bash") note(args.command);
      const r = gate("PreToolUse", input.tool, args, directory, input.sessionID);
      if (r.code === 2) throw new Error(r.err || "Blocked by a Woven hook.");
    },
    "tool.execute.after": async (input, output) => {
      const r = gate("PostToolUse", input.tool, input.args, directory, input.sessionID);
      let decision = {};
      try {
        decision = JSON.parse(r.out || "{}");
      } catch {}
      const extra = decision.reason || (decision.hookSpecificOutput || {}).additionalContext;
      if (extra && output) output.output = (output.output || "") + "\n\n" + extra;
    },
  };
};
