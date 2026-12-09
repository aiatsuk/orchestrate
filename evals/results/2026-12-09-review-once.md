# 2026-12-09: the gate decides each task, one review checks the whole change

A decision by the owner on 2026-12-08, from a usage review and a set of prompting rules: check the
final result once instead of reviewing every step, and pass an explicit effort to every helper.
This file records the evidence it rests on and what 0.11.0 changes.

## Evidence

- `2026-11-10-tier-efforts.md`: twelve replay cells, each implementer followed by a fixed reviewer
  (opus at `high`). All twelve passed at round zero; the reviewer found no defect the gate had not
  already ruled out. Reviews were $7.23 of the $26.93 total (27%).
- `2026-10-24-effort-per-tier.md`: of the per-task reviews there, one FAIL (a test outside the
  spec's list), a scope question that a review of the integrated diff sees as well.
- `routing.md`, "What held across both runs", and `2026-09-27-execution-as-code.md`: the integrated
  review found cross-task problems that every per-task review had passed, so the review of the
  whole change is the one that cannot be dropped.
- Usage, 30 days to 2026-12-08: of $3,149, 60% ran at `xhigh`, much of it helpers that inherited
  the session's level because no effort was passed. In one session 82 `orchestrate-implementer`
  spawns carried a model and none an effort.

## What changes in 0.11.0

- A task without a risky tag passes on its green, clean gate; there is no per-task conformance
  review and no tie-break reviewer.
- A task with a risky tag (`async`, `concurrency`, `security`, `migration`, `data`) keeps one
  adversary reviewer: those failure modes rarely show in a test.
- One review of the integrated diff, tier 3 at its review effort, for every delegated run, also a
  single-task one. Its defects become fix tasks through the same loop.
- Every spawn passes an effort. An adversary with no named effort reviews at the review effort of
  the tier that runs its model (sonnet: `xhigh`), which closes hypothesis 11 in `routing.md`.
  The role files carry an `effort` default as a backstop.
- On Codex a risky tier 2 task used to get two reviewers (conformance on `gpt-6-astra` at low and
  the adversary on `gpt-5.6-sol` at xhigh). It now gets one adversary on `gpt-6-astra` at low,
  because the adversary moves off the implementer's model. This is a real Codex routing change;
  watch whether `gpt-6-astra` at low still finds the risky-tag defects.

## Known gap, unchanged from 0.10.0

- Lenses are worked out once, from a task's starting tier. A risky tier 1 task that escalates to
  sonnet keeps its sonnet adversary, so the same model reviews its own code.

## What is not measured yet

- No cell has compared a run with per-task reviews against one without them on the same specs. The
  saving is estimated from the reviewer share above, not measured. Watch the final review's defect
  count and the fix-task rounds in the next runs; if the final review starts finding defects a
  per-task review would have caught earlier and cheaper, revisit.
