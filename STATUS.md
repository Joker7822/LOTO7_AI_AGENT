# LOTO7 AI Agent Status

- 更新日時 (JST): **2026-12-26T15:19:16+09:00**
- 最新取得回: **第709回 / 2026-12-25**
- 最新Production対象: **第710回（未発行）**
- 未照合予測: **0口**
- モデル: **subset32-no20-v1-m00+pair-ridge-bonus-v2+production-ai-ranked35-roi-cooccurrence-v4**
- データSHA256: `32f6e1595f52a5abc316631f82262cb44b9aaf52c022e71bf708de3f78fe6576`
- ソース検証: **verified_two_result_sources**
- 取得状態: **ok**

> Productionの新規凍結は金曜13:00以上17:00未満 JSTのProduction publisher系統のみが行います（通常目標13:00〜15:00、安全なpush開始は16:59未満）。通常checkpointは既存の凍結台帳を照合・表示するだけです。

## Continuous Research v4

- 研究世代: **8349**
- Production Champion: **baseline-5fdb8dc2ad**
- 最新Research Winner: **signal-g06845-c01-6183c9b064**
- 候補プール: **16モデル**
- 累積研究評価数: **58442**
- 過去データの研究スコアから本番昇格: **無効（禁止）**
- 現在ソース検証: **verified_two_result_sources**
- 本番昇格に利用可能なソース: **YES**

## Research Signal / Portfolio Separation

- Signal分離評価: **初回再評価待ち**

## 本番・案Aと比較用2方式（第709〜734回）

照合済み **1/26回**。同じ抽せんで3方式がそろう回だけを集計します。

| 方式 | 当せん回数 | 当せん率 | 4個以上 | 5個以上 | 参考回収率 |
|---|---:|---:|---:|---:|---:|
| 本番・案A | 0 | 0.00% | 0 | 0 | 0.00% |
| 従来方式 | 0 | 0.00% | 0 | 0 | 0.00% |
| 交換前 | 0 | 0.00% | 0 | 0 | 0.00% |

- 従来方式との比較　案Aのみ当せん 0回、相手のみ 0回
- 交換前との比較　案Aのみ当せん 0回、相手のみ 0回

各方式5口。参考回収率は公表配当での試算。実購入は確認していません。自動昇格は行いません。

## Historical Replay Accuracy

- 評価回数: **609回** (101〜709)
- Top7平均本数字一致: **1.3612** / random **1.3243**
- Top7近似両側p: **0.335414** / 判定 **not_confirmed**
- 5口平均最大一致: **2.2447** / random **2.4243**
- 5口平均score差 vs random: **-0.1971**
- 3個以上一致券あり: **36.5%** / random **42.8%**
- 4個以上一致券あり: **7.1%** / random **6.8%**
- 何らかの等級当選があった回: **16.42%**
- 用途: **過去回の精度確認専用。v4 Champion昇格の未来OOS証拠には使用しない**

## Historical Reconciliation

- 独立再照合: **609回 / 3045口**
- 当選口数: **127口** (4.171%)
- 参考購入額: **913,500円**
- 公表当選額ベース参考払戻: **175,900円**
- 参考回収率: **19.26%**
- 予測側実績とloto7.csvの不一致: **0件**

## Nested Champion / Research / Random

- Nested評価回数: **120回** (590〜709)
- 平均score Champion / Research / Random: **2.5237 / 2.6318 / 2.7704**
- Research差 vs Champion: **+0.1081** (95% CI -0.0788〜+0.2898)
- Research差 vs Random: **-0.1386** (95% CI -0.3510〜+0.0968)
- Research勝率 vs Champion / Random: **45.0% / 35.0%**
- 選択方法: **各対象回より前の成績のみで事前定義モデルから選択**

## Formal Challenger

- Formal Challenger: **evo-g05629-c02-06bbe6452d**
- block id: **fb998cd33171bb9a**
- strict block index: **3**
- block開始対象回: **第710回**
- trusted Future OOS: **0/8回**
- family weight: **0.08333333**
- 必要raw e-value: **240.00**
- 現在の凍結対象回: **第710回**
- Promotion候補数: **1**
- ポリシー: **同一Challengerを8 trusted drawsまで固定し、Champion・事前凍結Random・32-member geometry-matched permutation ensembleの全てに勝つことを要求**

## Strict Future OOS Governance

- ガバナンス版: **strict-oos-governance-v1**
- Matched null版: **matched-permutation-null-v1**
- 凍結済みshadow対象回: **第710回**
- Promotion対象shadow候補数: **1**
- 最終OOS採点回: **709**
- 累積Champion昇格数: **0**
- Uniform Random凍結: **YES** / Matched凍結: **YES**
- strict昇格条件: **8 paired trusted draws / adjusted e-value ≥ 20 / 平均score差 ≥ +0.05 / 勝率 ≥ 55% をChampion・Random・Matched Ensemble(32)の全てで満たす**
- Formal OOS証拠: **まだ蓄積なし**

## Matched Permutation Ensemble

- Ensemble版: **matched-permutation-ensemble-v1**
- Ensemble size: **32**
- Promotionで使用: **YES**
- 第710回事前凍結: **YES**
- Ensemble凍結日時(JST): **2026-12-25T23:03:02+09:00**
- member 0（旧single comparator）凍結日時(JST): **2026-12-25T23:03:02+09:00**
- Null構造: **32個の共通数字ラベル置換。各memberは5口のticket overlap / union coverage / portfolio geometryを元Challengerと同一に保持**
- 集約方法: **32 memberのportfolio score平均を1回のMatched Ensemble基準scoreとして使用**
- 旧single Matched: **監査・telemetry用として保持。Production昇格のMatchedゲートはEnsemble平均を使用**
- Ensemble trusted OOS: **0/8回**
- 平均score差 vs Matched Ensemble: **+0.0000**
- 勝率 vs Matched Ensemble: **0.0%**
- raw e-value vs Matched Ensemble: **1.0000**
- family-adjusted intersection e-value: **0.0000** / threshold **20.0000**
- Holdout Ensemble進捗: **16/26 trusted draws**
- Holdout平均score差 vs Matched Ensemble: **-0.2121**
- Holdout勝率 vs Matched Ensemble: **31.2%**
- Holdout e-value vs Matched Ensemble: **0.8476**
- Holdout Ensemble凍結: **YES**

### Ensemble Rank Diagnostics

- Rank診断版: **matched-ensemble-rank-diagnostics-v1**
- 定義: **percentileはnull内mid-rank、MC p=(1 + #null score ≥ Challenger score)/(32 + 1)**
- Rank診断用途: **diagnostic only（Production昇格判定には未使用。sequential e-processを維持）**
- 単回Monte-Carlo permutation p最小値: **0.0303** (= 1/33)
- Rank診断 trusted OOS: **0/8回**
- 直近 percentile / MC p / rank: **未採点**
- Holdout Rank診断: **16/26 trusted draws**
- Holdout直近(第709回) percentile / MC p / rank: **48.44% / 0.5455 / 17.5/33位相当**
- Holdout平均 percentile / 単回MC p平均: **49.80% / 0.5492**

### Ensemble Score Vector Audit

- Score vector監査版: **matched-ensemble-score-vector-audit-v1**
- Hash: **sha256**
- canonical float: **.17g binary64 round-trip decimal string**
- 用途: **diagnostic only。Promotion e-process / 閾値は変更しない**
- Formal 32-member reference SHA-256事前確定: **YES**
- Formal reference SHA-256: **9bc68898d1ca419c8a43cf2b40d68633f96bd819a9f75198904018559b971478**
- Holdout 32-member reference SHA-256事前確定: **YES**
- Holdout reference SHA-256: **728506cdbbd7e0274f9c4059a96f9d5ce06a010fda4c09f2cfc739ea06cd0d0f**
- Formal score vector audit status: **active**
- 直近score vector / audit record: **未採点**
- Holdout直近score vector SHA-256: **d7d656a0f521b0c8b2a072180fdf54ad61f70fb626c58d61853441636d7eb92f**
- Holdout直近rank/p replay一致: **YES**

## Fixed Prospective Holdout

- 状態: **active**
- 固定モデル: **global-g00001-c01-2ac3662ad1**
- 進捗: **16/26 trusted draws** / Matched **16/26**
- 現在の事前凍結対象回: **第710回**
- 平均score差 vs Champion / Random / Matched: **+0.0300 / -0.0675 / -0.4363**
- 勝率 vs Champion / Random / Matched: **50.0% / 43.8% / 37.5%**
- e-value vs Champion / Random / Matched: **0.9842 / 0.9082 / 0.6969**
- Matched reference frozen: **YES**
- 用途: **26 trusted draws固定のprospective診断。途中でconfig変更しない**

## Continuous Runtime

- 最新1回の研究実行時間: **1312秒**
- 直近20回平均: **1046.1秒**
- 累積実測回数: **10348回**
- 実行方式: **終了後、待ち時間なしで次の研究世代へ**
- Git checkpoint: **10世代ごと、または重要イベント発生時**

## Fixed Future OOS Evidence Claim

- Claim status: **not_confirmed_holdout_incomplete**
- 進捗: **16/26 trusted** / Matched **16/26**
- Protocol lock verified: **True**
- Confirmation policy preregistered before first outcome: **False**
- vs Random: mean delta **-0.0675** / win **43.8%** / e **0.9082**
- vs Matched Ensemble(32): mean delta **-0.2121** / win **31.2%** / e **0.8476**
- 26/26完了前は confirmed を出さない。
