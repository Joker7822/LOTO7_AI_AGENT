# Workflow Permissions Inventory

_Generated from a full static audit of `.github/workflows/` on 2026-11-24; updated for the three-job-split migration and external integration retirement on 2026-11-25; strict OOS bootstrap, role council and bibliography split on 2026-11-26.
Counts are measured, not estimated: 57 workflows, 39 with
`contents: write`, 18 read-only. Every `contents: write` workflow was
checked for an actual `git push` — all 39 push their own research or
production outputs back to `main`, so none of them can be downgraded to
read-only without breaking their function. The risk to manage is
therefore **when** the write token is exposed, not whether it exists._

The 2026-12-16 R25 prospective workflow adds one split-job workflow (category A). Its verification job has only `contents: read`, and the append job receives `contents: write` only after verification and only on main outside PRs. It stages only new research freeze/grade records, rejects edits and deletions, checks the pre-draw deadline before pushing a freeze, and verifies remote ancestry. The historical audit counts above are the November snapshot, not a new full inventory measurement.

The 2026-12-17 four-axis research health monitor adds a read-only workflow. It has no dispatch or repository write permission and stores only diagnostic Actions artifacts.

2026-12-18: the existing quality recovery workflow remains the only dispatcher for the new bounded pair-context diagnostic retry, using its existing `actions: write` permission and main-only guards. The four-axis monitor independently audits the run and protected baseline using `actions: read`. No new workflow, write scope, or model authority is added.

## Classification

### A. Split jobs — least privilege already applied (17)

Top-level permission is `contents: read`; only the publish job, gated by
`needs:` on the verify job and an `if:` excluding `pull_request`, receives
`contents: write`. This is the target pattern for category B.

| Workflow | Triggers | Extra permissions |
|---|---|---|
| `advanced_online_v3.yml` | PR, push(main), schedule, manual | - |
| `autonomous_fulltext_paper_lab.yml` | PR, push(main), schedule, manual | - |
| `dashboard_ops_snapshot.yml` | PR, push(main), schedule, manual | - |
| `disjoint_future_oos.yml` | PR, push(main), schedule, manual | - |
| `independent_loto7_result.yml` | PR, push(main), schedule, manual | - |
| `online_learning_boost_v2.yml` | PR, push(main), schedule, manual | - |
| `open_ended_evolution.yml` | PR, push(main), schedule, manual | - |
| `pair_context_v2.yml` | PR, push(main), schedule, manual | - |
| `recursive_self_evolution.yml` | PR, push(main), schedule, manual | - |
| `repair_online_schedule_20261111.yml` | PR, push(main) | - |
| `advanced_validation_lab.yml` | PR, push(main), schedule, manual | - |
| `always_on_accuracy_research.yml` | PR, push(main), schedule, manual, workflow_run (trusted main only) | - |
| `frequent_online_research_feed.yml` | PR, push(main), schedule, manual | - |
| `strict_oos_bootstrap.yml` | PR, push(main), manual | - |
| `agent_role_council.yml` | PR, push(main), schedule, manual, workflow_run (trusted main only) | - |
| `online_literature_auto_verify.yml` | PR, push(main), schedule, manual | - |
| `r25_prospective_oos.yml` | PR, push(main), schedule, manual | - |

### B. Single job, PR-triggered, push step guarded (12)

One job holds `contents: write` for its whole run, including on
`pull_request`. In every case the commit/push step (or the job itself) is
guarded by an event condition such as
`if: github.event_name != 'pull_request'`, so the explicit publication step is skipped. PR code still runs with a
requested write-capable token, subject to GitHub repository/fork token policy.
**Next step:** migrate these to the category-A split in small batches,
The first batch (hourly research, two-hourly discovery and three-hourly validation) now uses separate read-only validation and main-only publish jobs. Continue migrating the remaining 12 in reviewable batches. Until migrated,
the push guard is mandatory: a new workflow in this category without an
event guard on its push step must not be merged, and the net-zero rule
in `RESEARCH_EXPANSION_POLICY.md` applies.

| Workflow | Triggers | Extra permissions |
|---|---|---|
| `accuracy_extension_agent.yml` | PR, push(main), schedule, manual | - |
| `autonomous_evolution_lab.yml` | PR, push(main), schedule, manual | - |
| `autonomous_self_rewrite.yml` | PR, push(main), schedule, manual | - |
| `continuous_learning_agent.yml` | PR, push(main), schedule, manual | - |
| `first_prize_prospective_oos.yml` | PR, push(main), schedule, manual | - |
| `joint_set_v2_continuous_rank_bonus.yml` | PR, push(main), manual | - |
| `joint_set_v2_conversion_audit.yml` | PR, push(main), manual | - |
| `joint_set_v2_rank_portfolio.yml` | PR, push(main), manual | - |
| `joint_set_v2_signal_oos.yml` | PR, push(main), schedule, manual | - |
| `predictive_expert_agent.yml` | PR, push(main), schedule, manual | - |
| `research_data_quality_auto.yml` | PR, push(main), schedule, manual | actions: write |
| `watch_auto_improvement.yml` | PR, push(main), schedule, manual | - |

### C. Single job, no PR trigger (11)

Triggered only by pushes to `main`, schedules, or manual dispatch, so
unreviewed PR code never runs with the write token. Keep as is; re-check
if a `pull_request` trigger is ever added (that moves the workflow to
category B and the guard requirement applies).

| Workflow | Triggers | Extra permissions |
|---|---|---|
| `champion_calibration_oos.yml` | push(main), schedule, manual | - |
| `champion_ranking_calibration.yml` | push(main), manual | - |
| `continuous_loto7_v4.yml` | push(main), schedule, manual | actions: write |
| `joint_set_identity_ablation.yml` | push(main), manual | - |
| `joint_set_parallel_null.yml` | push(main), manual | - |
| `joint_set_research.yml` | push(main), schedule, manual | - |
| `publish_production_now.yml` | manual | - |
| `signal_expert_attribution_oos.yml` | push(main), schedule, manual | - |
| `signal_meta_research.yml` | push(main), manual | - |
| `weekly_production_fallback.yml` | schedule, manual | - |
| `weekly_production_publisher.yml` | push(main), schedule, manual, workflow_run (trusted main only) | - |

### Read-only (19)

`contents: read`; the four-axis monitor also reads Actions metadata (`actions: read`). Two watchdogs additionally hold `actions: write`
and no contents write; that is dispatch-only privilege, used to start
another workflow via `gh workflow run`.

| Workflow | Triggers | Extra permissions |
|---|---|---|
| `autonomous_research_specialists.yml` | PR, schedule, manual | - |
| `browser_dashboard_ci.yml` | PR, push(main), manual | - |
| `ci.yml` | PR, push(main) | - |
| `friday_production_publication_watchdog.yml` | push(main), schedule, manual | actions: write |
| `friday_result_check_watchdog.yml` | push(main), schedule, manual | actions: write |
| `full_round2_reforecast.yml` | PR, manual | - |
| `online_research_intelligence.yml` | PR, schedule, manual | - |
| `online_research_operational_audit.yml` | PR, schedule, manual | - |
| `production_combination_agent_full_replay.yml` | PR, manual | - |
| `production_geometry35_policy.yml` | PR, manual | - |
| `production_roi_cash_v2_adoption.yml` | PR, manual | - |
| `research_evolution_round2_replay.yml` | PR, schedule, manual | - |
| `research_health_monitor.yml` | PR, push(main), schedule, manual | actions: read |
| `operations_audit.yml` | hourly, manual, monitor edits on main | contents: read, actions: read |
| `research_intelligence_core.yml` | PR, schedule, manual | - |
| `prospective_recovery_v2.yml` | PR, manual | - |
| `research_roi_cash_v2.yml` | PR, manual | - |
| `round20_change_replay.yml` | PR, push(main), schedule, manual | - |
| `signal_portfolio_factorial.yml` | PR, manual | - |
| `top1_overlap34_research.yml` | PR, manual | - |

## Additional write permissions — all verified in use

| Permission | Workflows | Verified use |
|---|---|---|
| `actions: write` | `continuous_loto7_v4.yml`, `research_data_quality_auto.yml` | `gh workflow run` self/target re-dispatch |
| `actions: write` (no contents write) | `friday_production_publication_watchdog.yml`, `friday_result_check_watchdog.yml` | `gh workflow run` watchdog dispatch |

No other write scopes (`packages`, `deployments`, `id-token`, …) appear
anywhere in the inventory.

## SHA pinning

Every `uses:` reference (172 across 56 workflow files; one workflow uses
no actions) is pinned to a full 40-character commit SHA with the
major-version tag kept as a trailing comment, e.g.
`actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7`.
All referenced actions are first-party `actions/*`. Dependabot's
`github-actions` ecosystem (weekly, grouped, see `.github/dependabot.yml`)
proposes SHA updates as reviewable PRs, which is how pins advance from
here — tags must not be reintroduced.

## Operations audit (2026-12-28)

The hourly job reads main and the Actions API. Three hours is the dashboard freshness budget.
Worker-specific budgets are recorded in operations_audit.py. A missing success or unavailable
API fails the check. The audit compares published tickets and results with the canonical
projection and reports prospective score deltas without changing model eligibility.
JSONL files over 10 MiB produce advisory warnings. Preserve the entire audit chain when archiving.

During a complete Actions outage this job cannot start. The dashboard checks the snapshot age
in the browser. An independent runner can also execute `python operations_audit.py --actions`
on a fresh main checkout with requirements.txt installed and optional read-only GITHUB_TOKEN.

### Publication monitoring (2026-12-28)

The audit checks the latest Friday ledger after cutoff, with separate states for a holiday,
an open window and a pending publication. It checks scheduled main runs separately for
the publisher, fallback and watchdog. A successful scheduled start between 13:00 and
17:00 JST is a timing signal only. Missing the window raises a warning even if another
trigger published successfully. Missing or inconsistent publication evidence after cutoff
fails the audit. This read-only job never dispatches a publisher.

### External publication check (2026-12-28)

A change to `ops/publication_probe.txt` on main wakes Friday
publication monitoring via `friday_production_publication_watchdog.yml`.
Only the path matters. The workflow never reads or executes the marker contents.
An external scheduler may update this file with a JST timestamp during an open
draw window when the issue is missing. Use the current file SHA to prevent a
stale writer overwriting a newer check. Never put secrets or tickets in this file.

The watchdog checks both publishers, refreshes main and verifies publication
status, source freshness, ledger integrity and the deadline before dispatch.
A dispatch is not evidence of publication. Confirm the five active canonical
rows and the matching published state. The external check can detect stalled
Actions but a complete GitHub outage still prevents a GitHub-hosted issue.
