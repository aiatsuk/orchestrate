"""The execute workflow under an external authority (args.authority), with scripted agents."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import REPO
from test_workflow import defect, fail, red_gate

SCRIPT = REPO / "skill" / "workflows" / "orchestrate-execute.js"
VERSION = (REPO / "VERSION").read_text().strip()
HARNESS = REPO / "tests" / "workflow_harness.js"
NODE = shutil.which("node")


def task(tid, *, deps=(), lenses=("conformance",)):
    return {
        "id": tid, "title": f"task {tid}", "spec": f"/runroot/tasks/{tid}.json", "worktree": None, "branch": None,
        "scope": [f"src/{tid}.txt"], "depends_on": list(deps), "scaffold_from": [], "gate": [f"check {tid}"],
        "risk": [], "gate_label_prefix": f"task-{tid}", "chain": [{"tier": 0, "model": None, "effort": None}],
        "lenses": [{"key": key, "model": None, "effort": None} for key in lenses],
    }


def args(*tasks, integration=None, rounds=5):
    out = {
        "schema": "orchestrate-execute-args/v1", "version": VERSION, "harness": "claude", "run_dir": "/runroot",
        "authority": {"name": "delivery", "helper": ["python3", "/plugin/scripts/workflow_steps.py", "--run", "/runroot"]},
        "reviewer_brief": "/plugin/references/host-execution.md", "limits": {"rework_rounds": rounds}, "utility": None,
        "agent_types": {"implementer": None, "reviewer": None}, "role_text": {},
        "formats": {"report": "REPORT FORMAT TEXT", "verdict": "VERDICT FORMAT TEXT", "brief": "YOU ARE NOT ALONE"},
        "schemas": {k: {"type": "object", "properties": {}} for k in ("report", "verdict", "gate", "finish", "step")},
        "adversary_variations": ["two events in the same turn"],
        "tasks": list(tasks),
    }
    if integration:
        out["integration"] = integration
    return out


@unittest.skipUnless(NODE, "node is required to run workflow scripts")
class AuthorityWorkflowTests(unittest.TestCase):
    def run_flow(self, flow_args, responses=None, expect_error=False):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scenario.json"
            path.write_text(json.dumps({"args": flow_args, "responses": responses or {}}))
            proc = subprocess.run([NODE, str(HARNESS), str(SCRIPT), str(path)], capture_output=True, text=True, timeout=60)
        out = json.loads(proc.stdout)
        if expect_error:
            self.assertIn("error", out)
            return out
        self.assertNotIn("error", out, out.get("error"))
        self.assertEqual(out["unknownPhases"], [])
        return out

    def labels(self, out):
        return [c["label"] for c in out["calls"]]

    def prompt(self, out, label):
        return next(c["prompt"] for c in out["calls"] if c["label"] == label)

    def result(self, out, tid):
        return next(t for t in out["result"]["tasks"] if t["id"] == tid)

    def test_happy_path_records_every_step_with_the_authority(self):
        out = self.run_flow(args(task("a")))
        self.assertEqual(self.labels(out), [
            "prepare:a", "dispatch:a:r0", "impl:a:L0", "collect:a:r0", "gate:a:L0r0",
            "review-open:a:r0", "review:a:r0:conformance", "review-close:a:r0", "finish:a"])
        res = self.result(out, "a")
        self.assertEqual((res["status"], res["authority"], res["rounds"]), ("PASS", "delivery", 0))
        self.assertEqual(out["result"]["authority"], "delivery")
        self.assertIn("'python3' '/plugin/scripts/workflow_steps.py' '--run' '/runroot' prepare --task 'a'", self.prompt(out, "prepare:a"))
        self.assertIn("gate --task 'a' --label 'task-a-r0'", self.prompt(out, "gate:a:L0r0"))

    def test_a_task_without_lenses_goes_from_a_green_gate_to_the_authoritys_finish(self):
        out = self.run_flow(args(task("a", lenses=())))
        self.assertEqual(self.labels(out), ["prepare:a", "dispatch:a:r0", "impl:a:L0", "collect:a:r0", "gate:a:L0r0", "finish:a"])
        res = self.result(out, "a")
        self.assertEqual((res["status"], res["reviews"]), ("PASS", []))

    def test_a_finish_the_authority_refuses_for_a_task_without_lenses_blocks(self):
        out = self.run_flow(args(task("a", lenses=())), {"finish:a": [{"blocked": "task a needs a review: it carries a risky tag"}]})
        res = self.result(out, "a")
        self.assertEqual(res["status"], "BLOCKED")
        self.assertIn("needs a review", res["reason"])

    def test_a_red_gate_without_lenses_still_goes_back_through_the_authority(self):
        out = self.run_flow(args(task("a", lenses=())), {"gate:a:L0r0": [red_gate()]})
        self.assertEqual(self.labels(out)[:8], ["prepare:a", "dispatch:a:r0", "impl:a:L0", "collect:a:r0", "gate:a:L0r0",
                                                "return:a:r0", "dispatch:a:r1", "rework:a:L0r1"])
        self.assertEqual(self.labels(out)[-1], "finish:a")

    def test_no_model_is_pinned_when_the_authority_names_none(self):
        out = self.run_flow(args(task("a")))
        self.assertTrue(all(c.get("model") is None and c.get("effort") is None for c in out["calls"]))
        self.assertTrue(all(c.get("agentType") is None for c in out["calls"]))

    def test_prepared_worktree_and_dispatch_id_reach_the_implementer(self):
        out = self.run_flow(args(task("a")))
        prompt = self.prompt(out, "impl:a:L0")
        self.assertIn("'/wt/gov-a'", prompt)
        self.assertIn("dispatch_id must be exactly dispatch-a-r0", prompt)
        self.assertIn("sha256 spec-a", prompt)
        self.assertIn("REPORT FORMAT TEXT", prompt)
        self.assertIn("YOU ARE NOT ALONE", prompt)

    def test_review_token_reaches_each_lens_reviewer(self):
        out = self.run_flow(args(task("a", lenses=("conformance", "security"))))
        self.assertIn("--lens 'conformance' --lens 'security'", self.prompt(out, "review-open:a:r0"))
        self.assertIn("review_token must be exactly token-a-security", self.prompt(out, "review:a:r0:security"))
        self.assertIn("Your lens is security", self.prompt(out, "review:a:r0:security"))
        self.assertIn("VERDICT FORMAT TEXT", self.prompt(out, "review:a:r0:conformance"))

    def test_red_gate_is_recorded_as_rework_with_finding_keys_then_redispatched(self):
        out = self.run_flow(args(task("a")), {"gate:a:L0r0": [red_gate()]})
        labels = self.labels(out)
        self.assertEqual(labels[4:8], ["gate:a:L0r0", "return:a:r0", "dispatch:a:r1", "rework:a:L0r1"])
        self.assertNotIn("review-open:a:r0", labels)
        self.assertIn("--key '(gate) check|build'", self.prompt(out, "return:a:r0"))
        self.assertIn("dispatch_id must be exactly dispatch-a-r1", self.prompt(out, "rework:a:L0r1"))
        self.assertEqual(self.result(out, "a")["status"], "PASS")

    def test_authority_refusing_rework_blocks_with_its_reason(self):
        refusal = {"exit_code": 1, "output": "", "blocked": "non_converging: the same finding survived a rework round"}
        out = self.run_flow(args(task("a")), {"gate:a:L0r0": [red_gate()], "return:a:r0": [refusal]})
        res = self.result(out, "a")
        self.assertEqual(res["status"], "BLOCKED")
        self.assertIn("non_converging", res["reason"])
        self.assertNotIn("dispatch:a:r1", self.labels(out))

    def test_review_fail_is_decided_by_the_authority_without_a_tie_break(self):
        out = self.run_flow(args(task("a", lenses=("conformance", "adversary"))),
                            {"review:a:r0:adversary": [fail(defect(kind="regression"))]})
        labels = self.labels(out)
        self.assertFalse(any(label.startswith("confirm:") for label in labels))
        self.assertIn("rework:a:L0r1", labels)
        self.assertIn("regression", self.prompt(out, "rework:a:L0r1"))
        self.assertEqual(self.result(out, "a")["status"], "PASS")

    def test_review_close_refusal_blocks(self):
        closed = {"exit_code": 1, "output": "", "blocked": "rework_budget: two rework rounds exhausted"}
        out = self.run_flow(args(task("a")), {"review:a:r0:conformance": [fail(defect())], "review-close:a:r0": [closed]})
        res = self.result(out, "a")
        self.assertEqual(res["status"], "BLOCKED")
        self.assertIn("rework_budget", res["reason"])

    def test_the_authority_verdict_wins_over_the_reviewers(self):
        out = self.run_flow(args(task("a")), {"review-close:a:r0": [{"exit_code": 0, "output": "", "verdict": "FAIL"}]})
        self.assertIn("rework:a:L0r1", self.labels(out))
        self.assertIn("the review failed without naming a defect", self.prompt(out, "rework:a:L0r1"))

    def test_an_unaccepted_result_goes_back_to_rework_without_a_gate(self):
        out = self.run_flow(args(task("a")), {"collect:a:r0": [{"exit_code": 1, "output": "scope_violation: changes outside src/a.txt", "accepted": False}]})
        labels = self.labels(out)
        self.assertNotIn("gate:a:L0r0", labels)
        self.assertEqual(labels[4:6], ["dispatch:a:r1", "rework:a:L0r1"])
        self.assertIn("scope_violation", self.prompt(out, "rework:a:L0r1"))

    def test_a_blocked_collect_blocks(self):
        out = self.run_flow(args(task("a")), {"collect:a:r0": [{"exit_code": 1, "output": "", "accepted": False, "blocked": "support_budget exhausted"}]})
        self.assertEqual(self.result(out, "a")["status"], "BLOCKED")

    # The collect answer a relay returned in a live run: every empty text the helper printed came back
    # as a text of two quote marks.
    QUOTED_EMPTY_COLLECT = {"exit_code": 0, "output": "imported from the host journal", "blocked": '""', "worktree": '""',
                            "branch": '""', "head": '""', "worktree_id": '""', "spec_sha256": '""', "dispatch": '""',
                            "accepted": True, "tokens": {}, "verdict": '""'}

    def test_a_relay_answer_with_quoted_empty_texts_reads_as_empty_and_the_task_reaches_its_gate(self):
        gate = {"attempt_dir": "/g", "exit_code": 0, "results": [{"command": "check", "rc": 0, "outcome": "' '", "log": "1.log"}],
                "tail": "\u201c\u201d", "tree": "tree-a", "dirty": False, "unstaged": [], "untracked": [], "outside_scope": [],
                "head": "head-a", "blocked": '""'}
        out = self.run_flow(args(task("a")), {"collect:a:r0": [self.QUOTED_EMPTY_COLLECT], "gate:a:L0r0": [gate],
                                              "review-close:a:r0": [{"exit_code": 0, "output": '""', "verdict": "PASS", "blocked": "''"}],
                                              "finish:a": [{"patch": "/p", "sha256": "s", "files": ["a.txt"], "tree": "tree-a",
                                                            "verify_clean_exit": 0, "output": '""', "blocked": '""'}]})
        self.assertEqual(self.labels(out), [
            "prepare:a", "dispatch:a:r0", "impl:a:L0", "collect:a:r0", "gate:a:L0r0",
            "review-open:a:r0", "review:a:r0:conformance", "review-close:a:r0", "finish:a"])
        res = self.result(out, "a")
        self.assertEqual((res["status"], res["reason"]), ("PASS", ""))
        # Nested texts are read the same way; the loop passes the gate it read on in the result.
        self.assertEqual((res["gate"]["blocked"], res["gate"]["tail"], res["gate"]["results"][0]["outcome"]), ("", "", ""))

    def test_a_real_blocked_reason_in_a_relay_answer_still_blocks_with_that_reason(self):
        answer = {**self.QUOTED_EMPTY_COLLECT, "blocked": "support_budget exhausted"}
        out = self.run_flow(args(task("a")), {"collect:a:r0": [answer]})
        self.assertNotIn("gate:a:L0r0", self.labels(out))
        res = self.result(out, "a")
        self.assertEqual((res["status"], res["reason"]), ("BLOCKED", "support_budget exhausted"))

    def test_a_blocked_reason_that_contains_quote_marks_is_kept_unchanged(self):
        # Only a text that is the JSON literal of a text is unwrapped; every other text is kept, so these
        # reasons reach the result exactly as the relay returned them.
        kept = ('"support_budget" exhausted', 'refused: "a"', "''x''", '" "-', '"a" and "b"', '"unterminated',
                'unterminated"', '"ends in an escaped quote\\"', '"a raw break after a backslash \\\n"',
                "'single quoted'", "“curly quoted”", "42", '{"a": "b"}', '["a"]', "true", "null")
        for reason in kept:
            with self.subTest(reason=reason):
                out = self.run_flow(args(task("a")), {"collect:a:r0": [{**self.QUOTED_EMPTY_COLLECT, "blocked": reason}]})
                res = self.result(out, "a")
                self.assertEqual((res["status"], res["reason"]), ("BLOCKED", reason))

    # The gate answer a relay returned in a live run of 0.13.1 (answer 12 of that run): every top-level text
    # is its JSON token, quote marks included, while the texts inside `results` are plain.
    LIVE_WRAPPED_GATE = {"attempt_dir": '""', "exit_code": 0, "tail": '""', "tree": '"tree-a"', "head": '"head-a"',
                         "results": [{"command": "check a", "rc": 0, "outcome": "ok", "log": "<run dir>/evidence/gate-1.log"}],
                         "unstaged": [], "untracked": [], "outside_scope": [], "blocked": '""'}

    def test_the_live_gate_answer_with_every_top_level_text_wrapped_passes_at_round_0(self):
        out = self.run_flow(args(task("a")), {"gate:a:L0r0": [self.LIVE_WRAPPED_GATE]})
        self.assertEqual(self.labels(out), [
            "prepare:a", "dispatch:a:r0", "impl:a:L0", "collect:a:r0", "gate:a:L0r0",
            "review-open:a:r0", "review:a:r0:conformance", "review-close:a:r0", "finish:a"])
        res = self.result(out, "a")
        self.assertEqual((res["status"], res["reason"], res["rounds"], res["history"]), ("PASS", "", 0, []))
        gate = res["gate"]
        self.assertEqual((gate["head"], gate["tree"], gate["tail"], gate["attempt_dir"], gate["blocked"]),
                         ("head-a", "tree-a", "", "", ""))
        self.assertEqual(gate["results"], self.LIVE_WRAPPED_GATE["results"])
        self.assertIn("staged tree tree-a)", self.prompt(out, "review:a:r0:conformance"))
        # The same answer without a reviewer goes straight from the gate to the export.
        out = self.run_flow(args(task("a", lenses=())), {"gate:a:L0r0": [self.LIVE_WRAPPED_GATE]})
        self.assertEqual(self.labels(out)[-2:], ["gate:a:L0r0", "finish:a"])
        self.assertEqual((self.result(out, "a")["status"], self.result(out, "a")["rounds"]), ("PASS", 0))

    def test_wrapped_texts_of_prepare_dispatch_review_open_and_finish_read_as_the_texts_they_encode(self):
        wrap = json.dumps
        prepare = {"exit_code": 0, "output": wrap("prepared"), "worktree": wrap("/wt/gov a"), "branch": wrap("gov/a"),
                   "head": wrap("head-a"), "spec_sha256": wrap("spec-a"), "worktree_id": wrap("wt-a")}
        out = self.run_flow(args(task("a")), {
            "prepare:a": [prepare],
            "dispatch:a:r0": [{"exit_code": 0, "output": wrap(""), "dispatch": wrap("dispatch-7")}],
            "review-open:a:r0": [{"exit_code": 0, "output": wrap("issued"), "tokens": {"conformance": wrap("token-7")}}],
            "review-close:a:r0": [{"exit_code": 0, "output": wrap(""), "verdict": wrap("PASS")}],
            "finish:a": [{"patch": wrap("/p/a.patch"), "sha256": wrap("s"), "files": [wrap("src/a.txt")], "tree": wrap("tree-a"),
                          "verify_clean_exit": 0, "output": wrap("clean"), "blocked": wrap("")}],
        })
        impl = self.prompt(out, "impl:a:L0")
        self.assertIn("This attempt is dispatch dispatch-7: the report's dispatch_id must be exactly dispatch-7.", impl)
        self.assertIn("Worktree wt-a started at head-a.", impl)
        self.assertIn("work only inside the worktree '/wt/gov a' (branch gov/a)", impl)
        review = self.prompt(out, "review:a:r0:conformance")
        self.assertIn("The review_token must be exactly token-7.", review)
        self.assertIn("(sha256 spec-a)", review)
        self.assertIn("git -C '/wt/gov a' diff --cached", review)
        self.assertNotIn('"', impl.split("This attempt is dispatch")[1])
        res = self.result(out, "a")
        self.assertEqual((res["status"], res["rounds"], res["history"]), ("PASS", 0, []))
        self.assertEqual((res["patch"], res["sha256"], res["tree"], res["files"]), ("/p/a.patch", "s", "tree-a", ["src/a.txt"]))

    def test_a_wrapped_resume_point_resumes_at_the_gate(self):
        out = self.run_flow(args(task("a")), {"prepare:a": [self.resumed_prepare(resume_at='"gate"', head='"head-a"')]})
        self.assertEqual(self.labels(out), [
            "prepare:a", "gate:a:L0r0", "review-open:a:r0", "review:a:r0:conformance", "review-close:a:r0", "finish:a"])
        self.assertEqual(self.result(out, "a")["status"], "PASS")

    def test_a_head_that_really_moved_is_a_defect_whether_or_not_the_relay_wrapped_it(self):
        cases = {"plain": ({}, "someone-committed"), "wrapped": ({}, '"someone-committed"'),
                 "wrapped start": ({"prepare:a": [self.resumed_prepare(head='"head-a"')]}, "someone-committed"),
                 "wrapped twice": ({}, json.dumps(json.dumps("someone-committed")))}
        for name, (extra, head) in cases.items():
            with self.subTest(case=name):
                gate = {**self.LIVE_WRAPPED_GATE, "head": head}
                out = self.run_flow(args(task("a")), {**extra, "gate:a:L0r0": [gate]})
                self.assertNotIn("review-open:a:r0", self.labels(out))
                self.assertIn("HEAD moved from head-a to someone-committed: the work was committed", self.prompt(out, "return:a:r0"))
                rework = self.prompt(out, "rework:a:L0r1")
                self.assertIn("HEAD moved from head-a to someone-committed: the work was committed", rework)
                self.assertIn("reset --soft head-a", rework)
                res = self.result(out, "a")
                self.assertEqual((res["history"][0]["defects"][0]["kind"], res["history"][0]["defects"][0]["severity"]),
                                 ("scope", "blocker"))

    def test_a_real_blocked_reason_that_arrives_wrapped_still_blocks_with_the_reason_it_encodes(self):
        reason = "gate 0 cannot run: gate_state: Gates are not executable in this state."
        # Answer 27 of the live run, with its reason wrapped the way the other answers of that run were.
        gate = {"attempt_dir": '""', "exit_code": 1, "tail": "gate_state: Gates are not executable in this state.",
                "tree": "", "head": "", "results": [], "unstaged": [], "untracked": [], "outside_scope": [], "blocked": json.dumps(reason)}
        out = self.run_flow(args(task("a")), {"gate:a:L0r0": [gate]})
        self.assertEqual(self.labels(out)[-1], "gate:a:L0r0")
        res = self.result(out, "a")
        self.assertEqual((res["status"], res["reason"]), ("BLOCKED", reason))
        cases = (('"budget exhausted"', "budget exhausted"), (json.dumps(json.dumps("budget exhausted")), "budget exhausted"),
                 (json.dumps('refused: "a"'), 'refused: "a"'))
        for wrapped, expected in cases:
            with self.subTest(blocked=wrapped):
                out = self.run_flow(args(task("a")), {"collect:a:r0": [{**self.QUOTED_EMPTY_COLLECT, "blocked": wrapped}]})
                self.assertNotIn("gate:a:L0r0", self.labels(out))
                res = self.result(out, "a")
                self.assertEqual((res["status"], res["reason"]), ("BLOCKED", expected))
        # A refusal from the helper that arrives wrapped keeps its text too.
        out = self.run_flow(args(task("a")), {"dispatch:a:r0": [{"exit_code": 1, "output": '"pre_dispatch_changes: src/b.txt"'}]})
        self.assertEqual(self.result(out, "a")["reason"], "the authority refused the dispatch: pre_dispatch_changes: src/b.txt")

    # A refusal the relay wrapped once or twice, and an empty `blocked` it wrapped once or twice. In the
    # answers that should go on only `blocked` is wrapped, so nothing else can stop the task.
    WRAPPED_REFUSALS = (json.dumps, lambda text: json.dumps(json.dumps(text)))
    WRAPPED_EMPTIES = ('""', json.dumps(json.dumps("")))

    def test_a_wrapped_refusal_at_review_open_blocks_with_its_reason_and_a_wrapped_empty_one_goes_on(self):
        reason = "review_state: the task has no recorded gate pass"
        for wrap in self.WRAPPED_REFUSALS:
            with self.subTest(blocked=wrap(reason)):
                refusal = {"exit_code": 1, "output": wrap(""), "tokens": {}, "blocked": wrap(reason)}
                out = self.run_flow(args(task("a")), {"review-open:a:r0": [refusal]})
                self.assertEqual(self.labels(out)[-1], "review-open:a:r0")
                res = self.result(out, "a")
                self.assertEqual((res["status"], res["reason"]), ("BLOCKED", reason))
        for empty in self.WRAPPED_EMPTIES:
            with self.subTest(blocked=empty):
                opened = {"exit_code": 0, "output": "issued", "tokens": {"conformance": "token-7"}, "blocked": empty}
                out = self.run_flow(args(task("a")), {"review-open:a:r0": [opened]})
                self.assertEqual(self.labels(out)[-3:], ["review:a:r0:conformance", "review-close:a:r0", "finish:a"])
                self.assertIn("The review_token must be exactly token-7.", self.prompt(out, "review:a:r0:conformance"))
                res = self.result(out, "a")
                self.assertEqual((res["status"], res["reason"]), ("PASS", ""))

    def test_a_wrapped_refusal_at_review_close_blocks_with_its_reason_and_a_wrapped_empty_one_goes_on(self):
        reason = "rework_budget: two rework rounds exhausted"
        for wrap in self.WRAPPED_REFUSALS:
            with self.subTest(blocked=wrap(reason)):
                refusal = {"exit_code": 1, "output": wrap(""), "verdict": wrap(""), "blocked": wrap(reason)}
                out = self.run_flow(args(task("a")), {"review-close:a:r0": [refusal]})
                self.assertEqual(self.labels(out)[-1], "review-close:a:r0")
                res = self.result(out, "a")
                self.assertEqual((res["status"], res["reason"]), ("BLOCKED", reason))
        for empty in self.WRAPPED_EMPTIES:
            with self.subTest(blocked=empty):
                closed = {"exit_code": 0, "output": "imported", "verdict": "PASS", "blocked": empty}
                out = self.run_flow(args(task("a")), {"review-close:a:r0": [closed]})
                self.assertEqual(self.labels(out)[-2:], ["review-close:a:r0", "finish:a"])
                res = self.result(out, "a")
                self.assertEqual((res["status"], res["reason"]), ("PASS", ""))

    def test_a_wrapped_refusal_at_finish_blocks_with_its_reason_and_a_wrapped_empty_one_goes_on(self):
        reason = "export_state: the staged tree differs from the reviewed tree"
        for lenses in (("conformance",), ()):
            for wrap in self.WRAPPED_REFUSALS:
                with self.subTest(lenses=lenses, blocked=wrap(reason)):
                    refusal = {"patch": wrap(""), "sha256": wrap(""), "files": [], "tree": wrap(""), "verify_clean_exit": 1,
                               "output": wrap(""), "blocked": wrap(reason)}
                    out = self.run_flow(args(task("a", lenses=lenses)), {"finish:a": [refusal]})
                    self.assertEqual(self.labels(out)[-1], "finish:a")
                    res = self.result(out, "a")
                    self.assertEqual((res["status"], res["reason"]),
                                     ("BLOCKED", f"the authority did not export the reviewed patch: {reason}"))
            for empty in self.WRAPPED_EMPTIES:
                with self.subTest(lenses=lenses, blocked=empty):
                    finished = {"patch": "/p/a.patch", "sha256": "s", "files": ["src/a.txt"], "tree": "tree-a",
                                "verify_clean_exit": 0, "output": "clean", "blocked": empty}
                    out = self.run_flow(args(task("a", lenses=lenses)), {"finish:a": [finished]})
                    res = self.result(out, "a")
                    self.assertEqual((res["status"], res["reason"]), ("PASS", ""))
                    self.assertEqual((res["patch"], res["files"]), ("/p/a.patch", ["src/a.txt"]))

    def test_a_wrapped_multi_line_tail_and_a_text_wrapped_twice_are_unwrapped(self):
        tail = 'FAILED test_words: expected "a b"\n\tgot "a"\nRan 3 tests'
        gate = {**red_gate(), "tail": json.dumps(tail).replace("\\n", "\n").replace("\\t", "\t"),
                "head": json.dumps(json.dumps("head-a")), "tree": json.dumps(json.dumps("t"))}
        escaped = {**red_gate(), "tail": json.dumps(tail), "head": '"head-a"'}
        for name, answer in (("raw line breaks", gate), ("escaped line breaks", escaped)):
            with self.subTest(form=name):
                self.assertEqual("\n" in answer["tail"], name == "raw line breaks")
                out = self.run_flow(args(task("a")), {"gate:a:L0r0": [answer]})
                rework = self.prompt(out, "rework:a:L0r1")
                self.assertIn(f"Gate output (the last lines of each failing command; full logs in /run/gates/x):\n{tail}\n\n", rework)
                self.assertNotIn("HEAD moved", rework)
                res = self.result(out, "a")
                self.assertEqual(res["history"][0]["defects"][0]["scenario"], tail)
                self.assertEqual(res["status"], "PASS")

    def test_a_refused_dispatch_blocks_before_any_implementer(self):
        out = self.run_flow(args(task("a")), {"dispatch:a:r0": [{"exit_code": 1, "output": "pre_dispatch_changes"}]})
        self.assertEqual(self.labels(out), ["prepare:a", "dispatch:a:r0"])
        self.assertIn("pre_dispatch_changes", self.result(out, "a")["reason"])

    def test_failed_preparation_blocks_and_skips_dependents(self):
        out = self.run_flow(args(task("a"), task("b", deps=["a"])), {"prepare:a": [{"exit_code": 1, "output": "task_exists"}]})
        self.assertEqual(self.result(out, "a")["status"], "BLOCKED")
        self.assertEqual(self.result(out, "b")["status"], "SKIPPED")
        self.assertNotIn("prepare:b", self.labels(out))

    def test_a_dependent_is_prepared_only_after_its_dependency_passed(self):
        out = self.run_flow(args(task("a"), task("b", deps=["a"])))
        labels = self.labels(out)
        self.assertLess(labels.index("finish:a"), labels.index("prepare:b"))
        self.assertEqual(self.result(out, "b")["status"], "PASS")

    def test_the_round_bound_stops_a_runaway_loop(self):
        gates = {f"gate:a:L0r{i}": [red_gate()] for i in range(3)}
        out = self.run_flow(args(task("a"), rounds=1), gates)
        res = self.result(out, "a")
        self.assertEqual(res["status"], "BLOCKED")
        self.assertIn("bound of 1 rework rounds", res["reason"])
        self.assertEqual(len(res["history"]), 2)

    def test_the_token_reaches_reviewers_without_format_overrides(self):
        flow = args(task("a"))
        del flow["formats"]
        out = self.run_flow(flow)
        prompt = self.prompt(out, "review:a:r0:conformance")
        self.assertIn("review_token must be exactly token-a-conformance", prompt)
        self.assertIn("dispatch_id must be exactly dispatch-a-r0", self.prompt(out, "impl:a:L0"))

    def test_an_implementer_without_result_is_collected_and_reworked(self):
        out = self.run_flow(args(task("a")), {"impl:a:L0": [None], "collect:a:r0": [{"exit_code": 1, "output": "journal_result_missing", "accepted": False}]})
        prompt = self.prompt(out, "rework:a:L0r1")
        self.assertIn("the previous attempt returned no report", prompt)
        self.assertIn("journal_result_missing", prompt)
        self.assertEqual(self.result(out, "a")["status"], "PASS")

    def test_a_quote_in_a_gate_failure_is_quoted_for_the_shell(self):
        gate = red_gate()
        gate["results"][0]["command"] = "it's check"
        out = self.run_flow(args(task("a")), {"gate:a:L0r0": [gate]})
        self.assertIn("--key '(gate) it'\\''s check|build'", self.prompt(out, "return:a:r0"))

    def test_a_moved_head_under_an_authority_is_a_defect(self):
        gate = {**red_gate(), "exit_code": 0, "head": "someone-committed"}
        out = self.run_flow(args(task("a")), {"gate:a:L0r0": [gate]})
        self.assertIn("reset --soft head-a", self.prompt(out, "rework:a:L0r1"))

    def test_a_preparation_without_a_worktree_blocks(self):
        out = self.run_flow(args(task("a")), {"prepare:a": [{"exit_code": 0, "output": "ok"}]})
        self.assertEqual(self.result(out, "a")["status"], "BLOCKED")
        self.assertEqual(self.labels(out), ["prepare:a"])

    def test_a_missing_reviewer_blocks_without_closing(self):
        out = self.run_flow(args(task("a")), {"review:a:r0:conformance": [None]})
        self.assertEqual(self.result(out, "a")["status"], "BLOCKED")
        self.assertNotIn("review-close:a:r0", self.labels(out))

    def test_export_with_another_tree_blocks(self):
        finish = {"patch": "/p", "sha256": "s", "files": [], "tree": "other", "verify_clean_exit": 0, "output": ""}
        out = self.run_flow(args(task("a")), {"finish:a": [finish]})
        self.assertEqual(self.result(out, "a")["status"], "BLOCKED")

    def resumed_prepare(self, tid="a", **extra):
        return {"exit_code": 0, "output": "prepared", "worktree": f"/wt/gov-{tid}", "branch": f"gov/{tid}",
                "head": f"head-{tid}", "spec_sha256": f"spec-{tid}", **extra}

    def test_a_task_resumed_at_the_gate_skips_dispatch_and_implementer(self):
        out = self.run_flow(args(task("a")), {"prepare:a": [self.resumed_prepare(resume_at="gate")]})
        labels = self.labels(out)
        self.assertEqual(labels, [
            "prepare:a", "gate:a:L0r0", "review-open:a:r0", "review:a:r0:conformance", "review-close:a:r0", "finish:a"])
        self.assertFalse(any(label.startswith(("dispatch:", "impl:", "rework:", "collect:")) for label in labels))
        self.assertIn("gate --task 'a' --label 'task-a-r0'", self.prompt(out, "gate:a:L0r0"))
        self.assertIn("'/wt/gov-a'", self.prompt(out, "review:a:r0:conformance"))
        res = self.result(out, "a")
        self.assertEqual((res["status"], res["rounds"]), ("PASS", 0))

    def test_reviewers_of_a_resumed_task_are_told_it_resumed_and_its_pass_has_no_open_items(self):
        out = self.run_flow(args(task("a")), {"prepare:a": [self.resumed_prepare(resume_at="gate")]})
        prompt = self.prompt(out, "review:a:r0:conformance")
        self.assertIn("resumed at the gate: the authority holds this attempt's report; verify the staged diff itself", prompt)
        self.assertNotIn("returned no report", prompt)
        res = self.result(out, "a")
        self.assertEqual(res["status"], "PASS")
        self.assertEqual(res["open"], {"not_done": [], "questions": []})

    def test_the_rework_of_a_resumed_task_is_told_it_resumed(self):
        out = self.run_flow(args(task("a")), {"prepare:a": [self.resumed_prepare(resume_at="gate")],
                                              "gate:a:L0r0": [red_gate()]})
        prompt = self.prompt(out, "rework:a:L0r1")
        self.assertIn("resumed at the gate", prompt)
        self.assertNotIn("returned no report", prompt)

    def test_a_governed_pass_carries_the_implementers_open_items(self):
        report = {"files_changed": [], "gate": [], "tests": [], "not_done": ["x"], "questions": ["q?"]}
        res = self.result(self.run_flow(args(task("a")), {"impl:a:L0": [report]}), "a")
        self.assertEqual(res["status"], "PASS")
        self.assertEqual(res["open"], {"not_done": ["x"], "questions": ["q?"]})

    def test_a_resumed_task_with_a_red_gate_is_reworked_through_a_dispatch(self):
        out = self.run_flow(args(task("a")), {"prepare:a": [self.resumed_prepare(resume_at="gate")],
                                              "gate:a:L0r0": [red_gate()]})
        labels = self.labels(out)
        self.assertEqual(labels[:6], ["prepare:a", "gate:a:L0r0", "return:a:r0", "dispatch:a:r1", "rework:a:L0r1", "collect:a:r1"])
        self.assertNotIn("impl:a:L0", labels)
        self.assertIn("dispatch_id must be exactly dispatch-a-r1", self.prompt(out, "rework:a:L0r1"))
        self.assertEqual(self.result(out, "a")["status"], "PASS")

    def test_a_preparation_without_resume_at_dispatches_as_before(self):
        for prep in (self.resumed_prepare(), self.resumed_prepare(resume_at=None)):
            out = self.run_flow(args(task("a")), {"prepare:a": [prep]})
            self.assertEqual(self.labels(out), [
                "prepare:a", "dispatch:a:r0", "impl:a:L0", "collect:a:r0", "gate:a:L0r0",
                "review-open:a:r0", "review:a:r0:conformance", "review-close:a:r0", "finish:a"])
            self.assertEqual(self.result(out, "a")["status"], "PASS")

    def test_an_unknown_resume_point_blocks(self):
        for point in ("review", "", "GATE", 0, False):
            with self.subTest(resume_at=point):
                out = self.run_flow(args(task("a")), {"prepare:a": [self.resumed_prepare(resume_at=point)]})
                self.assertEqual(self.labels(out), ["prepare:a"])
                res = self.result(out, "a")
                self.assertEqual(res["status"], "BLOCKED")
                self.assertIn("resume", res["reason"])

    def test_integration_review_runs_after_tasks_with_tokens(self):
        target = {"worktree": "/wt/integration", "base_sha": "abc", "acceptance": "all requirements", "requirements": ["R1: oracle"],
                  "gate": ["make test"], "brief": "/runroot/plan.json", "lenses": [{"key": "conformance"}, {"key": "adversary"}]}
        out = self.run_flow(args(integration=target), {"review:integration:adversary": [fail(defect())]})
        self.assertEqual(self.labels(out), ["review-open:integration", "review:integration:conformance",
                                            "review:integration:adversary", "review-close:integration"])
        self.assertIn("--integration --lens 'conformance' --lens 'adversary'", self.prompt(out, "review-open:integration"))
        prompt = self.prompt(out, "review:integration:conformance")
        self.assertIn("git -C '/wt/integration' diff abc", prompt)
        self.assertIn("R1: oracle", prompt)
        self.assertIn("review_token must be exactly token-integration-conformance", prompt)
        self.assertEqual(out["result"]["integration"]["status"], "FAIL")
        self.assertEqual(out["result"]["tasks"], [])

    def test_integration_without_an_authority_refuses_to_start(self):
        flow = args(integration={"worktree": "/w", "base_sha": "a", "acceptance": "x", "lenses": [{"key": "conformance"}]})
        del flow["authority"]
        flow["scripts"] = {"task": "/t.py", "python": "python3"}
        out = self.run_flow(flow, expect_error=True)
        self.assertIn("args.integration needs args.authority", out["error"])

    def test_an_authority_without_a_helper_refuses_to_start(self):
        flow = args(task("a"))
        flow["authority"] = {"name": "delivery", "helper": []}
        out = self.run_flow(flow, expect_error=True)
        self.assertIn("helper", out["error"])


if __name__ == "__main__":
    unittest.main()
