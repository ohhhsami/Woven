"""Run with the QA Python environment. Only the model process is stubbed."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib import error, parse, request

from test_e2e_versioning import Daemon, EDITOR_DIR, _free_port, setup_project

sys.path.insert(0, EDITOR_DIR)
from build_recipes import phase


class LocalDaemon(Daemon):
    def __init__(self, workspace):
        self.port = _free_port()
        # Use the real Run, commit, browser QA and progress endpoints. Only
        # physical inference is substituted with a reserved successful launch.
        driver = """
from http.server import ThreadingHTTPServer
import serve
def launch(self, **args):
    return args['run_id'], None
serve.H._spawn_node_agent = launch
ThreadingHTTPServer(('127.0.0.1', serve.PORT), serve.H).serve_forever()
"""
        self.proc = subprocess.Popen([sys.executable, "-c", driver], cwd=EDITOR_DIR,
                env=dict(os.environ, TH_WORKSPACE_DIR=workspace, PORT=str(self.port)),
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self._wait_healthy()

    def post(self, route, body):
        return self.post_json(route + "?project=fixture", body)


def main():
    with tempfile.TemporaryDirectory() as workspace:
        root = Path(setup_project(workspace, "fixture"))
        host = root / "source/main/index.html"
        host.parent.mkdir(exist_ok=True)
        host.write_text('<iframe data-sim="city" src="simulations/city/runtime.html"></iframe>')
        plan = {"planId": "p", "phases": [phase("simulation-orchestrator")]}
        (root / "pipeline.json").write_text(json.dumps(plan))
        daemon = LocalDaemon(workspace)
        try:
            body = dict(planId="p", family="simulation", prototype="main", slotId="city",
                        hostPage="source/main/index.html")
            result = daemon.post("/__workflow/surface", body)
            assert len(result["addedNodes"]) == 3
            assert not daemon.post("/__workflow/surface", body)["addedNodes"]
            binding = result["surface"]

            def run(member):
                route = "/__workflow/node/" + binding[member] + "/run"
                return daemon.post(route, {})["output"]["runId"]

            def commit(member, outputs):
                return daemon.post("/__workflow/node/" + binding[member] + "/commit",
                                   {"runStatus": "done", "outputs": outputs})

            attempt = run("builderNode")
            runtime = "source/main/simulations/city/runtime.html"
            target = root / runtime
            target.parent.mkdir(parents=True)
            target.write_text('<button id="add" onclick="this.textContent=2">1</button>')
            (target.parent / "research.md").write_text("A button increases the visible population.")
            case = {"id": "increase", "kind": "journey", "steps": [{"type": "click", "selector": "#add"}],
                    "expect": [{"type": "eval", "expr": "document.querySelector('#add').textContent", "equals": "2"}]}
            (target.parent / "test-cases.json").write_text(json.dumps({"family": "simulation", "cases": [case]}))
            commit("builderNode", dict(builderRunId=attempt, runtime=runtime))
            review = run("gateNode")
            query = parse.urlencode(dict(project="fixture", page=runtime, mode="interactive", detail="full",
                                         surface=binding["builderNode"], builderRunId=attempt))
            with request.urlopen(daemon.url("/__qa/run?" + query), timeout=70) as response:
                qa = json.load(response)
            assert qa["verdict"] == "pass" and qa["casesSummary"]["pass"] == 1, qa.get("reasons")
            daemon.post("/__workflow/review", {"prototype": "main", "entry": dict(componentId="city",
                        builderRunId=attempt, reviewRunId=review, verdict="pass", lens="reviewer")})
            evidence = dict(builderRunId=attempt, reviewRunId=review, lensVerdict="pass", reviewer="pass",
                            qaReport=qa["surfaceReport"], iterationCount=1)
            commit("containerNode", evidence)
            commit("gateNode", evidence)
            assert daemon.get_json("/__pipeline?project=fixture")["complete"]
            run("builderNode")
            assert not daemon.get_json("/__pipeline?project=fixture")["complete"]
            try:
                commit("gateNode", evidence)
            except error.HTTPError as exc:
                assert exc.code == 409
            else:
                raise AssertionError("stale review accepted after builder rerun")
            print("Passed surface scaffold, Run, Chromium case, review, commit, completion and stale retry checks")
        finally:
            daemon.shutdown()


if __name__ == "__main__":
    main()
