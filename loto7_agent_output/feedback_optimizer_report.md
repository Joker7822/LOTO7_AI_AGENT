# Full-History Feedback Optimizer — Signal / Portfolio Separated

- generation: **8179**
- incumbent: **signal-g06845-c01-6183c9b064**
- trials: **2**
- accepted: **なし**
- incumbent portfolio objective: **+0.2203**
- incumbent signal objective: **-0.0458**
- eta探索範囲: **0.1〜6.0**
- overlap_penalty探索範囲: **0.25〜2.0**
- Production昇格証拠: **使用しない**

- feedback-g08179-c01-44c30b50ff: portfolio gain **-0.1211** / signal **-0.0614** / accepted **NO**
- feedback-g08179-c02-89dfe526b8: portfolio gain **-0.1451** / signal **-0.2252** / accepted **NO**

> 5口分散で最大一致だけを上げる候補を防ぐため、確率分布そのもののSignalを別ゲートで評価します。
> このoptimizerは過去データへの研究最適化です。独立精度の証明は未来OOSのみです。
