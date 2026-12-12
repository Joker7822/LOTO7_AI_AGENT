# Research checkpoint and Pair Context v2 operations

2026-12-12 JST. Historical research only; no changes to the official Production
algorithm, prior tickets, or preregistered future forecasts.

* The previous rejected-candidate feedback path set force_checkpoint=True on
  every replay, bypassing the 10-iteration/900-second checkpoint policy.
  Rejected same-data candidates now retain their historical audit records in
  the runner and flush through the existing periodic/final checkpoint.
  New draw, accepted parent, existing urgent checkpoint flags, registered OOS,
  and per-world matched-null persistence are preserved.
* As before, an interrupted runner may lose uncommitted ordinary search work.
  No new draw evidence or frozen reference is intentionally delayed.
* Pair Context v2 runs after first-party verified result workflows, with the
  existing daily recovery cron and manual dispatch retained. The publisher
  verifies source identity, exact draw CSV SHA, history count, and algorithm SHA
  before committing only pair_context_v2_validation.json.
  The independent 37x37 Boolean oracle and legacy int8 reference are unchanged.
  This is numerical/historical validation, not independent predictive evidence.
* Dashboard push triggers are restricted to public result/issuance inputs and
  dashboard code; the 30-minute cadence and critical workflow completion
  triggers remain. This is not a change to GitHub Pages site source settings.
  Branch-mode Pages can still deploy after any main commit, so savings depend
  on actual checkpoint frequency. Current running jobs use their old workflow
  definition until completion; measure the new cadence on subsequent runs.
