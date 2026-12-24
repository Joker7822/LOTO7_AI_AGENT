# LOTO7 AI Agent Status

- 更新日時 (JST): **2026-12-25T06:48:34+09:00**
- 最新取得回: **第708回 / 2026-12-18**
- 最新Production対象: **第709回（未発行）**
- 未照合予測: **0口**
- モデル: **baseline-5fdb8dc2ad+production-ai-ranked35-roi-cooccurrence-v4**
- データSHA256: `8c9cbd09b7602d51321b28265addcf082154d7277deeb4e5f80d1df219ec1b81`
- ソース検証: **verified_two_result_sources**
- 取得状態: **ok**

> Productionの新規凍結は金曜13:00以上17:00未満 JSTのProduction publisher系統のみが行います（通常目標13:00〜15:00、安全なpush開始は16:59未満）。通常checkpointは既存の凍結台帳を照合・表示するだけです。

## Continuous Research v4

- 研究世代: **8048**
- Production Champion: **baseline-5fdb8dc2ad**
- 最新Research Winner: **signal-g06845-c01-6183c9b064**
- 候補プール: **16モデル**
- 累積研究評価数: **56335**
- 過去データの研究スコアから本番昇格: **無効（禁止）**
- 現在ソース検証: **verified_two_result_sources**
- 本番昇格に利用可能なソース: **YES**

## Research Signal / Portfolio Separation

- Signal分離評価: **初回再評価待ち**

## 本番・案Aと比較用2方式（第709〜734回）

照合済み **0/26回**。同じ抽せんで3方式がそろう回だけを集計します。

各方式5口。参考回収率は公表配当での試算。実購入は確認していません。自動昇格は行いません。

## Historical Replay Accuracy

- 評価回数: **608回** (101〜708)
- Top7平均本数字一致: **1.3618** / random **1.3243**
- Top7近似両側p: **0.328092** / 判定 **not_confirmed**
- 5口平均最大一致: **2.2434** / random **2.4243**
- 5口平均score差 vs random: **-0.1986**
- 3個以上一致券あり: **36.3%** / random **42.8%**
- 4個以上一致券あり: **7.1%** / random **6.8%**
- 何らかの等級当選があった回: **16.45%**
- 用途: **過去回の精度確認専用。v4 Champion昇格の未来OOS証拠には使用しない**

## Historical Reconciliation

- 独立再照合: **608回 / 3040口**
- 当選口数: **127口** (4.178%)
- 参考購入額: **912,000円**
- 公表当選額ベース参考払戻: **175,900円**
- 参考回収率: **19.29%**
- 予測側実績とloto7.csvの不一致: **0件**

## Nested Champion / Research / Random

- Nested評価回数: **120回** (589〜708)
- 平均score Champion / Research / Random: **2.5228 / 2.6113 / 2.7699**
- Research差 vs Champion: **+0.0885** (95% CI -0.0868〜+0.2714)
- Research差 vs Random: **-0.1586** (95% CI -0.3744〜+0.0703)
- Research勝率 vs Champion / Random: **44.2% / 34.2%**
- 選択方法: **各対象回より前の成績のみで事前定義モデルから選択**

## Formal Challenger

- Formal Challenger: **evo-g04766-c01-a63936bd65**
- block id: **e48bc9ec5d6c52c5**
- strict block index: **2**
- block開始対象回: **第702回**
- trusted Future OOS: **7/8回**
- family weight: **0.16666667**
- 必要raw e-value: **120.00**
- 現在の凍結対象回: **第709回**
- Promotion候補数: **1**
- ポリシー: **同一Challengerを8 trusted drawsまで固定し、Champion・事前凍結Random・32-member geometry-matched permutation ensembleの全てに勝つことを要求**

## Strict Future OOS Governance

- ガバナンス版: **strict-oos-governance-v1**
- Matched null版: **matched-permutation-null-v1**
- 凍結済みshadow対象回: **第709回**
- Promotion対象shadow候補数: **1**
- 最終OOS採点回: **708**
- 累積Champion昇格数: **0**
- Uniform Random凍結: **YES** / Matched凍結: **YES**
- strict昇格条件: **8 paired trusted draws / adjusted e-value ≥ 20 / 平均score差 ≥ +0.05 / 勝率 ≥ 55% をChampion・Random・Matched Ensemble(32)の全てで満たす**
- Formal OOS候補: **evo-g04766-c01-a63936bd65**
- Champion比較 trusted: **7回** / Random比較 trusted: **7回** / Matched比較 trusted: **7回**
- 平均score差 vs Champion / Random / Matched: **+0.3414 / +0.2829 / -0.8743**
- 勝率 vs Champion / Random / Matched: **42.9% / 42.9% / 42.9%**
- raw e-value vs Champion: **1.1126**
- raw e-value vs Random: **1.0820**
- raw e-value vs Matched: **0.7444**
- family-adjusted intersection e-value: **0.1372** / threshold **20.0000**
- 現block必要raw e-value: **120.00**
- Random reference valid: **YES**
- Matched reference valid: **YES**

## Matched Permutation Ensemble

- Ensemble版: **matched-permutation-ensemble-v1**
- Ensemble size: **32**
- Promotionで使用: **YES**
- 第709回事前凍結: **YES**
- Ensemble凍結日時(JST): **2026-12-18T20:34:22+09:00**
- member 0（旧single comparator）凍結日時(JST): **2026-12-18T20:34:22+09:00**
- Null構造: **32個の共通数字ラベル置換。各memberは5口のticket overlap / union coverage / portfolio geometryを元Challengerと同一に保持**
- 集約方法: **32 memberのportfolio score平均を1回のMatched Ensemble基準scoreとして使用**
- 旧single Matched: **監査・telemetry用として保持。Production昇格のMatchedゲートはEnsemble平均を使用**
- Ensemble trusted OOS: **7/8回**
- 平均score差 vs Matched Ensemble: **-0.6105**
- 勝率 vs Matched Ensemble: **14.3%**
- raw e-value vs Matched Ensemble: **0.8234**
- family-adjusted intersection e-value: **0.1372** / threshold **20.0000**
- Holdout Ensemble進捗: **15/26 trusted draws**
- Holdout平均score差 vs Matched Ensemble: **-0.1806**
- Holdout勝率 vs Matched Ensemble: **33.3%**
- Holdout e-value vs Matched Ensemble: **0.8732**
- Holdout Ensemble凍結: **YES**

### Ensemble Rank Diagnostics

- Rank診断版: **matched-ensemble-rank-diagnostics-v1**
- 定義: **percentileはnull内mid-rank、MC p=(1 + #null score ≥ Challenger score)/(32 + 1)**
- Rank診断用途: **diagnostic only（Production昇格判定には未使用。sequential e-processを維持）**
- 単回Monte-Carlo permutation p最小値: **0.0303** (= 1/33)
- Rank診断 trusted OOS: **7/8回**
- 直近(第708回) percentile / MC p: **37.50% / 0.6667**
- 直近 observed+null rank: **21.0/33位相当** (null below/equal/above = 11/2/19)
- trusted平均 percentile / 単回MC p平均: **35.27% / 0.6970**
- Holdout Rank診断: **15/26 trusted draws**
- Holdout直近(第708回) percentile / MC p / rank: **82.81% / 0.2121 / 6.5/33位相当**
- Holdout平均 percentile / 単回MC p平均: **49.90% / 0.5495**

### Ensemble Score Vector Audit

- Score vector監査版: **matched-ensemble-score-vector-audit-v1**
- Hash: **sha256**
- canonical float: **.17g binary64 round-trip decimal string**
- 用途: **diagnostic only。Promotion e-process / 閾値は変更しない**
- Formal 32-member reference SHA-256事前確定: **YES**
- Formal reference SHA-256: **d33c4b730de4c49f5ebee53f48f6253da3bbadaaf6596f357ec51ec06f3afd93**
- Holdout 32-member reference SHA-256事前確定: **YES**
- Holdout reference SHA-256: **431f04908b88b4d7334835af46ce0ec434b637b1e6a0ef0408d5eeb1086621f5**
- Formal score vector audit status: **active**
- 直近score vector: **第708回 / SHA-256 4105588e53b1b1d46c6c682472e620d73cb97a8d3896b61be9ad1035eab3be0d**
- 直近audit record SHA-256: **ce2274524418f5021d3914b94e88a73903d53d71e364bd8ff70686e7618ed1b2**
- 直近rank/p replay一致: **YES**
- Holdout直近score vector SHA-256: **793ae43f4d895fdca13e600d5bf09a267489359ec1863763fdd610ff86bf5d79**
- Holdout直近rank/p replay一致: **YES**

## Fixed Prospective Holdout

- 状態: **active**
- 固定モデル: **global-g00001-c01-2ac3662ad1**
- 進捗: **15/26 trusted draws** / Matched **15/26**
- 現在の事前凍結対象回: **第709回**
- 平均score差 vs Champion / Random / Matched: **+0.0307 / -0.0720 / -0.4707**
- 勝率 vs Champion / Random / Matched: **46.7% / 46.7% / 33.3%**
- e-value vs Champion / Random / Matched: **0.9834 / 0.9082 / 0.6947**
- Matched reference frozen: **YES**
- 用途: **26 trusted draws固定のprospective診断。途中でconfig変更しない**

## Continuous Runtime

- 最新1回の研究実行時間: **1353秒**
- 直近20回平均: **833.8秒**
- 累積実測回数: **10014回**
- 実行方式: **終了後、待ち時間なしで次の研究世代へ**
- Git checkpoint: **10世代ごと、または重要イベント発生時**

## Fixed Future OOS Evidence Claim

- Claim status: **not_confirmed_holdout_incomplete**
- 進捗: **15/26 trusted** / Matched **15/26**
- Protocol lock verified: **True**
- Confirmation policy preregistered before first outcome: **False**
- vs Random: mean delta **-0.0720** / win **46.7%** / e **0.9082**
- vs Matched Ensemble(32): mean delta **-0.1806** / win **33.3%** / e **0.8732**
- 26/26完了前は confirmed を出さない。
