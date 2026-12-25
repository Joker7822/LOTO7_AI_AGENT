# Full-History Feedback Optimizer — Signal / Portfolio Separated

- generation: **8339**
- incumbent: **signal-g06845-c01-6183c9b064**
- trials: **2**
- accepted: **なし**
- incumbent portfolio objective: **+0.2203**
- incumbent signal objective: **-0.0458**
- eta探索範囲: **0.1〜6.0**
- overlap_penalty探索範囲: **0.25〜2.0**
- Production昇格証拠: **使用しない**

- feedback-g08339-c01-1e81941e6c: portfolio gain **-0.2068** / signal **-0.0572** / accepted **NO**
- feedback-g08339-c02-6194b3f2c2: portfolio gain **-0.0740** / signal **-0.1181** / accepted **NO**

> 5口分散で最大一致だけを上げる候補を防ぐため、確率分布そのもののSignalを別ゲートで評価します。
> このoptimizerは過去データへの研究最適化です。独立精度の証明は未来OOSのみです。
