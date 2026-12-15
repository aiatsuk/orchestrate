"""The execute workflow's control flow, run under node with scripted agents (tests/workflow_harness.js)."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import REPO

SCRIPT = REPO / "skill" / "workflows" / "orchestrate-execute.js"
VERSION = (REPO / "VERSION").read_text().strip()
HARNESS = REPO / "tests" / "workflow_harness.js"
NODE = shutil.which("node")


def task(tid, *, deps=(), scaffold=None, risky=False, chain=("sonnet", "opus"), lenses=("conformance",)):
    # The loop runs whatever lenses a task names; plan.py names none for an ordinary task and the
    # adversary for a risky one. One conformance lens here exercises the review mechanics.
    lenses = [{"key": key, "model": "opus", "effort": None} for key in lenses]
    if risky:
        lenses.append({"key": "adversary", "model": "sonnet", "effort": None})
    return {
        "id": tid, "title": f"task {tid}", "spec": f"/run/task-{tid}.md", "worktree": f"/wt/run-{tid}",
        "branch": f"run/{tid}", "scope": [f"src/{tid}.txt"], "depends_on": list(deps),
        "scaffold_from": list(scaffold if scaffold is not None else deps), "gate": [f"check {tid}"],
        "risk": ["async"] if risky else [], "gate_label_prefix": f"task-{tid}", "spec_sha256": f"sha-of-{tid}",
        "start_head": f"base-{tid}" if (scaffold if scaffold is not None else deps) else f"head-{tid}", "worktree_id": f"wt-id-{tid}",
        "chain": [{"tier": 2 + i, "model": m, "effort": None} for i, m in enumerate(chain)],
        "lenses": lenses, "patch": f"/run/patches/task-{tid}.patch",
    }


def args(*tasks, agent_types=True):
    names = {"implementer": "orchestrate-implementer", "reviewer": "orchestrate-reviewer"}
    return {
        "schema": "orchestrate-execute-args/v1", "version": VERSION, "harness": "claude", "run_dir": "/run", "repo": "/repo",
        "base": "main", "scripts": {"task": "/skill/scripts/task.py", "python": "python3"},
        "reviewer_brief": "/run/reviewer-brief.md", "limits": {"rework_rounds": 2},
        "utility": {"model": "haiku", "effort": "low"},
        "agent_types": names if agent_types else {"implementer": None, "reviewer": None},
        "role_text": {"implementer": "" if agent_types else "IMPLEMENTER ROLE TEXT", "reviewer": "" if agent_types else "REVIEWER ROLE TEXT"},
        "schemas": {k: {"type": "object", "properties": {}} for k in ("report", "verdict", "gate", "finish", "scaffold")},
        "adversary_variations": ["two events in the same turn", "duplicate delivery"],
        "tasks": list(tasks),
    }


def fail(*defects):
    return {"verdict": "FAIL", "defects": list(defects), "notes": [], "gate": []}


def defect(file="src/a.txt", kind="behavior", severity="major", summary="wrong"):
    return {"file": file, "line": 1, "kind": kind, "severity": severity, "summary": summary, "scenario": "scenario"}


def red_gate():
    return {"attempt_dir": "/run/gates/x", "exit_code": 1, "results": [{"command": "check", "rc": 1, "outcome": "exit 1", "log": "1.log"}],
            "tail": "FAILED: expected 2 got 1", "tree": "t", "dirty": False, "unstaged": [], "untracked": [], "outside_scope": [], "head": "head-a"}


def green_gate(**state):
    return {"attempt_dir": "/g", "exit_code": 0, "results": [], "tail": "", "tree": "tree-a", "dirty": bool(state),
            "unstaged": [], "untracked": [], "outside_scope": [], "head": "head-a", **state}


@unittest.skipUnless(NODE, "node is required to run workflow scripts")
class WorkflowTests(unittest.TestCase):
    def run_flow(self, flow_args, responses=None):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scenario.json"
            path.write_text(json.dumps({"args": flow_args, "responses": responses or {}}))
            proc = subprocess.run([NODE, str(HARNESS), str(SCRIPT), str(path)], capture_output=True, text=True, timeout=60)
        out = json.loads(proc.stdout)
        self.assertNotIn("error", out, out.get("error"))
        self.assertEqual(out["unknownPhases"], [])
        return out

    def labels(self, out):
        return [c["label"] for c in out["calls"]]

    def by_id(self, out):
        return {t["id"]: t for t in out["result"]["tasks"]}

    def test_meta_is_first_and_pure_and_names_every_phase(self):
        out = self.run_flow(args(task("a")))
        self.assertEqual(out["meta"]["name"], "orchestrate-execute")
        self.assertEqual(out["result"]["schema"], "orchestrate-execute-result/v1")

    def test_tier_efforts_reach_the_implementer_and_every_reviewer(self):
        flow = args(task("a", risky=True))
        flow["tasks"][0]["chain"][0]["effort"] = "xhigh"
        for lens, effort in zip(flow["tasks"][0]["lenses"], ("high", "medium")):
            lens["effort"] = effort
        calls = {c["label"]: c for c in self.run_flow(flow)["calls"]}
        self.assertEqual(calls["impl:a:L0"]["effort"], "xhigh")
        self.assertEqual(calls["review:a:conformance:L0r0"]["effort"], "high")
        self.assertEqual(calls["review:a:adversary:L0r0"]["effort"], "medium")

    def test_happy_path_runs_implement_gate_review_finish_with_roles_and_models(self):
        out = self.run_flow(args(task("a")))
        self.assertEqual(self.labels(out), ["impl:a:L0", "gate:a:L0r0", "review:a:conformance:L0r0", "finish:a"])
        calls = {c["label"]: c for c in out["calls"]}
        self.assertEqual(calls["impl:a:L0"]["agentType"], "orchestrate-implementer")
        self.assertEqual(calls["impl:a:L0"]["model"], "sonnet")
        self.assertEqual(calls["review:a:conformance:L0r0"]["agentType"], "orchestrate-reviewer")
        self.assertEqual(calls["gate:a:L0r0"]["model"], "haiku")
        self.assertEqual(calls["gate:a:L0r0"]["effort"], "low")
        self.assertTrue(all(c["schema"] for c in out["calls"]))
        result = self.by_id(out)["a"]
        self.assertEqual((result["status"], result["tier"], result["rounds"]), ("PASS", 2, 0))
        self.assertEqual(result["patch"], "/run/patches/task-a.patch")

    def test_gate_command_is_quoted_and_uses_the_helper(self):
        t = task("a")
        t["gate"] = ["flutter test 'test/it'\"s.dart'"]
        out = self.run_flow(args(t))
        prompt = next(c["prompt"] for c in out["calls"] if c["label"] == "gate:a:L0r0")
        self.assertIn("python3 '/skill/scripts/task.py' gate --run-dir '/run/gates' --label 'task-a-L0r0' --worktree '/wt/run-a' --scope 'src/a.txt' --", prompt)
        self.assertIn("'flutter test '\\''test/it'\\''\"s.dart'\\'''", prompt)

    def test_red_gate_goes_to_rework_without_spending_a_review(self):
        out = self.run_flow(args(task("a")), {"gate:a:L0r0": [red_gate()]})
        self.assertEqual(self.labels(out), ["impl:a:L0", "gate:a:L0r0", "rework:a:L0r1", "gate:a:L0r1", "review:a:conformance:L0r1", "finish:a"])
        rework = next(c["prompt"] for c in out["calls"] if c["label"] == "rework:a:L0r1")
        self.assertIn("FAILED: expected 2 got 1", rework)
        self.assertEqual(self.by_id(out)["a"]["rounds"], 1)

    def test_rework_prompt_names_the_full_logs_and_quotes_the_gate_tail_once(self):
        out = self.run_flow(args(task("a")), {"gate:a:L0r0": [red_gate()]})
        rework = next(c["prompt"] for c in out["calls"] if c["label"] == "rework:a:L0r1")
        self.assertIn("Gate output (the last lines of each failing command; full logs in /run/gates/x):", rework)
        self.assertNotIn("verbatim", rework)
        self.assertEqual(rework.count("FAILED: expected 2 got 1"), 1)
        self.assertIn("(gate) check: gate command exit 1 (build, blocker). Output: see the gate output below.", rework)

    def test_rework_prompt_names_no_log_folder_when_the_gate_gives_none(self):
        # a host that maps this loop onto its own gate step may return no attempt_dir
        gate = {k: v for k, v in red_gate().items() if k != "attempt_dir"}
        out = self.run_flow(args(task("a")), {"gate:a:L0r0": [gate]})
        rework = next(c["prompt"] for c in out["calls"] if c["label"] == "rework:a:L0r1")
        self.assertIn("Gate output (the last lines of each failing command):", rework)
        self.assertNotIn("undefined", rework)

    def test_rework_prompt_keeps_the_scenario_of_review_defects(self):
        out = self.run_flow(args(task("a")), {"review:a:conformance:L0r0": [fail(defect(summary="off by one"))]})
        rework = next(c["prompt"] for c in out["calls"] if c["label"] == "rework:a:L0r1")
        self.assertIn("src/a.txt:1: off by one (behavior, major). Scenario: scenario", rework)
        self.assertNotIn("Gate output", rework)
        self.assertNotIn("see the gate output below", rework)

    def test_a_pass_carries_the_last_reports_not_done_and_questions_as_open(self):
        first = {"files_changed": [], "gate": [], "tests": [], "not_done": ["stale"], "questions": []}
        last = {"files_changed": [{"path": "src/a.txt", "change": "fixed"}], "gate": [], "tests": [],
                "not_done": ["x"], "questions": ["is y in scope?"]}
        out = self.run_flow(args(task("a")), {"impl:a:L0": [first], "gate:a:L0r0": [red_gate()], "rework:a:L0r1": [last]})
        result = self.by_id(out)["a"]
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["open"], {"not_done": ["x"], "questions": ["is y in scope?"]})

    def test_a_pass_without_open_items_carries_empty_lists(self):
        report = {"files_changed": [], "gate": [], "tests": []}
        for value in (report, {**report, "not_done": "x", "questions": None}):
            with self.subTest(report=value):
                result = self.by_id(self.run_flow(args(task("a")), {"impl:a:L0": [value]}))["a"]
                self.assertEqual(result["status"], "PASS")
                self.assertEqual(result["open"], {"not_done": [], "questions": []})

    def test_gate_artifacts_outside_the_scope_block_as_environment_without_rework(self):
        out = self.run_flow(args(task("a")), {"gate:a:L0r0": [green_gate(untracked=["pkg/__pycache__/m.pyc"])]})
        self.assertEqual(self.labels(out), ["impl:a:L0", "gate:a:L0r0"])
        result = self.by_id(out)["a"]
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("environment", result["reason"])
        self.assertIn("pkg/__pycache__/m.pyc", result["reason"])

    def test_unstaged_work_inside_the_scope_is_the_implementers_defect(self):
        for state in ({"untracked": ["src/a.txt"]}, {"untracked": ["src/a.txt/new.txt"]}, {"unstaged": ["src/a.txt"]}):
            with self.subTest(state=state):
                out = self.run_flow(args(task("a")), {"gate:a:L0r0": [green_gate(**state)]})
                self.assertIn("rework:a:L0r1", self.labels(out))
                self.assertNotIn("review:a:conformance:L0r0", self.labels(out))
                rework = next(c["prompt"] for c in out["calls"] if c["label"] == "rework:a:L0r1")
                self.assertIn("not staged", rework)

    def test_staged_files_outside_the_scope_are_a_defect(self):
        out = self.run_flow(args(task("a")), {"gate:a:L0r0": [green_gate(outside_scope=["notes.txt"])]})
        rework = next(c["prompt"] for c in out["calls"] if c["label"] == "rework:a:L0r1")
        self.assertIn("notes.txt", rework)
        self.assertIn("outside the task scope", rework)

    def test_two_rework_rounds_then_one_tier_up(self):
        responses = {f"review:a:conformance:L0r{r}": [fail(defect(file=f"src/f{r}.txt"))] for r in range(3)}
        out = self.run_flow(args(task("a")), responses)
        labels = self.labels(out)
        self.assertEqual([l for l in labels if l.startswith(("impl", "rework"))], ["impl:a:L0", "rework:a:L0r1", "rework:a:L0r2", "impl:a:L1"])
        calls = {c["label"]: c for c in out["calls"]}
        self.assertEqual(calls["impl:a:L1"]["model"], "opus")
        self.assertIn("Earlier attempts on this task failed on", calls["impl:a:L1"]["prompt"])
        result = self.by_id(out)["a"]
        self.assertEqual((result["status"], result["tier"], result["level"]), ("PASS", 3, 1))
        self.assertEqual(len(result["history"]), 3)

    def test_same_defect_after_a_rework_escalates_early(self):
        same = defect(file="src/a.txt", kind="behavior")
        out = self.run_flow(args(task("a")), {"review:a:conformance:L0r0": [fail(same)], "review:a:conformance:L0r1": [fail(same)]})
        labels = self.labels(out)
        self.assertNotIn("rework:a:L0r2", labels)
        self.assertIn("impl:a:L1", labels)
        self.assertTrue(any("not converging" in line for line in out["logs"]))

    def test_regression_introduced_by_a_rework_escalates_early(self):
        out = self.run_flow(args(task("a")), {
            "review:a:conformance:L0r0": [fail(defect(file="src/a.txt"))],
            "review:a:conformance:L0r1": [fail(defect(file="src/b.txt", kind="regression"))],
        })
        self.assertNotIn("rework:a:L0r2", self.labels(out))
        self.assertIn("impl:a:L1", self.labels(out))

    def test_last_tier_failing_reports_escalate_and_skips_dependents(self):
        responses = {f"review:a:conformance:L{l}r{r}": [fail(defect(file=f"src/{l}{r}.txt"))] for l in range(2) for r in range(3)}
        out = self.run_flow(args(task("a"), task("b", deps=["a"])), responses)
        result = self.by_id(out)
        self.assertEqual(result["a"]["status"], "ESCALATE")
        self.assertEqual(result["b"]["status"], "SKIPPED")
        self.assertFalse(any(label.endswith(":b:L0") for label in self.labels(out)))

    def test_risky_task_gets_an_adversary_lens_on_another_model(self):
        out = self.run_flow(args(task("a", risky=True)))
        calls = {c["label"]: c for c in out["calls"]}
        self.assertEqual(calls["review:a:adversary:L0r0"]["model"], "sonnet")
        self.assertEqual(calls["review:a:conformance:L0r0"]["model"], "opus")
        self.assertIn("two events in the same turn", calls["review:a:adversary:L0r0"]["prompt"])
        self.assertNotIn("two events in the same turn", calls["review:a:conformance:L0r0"]["prompt"])

    def test_an_escalated_step_is_reviewed_by_its_own_adversary_not_the_starting_tiers(self):
        # plan.py chooses the adversary per tier: tier 2 (sonnet) is reviewed by opus, tier 3 (opus) by sonnet.
        flow = args(task("a", lenses=()))
        flow["tasks"][0]["risk"] = ["async"]
        flow["tasks"][0]["chain"][0]["lenses"] = [{"key": "adversary", "model": "opus", "effort": "high"}]
        flow["tasks"][0]["chain"][1]["lenses"] = [{"key": "adversary", "model": "sonnet", "effort": "xhigh"}]
        flow["tasks"][0]["lenses"] = flow["tasks"][0]["chain"][0]["lenses"]
        responses = {f"review:a:adversary:L0r{r}": [fail(defect(file=f"src/{r}.txt"))] for r in range(3)}
        out = self.run_flow(flow, responses)
        calls = {c["label"]: c for c in out["calls"]}
        self.assertEqual((calls["impl:a:L0"]["model"], calls["review:a:adversary:L0r0"]["model"]), ("sonnet", "opus"))
        self.assertEqual((calls["impl:a:L1"]["model"], calls["review:a:adversary:L1r0"]["model"]), ("opus", "sonnet"))
        self.assertEqual(calls["review:a:adversary:L1r0"]["effort"], "xhigh")
        result = self.by_id(out)["a"]
        self.assertEqual((result["status"], result["tier"]), ("PASS", 3))
        self.assertEqual(result["reviews"], [{"lens": "adversary", "model": "sonnet", "verdict": "PASS", "defects": 0}])

    def test_a_step_without_its_own_lenses_falls_back_to_the_tasks(self):
        out = self.run_flow(args(task("a", risky=True)), {f"review:a:adversary:L0r{r}": [fail(defect(file=f"src/{r}.txt"))] for r in range(3)})
        calls = {c["label"]: c for c in out["calls"]}
        self.assertEqual(calls["review:a:adversary:L1r0"]["model"], "sonnet")
        self.assertEqual(self.by_id(out)["a"]["status"], "PASS")

    def test_a_task_without_lenses_passes_on_its_green_gate(self):
        out = self.run_flow(args(task("a", lenses=())))
        self.assertEqual(self.labels(out), ["impl:a:L0", "gate:a:L0r0", "finish:a"])
        result = self.by_id(out)["a"]
        self.assertEqual((result["status"], result["reviews"]), ("PASS", []))

    def test_a_task_without_lenses_still_reworks_a_red_gate(self):
        out = self.run_flow(args(task("a", lenses=())), {"gate:a:L0r0": [red_gate()]})
        self.assertEqual(self.labels(out), ["impl:a:L0", "gate:a:L0r0", "rework:a:L0r1", "gate:a:L0r1", "finish:a"])

    def test_one_failing_lens_goes_to_rework_without_a_tie_break(self):
        out = self.run_flow(args(task("a", risky=True)), {"review:a:adversary:L0r0": [fail(defect())]})
        self.assertFalse(any(label.startswith("confirm:") for label in self.labels(out)))
        self.assertIn("rework:a:L0r1", self.labels(out))
        self.assertEqual(self.by_id(out)["a"]["status"], "PASS")

    def test_both_lenses_failing_needs_no_tie_break(self):
        out = self.run_flow(args(task("a", risky=True)), {
            "review:a:adversary:L0r0": [fail(defect())], "review:a:conformance:L0r0": [fail(defect(file="src/x.txt"))],
        })
        rework = next(c["prompt"] for c in out["calls"] if c["label"] == "rework:a:L0r1")
        self.assertIn("src/x.txt", rework)
        self.assertIn("src/a.txt", rework)

    def test_fail_without_defects_is_not_a_pass(self):
        out = self.run_flow(args(task("a")), {"review:a:conformance:L0r0": [fail()]})
        self.assertIn("rework:a:L0r1", self.labels(out))

    def test_dependent_waits_and_scaffolds_on_every_transitive_patch_in_order(self):
        out = self.run_flow(args(task("a"), task("b"), task("c", deps=["b"], scaffold=["a", "b"])))
        labels = self.labels(out)
        self.assertLess(labels.index("finish:a"), labels.index("scaffold:c"))
        self.assertLess(labels.index("finish:b"), labels.index("scaffold:c"))
        self.assertLess(labels.index("scaffold:c"), labels.index("impl:c:L0"))
        scaffold = next(c["prompt"] for c in out["calls"] if c["label"] == "scaffold:c")
        self.assertIn("--patch '/run/patches/task-a.patch' --patch '/run/patches/task-b.patch'", scaffold)

    def test_independent_tasks_start_before_either_finishes(self):
        out = self.run_flow(args(task("a"), task("b")))
        labels = self.labels(out)
        self.assertLess(labels.index("impl:b:L0"), labels.index("finish:a"))

    def test_failed_scaffold_blocks_the_dependent(self):
        out = self.run_flow(args(task("a"), task("b", deps=["a"])), {"scaffold:b": [{"exit_code": 1, "output": "conflict", "head": ""}]})
        result = self.by_id(out)["b"]
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("conflict", result["reason"])

    def test_agent_without_result_blocks_instead_of_passing(self):
        for label in ("impl:a:L0", "gate:a:L0r0", "review:a:conformance:L0r0", "finish:a"):
            with self.subTest(label=label):
                out = self.run_flow(args(task("a")), {label: [None]})
                self.assertEqual(self.by_id(out)["a"]["status"], "BLOCKED")

    def test_tree_changed_between_gate_and_export_blocks(self):
        finish = {"patch": "/p", "sha256": "s", "files": [], "tree": "another-tree", "verify_clean_exit": 0, "output": ""}
        out = self.run_flow(args(task("a")), {"finish:a": [finish]})
        result = self.by_id(out)["a"]
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("staged tree changed", result["reason"])

    def test_verify_clean_failure_blocks(self):
        finish = {"patch": "/p", "sha256": "s", "files": [], "tree": "tree-a", "verify_clean_exit": 1, "output": "untracked files present"}
        out = self.run_flow(args(task("a")), {"finish:a": [finish]})
        self.assertIn("untracked files present", self.by_id(out)["a"]["reason"])

    def test_missing_roles_are_inlined_into_prompts(self):
        out = self.run_flow(args(task("a"), agent_types=False))
        calls = {c["label"]: c for c in out["calls"]}
        self.assertIsNone(calls["impl:a:L0"].get("agentType"))
        self.assertTrue(calls["impl:a:L0"]["prompt"].startswith("IMPLEMENTER ROLE TEXT"))
        self.assertTrue(calls["review:a:conformance:L0r0"]["prompt"].startswith("REVIEWER ROLE TEXT"))

    def test_tracked_files_changed_outside_the_scope_block_as_environment(self):
        out = self.run_flow(args(task("a")), {"gate:a:L0r0": [green_gate(unstaged=["pubspec.lock"])]})
        self.assertEqual(self.labels(out), ["impl:a:L0", "gate:a:L0r0"])
        result = self.by_id(out)["a"]
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("tracked files outside the scope changed", result["reason"])
        self.assertIn("pubspec.lock", result["reason"])

    def test_a_rework_that_fixes_some_defects_keeps_its_rounds(self):
        two = fail(defect(file="src/a.txt"), defect(file="src/a.txt", summary="second"))
        one = fail(defect(file="src/a.txt"))
        out = self.run_flow(args(task("a")), {"review:a:conformance:L0r0": [two], "review:a:conformance:L0r1": [one]})
        self.assertIn("rework:a:L0r2", self.labels(out))
        self.assertNotIn("impl:a:L1", self.labels(out))

    def test_a_red_gate_with_changed_failures_keeps_its_rounds(self):
        first = dict(red_gate(), tail="FAILED test_one\nFAILED test_two\n2 failed in 0.31s")
        second = dict(red_gate(), tail="FAILED test_two\n1 failed in 0.29s")
        out = self.run_flow(args(task("a")), {"gate:a:L0r0": [first], "gate:a:L0r1": [second]})
        self.assertIn("rework:a:L0r2", self.labels(out))

    def test_the_same_red_gate_after_a_rework_escalates(self):
        first = dict(red_gate(), tail="FAILED test_two\n1 failed in 0.31s")
        second = dict(red_gate(), tail="FAILED test_two\n1 failed in 0.52s")
        out = self.run_flow(args(task("a")), {"gate:a:L0r0": [first], "gate:a:L0r1": [second]})
        self.assertNotIn("rework:a:L0r2", self.labels(out))
        self.assertIn("impl:a:L1", self.labels(out))

    def test_counts_in_a_summary_footer_are_progress(self):
        for first, second in (("Tests: 3 failed, 12 passed, 15 total\nTime: 4.1 s\nRan all test suites.",
                               "Tests: 1 failed, 14 passed, 15 total\nTime: 3.9 s\nRan all test suites."),
                              ("Found 6 errors in 2 files.", "Found 5 errors in 2 files.")):
            with self.subTest(first=first):
                out = self.run_flow(args(task("a")), {"gate:a:L0r0": [dict(red_gate(), tail=first)],
                                                       "gate:a:L0r1": [dict(red_gate(), tail=second)]})
                self.assertIn("rework:a:L0r2", self.labels(out))

    def test_only_durations_and_times_are_ignored(self):
        first = dict(red_gate(), tail="FAILED test_two at 10:41:07\nTests: 1 failed\nTime: 4.12 s")
        second = dict(red_gate(), tail="FAILED test_two at 10:44:52\nTests: 1 failed\nTime: 812 ms")
        out = self.run_flow(args(task("a")), {"gate:a:L0r0": [first], "gate:a:L0r1": [second]})
        self.assertNotIn("rework:a:L0r2", self.labels(out))
        self.assertIn("impl:a:L1", self.labels(out))

    def test_environment_advice_distinguishes_tracked_from_untracked(self):
        out = self.run_flow(args(task("a")), {"gate:a:L0r0": [green_gate(unstaged=["pubspec.lock"])]})
        reason = self.by_id(out)["a"]["reason"]
        self.assertIn("ignore rules do not apply to tracked files", reason)
        self.assertNotIn(".git/info/exclude", reason)
        out = self.run_flow(args(task("a")), {"gate:a:L0r0": [green_gate(untracked=["build/out.bin"])]})
        self.assertIn(".git/info/exclude", self.by_id(out)["a"]["reason"])

    def test_a_moved_head_is_a_defect_with_the_reset_command(self):
        moved = dict(green_gate(), head="c0ffee")
        out = self.run_flow(args(task("a")), {"gate:a:L0r0": [moved]})
        rework = next(c["prompt"] for c in out["calls"] if c["label"] == "rework:a:L0r1")
        self.assertIn("HEAD moved from head-a to c0ffee", rework)
        self.assertIn("reset --soft head-a", rework)
        self.assertNotIn("review:a:conformance:L0r0", self.labels(out))

    def test_scaffold_head_becomes_the_expected_head(self):
        out = self.run_flow(args(task("a"), task("b", deps=["a"])))
        self.assertEqual(self.by_id(out)["b"]["status"], "PASS")
        out = self.run_flow(args(task("a"), task("b", deps=["a"])), {"gate:b:L0r0": [dict(green_gate(), head="base-b")]})
        self.assertIn("rework:b:L0r1", self.labels(out))

    def test_worktree_identity_and_start_are_in_implementer_prompts(self):
        out = self.run_flow(args(task("a")))
        prompt = next(c["prompt"] for c in out["calls"] if c["label"] == "impl:a:L0")
        self.assertIn("Worktree wt-id-a started at head-a", prompt)

    def test_spec_hash_is_part_of_every_implementer_prompt(self):
        out = self.run_flow(args(task("a")), {"review:a:conformance:L0r0": [fail(defect())]})
        for label in ("impl:a:L0", "rework:a:L0r1"):
            prompt = next(c["prompt"] for c in out["calls"] if c["label"] == label)
            self.assertIn("sha256 sha-of-a", prompt)

    def test_carried_over_dependency_is_not_rerun(self):
        done = task("a")
        done.update(done=True, previous={"id": "a", "status": "PASS", "patch": "/run/patches/task-a.patch", "sha256": "s", "tree": "t"})
        out = self.run_flow(args(done, task("b", deps=["a"])))
        labels = self.labels(out)
        self.assertFalse(any(label.endswith(":a:L0") or label == "finish:a" for label in labels))
        self.assertIn("scaffold:b", labels)
        result = self.by_id(out)
        self.assertEqual((result["a"]["status"], result["a"]["carried"]), ("PASS", True))
        self.assertEqual(result["b"]["status"], "PASS")

    def test_a_carried_over_task_without_a_pass_blocks(self):
        done = task("a")
        done.update(done=True, previous={"id": "a", "status": "ESCALATE"})
        out = self.run_flow(args(done, task("b", deps=["a"])))
        self.assertEqual(self.by_id(out)["a"]["status"], "BLOCKED")
        self.assertEqual(self.by_id(out)["b"]["status"], "SKIPPED")

    def test_a_throwing_agent_blocks_only_its_task(self):
        out = self.run_flow(args(task("a"), task("b")), {"impl:a:L0": ["__throw__"]})
        result = self.by_id(out)
        self.assertEqual(result["a"]["status"], "BLOCKED")
        self.assertIn("the loop stopped for this task", result["a"]["reason"])
        self.assertEqual(result["b"]["status"], "PASS")

    def test_args_that_are_not_the_workflow_args_object_refuse_to_start(self):
        for value in (None, "run/execute-args.json", {"tasks": []}):
            with self.subTest(value=value):
                with tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp) / "scenario.json"
                    path.write_text(json.dumps({"args": value, "responses": {}}))
                    proc = subprocess.run([NODE, str(HARNESS), str(SCRIPT), str(path)], capture_output=True, text=True, timeout=60)
                self.assertIn("plan.py workflow-args", json.loads(proc.stdout)["error"])

    def test_args_of_another_version_refuse_to_start(self):
        flow = args(task("a"))
        flow["version"] = "0.0.1"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scenario.json"
            path.write_text(json.dumps({"args": flow, "responses": {}}))
            proc = subprocess.run([NODE, str(HARNESS), str(SCRIPT), str(path)], capture_output=True, text=True, timeout=60)
        error = json.loads(proc.stdout)["error"]
        self.assertIn("rerun install.sh", error)
        self.assertIn("0.0.1", error)

    def test_invalid_rework_rounds_refuse_to_start(self):
        for value in (None, -1, 1.5, 9):
            with self.subTest(value=value):
                flow = args(task("a"))
                flow["limits"]["rework_rounds"] = value
                with tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp) / "scenario.json"
                    path.write_text(json.dumps({"args": flow, "responses": {}}))
                    proc = subprocess.run([NODE, str(HARNESS), str(SCRIPT), str(path)], capture_output=True, text=True, timeout=60)
                self.assertIn("rework_rounds", json.loads(proc.stdout)["error"])

    def test_relays_ask_for_the_long_timeout_and_forbid_guessing(self):
        out = self.run_flow(args(task("a")))
        for label in ("gate:a:L0r0", "finish:a"):
            prompt = next(c["prompt"] for c in out["calls"] if c["label"] == label)
            self.assertIn("600000 ms", prompt)
            self.assertIn("never write or guess the output", prompt)

    def test_quoted_empty_texts_in_relay_answers_read_as_empty_but_reports_are_left_alone(self):
        gate = green_gate(head="head-a", tail='""', results=[{"command": "check", "rc": 0, "outcome": '"\'\'"', "log": "1.log"}])
        report = {"files_changed": [{"path": "a.txt", "change": "edited"}], "gate": [], "tests": [],
                  "not_done": ['""'], "questions": ['"is y in scope?"']}
        finish = {"patch": "/p", "sha256": "s", "files": ["a.txt"], "tree": "tree-a", "verify_clean_exit": 0, "output": " '' "}
        out = self.run_flow(args(task("a")), {"impl:a:L0": [report], "gate:a:L0r0": [gate], "finish:a": [finish]})
        result = out["result"]["tasks"][0]
        self.assertEqual(result["status"], "PASS")
        self.assertEqual((result["gate"]["tail"], result["gate"]["results"][0]["outcome"]), ("", ""))
        self.assertEqual(result["open"], {"not_done": ['""'], "questions": ['"is y in scope?"']})

    def test_the_live_gate_answer_shape_with_wrapped_texts_passes_at_round_0(self):
        # Every top-level text of the gate answer is its JSON token, as a relay returned it in a live run;
        # the texts inside `results` are plain. The finish answer is wrapped the same way.
        gate = green_gate(attempt_dir='""', tail='""', tree='"tree-a"', head='"head-a"', blocked='""',
                          results=[{"command": "check a", "rc": 0, "outcome": "ok", "log": "1.log"}])
        finish = {"patch": '"/p"', "sha256": '"s"', "files": ['"a.txt"'], "tree": '"tree-a"', "verify_clean_exit": 0, "output": '""'}
        out = self.run_flow(args(task("a")), {"gate:a:L0r0": [gate], "finish:a": [finish]})
        self.assertEqual(self.labels(out), ["impl:a:L0", "gate:a:L0r0", "review:a:conformance:L0r0", "finish:a"])
        result = self.by_id(out)["a"]
        self.assertEqual((result["status"], result["rounds"], result["history"]), ("PASS", 0, []))
        self.assertEqual((result["gate"]["head"], result["tree"], result["patch"], result["files"]), ("head-a", "tree-a", "/p", ["a.txt"]))
        review = next(c["prompt"] for c in out["calls"] if c["label"] == "review:a:conformance:L0r0")
        self.assertIn("staged tree tree-a)", review)

    def test_a_wrapped_scaffold_head_is_the_expected_head_and_a_wrapped_moved_head_is_still_a_defect(self):
        scaffold = {"exit_code": 0, "output": '"applied"', "head": '"base-b"'}
        out = self.run_flow(args(task("a"), task("b", deps=["a"])),
                            {"scaffold:b": [scaffold], "gate:b:L0r0": [green_gate(head='"base-b"', tree='"tree-b"')]})
        self.assertEqual((self.by_id(out)["b"]["status"], self.by_id(out)["b"]["rounds"]), ("PASS", 0))
        for head in ("c0ffee", '"c0ffee"'):
            with self.subTest(head=head):
                out = self.run_flow(args(task("a")), {"gate:a:L0r0": [green_gate(head=head, tree='"tree-a"')]})
                rework = next(c["prompt"] for c in out["calls"] if c["label"] == "rework:a:L0r1")
                self.assertIn("HEAD moved from head-a to c0ffee: the work was committed", rework)
                self.assertNotIn("review:a:conformance:L0r0", self.labels(out))

    def test_implementer_reports_and_reviewer_verdicts_keep_wrapped_texts(self):
        report = {"files_changed": [{"path": '"a.txt"', "change": '"edited"'}], "gate": [], "tests": [],
                  "not_done": ['"x"'], "questions": ['"y?"']}
        verdict = fail(defect(file='"src/a.txt"', summary='"counts twice"'))
        out = self.run_flow(args(task("a")), {"impl:a:L0": [report], "review:a:conformance:L0r0": [verdict],
                                              "rework:a:L0r1": [report]})
        rework = next(c["prompt"] for c in out["calls"] if c["label"] == "rework:a:L0r1")
        self.assertIn('- "a.txt": "edited"', rework)
        self.assertIn('"src/a.txt":1: "counts twice"', rework)
        result = self.by_id(out)["a"]
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["open"], {"not_done": ['"x"'], "questions": ['"y?"']})
        self.assertEqual(result["history"][0]["defects"][0]["summary"], '"counts twice"')

    def test_adversary_does_not_rerun_the_full_gate(self):
        out = self.run_flow(args(task("a", risky=True)))
        calls = {c["label"]: c for c in out["calls"]}
        self.assertIn("do not rerun the full gate", calls["review:a:adversary:L0r0"]["prompt"])
        self.assertIn("check a", calls["review:a:conformance:L0r0"]["prompt"])
        self.assertNotIn("- check a", calls["review:a:adversary:L0r0"]["prompt"])

    def test_review_prompts_carry_the_staged_tree_and_the_spec_hash(self):
        out = self.run_flow(args(task("a", risky=True)))
        for label in ("review:a:conformance:L0r0", "review:a:adversary:L0r0"):
            prompt = next(c["prompt"] for c in out["calls"] if c["label"] == label)
            self.assertIn("staged tree tree-a", prompt)
            self.assertIn("sha256 sha-of-a", prompt)

    def test_worktree_paths_with_spaces_are_quoted_in_prompts(self):
        t = task("a")
        t["worktree"] = "/wt/run a"
        out = self.run_flow(args(t))
        review = next(c["prompt"] for c in out["calls"] if c["label"] == "review:a:conformance:L0r0")
        self.assertIn("git -C '/wt/run a' diff --cached", review)

    def test_rework_prompt_is_self_contained(self):
        out = self.run_flow(args(task("a")), {"review:a:conformance:L0r0": [fail(defect(summary="counts twice"))]})
        rework = next(c["prompt"] for c in out["calls"] if c["label"] == "rework:a:L0r1")
        for needle in ("/run/task-a.md", "counts twice", "/wt/run-a", "a.txt: edited", "Do not commit"):
            self.assertIn(needle, rework)
        rereview = next(c["prompt"] for c in out["calls"] if c["label"] == "review:a:conformance:L0r1")
        self.assertIn("counts twice", rereview)


if __name__ == "__main__":
    unittest.main()
