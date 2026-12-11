# LOTO7 Nested Walk-Forward Comparison

- 評価回数: **120回** (588〜707)
- Research選択: **対象回より前の予測成績だけで選択**
- 現在のResearch Winnerを過去へ後付け: **していない**
- 事前定義モデル: **4個**

| 指標 | Champion reference | Nested Research | Random reference |
|---|---:|---:|---:|
| 平均最大一致 | 2.2417 | 2.2833 | 2.4294 |
| 1口平均一致 | 1.3550 | 1.3933 | 1.3221 |
| 3個以上一致回率 | 33.33% | 34.17% | 43.36% |
| 4個以上一致回率 | 5.00% | 9.17% | 7.47% |
| 平均score | 2.5313 | 2.6110 | 2.7694 |

- Research score差 vs Champion: **+0.0797** (bootstrap 95% CI -0.0997〜+0.2561)
- Research score差 vs Random: **-0.1584** (bootstrap 95% CI -0.3788〜+0.0684)
- Research勝率 vs Champion: **43.3%**
- Research勝率 vs Random: **34.2%**
- 選択モデル回数: adaptive-56ece3c481: 5 / balanced-ac45a2d3fd: 57 / stable-9892a39bad: 58

> nested replayは過去診断専用です。Production昇格は引き続き事前凍結した未来OOSだけで判定します。
