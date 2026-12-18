# Full-History Feedback Optimizer — Signal / Portfolio Separated

- generation: **8011**
- incumbent: **signal-g06845-c01-6183c9b064**
- trials: **2**
- accepted: **なし**
- incumbent portfolio objective: **+0.2294**
- incumbent signal objective: **-0.0459**
- eta探索範囲: **0.1〜6.0**
- overlap_penalty探索範囲: **0.25〜2.0**
- Production昇格証拠: **使用しない**

- feedback-g08011-c01-2752d92cac: portfolio gain **-0.1136** / signal **-0.0668** / accepted **NO**
- feedback-g08011-c02-8f74c58f95: portfolio gain **-0.2500** / signal **-0.1299** / accepted **NO**

> 5口分散で最大一致だけを上げる候補を防ぐため、確率分布そのもののSignalを別ゲートで評価します。
> このoptimizerは過去データへの研究最適化です。独立精度の証明は未来OOSのみです。
