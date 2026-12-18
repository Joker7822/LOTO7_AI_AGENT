# LOTO7 Nested Walk-Forward Comparison

- 評価回数: **120回** (589〜708)
- Research選択: **対象回より前の予測成績だけで選択**
- 現在のResearch Winnerを過去へ後付け: **していない**
- 事前定義モデル: **4個**

| 指標 | Champion reference | Nested Research | Random reference |
|---|---:|---:|---:|
| 平均最大一致 | 2.2333 | 2.2833 | 2.4297 |
| 1口平均一致 | 1.3533 | 1.3967 | 1.3226 |
| 3個以上一致回率 | 33.33% | 34.17% | 43.41% |
| 4個以上一致回率 | 5.00% | 9.17% | 7.47% |
| 平均score | 2.5228 | 2.6113 | 2.7699 |

- Research score差 vs Champion: **+0.0885** (bootstrap 95% CI -0.0868〜+0.2714)
- Research score差 vs Random: **-0.1586** (bootstrap 95% CI -0.3744〜+0.0703)
- Research勝率 vs Champion: **44.2%**
- Research勝率 vs Random: **34.2%**
- 選択モデル回数: adaptive-56ece3c481: 5 / balanced-ac45a2d3fd: 56 / stable-9892a39bad: 59

> nested replayは過去診断専用です。Production昇格は引き続き事前凍結した未来OOSだけで判定します。
