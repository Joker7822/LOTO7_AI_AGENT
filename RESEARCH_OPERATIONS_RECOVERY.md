# Bounded research operations recovery — 2026-12-18 (JST)

The five-worker four-axis monitor diagnoses operational symptoms, safety stops,
artifact drift and evidence gates separately. An Actions failure conclusion is
not evidence of its root cause; absent job-level proof the cause remains unknown.

## Automatic authority

- No new workflow or token scope. The existing four-hour quality workflow has
  precedence for source/quality recovery; only its main job may request a
  single additional dispatch of Pair Context v2 Numeric Diagnostics.
- Only a first-attempt routine timeout (schedule or trusted workflow_run) within
  24 hours, following a successful run, with no active run and no main dispatch
  within 24 hours, is eligible. Any manual dispatch counts toward the cooldown.
- Current two-source verification, current historical-only numeric diagnostics,
  1369 independently checked cells, zero int64 corruption, no promotion,
  no Production or future-OOS change, and unchanged protected baseline are required.
- Failed, cancelled, unknown, repeated, stale, or scientifically blocked cases
  are not auto-retried by this policy. Original #701 freeze is never reconstructed.
- Re-read history and evidence before dispatch, require main SHA equality;
  a successful API request is only a request. An ambiguous API response is
  never immediately retried. The target's own workflow guards still apply.

## Independent verification

The existing read-only monitor checks whether a subsequent main workflow_dispatch
follows a timeout. It checks actual Actions conclusion, trusted source and
current diagnostic, and compares protected paths against the timeout run's
GitHub-recorded head commit. If the baseline changed, do not attribute the
change to the retry; other jobs may legitimately change it. Manual and automatic
dispatches cannot be distinguished from run metadata alone. This is a conservative
operational/evidence check, not a proof of cause, new forecast skill, or exclusive
attribution to the controller. No retry is chained from an unsuccessful dispatch.

Artifacts: `recovery_audit.json` (monitor, 30 days) and
`dispatch_audit.json` (quality workflow when the new gate runs, 90 days).
No source numbers, Production, Champion, trial budget or frozen ledgers are written.
