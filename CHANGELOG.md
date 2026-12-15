# Changelog

All notable changes to the skill. The format follows Keep a Changelog; versions follow semantic versioning.

## [0.13.3] - 2026-12-15

The skill's opening now agrees with its delegation gate, and three more relay cases are tested.

### Fixed
- The opening of `SKILL.md` said the orchestrator never implements anything itself, while the
  delegation gate a few lines down tells it to make the change directly on the root-only and root
  plus review paths. A model that follows the opening closely could delegate a one-line edit or
  refuse a root path. The opening now says the no-implementing rule holds unless the gate picks a
  root path. The gate itself is unchanged.

### Added
- Tests for a relay that wraps the `blocked` text in quote marks at the review-open, review-close
  and finish steps under an authority: a real refusal, wrapped once or twice, still stops the task
  and is shown without the added quote marks, and an empty `blocked`, wrapped once or twice, lets
  the task go on. The loop itself is unchanged apart from its version.

## [0.13.2] - 2026-12-15

A relay that returns every text with its quote marks no longer sends a correct task to rework.

### Fixed
- A live run through the 0.13.1 loop showed the other half of the relay problem: in three of five
  gate answers the relay returned every top-level text as its JSON token, so an empty text came back
  as two quote marks and the commit hash and staged tree came back with a quote mark at each end.
  0.13.1 emptied the quote-only texts, but the hash kept its quote marks, so the loop reported that
  HEAD had moved from the starting commit to the same commit in quote marks, sent a correct task to
  rework, got the same answer again and blocked it. Two of three good tasks stopped this way.
- The loop now also reads a text of a relayed answer that is the JSON literal of a text as the text
  it encodes, at every depth and again for a text wrapped twice; line breaks written as real
  characters inside the quote marks count as escaped ones. A HEAD that really moved is still a
  defect, and a wrapped `blocked` reason still blocks, now with the text inside the quote marks.
  Every other text is kept as it is, including `"a" and "b"`, an unterminated quote and texts such
  as `42` or `{"a": 1}`. Implementer reports and reviewer verdicts are read as before
  (`references/authority.md`).

## [0.13.1] - 2026-12-15

A relay that wraps an empty text in quote marks no longer stops a task.

### Fixed
- The cheap relay agents that run the loop's mechanical steps are told to pass on the JSON a
  command prints unchanged. In a live run one did not: the command printed eight empty text fields
  (`"blocked": ""` among them) and the relay returned each as a text of two quote marks. The loop
  took that `blocked` as a reason, so the task ended BLOCKED with the reason `""` before its gate
  ran, and the gate had to be run by hand in a second launch. The loop now reads any text field of
  a relayed answer that holds only quote marks and whitespace as empty, at every depth of the
  answer, so such a task goes on to its gate as if the relay had copied the output correctly. Real
  text is kept as it is, including a reason that starts, ends or is wrapped in quote marks.
  Implementer reports and reviewer verdicts are not relayed and are read as before
  (`references/authority.md`).

## [0.13.0] - 2026-12-14

A passed task now brings back what its implementer left undone or asked, and the prompts after a
red gate or a resume say what they actually hold.

### Added
- Every PASS in the execute result carries `open: {not_done, questions}` from the last
  implementer report (empty lists after a resume at the gate, where the authority holds the report,
  so empty there means "not known here"). A green gate does not answer these,
  so the completion gate in SKILL.md now lists them with the findings to integrate, answer or
  follow up.

### Changed
- The top rung's spawn message on Claude Code ends with a finishing-work block, so it does not
  stop at `medium` effort while work the spec asks for remains (`references/harness-claude.md`).
- The rework prompt says the gate output is the last lines of each failing command and, when the
  gate gives an attempt directory, names it as the place of the full logs; a build defect points
  at that output instead of repeating it.

### Fixed
- A task resumed at the gate no longer tells its reviewers and its rework implementer that the
  attempt returned no report; they are told the task resumed at the gate and that the authority
  holds the report (`references/authority.md`).
- The skill text no longer names `evals/` and `examples/` paths as if they sat next to it: only
  `skill/` is installed, so the usage scripts are named as files of the orchestrate repository and
  the plan example points at the docstring of `scripts/plan.py`.
- The `AGENTS.md` block that `install.sh --repo` writes now tells the model to suggest
  `/orchestrate` (the skill starts only when the user invokes it) and describes the current
  protocol: a gate decides each task, risky tasks get an adversary review, and the integrated diff
  is reviewed once. Repositories that already carry the block keep the old text until it is removed
  and `install.sh --repo` runs again.

## [0.12.0] - 2026-12-10

A risky task's adversary is chosen again for every tier it escalates to.

### Fixed
- `plan.py workflow-args` gives every chain step its own `lenses`, worked out for that step's tier
  and a reviewer tier not below it; the loop reviews each step with that step's lenses and falls
  back to the task's `lenses` when a step names none. A risky tier 2 task that escalates to opus is
  now reviewed by the sonnet adversary instead of the opus one chosen at tier 2, so no tier is
  reviewed by its own implementer's model. The task's `lenses` stay the first step's, and the
  authority contract is unchanged (one step, the task's `lenses`).

## [0.11.0] - 2026-12-09

Each task is decided by its gate, the whole change gets one review, and every agent names its effort.

### Changed
- Review once, at the end. A task without a risky tag passes on its green, clean gate; the
  per-task conformance review and the tie-break reviewer are gone. A risky task keeps one
  adversary reviewer. Every delegated run, single-task runs included, ends with one review of the
  integrated diff at tier 3 and its review effort (`final_review` in the loop's args); its defects
  become fix tasks through the same loop. Evidence: `evals/results/2026-12-09-review-once.md`.
- Every spawn passes an effort. `SKILL.md` and `references/harness-claude.md` tell Claude Code to
  pass `effort` with `model` on every `Agent` call, explorers and the final review included. The
  adversary, which named no effort, reviews at the review effort of the tier that runs its model
  (sonnet: `xhigh`). The Claude Code role files name a default effort as a backstop: implementer
  `medium`, reviewer `high`, explorer `medium`.
- Under an external authority a task may have no lenses; the authority's `finish` then decides
  whether its gate verifies it (`references/authority.md`).
- `plan.py render` shows each task's check (gate, or gate plus adversary) and a cost line with the
  one final review instead of per-tier reviewer counts. `evals/score.py` asks for a review only on
  risky tasks, and for the final review of the run in `<run dir>/final-review.md`, which
  `SKILL.md` now names. On Codex a risky tier 2 task gets one adversary instead of two reviewers.
- The reviewer brief covers both the adversary review and the final review, with cross-task checks.

### Removed
- The `confirm` schema and the tie-break step.

## [0.10.0] - 2026-11-10

The orchestrator follows the session's model, and the rung above tier 3 has a name.

### Changed
- Routing: implementers run one level lower, reviewers stay where they were. Tier 2 sonnet
  implements at `high` and reviews at `xhigh`; tier 3 opus implements at `medium` and reviews at
  `high`. Evidence: `evals/results/2026-11-10-tier-efforts.md` (twelve replay cells, all passed at
  round zero; tier 3 at `medium` cost about a quarter less than the same-day control at `high`).
- The skill's frontmatter says `model: inherit` (effort `high` stays). A frontmatter pin lasts one
  turn while a run spans many, so the 0.9.0 pin to opus covered only the planning turn; on a
  session that runs a higher model it moved that turn down a tier and re-wrote the prompt cache on
  each switch. Start a run in a fresh session on the model that should lead it: fable for a run
  that leads many agents or a major migration, opus otherwise. A session below the tier 3 model
  is refused before planning.
- A task that failed at tier 3 goes once to the top rung, fable at `medium`, instead of to "the
  orchestrator tier", which on an opus session repeated tier 3. By decision from the published
  model guide (the next model up at a lower effort); not yet measured here.
- `references/harness-claude.md`: how to pick the session model, why not to switch during a run,
  how to keep exploration on a small model, and what an unset effort means off the session's model.

### Fixed
- `run_workflow.js` reads the process table with a 64 MiB buffer. On a machine with a few thousand
  processes the listing passed the 1 MiB default, the read failed silently, and a live leftover
  process group was listed as "members unknown" instead of with its processes.

### Added
- `routing.json`: an optional `review_effort` per tier, the level that tier reviews at;
  `plan.py` uses it for the conformance lens, the tie-break and an adversary moved to that tier.
  A tier without it reviews at its own effort, as before.
- `evals/results/2026-11-10-model-guide.md`: the published guide, the harness documentation and
  local usage data checked against the routing table, with the cells to measure next.
- Hypotheses 7 to 11 in `references/routing.md`: the top rung, the next model up at a lower effort
  for tier 2 (measured and rejected), rework one level up, a tier 2 reviewer at the corrected price,
  and a named effort for the adversary.

## [0.9.0] - 2026-10-24

Fewer delegated runs for small work, and checks that make tier 1 safe to use.

### Added
- Delegation gate: a **root plus review** path for one change in one module with no independent
  parts and no risky tag: implement directly, run the gate, then one read-only reviewer one tier
  above the work, with no plan and no workflow. The delegated path now names its triggers
  concretely (independent parts, several modules, exploration first, a risky tag, a user request).
- `plan.py check` warns, on stderr and in its JSON `warnings`, about a one-task plan without a
  risky tag; the plan then has to say why it is delegated.
- `plan.py check` refuses a tier 1 task with a risky tag (async, concurrency, security, migration,
  data) and a tier 1 task with `reviewer_tier` 1; with `--check-files` it also refuses a tier 1
  spec without a filled-in `Copy patterns from:` line (the template placeholder does not count).

### Changed
- Routing: the Claude Code tiers name an effort instead of inheriting the session's: tier 1 haiku
  `medium`, tier 2 sonnet `xhigh`, tier 3 opus `high`. Evidence:
  `evals/results/2026-10-24-effort-per-tier.md`.
- The skill's frontmatter names `model: opus` and `effort: high` for the orchestrator turn, and the
  orchestrator row of the tier tables names opus, the top tier.

## [0.8.0] - 2026-10-04

A protocol addition for external authorities: a task that already reported can resume at the gate.

### Added
- `resume_at: "gate"` in the authority's prepare result: the loop skips the dispatch, implementer
  and collect steps of the task's first round and continues with the gate, review, rework and
  finish steps as usual. Without the field (or with null) nothing changes; any other value,
  the empty string included, blocks the task.
  Contract in `references/authority.md`.

## [0.7.1] - 2026-10-01

Wording fixes from a prompt audit; no behaviour change in the scripts.

### Changed
- `SKILL.md`: the delegation rule forbids describing or simulating delegation in place of a spawn,
  without forbidding reasoning about it.
- `SKILL.md`: planning step 4 spawns explorers only for task areas that need more than the targeted
  reads of step 2, instead of one per area in every run.
- `references/routing.md`: the numbered hypotheses list gets back its missing heading,
  "Hypotheses to confirm before promoting into the table".

## [0.7.0] - 2026-09-28

One execution loop for both harnesses of this family: Delivery Harness drops its own dispatch and
review scripts and runs `orchestrate-execute` under its authority.

### Added
- `args.authority`: every mechanical step (prepare, dispatch, collect, gate, rework, review-open,
  review-close, finish) becomes a subcommand of the authority's helper, run by a relay agent; any
  step can block the task with the authority's reason. The authority decides rework budgets and
  convergence, so the loop neither escalates nor tie-breaks under it. Contract in
  `references/authority.md`.
- `args.integration`: an independent review of the integrated diff under authority tokens.
- A security review lens; `formats` to supply the authority's report, verdict and brief texts.

### Changed
- A step or lens without a model inherits the host's configured model instead of passing null.
- Missing role data no longer breaks prompt building.
- `scripts/run_workflow.js` refuses authority arguments: it writes no host journal to read
  identity from.

## [0.6.0] - 2026-09-27

The execution loop (implement, gate, review, rework, escalate, export) runs as code instead of from
the orchestrator's memory. Evidence: `evals/results/2026-09-27-execution-as-code.md`.

### Added
- `workflows/orchestrate-execute.js`: phases 2 to 4 as a Claude Code workflow script, launched with
  the `Workflow` tool; every agent returns JSON checked against `schemas/`, the round limit and the
  escalation are code, and the export refuses a staged tree that changed after the gate.
- `scripts/run_workflow.js`: runs the same script on Codex, one `codex exec` per agent with a strict
  output schema, a journal for resume, and the gate, scaffold and export steps as local commands.
- `scripts/plan.py`: `plan.json` checks (literal scopes, cycles, unknown dependencies, overlapping
  scopes that are not serialized), the rendered plan table, the workflow arguments (worktrees,
  transitive scaffolding order, tier chain, review lenses), `verify-result` against the files, and
  the final report table.
- `scripts/task.py`: `gate`, `scaffold` and `finish`, each one mechanical step that prints JSON;
  `integrate.sh scaffold` applies dependency patches all or nothing and commits them as scaffolding.
- `routing.json`: the routing table in machine-readable form, plus the adversary and utility models
  and the adversary failure scenarios. `schemas/`: report, verdict, gate, finish, scaffold, confirm.
- An adversary review lens on another model for tasks tagged `async`, `concurrency`, `security`,
  `migration` or `data`, with a tie-break reviewer when the lenses disagree.
- Early escalation when a rework makes no progress (no fewer defects, all of them seen before; for a
  red gate the same failing output) or introduces a regression. Reports carry, per test, the change
  that makes it fail.
- Triage of gate results: `task.py gate` lists unstaged, untracked and out-of-scope staged paths and
  records them in `state.json`; changes outside the scope that the gate or build left behind stop the
  task with an environment reason instead of charging the implementer, and the baseline gate must
  leave none.
- Reruns: `plan.py workflow-args --only <id> --previous execute-result.json` carries passed
  dependencies over; scaffolding is idempotent; implementer prompts carry the spec's sha256, so a
  resume after a spec edit reruns that task; the Codex runtime never replays gate, scaffold or
  export steps, bounds every `codex exec` by a total and an idle timeout, refuses to start on a
  changed spec or on live process groups left by an earlier run, and stops every child group on
  SIGINT, SIGTERM and SIGHUP. Scaffolding on changed dependency patches is refused, not stacked.
- `plan.py verify-result` also binds the gate to the exported tree and to the task's own attempt
  directory; `plan.py check` refuses shared, nested or in-repository worktrees and multi-line gates.
- `evals/claude_usage.py`: per-agent, per-model and total tokens from Claude Code transcripts.
- `install.sh` copies the workflow scripts into `~/.claude/workflows/` (and `<repo>/.claude/workflows/`
  with `--repo`), so the loop is also a saved `/orchestrate-execute` command; uninstall removes only
  its own copies. The script refuses args that are not the `plan.py workflow-args` object, and args
  from another skill version, so a stale saved copy fails at once.
- Harness notes from end-to-end runs: on Claude Code launch the saved workflow by name (works when the
  skill directory is not readable from the session) and take the result from the task output file;
  on Codex close stdin for `codex exec`, and start the runner outside the Codex sandbox (a headless
  run splits into an orchestrator session, the runner, and a continuing session).
- `evals/score.py` scores `plan.json` runs and their execute result.

### Changed
- `SKILL.md` phases 1 to 5 use `plan.json`, the loop and `verify-result`; the manual loop is a
  fallback for hosts without a workflow runtime. The roles return structured output when asked.
- `task.py finish` fails on an empty staged diff.

## [0.5.0] - 2026-09-13

Second reliability release after the external review of 0.4.1. Each item has a regression test.
The gate's run-directory layout changed, hence the minor bump before 1.0.

### Fixed
- `gate.py`: commands ran under a plain shell, so a failure inside a pipeline (`false | cat`, a test piped through `tee`) counted as success; commands now run under `bash -o pipefail`.
- `gate.py`: log overwrite protection only worked after a completed attempt; an interrupted attempt or two concurrent runs with one label overwrote logs. Each run now reserves an attempt directory atomically (`<label>/`, `<label>-r2/`, ...) with `<n>.log` and `result.json` inside.
- `gate.py delta`: ESLint stylish output puts the file on its own line, so the same issue in a second file, or twice, was not new; issues are now keyed by file and text and counted.
- `integrate.sh verify-clean --scope`: a rename from outside the scope into it passed; the check now sees the old path of a rename.
- `integrate.sh apply`: adoption could overwrite an untracked or ignored file present in the integration worktree; it now refuses and leaves the worktree unchanged.
- `install.sh --uninstall`: a symlink whose target merely started with the skill path counted as ours; ownership is now an exact path or a path inside it.
- CI: the signal test used a nested shell that reports 143 on Linux; the gate is now killed directly.

### Changed
- Documentation no longer calls the Claude Code reviewer read-only: the role lacks Edit and Write but keeps Bash; `verify-clean` after a review is the mechanical check. Codex roles remain sandbox-enforced.

## [0.4.1] - 2026-09-13

### Changed
- Results of the 2026-09-13 two-harness evaluation completed with the addendum on the profile coalescing fix round, recorded as the evidence for the routing hypotheses in `references/routing.md`; no protocol or script change since 0.4.0.

## [0.4.0] - 2026-09-13

Reliability release after an external review of 0.2.0. Every item below has a regression test in
`tests/test_reliability.py` that reproduced the defect first.

### Fixed
- `gate.py`: a command killed by a signal (negative return code) was reported as success; any non-zero code now fails, and the outcome names the signal.
- `gate.py`: re-running a label overwrote earlier logs; repeated labels get `-r2`, `-r3` suffixes.
- `gate.py delta`: ESLint-style `line:col  warning` lines were invisible to the default issue pattern.
- `integrate.sh apply`: patches were checked one by one against the base, so a patch that depended on an earlier one was rejected, and a conflict mid-sequence left the integration worktree half applied with conflict markers. Patches now apply in order on a temporary worktree and the result is adopted whole or not at all; only the patches' files are staged.
- `prepare_worktrees.sh`: the dependency log was written inside the worktree where `git add -A` would stage it; it goes to `--log-dir` (default: next to the worktree).
- `install.sh --uninstall` removed any symlink at the target path; it now removes only links that point into this repository.

### Added
- `integrate.sh verify-clean <worktree> <patch> [--scope <pathspec>...]`: the check before a worktree is removed (staged diff equals the patch byte for byte, nothing unstaged or untracked, staged paths inside the scope). `same-tree` is kept for integration-versus-replay comparison only.
- Reviewer brief: refactors that move async coordination must be checked with same-turn event pairs against fakes that complete synchronously.
- README section on what the scripts enforce and what only the prompt enforces; least-privilege `--add-dir` guidance for Codex.
- Routing evidence: the 2026-09-13 two-harness run in `evals/results/` and `references/routing.md`.

## [0.3.1] - 2026-09-13

### Fixed
- Codex ignores symlinked custom-agent files; `install.sh` now copies the Codex roles and links only the Claude ones. The Codex spawn parameter for a role is `agent_type`.
- The delegation gate distinguishes a rejected role name (spawn again without the role, instructions inlined) from an unavailable spawn tool (report and stop). Found when an eval run stopped at Phase 0.
- Codex run directory moved to `~/.local/share/orchestrate/runs/`; `~/.agents` is sandbox-protected like `~/.codex`.
- `prepare_worktrees.sh` flattens a prefix containing `/` into the directory name (`feature/run` gives `feature-run-<slug>` on branch `feature/run/<slug>`).

## [0.3.0] - 2026-09-13

### Added
- Named roles for both harnesses: `orchestrate-explorer` (read-only, tier 1), `orchestrate-implementer` (workspace-write), `orchestrate-reviewer` (read-only, tier 3), with `install.sh` linking them into `~/.claude/agents` and `~/.codex/agents`.
- `evals/codex_usage.py`: attribution of one Codex run from the rollout logs, per thread and model, with cache hit rate and the rate-limit window delta labelled by window length.
- Delegation gate (root-only versus delegated, real spawns only) and a completion gate before the final report.
- Explorer phase: task areas are mapped by read-only tier-1 agents before specs are written, keeping the orchestrator context small.
- Orchestration-overhead protocol in `evals/README.md` with the 2026-09-12 reference point.
- `install.sh --repo <path> [--force]`: project-scope install that appends an orchestration block to `AGENTS.md` once.
- `skill/codex/config.example.toml` with the `[agents]` keys the skill relies on; `service_tier` noted as an option.

### Changed
- Codex orchestrator effort from `xhigh` to `high`; the 2026-09-12 measurement at `xhigh` stays as the baseline.

## [0.2.0] - 2026-09-12

### Changed
- Codex tier 1 (`gpt-5.6-luna`) and tier 2 (`gpt-5.6-sol`) run at `xhigh` reasoning effort. The 2026-09-12 measurements were taken at `medium` and remain in `skill/references/routing.md` as the baseline.

### Added
- Versioning: `metadata.version` in the skill frontmatter, the `VERSION` file, this changelog, a consistency test, and `make tag`.
- The final report of a run states the skill version.

## [0.1.0] - 2026-09-12

### Added
- The unified skill for Claude Code and Codex with references, scripts, evals, examples, tests, installer and CI.
