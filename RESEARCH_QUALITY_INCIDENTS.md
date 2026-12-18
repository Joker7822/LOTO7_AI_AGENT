# Research quality incidents reviewed 2026-12-18 JST

All 14 scheduled main failures stopped at the literature regression step before
the live quality audit. These runs provide no finding about draw validity.
Eight runs failed the historical mode assertion and eight failed the
prior-record checks and priority ordering. Two runs had both symptoms.

| Actions run | JST date | Discovery mode | Failed tests |
|---|---|---|---:|
| [47548062781](https://github.com/Joker7822/LOTO7_AI_AGENT/actions/runs/47548062781) | 2026-12-06 | VALIDATION_ONLY | 1 |
| [47498720886](https://github.com/Joker7822/LOTO7_AI_AGENT/actions/runs/47498720886) | 2026-12-05 | VALIDATION_ONLY | 1 |
| [47447136510](https://github.com/Joker7822/LOTO7_AI_AGENT/actions/runs/47447136510) | 2026-12-05 | VALIDATION_ONLY | 1 |
| [46211872900](https://github.com/Joker7822/LOTO7_AI_AGENT/actions/runs/46211872900) | 2026-11-29 | VALIDATION_ONLY | 1 |
| [46168980855](https://github.com/Joker7822/LOTO7_AI_AGENT/actions/runs/46168980855) | 2026-11-29 | VALIDATION_ONLY | 1 |
| [46125558663](https://github.com/Joker7822/LOTO7_AI_AGENT/actions/runs/46125558663) | 2026-11-28 | SEARCH | 1 |
| [45259982905](https://github.com/Joker7822/LOTO7_AI_AGENT/actions/runs/45259982905) | 2026-11-24 | WAIT_FOR_NEW_DATA | 4 |
| [45136162073](https://github.com/Joker7822/LOTO7_AI_AGENT/actions/runs/45136162073) | 2026-11-23 | WAIT_FOR_NEW_DATA | 4 |
| [45075082823](https://github.com/Joker7822/LOTO7_AI_AGENT/actions/runs/45075082823) | 2026-11-23 | WAIT_FOR_NEW_DATA | 4 |
| [45044815630](https://github.com/Joker7822/LOTO7_AI_AGENT/actions/runs/45044815630) | 2026-11-23 | WAIT_FOR_NEW_DATA | 4 |
| [44998036015](https://github.com/Joker7822/LOTO7_AI_AGENT/actions/runs/44998036015) | 2026-11-22 | WAIT_FOR_NEW_DATA | 4 |
| [44953640721](https://github.com/Joker7822/LOTO7_AI_AGENT/actions/runs/44953640721) | 2026-11-22 | WAIT_FOR_NEW_DATA | 4 |
| [44906455789](https://github.com/Joker7822/LOTO7_AI_AGENT/actions/runs/44906455789) | 2026-11-21 | VALIDATION_ONLY | 5 |
| [44851783724](https://github.com/Joker7822/LOTO7_AI_AGENT/actions/runs/44851783724) | 2026-11-21 | SEARCH | 5 |

The mode assertion previously required WAIT_FOR_NEW_DATA. The current test
compares against the verified state. Older tests modified a stale prior report
that the verifier correctly ignored. The current tests anchor a fresh report
before tampering and explicitly start the priority test at cursor zero.

A remaining issue allowed the stale priority cursor to persist after the
verifier discarded the prior records. The verifier now resets it on invalidation
and rejects malformed cursors on bound evidence. The historical replay reads
three data blobs per commit and uses offline provider doubles. Run
`python -m pytest -v tests/replay_quality_incidents.py` in a full checkout.
PR and main push checks run this replay. Scheduled audits retain the small
regression suite and live verification without the historical replay.
