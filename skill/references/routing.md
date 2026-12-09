# Routing: measured results and open hypotheses

Two runs on the same repository, a Flutter mobile application with a canon-alignment backlog,
on 2026-09-12. Same protocol, two harnesses, comparable task archetypes, one data point per cell.
Task archetypes are defined in `evals/tasks/`.

## Claude Code run (5 tasks, 4 implementers + 5 reviewers + 1 final review)

| Archetype | Implementer | Reviewer | Rework | Outcome | Tokens impl / review |
|-----------|-------------|----------|--------|---------|----------------------|
| T1 mechanical unit test (43-line class) | haiku | sonnet | 0 | pass | 61k / 63k |
| T2 structural move (12 files, 10 imports) | opus | opus | 0 | pass, fewest tool calls | 82k / 45k |
| T3 multi-file behaviour-preserving refactor (4 files) | sonnet | sonnet | 0 | pass, found a non-code site itself | 90k / 78k |
| T4 async test (stream subscription, skip, dispose) | sonnet | sonnet | 1 | non-discriminating assertion, fixed | 184k / 89k |
| T5 dependent docs sync (9 files) | sonnet | sonnet | 2 | both rounds caused by the orchestrator | 147k / 86k |
| integrated review | | opus | | pass, found two cross-task issues | 97k |

Totals: haiku 61k, sonnet 737k, opus 224k. Three of four rework rounds were orchestrator errors
(a grep gate scoped too widely; a dependent worktree scaffolded on one predecessor instead of all).

## Codex run (6 tasks, 6 implementers + 6 reviewers + 1 final review, 54 minutes)

Tiers: Luna = gpt-5.6-luna medium, Sol = gpt-5.6-sol medium, Astra = gpt-6-astra low,
orchestrator gpt-6-astra xhigh. Cost is the API-equivalent estimate from local logs.

| Archetype | Implementer | Reviewer | Rework | Outcome | Cost impl + review |
|-----------|-------------|----------|--------|---------|--------------------|
| T1 mechanical unit test (73-line class) | Luna | Sol | 1 | three gaps found by the reviewer, fixed | $0.07 + $0.9 |
| T4 async test (BLoC stream) | Sol | Astra | 0 | pass | $1-2 + $1 |
| T3 multi-file refactor + localization (15 files) | Sol | Astra | 0 | pass | $2 + $1 |
| T2 structural retirement (8 callers, class deleted) | Astra | Astra | 0 | pass | $4 + $1.6 |
| T5 dependent docs sync (7 files) | Sol | Astra | 1 | one wording fix | $0.5 + $1 |
| lint follow-up on the integrated tree | Luna | Sol | 0 | pass | $0.02 + $0.3 |
| integrated review | | Astra | | pass | $0.6 |

Totals: orchestrator $19.8 (117 requests), subagents about $16. Zero orchestrator-caused reworks;
the orchestrator compared analyzer issues against the baseline list, caught a new info-level issue,
and opened a task for it.

## What held across both runs

- Tier 1 works only with an exact reference file, a runnable check and a reviewer one tier up.
  haiku passed at round zero; Luna needed one round on a comparable task.
- Tier 3 was the best value on structural work and as a reviewer: zero rework, complete reports,
  and the only tier that found cross-task problems in the integrated diff.
- The spec moved cost more than the tier did. The discriminating-test criterion in the definition
  of done coincided with a round-zero pass on the async test in the second run.
- A resumed reviewer for round two cost 10k to 18k tokens against 60k to 80k for a fresh one.

## Configuration decisions after the runs

- 0.11.0: the gate decides each task; one review of the integrated diff, tier 3 at its review
  effort, checks the whole change; risky tasks keep one adversary reviewer, and the tie-break is
  gone. Every spawn carries an effort, the adversary at the review effort of the tier that runs its
  model. Evidence and what is still unmeasured: `evals/results/2026-12-09-review-once.md`.
- 0.10.0: the orchestrator runs on the session's model at `high` (frontmatter `model: inherit`).
  A skill's pin lasts one turn, so the 0.9.0 pin to opus covered only the planning turn, and on a
  fable session it moved that turn one tier down and re-wrote the conversation's cache on the way
  there and back. The rung above tier 3 is named: fable at `medium`, by the published guide's rule
  (the next model up at a lower effort). Evidence: `evals/results/2026-11-10-model-guide.md`.
- 0.10.0: implementers run one level lower and reviewers stay where they were: tier 2 sonnet at
  `high` (reviews at `xhigh`), tier 3 opus at `medium` (reviews at `high`); a tier's
  `review_effort` in `routing.json` names the review level. Measured by a per-task replay:
  `evals/results/2026-11-10-tier-efforts.md` (T2 at `medium` passed twice for about a quarter less
  than the same-day control at `high`; T4 at `high` passed three times; opus at `medium` on T4 cost
  twice sonnet at `high`; fable at `medium` passed T2 twice at 1.8 times opus at `medium`).

- 0.9.0: the Claude Code tiers name an effort: tier 1 haiku `medium`, tier 2 sonnet `xhigh`, tier 3
  opus `high` (reviews at a tier follow it). Measured by a per-task replay on the 2026-09-13 specs:
  `evals/results/2026-10-24-effort-per-tier.md` (T2 at high passed twice at about a third
  less cost than xhigh; T4 at high failed once in two; T1 passed at every level).

- 0.2.0: Codex tiers 1 and 2 moved from `medium` to `xhigh` reasoning effort by decision, not by
  measurement. The medium numbers above stay as the baseline; the next Codex run should record
  whether tier 1 still needs a rework round at xhigh and what it costs.

- 0.3.0: the Codex orchestrator moved from `xhigh` to `high` by decision. In the 2026-09-12 run the
  orchestrator thread was 49% of all tokens (15.2M of 31.3M, 96% cached) and $19.8 of $36; the
  reference setup this change follows runs its root at `medium`. Measure the rework count at `high`.

## 2026-09-13 run, skill 0.3.x, same brief on both harnesses

Full data: `evals/results/2026-09-13-skill-0.3.md`. Both cells passed all five tasks. Claude Code:
zero rework rounds, 50 minutes. Codex: two rounds (a coalescing regression in the structural
refactor, one misclassified colour literal), 56 minutes, 7 points of the 7-day window. An
independent cross-check found the same coalescing regression in the Claude implementation that its
opus review had passed; the Astra-low reviewer had caught it on Codex.

Confirmed: tier 1 at xhigh passes mechanical tests at round zero on both harnesses; the
discriminating-test criterion makes tier 2 pass async tests at round zero on both harnesses; the
orchestrator at `high` loses nothing observable against `xhigh`.

## Hypotheses to confirm before promoting into the table

1. Tier 3 as the default reviewer for tier 2 and 3 work; tier 2 reviewers only for tier 1 work. Two
   data points now favour it; and for refactors of async coordination the reviewer must exercise
   same-turn event pairs with synchronously completing fakes (added to the reviewer brief in 0.3.2).
2. Async and timer tests: tier 2 with the discriminating criterion, tier 3 without it.
3. An orchestrator at the top effort pays for itself on runs of five or more tasks by avoiding
   spec-caused rework; measure on a run of two or three tasks.
4. Explorers at tier 1 with `medium` or `low` effort instead of `xhigh`: on Codex the five explorers
   were 30% of all tokens; check whether spec quality holds at lower effort.
5. A second reviewer with an adversarial lens on another model for tasks tagged `async`,
   `concurrency`, `security`, `migration` or `data` (0.6.0 protocol default; evidence in
   `evals/results/2026-09-27-execution-as-code.md`). Measure on the T2 archetype whether it catches
   the same-turn coalescing class at round zero, and its cost per risky task.
6. Fresh agents for every rework round and re-review (the workflow runtime cannot resume an agent):
   measure the cost against the resumed-reviewer numbers above.
7. The top rung, fable at `medium`, passes a task that failed twice at tier 3, at a cost per task
   below a third tier 3 attempt plus its reviews. Measured so far only on a task tier 3 passes
   (two passes at $4.3); still open on a task tier 3 failed.
8. Rejected on 2026-11-10: opus at `medium` as tier 2. It passed the async-test archetype twice at
   twice the same-day cost of sonnet at `high`.
9. Rework one level up: a tier 2 rework at `xhigh` and a tier 3 rework at `high` (the loop reworks
   at the tier's own level today). The first-attempt half is in the table since 0.10.0; no cell has
   failed yet, so the rework half has no data. A defect only a reviewer finds also costs a review
   round, so count reviews in the price.
10. A tier 2 reviewer for tier 1 and 2 work at `high`: at the corrected price (sonnet's cache reads
    are half of opus's) it halves the largest cost of a run, if it still finds the defects the
    tier 3 reviewer found in the 2026-09-13 and 2026-10-24 cells.
11. Closed in 0.11.0: the adversary reviews at the review effort of the tier that runs its model
    (sonnet: `xhigh`), so its spawn always names a level. Whether a lower level finds the same
    defects is not measured.
12. Closed in 0.12.0: a risky task that escalates chooses its adversary again at every tier, so a
    tier 2 task that moves to opus is reviewed by sonnet, not by opus. Before, the lenses came from
    the starting tier only (the known gap in `evals/results/2026-12-09-review-once.md`).
