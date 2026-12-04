# Full-History Feedback Optimizer — Signal / Portfolio Separated

- generation: **7221**
- incumbent: **signal-g06845-c01-6183c9b064**
- trials: **2**
- accepted: **なし**
- incumbent portfolio objective: **+0.2459**
- incumbent signal objective: **-0.0457**
- eta探索範囲: **0.1〜6.0**
- overlap_penalty探索範囲: **0.25〜2.0**
- Production昇格証拠: **使用しない**

- feedback-g07221-c01-bc50df1ae4: portfolio gain **-0.0707** / signal **-0.0603** / accepted **NO**
- feedback-g07221-c02-a7ed9d8123: portfolio gain **-0.4262** / signal **-0.3683** / accepted **NO**

> 5口分散で最大一致だけを上げる候補を防ぐため、確率分布そのもののSignalを別ゲートで評価します。
> このoptimizerは過去データへの研究最適化です。独立精度の証明は未来OOSのみです。
