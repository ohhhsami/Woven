"""Plan-mode split groups: ownership, the git-discard guard, and the plan check.

Regression for sample-portal (2026-09-29): two threads split from one plan ran in
the same working tree with no link between them. One saw its sibling's edit in
`git status`, took it for its own subagent's stray and ran
`git checkout -- source/prototype/admin-nav.js`, wiping the sibling's work.
Nothing ever compared the finished threads with the plan.

And sample-portal (2026-09-30): seven unrelated changes to one form were merged into
ONE thread because they "share two files"; the plan check ran inside the
planning thread the user had stopped; a user-stopped duplicate triggered that
check; and a typed "split" opened a second copy of a still-running item.

The check now goes back into the planning thread (one more turn there, not a
whole new thread), and opens a separate thread only when the planner was
stopped or is gone.

Run: python3 -m unittest discover -s editor/tests -p test_plan_split.py -v
"""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

EDITOR = Path(__file__).resolve().parents[1]
REPO = EDITOR.parent
HOOK = REPO / ".claude" / "hooks" / "guard-shared-tree.py"
sys.path.insert(0, str(EDITOR))
import plan_split
import serve
from kinds import capabilities as caps

_spec = importlib.util.spec_from_file_location("guard_shared_tree", HOOK)
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)

ITEMS = [
    {"title": "Inventory overview", "owns": ["source/prototype/order-stock.js",
                                                   "./source/prototype/order-stock-overview.html"]},
    {"title": "Rename the sidebar entry", "owns": ["source/prototype/admin-nav.js"]},
]


def split(index, sid="plan1-abc"):
    return plan_split.normalize({"id": sid, "index": index, "items": ITEMS}, "plan1")


class NormalizeTests(unittest.TestCase):
    def test_valid_group_is_kept_with_clean_paths(self):
        s = split(1)
        self.assertEqual(s["parent"], "plan1")
        self.assertEqual(s["index"], 1)
        self.assertEqual(s["items"][0]["owns"][1], "source/prototype/order-stock-overview.html")

    def test_parent_comes_from_the_daemon_not_the_body(self):
        s = plan_split.normalize({"id": "x", "index": 0, "items": ITEMS, "parent": "evil"}, "real")
        self.assertEqual(s["parent"], "real")

    def test_rejects_malformed(self):
        self.assertIsNone(plan_split.normalize({"id": "x", "index": 5, "items": ITEMS}, "p"))
        self.assertIsNone(plan_split.normalize({"id": "a b", "index": 0, "items": ITEMS}, "p"))
        self.assertIsNone(plan_split.normalize({"id": "x", "index": 0, "items": []}, "p"))
        self.assertIsNone(plan_split.normalize({"id": "x", "index": 0, "items": ITEMS}, None))
        self.assertIsNone(plan_split.normalize({"id": "x", "index": True, "items": ITEMS}, "p"))

    def test_region_claims_are_kept_and_cleaned(self):
        s = plan_split.normalize({"id": "x", "index": 0, "items": [
            {"title": "t", "owns": ["./form.html#  deliveryDateCard()   and CSS ", "form.html#"]}]}, "p")
        self.assertEqual(s["items"][0]["owns"], ["form.html#deliveryDateCard() and CSS", "form.html"])

    def test_escaping_paths_are_dropped(self):
        s = plan_split.normalize({"id": "x", "index": 0, "items": [
            {"title": "t", "owns": ["../other/secret.js", "/etc/passwd", "ok.js"]}]}, "p")
        self.assertEqual(s["items"][0]["owns"], ["ok.js"])


class SiblingBlockTests(unittest.TestCase):
    def test_names_siblings_and_their_claims_not_itself(self):
        text = plan_split.sibling_block(split(0))
        self.assertIn('"Rename the sidebar entry" claims: source/prototype/admin-nav.js', text)
        self.assertIn("You claim: source/prototype/order-stock.js", text)
        self.assertNotIn('item 1 "Inventory overview"', text)
        self.assertIn("git checkout", text)
        self.assertIn("never rewrite, reformat or re-save the whole file", text)
        self.assertEqual(plan_split.strip_sibling_block("brief" + text), "brief")

    def test_different_regions_of_one_file_run_in_parallel(self):
        items = [{"title": "Delivery date", "owns": ["form.html#deliveryDateCard()", "model.js#validators: delivery date"]},
                 {"title": "Quota copy", "owns": ["form.html#quota field", "model.js#labels: quota"]},
                 {"title": "Export", "owns": ["export.html"]}]
        self.assertEqual(plan_split.overlaps(items), [])

    def test_real_collisions_are_caught(self):
        same_whole = ITEMS + [{"title": "C", "owns": ["source/prototype/admin-nav.js"]}]
        self.assertEqual(plan_split.overlaps(same_whole)[0]["path"], "source/prototype/admin-nav.js")
        whole_and_part = [{"title": "A", "owns": ["form.html"]}, {"title": "B", "owns": ["form.html#x()"]}]
        self.assertEqual(plan_split.overlaps(whole_and_part)[0]["titles"], ["A", "B"])
        same_region = [{"title": "A", "owns": ["form.html#X()"]}, {"title": "B", "owns": ["form.html#x()"]}]
        self.assertEqual(plan_split.overlaps(same_region)[0]["path"], "form.html#x()")


PLAN_EVENTS = [
    {"type": "user_message", "data": {"text": "[Context: routing...]\n<chat-target prototype=\"p\">x</chat-target>\n\nrename delivery due date\nadd region split"}},
    {"type": "agent", "data": {"type": "text_delta", "delta": "**1. UI** " + "row " * 300}},
    {"type": "agent", "data": {"type": "text_delta", "delta": '<decision-request id="plan-next-1">'}},
    {"type": "user_message", "data": {"text": "wrong text, call it Estimated First Delivery Date"}},
    {"type": "agent", "data": {"type": "text_delta", "delta": "**1. UI** revised " + "row " * 300 + '<decision-request id="plan-next-2">'}},
    {"type": "user_message", "data": {"text": "split"}},
    {"type": "agent", "data": {"type": "text_delta", "delta": '<decision-request id="plan-next-3">'}},
    {"type": "user_message", "data": {"text": "[decision:plan-next-3] split - Split it"}},
]


class GroupReadyTests(unittest.TestCase):
    def test_waits_for_every_item_and_every_thread(self):
        s = split(0)
        self.assertFalse(plan_split.group_ready(s, [{"index": 0, "settled": True}]))
        self.assertFalse(plan_split.group_ready(s, [{"index": 0, "settled": True},
                                                    {"index": 1, "settled": False}]))
        self.assertTrue(plan_split.group_ready(s, [{"index": 0, "settled": True},
                                                   {"index": 1, "settled": True}]))

    def test_a_fully_stopped_group_is_not_checked(self):
        self.assertFalse(plan_split.worth_checking([{"stopped": True}, {"stopped": True}]))
        self.assertTrue(plan_split.worth_checking([{"stopped": True}, {"stopped": False}]))

    def test_snapshot_takes_the_approved_plan_not_a_bare_re_emitted_card(self):
        snap = plan_split.plan_snapshot(PLAN_EVENTS)
        self.assertTrue(snap["plan"].startswith("**1. UI** revised"))
        self.assertEqual(snap["asks"][0], "rename delivery due date\nadd region split")
        self.assertIn("wrong text, call it Estimated First Delivery Date", snap["asks"])
        self.assertFalse(any(a.startswith("[decision:") for a in snap["asks"]))

    def test_typed_execute_is_an_approval_not_an_ask(self):
        events = PLAN_EVENTS[:5] + [{"type": "user_message", "data": {"text": "Execute the plan!"}}]
        self.assertNotIn("Execute the plan!", plan_split.plan_snapshot(events)["asks"])

    def test_check_brief_is_self_contained_and_skips_stopped_items(self):
        rows = [{"index": 0, "runId": "a", "status": "done", "report": "x" * 5000,
                 "brief": "build the quota screen" + plan_split.sibling_block(split(0))},
                {"index": 1, "runId": "b", "status": "stopped", "stopped": True, "brief": "rename"}]
        text = plan_split.check_brief(split(0), rows, plan_split.plan_snapshot(PLAN_EVENTS))
        self.assertTrue(text.startswith("PLAN CHECK"))
        for word in ("DONE", "MISSING", "UNDONE", "DRIFT", "THE PLAN THEY APPROVED",
                     "WHAT THE USER ASKED", "build the quota screen"):
            self.assertIn(word, text)
        self.assertNotIn("PARALLEL THREADS", text)      # sibling block stripped
        self.assertIn("STOPPED by the user", text)
        self.assertIn("Do NOT check it and do NOT build it", text)
        self.assertNotIn("its brief: <<<\nrename", text)
        self.assertLess(len(text), 12000)              # a long report is truncated

    def test_check_holds_the_build_against_the_wireframe_too(self):
        # 2026-10-15: a brief named a radio helper while the approved wireframe
        # drew switch rows; checking the brief alone passed the build.
        text = plan_split.check_brief(split(0), [], plan_split.plan_snapshot(PLAN_EVENTS))
        self.assertIn("AFTER wireframes", text)
        self.assertIn("the user approved the wireframe, never the brief", text)
        self.assertIn("WAITING", text)

    def test_split_thread_stores_the_plans_wireframe_checks(self):
        text = plan_split.sibling_block(split(1))
        self.assertIn("plan-splits/plan1.json` (items[1]", text)
        self.assertIn("visual-checks.json", text)
        self.assertIn('"screen criteria: plan plan1 item 2"', text)
        self.assertIn("Never reword a check to fit what you built", text)

    def test_check_asks_the_stored_wireframe_checks(self):
        text = plan_split.check_brief(split(0), [], {})
        self.assertIn("plan-splits/plan1.json", text)
        self.assertIn('checks=[]', text)
        self.assertIn("`passed` false with `band` act is a sure no: DRIFT", text)
        self.assertIn("No `visualReport` in the answer means the image judge is off", text)

    def test_split_thread_flags_a_brief_that_breaks_its_neighbours(self):
        text = plan_split.sibling_block(split(0))
        self.assertIn("current entries are built another way", text)
        self.assertIn("decision card naming both ways", text)


GOOD_CHECKS = [
    {"id": "shipping-in-list", "page": "form-shipping-version.html", "query": "plan=a&v=v2&clone=1",
     "where": "Delivery tab, the list holding the row 'Signature Required'",
     "shape": "shows", "x": "a row labelled 'Express Shipping'"},
    {"id": "shipping-control", "page": "form-shipping-version.html",
     "where": "Delivery tab, the row 'Express Shipping'",
     "shape": "which", "list": "control_kind", "x": "the control on the row 'Express Shipping'",
     "expect": "switch"},
]


class ManifestCheckTests(unittest.TestCase):

    def manifest(self, checks):
        return {"items": [{"title": "Shipping setup", "brief": "b",
                           "owns": ["source/prototype/form-shipping-version.html#selection card"],
                           "checks": checks}]}

    def test_literal_wireframe_checks_pass(self):
        self.assertEqual(plan_split.check_manifest(self.manifest(GOOD_CHECKS)), [])
        self.assertEqual(plan_split.check_manifest({"items": [{"title": "t", "brief": "b"}]}), [])

    def test_a_claim_about_the_drawing_or_intent_is_refused(self):
        # The user's rule: never "does it follow the wireframe", always what
        # the screen shows.
        for x in ("the card follows the wireframe", "a layout that matches the design"):
            out = plan_split.check_manifest(self.manifest([dict(GOOD_CHECKS[0], x=x)]))
            self.assertTrue(any("instead of what the screen shows" in o for o in out), out)
        out = plan_split.check_manifest(self.manifest([
            {"id": "c", "page": "a.html", "where": "w", "statement": "The row works correctly."}]))
        self.assertTrue(any("restates intent" in o for o in out), out)

    def test_choices_need_an_expect_from_their_list(self):
        bad = dict(GOOD_CHECKS[1], expect="toggle")
        out = plan_split.check_manifest(self.manifest([bad]))
        self.assertTrue(any("expect must be options of list control_kind" in o for o in out), out)
        out = plan_split.check_manifest(self.manifest([{k: v for k, v in GOOD_CHECKS[1].items()
                                                          if k != "expect"}]))
        self.assertTrue(any("needs expect" in o for o in out), out)

    def test_page_where_ids_and_two_image_shapes(self):
        out = plan_split.check_manifest(self.manifest(GOOD_CHECKS + [GOOD_CHECKS[0]]))
        self.assertTrue(any("used twice" in o for o in out), out)
        out = plan_split.check_manifest(self.manifest([dict(GOOD_CHECKS[0], page="fa.js", where="")]))
        self.assertTrue(any("page must be" in o for o in out) and any("where must" in o for o in out), out)
        out = plan_split.check_manifest(self.manifest([dict(GOOD_CHECKS[0], shape="same_as")]))
        self.assertTrue(any("two images" in o for o in out), out)

    def cli(self, path, env):
        return subprocess.run([sys.executable, str(Path(plan_split.__file__)), "--check", path],
                              capture_output=True, text=True, env=dict(os.environ, **env))

    def test_cli_prints_ok_or_every_problem(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "plan-splits"))
            good = os.path.join(d, "plan-splits", "plan1.json")
            bad = os.path.join(d, "plan-splits", "plan2.json")
            Path(good).write_text(json.dumps(self.manifest(GOOD_CHECKS)))
            Path(bad).write_text(json.dumps(self.manifest([dict(GOOD_CHECKS[1], expect="toggle")])))
            ok = self.cli(good, {"TH_PROJECT_ROOT": d, "TH_RUN_ID": "plan1"})
            self.assertEqual((ok.returncode, ok.stdout.strip()), (0, "OK: 1 item(s), 2 wireframe check(s)"))
            no = self.cli(bad, {"TH_PROJECT_ROOT": d, "TH_RUN_ID": "plan2"})
            self.assertEqual(no.returncode, 1)
            self.assertIn("expect must be options", no.stdout)

    def test_cli_refuses_a_manifest_the_app_never_reads(self):
        # A planner `cd`'d into the prototype, wrote `plan-splits/<id>.json`
        # relative to it and checked that same file: OK, then Execute found nothing.
        with tempfile.TemporaryDirectory() as d:
            stray = os.path.join(d, "source", "prototype", "plan-splits")
            os.makedirs(stray)
            path = os.path.join(stray, "plan1.json")
            Path(path).write_text(json.dumps(self.manifest(GOOD_CHECKS)))
            no = self.cli(path, {"TH_PROJECT_ROOT": d, "TH_RUN_ID": "plan1"})
            self.assertEqual(no.returncode, 1)
            self.assertIn("wrong folder", no.stdout)
            self.assertIn(os.path.join(os.path.realpath(d), "plan-splits", "plan1.json"), no.stdout)
        root = os.path.join("proj", "plan-splits", "other.json")
        self.assertEqual(plan_split.place_problems(root, None, None), [])
        self.assertTrue(plan_split.place_problems(os.path.join("proj", "x.json"), None, None))
        out = plan_split.place_problems(root, None, "plan1")
        self.assertTrue(any("wrong name" in o and "plan1.json" in o for o in out), out)


class GuardHookTests(unittest.TestCase):
    BLOCKED = [
        # the exact command from the sample-portal incident
        'cd "/path/to/sample-portal" && git checkout -- '
        'source/prototype/admin-nav.js && git status --porcelain | grep -v "^A  share/"',
        "git checkout .",
        "git -C source restore page.html",
        "git stash",
        "git stash push -m wip",
        "git reset --hard HEAD",
        "git clean -fd",
        "git switch main",
        "echo ok; git checkout HEAD -- a.js",
        "x=$(git checkout -- a.js)",
    ]
    ALLOWED = [
        "git status --porcelain",
        "git diff -- source/prototype/admin-nav.js",
        "git log --oneline -3",
        "git restore --staged a.js",
        "git stash list",
        "git reset HEAD a.js",
        "git clean -n",
        'grep -n "git checkout" notes.md',
        "python3 - <<'PY'\nprint('run git checkout -- x to undo')\nPY\necho done",
        "cat > /tmp/doc.md <<EOF\ngit reset --hard\nEOF",
    ]

    def test_blocks_discards(self):
        for cmd in self.BLOCKED:
            self.assertIsNotNone(guard.offending(cmd), cmd)

    def test_allows_reads_and_index_only(self):
        for cmd in self.ALLOWED:
            self.assertIsNone(guard.offending(cmd), cmd)

    def test_hook_process_denies_with_a_reason(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": "git checkout -- a.js"}}
        out = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload),
                             capture_output=True, text=True, timeout=20).stdout
        d = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(d["permissionDecision"], "deny")
        self.assertIn("other threads", d["permissionDecisionReason"])
        ok = subprocess.run([sys.executable, str(HOOK)], input="not json",
                            capture_output=True, text=True, timeout=20).stdout
        self.assertEqual(json.loads(ok), {})   # fails open


def fake_run(rid, split_obj=None, turn_done=True, turns=1, done=False, result="ok",
             brief="brief"):
    state = SimpleNamespace(run_id=rid, title=rid, split=split_obj, parent_run_id=None,
        project_root="/fixture/sample", project_id="sample", done=done, turn_done=turn_done,
        turns_completed=turns, stop_reason=None, jobs={}, lock=threading.Lock(), events=[],
        msg_queue=[], tier="scoped", prototype="prototype",
        guards={"visual": True, "dsGuard": True, "plan": True})
    def append(kind, data):
        state.events.append({"seq": len(state.events), "type": kind, "data": data})
    state.append = append
    append("user_message", {"text": brief})
    if turns:   # the CLI's result frame, as _drain_stdout records it
        append("agent", {"type": "status", "label": "done", "result": result})
    return state


class ParentAfterRestartTests(unittest.TestCase):
    """A plan executed right after a daemon restart: its children name a
    planning thread RUNS no longer holds. They must still find it, from the
    chat log, or they open with no group, no sibling briefs and the wrong
    tier."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "sample")
        os.makedirs(os.path.join(self.root, "editor"))
        head = {"runId": "plan9", "branch": "prototype", "agentId": "claude", "kind": "freeform",
                "tier": "scoped", "prototype": "prototype", "title": "plan", "startedAt": 1000.0}
        with open(os.path.join(self.root, "editor", "chat.jsonl"), "w") as f:
            for seq, (kind, data) in enumerate([
                    ("status", {"label": "spawned", "agentId": "claude", "kind": "freeform",
                                "tier": "scoped", "prototype": "prototype"}),
                    ("agent", {"type": "system", "sessionId": "sess-9"}),
                    ("user_message", {"text": "plan the inventory screens"})]):
                f.write(json.dumps(dict(head, seq=seq, type=kind, data=data, ts=1000.0 + seq)) + "\n")
        p = patch.dict(serve.RUNS, {}, clear=True)
        p.start()
        self.addCleanup(p.stop)

    def test_a_parent_missing_from_memory_is_loaded_from_the_log(self):
        parent = serve._delegating_parent("plan9", self.root)
        self.assertIsNotNone(parent)
        self.assertEqual((parent.tier, parent.prototype), ("scoped", "prototype"))
        self.assertIs(serve.RUNS.get("plan9"), parent)       # the planner's own resume reuses it

    def test_children_opened_together_load_it_once(self):
        loads, real = [], serve._rehydrate_run_from_jsonl
        def load(rid, root):
            loads.append(rid)
            return real(rid, root)
        with patch.object(serve, "_rehydrate_run_from_jsonl", side_effect=load):
            got = []
            ts = [threading.Thread(target=lambda: got.append(serve._delegating_parent("plan9", self.root)))
                  for _ in range(3)]
            for t in ts: t.start()
            for t in ts: t.join(10)
        self.assertEqual(loads, ["plan9"])
        self.assertEqual(len({id(g) for g in got}), 1)

    def test_another_projects_run_or_a_bad_id_is_no_parent(self):
        other = os.path.join(self.tmp, "other")
        os.makedirs(os.path.join(other, "editor"))
        self.assertIsNone(serve._delegating_parent("plan9", other))
        serve._delegating_parent("plan9", self.root)
        self.assertIsNone(serve._delegating_parent("plan9", other))   # in RUNS, wrong project
        self.assertIsNone(serve._delegating_parent("../plan9", self.root))


class JoinTests(unittest.TestCase):
    def setUp(self):
        serve._SPLIT_JOINED.clear()
        self.parent = fake_run("plan1")
        s0 = split(0)
        s0["snapshot"] = plan_split.plan_snapshot(PLAN_EVENTS)
        self.a = fake_run("a", s0, result="quota built", brief="build the quota screen")
        self.b = fake_run("b", split(1), turn_done=False, turns=0)
        self.runs = {"plan1": self.parent, "a": self.a, "b": self.b}
        self.opened = []
        self.drained = []
        patches = [patch.dict(serve.RUNS, self.runs, clear=True),
                   patch.object(serve, "_split_open_check",
                                lambda body, pid, parent: self.opened.append((body, pid, parent))),
                   patch.object(serve, "_queue_persist", lambda state: None),
                   patch.object(serve, "_queue_drain_maybe",
                                lambda state, mode="stdin": self.drained.append((state.run_id, mode)))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def finish_b(self, result="renamed"):
        self.b.turn_done, self.b.turns_completed = True, 1
        self.b.append("agent", {"type": "status", "label": "done", "result": result})

    def queued_check(self):
        self.assertEqual(len(self.parent.msg_queue), 1)
        return self.parent.msg_queue[0]

    def test_queues_the_check_into_the_planning_thread_after_the_last_sibling(self):
        serve._split_join_maybe(self.a)
        self.assertEqual(self.parent.msg_queue, [])
        self.finish_b()
        serve._split_join_maybe(self.b)
        serve._split_join_maybe(self.a)          # a later turn end must not re-fire
        self.assertEqual(self.opened, [])        # no separate thread
        entry = self.queued_check()
        self.assertEqual((entry["auto"], entry["mode"]), ("split-check", "normal"))
        self.assertTrue(entry["text"].startswith("Plan check: the 2 split threads finished"))
        self.assertIn("quota built", entry["send"])
        self.assertIn("The plan you wrote in this thread", entry["send"])
        # the planner already holds the asks and the plan
        self.assertNotIn("THE PLAN THEY APPROVED", entry["send"])
        self.assertNotIn("WHAT THE USER ASKED", entry["send"])
        # no manifest on disk to match: the briefs ride along
        self.assertIn("build the quota screen", entry["send"])
        self.assertEqual(self.drained, [("plan1", "stdin"), ("plan1", "resume")])
        st = [e["data"] for e in self.parent.events if e["data"].get("label") == "split-check"]
        self.assertEqual(st, [{"label": "split-check", "splitId": "plan1-abc",
                               "checkRunId": "plan1", "inPlanner": True}])

    def test_reads_the_briefs_from_the_manifest_it_executed(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        os.makedirs(os.path.join(root, "plan-splits"))
        with open(os.path.join(root, "plan-splits", "plan1.json"), "w") as f:
            json.dump({"items": [dict(it, brief="b%d" % i) for i, it in enumerate(ITEMS)]}, f)
        self.a.split["revision"] = serve.context_artifacts.digest(
            {"items": [dict(it, brief="b%d" % i) for i, it in enumerate(ITEMS)]})
        self.parent.project_root = root
        self.finish_b()
        serve._split_join_maybe(self.b)
        send = self.queued_check()["send"]
        self.assertIn("its brief: items[0].brief in your manifest", send)
        self.assertNotIn("build the quota screen", send)

    def test_a_re_planned_manifest_sends_the_briefs_again(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        os.makedirs(os.path.join(root, "plan-splits"))
        with open(os.path.join(root, "plan-splits", "plan1.json"), "w") as f:
            json.dump({"items": [{"title": "A revised item", "brief": "x"}]}, f)
        self.parent.project_root = root
        self.finish_b()
        serve._split_join_maybe(self.b)
        self.assertIn("build the quota screen", self.queued_check()["send"])

    def test_a_stopped_planning_thread_gets_a_separate_check(self):
        self.parent.stop_reason, self.parent.done = "user-stop", True
        self.finish_b()
        serve._split_join_maybe(self.b)
        self.assertEqual(self.parent.msg_queue, [])   # a stop stays a stop
        self.assertEqual(len(self.opened), 1)
        body, pid, parent = self.opened[0]
        self.assertEqual((pid, parent, body["parent"]), ("sample", self.parent, "plan1"))
        self.assertNotIn("split", body)          # the check is not a split member
        self.assertIn("quota built", body["prompt"])
        self.assertIn("THE PLAN THEY APPROVED", body["prompt"])
        self.assertTrue(body["title"].startswith("Plan check: "))

    def test_missing_planning_thread_still_gets_a_check(self):
        del serve.RUNS["plan1"]
        self.a.agent_id, self.a.model = "codex", "gpt-custom"
        self.finish_b()
        serve._split_join_maybe(self.b)
        body = self.opened[0][0]
        self.assertEqual((body["agentId"], body["model"]), ("codex", "gpt-custom"))
        self.assertNotIn("parent", body)
        self.assertEqual((body["tier"], body["prototype"], body["guards"]["plan"]),
                         ("scoped", "prototype", False))

    def test_a_user_stopped_thread_settles_but_is_not_rebuilt(self):
        self.b.stop_reason, self.b.done = "user-stop", True
        serve._split_join_maybe(self.b)
        self.assertIn('"Rename the sidebar entry" - thread b - STOPPED by the user',
                      self.queued_check()["send"])

    def test_a_fully_stopped_group_opens_nothing(self):
        for r in (self.a, self.b):
            r.stop_reason, r.done = "user-stop", True
        serve._split_join_maybe(self.b)
        self.assertEqual((self.opened, self.parent.msg_queue), ([], []))

    def test_a_restart_does_not_re_fire_a_checked_group(self):
        self.finish_b()
        self.parent.append("status", {"label": "split-check", "splitId": "plan1-abc"})
        serve._split_join_maybe(self.b)
        self.assertEqual((self.opened, self.parent.msg_queue), ([], []))

    def test_ordinary_runs_are_untouched(self):
        serve._split_join_maybe(fake_run("solo"))
        self.assertEqual((self.opened, self.parent.msg_queue), ([], []))

    def test_a_resumed_delivery_echoes_the_short_line_and_sends_the_brief(self):
        import urllib.request
        sent = []

        class Resp:
            status = 200
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
        def urlopen(req, timeout=None):
            sent.append(json.loads(req.data.decode("utf-8")))
            return Resp()
        with patch.object(urllib.request, "urlopen", urlopen):
            ok = serve._queue_deliver_via_resume(self.parent, "Plan check: done.", auto="split-check",
                                                 queue_id="q1", mode="normal", send="PLAN CHECK. full brief")
        self.assertTrue(ok)
        self.assertEqual(sent[0], {"text": "Plan check: done.", "auto": "split-check", "queueId": "q1",
                                   "mode": "normal", "send": "PLAN CHECK. full brief"})

    def test_a_second_split_is_refused_while_the_first_is_working(self):
        busy = serve._split_busy_group("plan1", "plan1-new")
        self.assertIs(busy, self.b)                       # b is still mid-turn
        self.assertIsNone(serve._split_busy_group("plan1", "plan1-abc"))   # own group
        self.finish_b()
        self.assertIsNone(serve._split_busy_group("plan1", "plan1-new"))

    def test_a_leftover_background_command_is_named_and_a_stop_after_the_turn_counts_as_done(self):
        self.assertEqual(serve._split_busy_job(self.b), "")      # mid-turn: no command to name
        # b finished its turn, but a wait loop a subagent left running keeps it busy.
        self.finish_b()
        self.b.jobs["bw"] = {"jobId": "bw", "source": "native", "status": "running", "required": True,
                             "description": '\nuntil [ -s /private/tmp/x/tasks/bh2.output ] && '
                                            '[ "$(wc -c < /private/tmp/x/tasks/bh2.output)" -gt 1000 ]; '
                                            'do sleep 5; done\necho done'}
        self.assertIs(serve._split_busy_group("plan1", "plan1-new"), self.b)
        self.assertEqual(serve._split_busy_job(self.b),
                         'until [ -s .../bh2.output ] && [ "$(wc -c < .../bh2.output)" -gt 1000 ]; '
                         'do sleep 5; done')
        # The user's Stop lands after the turn: the command ends, the work stands.
        self.b.stopped_after_turn, self.b.stop_reason = True, "user-stop"
        self.b.jobs["bw"]["status"] = "stopped"
        row = serve._split_member_row(self.b)
        self.assertEqual((row["status"], row["stopped"], row["settled"]), ("done", False, True))
        self.assertIsNone(serve._split_busy_group("plan1", "plan1-new"))
        # A Stop that interrupts a turn still reads as stopped.
        self.b.stopped_after_turn = False
        self.assertEqual(serve._split_member_row(self.b)["status"], "stopped")

    def test_the_plan_message_tells_the_planner_to_report_the_app_line(self):
        self.assertEqual(caps.PLAN_MODE_MESSAGE.count("appends an `[app]` line"), 1)
        self.assertNotIn("[app]", caps.PLAN_MODE_STUB)            # old threads' prompt unchanged


class PlanRoleBadgeTests(unittest.TestCase):
    """The runs list and thread header tell the planning thread, its split
    items and the plan check apart (they otherwise look identical)."""

    def test_thread_role(self):
        self.assertEqual(plan_split.thread_role({"plan": True}, None, None), {"role": "plan"})
        self.assertEqual(plan_split.thread_role({"plan": False}, split(1), None),
                         {"role": "split", "index": 1, "count": 2, "parent": "plan1", "group": "plan1-abc"})
        self.assertEqual(plan_split.thread_role(None, None, {"group": "g", "parent": "plan1"}),
                         {"role": "check", "parent": "plan1", "group": "g"})
        self.assertIsNone(plan_split.thread_role({"plan": False}, None, None))
        self.assertIsNone(plan_split.thread_role(None, None, None))

    def _write_history(self, root):
        lines = []
        def spawned(rid, title, **extra):
            lines.append({"runId": rid, "branch": "prototype", "agentId": "claude", "kind": "freeform",
                          "title": title, "startedAt": 1000.0, "seq": 0, "type": "status", "ts": 1000.0,
                          "data": {"label": "spawned", "guards": extra.pop("guards", {"plan": False}), **extra}})
        spawned("plan1", "orders and deliveries", guards={"plan": True})
        spawned("a", "Remove reinstate", split=split(0))
        spawned("b", "Fix the Columns control", split=split(1))
        spawned("chk", "Plan check: offers", splitCheck={"group": "plan1-abc", "parent": "plan1"})
        spawned("solo", "just a chat")
        os.makedirs(os.path.join(root, "editor"), exist_ok=True)
        with open(os.path.join(root, "editor", "chat.jsonl"), "w") as f:
            f.write("\n".join(json.dumps(l) for l in lines) + "\n")

    def test_runs_list_tags_every_role_and_names_the_plan(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        self._write_history(root)
        got = {}
        fake = SimpleNamespace(_reply=lambda code, body: got.update(body))
        with patch.object(serve, "resolve_project_root", lambda qs: root), \
             patch.dict(serve.RUNS, {}, clear=True):
            serve.H._runs_list(fake, {"project": ["sample"]})
        roles = {r["runId"]: r.get("planRole") for r in got["runs"]}
        self.assertEqual(roles["plan1"], {"role": "plan"})
        self.assertEqual((roles["b"]["role"], roles["b"]["index"], roles["b"]["count"]), ("split", 1, 2))
        self.assertEqual(roles["b"]["parentTitle"], "orders and deliveries")
        self.assertEqual((roles["chk"]["role"], roles["chk"]["parentTitle"]), ("check", "orders and deliveries"))
        self.assertIsNone(roles["solo"])

    def test_live_run_row_carries_its_role(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        os.makedirs(os.path.join(root, "editor"))
        live = fake_run("a", split(0))
        live.__dict__.update(agent_id="claude", branch="prototype", kind="freeform", started_at=1.0,
                             updated_at=2.0, gate_pending=False, activity=serve.run_activity.new(), jobs={}, activity_seq=-1, execution_profile=None,
                             process_running=True, exit_code=None, modifying=False,
                             touched_paths=[], split_check=None)
        parent = fake_run("plan1")
        parent.__dict__.update(live.__dict__, run_id="plan1", title="orders and deliveries",
                               split=None, guards={"plan": True}, events=[], lock=threading.Lock())
        got = {}
        fake = SimpleNamespace(_reply=lambda code, body: got.update(body))
        with patch.object(serve, "resolve_project_root", lambda qs: root), \
             patch.dict(serve.RUNS, {"a": live, "plan1": parent}, clear=True):
            serve.H._runs_list(fake, {"project": ["sample"]})
        roles = {r["runId"]: r["planRole"] for r in got["runs"]}
        self.assertEqual(roles["plan1"], {"role": "plan"})
        self.assertEqual((roles["a"]["role"], roles["a"]["parentTitle"]), ("split", "orders and deliveries"))


class WiringTests(unittest.TestCase):
    def test_harness_registers_the_bash_guard(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        hooks = root / ".claude" / "hooks"
        hooks.mkdir(parents=True)
        (hooks / "require-orchestrator.sh").write_text("#!/bin/sh\n")
        shutil.copy(HOOK, hooks / "guard-shared-tree.py")
        with patch.object(serve, "INSTALL_ROOT", str(root)):
            path = serve._ensure_harness_settings()
        pre = json.loads(Path(path).read_text())["hooks"]["PreToolUse"]
        bash = [h for h in pre if h["matcher"] == "Bash"]
        self.assertEqual(len(bash), 1)
        self.assertIn("guard-shared-tree.py", bash[0]["hooks"][0]["command"])

    def test_plan_stub_splits_by_region_not_by_file(self):
        stub = caps.PLAN_MODE_STUB
        self.assertIn('"owns"', stub)
        self.assertIn("path#region", stub)
        self.assertIn("SHARING A FILE IS NOT COUPLING", stub)
        self.assertNotIn("no two items write the same file", stub)
        self.assertIn("SEPARATE plan-check thread", stub)
        self.assertNotIn("[split-reconcile]", stub)

    def test_each_plan_writes_its_own_manifest(self):
        # 2026-10-02: three plans shared PLAN_SPLIT.json and overwrote each other.
        stub = caps.PLAN_MODE_STUB
        self.assertIn("plan-splits/<your run id>.json", stub)
        self.assertIn('"$TH_PROJECT_ROOT/plan-splits/$TH_RUN_ID.json"', stub)   # never relative
        self.assertIn("$TH_RUN_ID", stub)
        self.assertEqual(stub.count("PLAN_SPLIT.json"), 1)   # only the "never write it" warning
        self.assertIn("NEVER write `PLAN_SPLIT.json`", stub)
        self.assertIn("plan-splits/", serve._GITIGNORE_LOCAL)

    def test_plan_takes_the_neighbours_pattern(self):
        stub = caps.PLAN_MODE_STUB
        self.assertIn("TAKE ITS NEIGHBOURS' PATTERN", stub)
        self.assertIn("not that pattern", stub)
        self.assertIn("the two must never disagree", stub)
        self.assertNotIn("sample-portal", stub)            # incident history stays in comments

    def test_plan_writes_wireframe_checks_and_validates_them(self):
        stub = caps.PLAN_MODE_STUB
        self.assertIn('"checks": [<wireframe checks>]', stub)
        self.assertIn('"list": "control_kind"', stub)
        self.assertIn('"list": "label_place"', stub)
        self.assertIn('plan_split.py" --check "$TH_PROJECT_ROOT/plan-splits/$TH_RUN_ID.json"', stub)
        self.assertIn("the crop is the CONTAINER the drawing puts it in", stub)


if __name__ == "__main__":
    unittest.main()
