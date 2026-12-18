# Full-History Feedback Optimizer — Signal / Portfolio Separated

- generation: **8021**
- incumbent: **signal-g06845-c01-6183c9b064**
- trials: **2**
- accepted: **なし**
- incumbent portfolio objective: **+0.2294**
- incumbent signal objective: **-0.0459**
- eta探索範囲: **0.1〜6.0**
- overlap_penalty探索範囲: **0.25〜2.0**
- Production昇格証拠: **使用しない**

- feedback-g08021-c01-25614a5f35: portfolio gain **-0.3186** / signal **-0.0637** / accepted **NO**
- feedback-g08021-c02-f263cd5124: portfolio gain **-0.2967** / signal **-0.1660** / accepted **NO**

> 5口分散で最大一致だけを上げる候補を防ぐため、確率分布そのもののSignalを別ゲートで評価します。
> このoptimizerは過去データへの研究最適化です。独立精度の証明は未来OOSのみです。
