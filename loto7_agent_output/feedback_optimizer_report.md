# Full-History Feedback Optimizer — Signal / Portfolio Separated

- generation: **7552**
- incumbent: **signal-g06845-c01-6183c9b064**
- trials: **2**
- accepted: **なし**
- incumbent portfolio objective: **+0.2211**
- incumbent signal objective: **-0.0460**
- eta探索範囲: **0.1〜6.0**
- overlap_penalty探索範囲: **0.25〜2.0**
- Production昇格証拠: **使用しない**

- feedback-g07552-c01-228d2362e6: portfolio gain **-0.1038** / signal **-0.0644** / accepted **NO**
- feedback-g07552-c02-42a1b03d45: portfolio gain **-0.4222** / signal **-0.1751** / accepted **NO**

> 5口分散で最大一致だけを上げる候補を防ぐため、確率分布そのもののSignalを別ゲートで評価します。
> このoptimizerは過去データへの研究最適化です。独立精度の証明は未来OOSのみです。
