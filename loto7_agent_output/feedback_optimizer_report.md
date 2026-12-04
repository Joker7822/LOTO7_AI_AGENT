# Full-History Feedback Optimizer — Signal / Portfolio Separated

- generation: **7324**
- incumbent: **signal-g06845-c01-6183c9b064**
- trials: **2**
- accepted: **なし**
- incumbent portfolio objective: **+0.2459**
- incumbent signal objective: **-0.0457**
- eta探索範囲: **0.1〜6.0**
- overlap_penalty探索範囲: **0.25〜2.0**
- Production昇格証拠: **使用しない**

- feedback-g07324-c01-0c4b1cc6bc: portfolio gain **-0.1509** / signal **-0.0570** / accepted **NO**
- feedback-g07324-c02-51b155ab95: portfolio gain **-0.2655** / signal **-0.2710** / accepted **NO**

> 5口分散で最大一致だけを上げる候補を防ぐため、確率分布そのもののSignalを別ゲートで評価します。
> このoptimizerは過去データへの研究最適化です。独立精度の証明は未来OOSのみです。
