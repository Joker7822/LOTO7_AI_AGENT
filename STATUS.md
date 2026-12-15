# LOTO7 AI Agent Status

- 更新日時 (JST): **2026-12-15T20:17:29+09:00**
- 最新取得回: **第707回 / 2026-12-11**
- 最新Production対象: **第708回（未発行）**
- 未照合予測: **0口**
- モデル: **baseline-5fdb8dc2ad+production-ai-ranked35-roi-cooccurrence-v4**
- データSHA256: `59aa4f632d8bd05225e7bbaa3d98c6d97c39fedc0dd14ff4b647bd963c7072b6`
- ソース検証: **verified_two_result_sources**
- 取得状態: **ok**

> Productionの新規凍結は金曜13:00以上17:00未満 JSTのProduction publisher系統のみが行います（通常目標13:00〜15:00、安全なpush開始は16:59未満）。通常checkpointは既存の凍結台帳を照合・表示するだけです。

## Continuous Research v4

- 研究世代: **7747**
- Production Champion: **baseline-5fdb8dc2ad**
- 最新Research Winner: **signal-g06845-c01-6183c9b064**
- 候補プール: **16モデル**
- 累積研究評価数: **54228**
- 過去データの研究スコアから本番昇格: **無効（禁止）**
- 現在ソース検証: **verified_two_result_sources**
- 本番昇格に利用可能なソース: **YES**

## Research Signal / Portfolio Separation

- Signal分離評価: **初回再評価待ち**

## Historical Replay Accuracy

- 評価回数: **607回** (101〜707)
- Top7平均本数字一致: **1.3624** / random **1.3243**
- Top7近似両側p: **0.320864** / 判定 **not_confirmed**
- 5口平均最大一致: **2.2438** / random **2.4244**
- 5口平均score差 vs random: **-0.1981**
- 3個以上一致券あり: **36.4%** / random **42.9%**
- 4個以上一致券あり: **7.1%** / random **6.8%**
- 何らかの等級当選があった回: **16.47%**
- 用途: **過去回の精度確認専用。v4 Champion昇格の未来OOS証拠には使用しない**

## Historical Reconciliation

- 独立再照合: **607回 / 3035口**
- 当選口数: **127口** (4.185%)
- 参考購入額: **910,500円**
- 公表当選額ベース参考払戻: **175,900円**
- 参考回収率: **19.32%**
- 予測側実績とloto7.csvの不一致: **0件**

## Nested Champion / Research / Random

- Nested評価回数: **120回** (588〜707)
- 平均score Champion / Research / Random: **2.5313 / 2.6110 / 2.7694**
- Research差 vs Champion: **+0.0797** (95% CI -0.0997〜+0.2561)
- Research差 vs Random: **-0.1584** (95% CI -0.3788〜+0.0684)
- Research勝率 vs Champion / Random: **43.3% / 34.2%**
- 選択方法: **各対象回より前の成績のみで事前定義モデルから選択**

## Formal Challenger

- Formal Challenger: **evo-g04766-c01-a63936bd65**
- block id: **e48bc9ec5d6c52c5**
- strict block index: **2**
- block開始対象回: **第702回**
- trusted Future OOS: **6/8回**
- family weight: **0.16666667**
- 必要raw e-value: **120.00**
- 現在の凍結対象回: **第708回**
- Promotion候補数: **1**
- ポリシー: **同一Challengerを8 trusted drawsまで固定し、Champion・事前凍結Random・32-member geometry-matched permutation ensembleの全てに勝つことを要求**

## Strict Future OOS Governance

- ガバナンス版: **strict-oos-governance-v1**
- Matched null版: **matched-permutation-null-v1**
- 凍結済みshadow対象回: **第708回**
- Promotion対象shadow候補数: **1**
- 最終OOS採点回: **707**
- 累積Champion昇格数: **0**
- Uniform Random凍結: **YES** / Matched凍結: **YES**
- strict昇格条件: **8 paired trusted draws / adjusted e-value ≥ 20 / 平均score差 ≥ +0.05 / 勝率 ≥ 55% をChampion・Random・Matched Ensemble(32)の全てで満たす**
- Formal OOS候補: **evo-g04766-c01-a63936bd65**
- Champion比較 trusted: **6回** / Random比較 trusted: **6回** / Matched比較 trusted: **6回**
- 平均score差 vs Champion / Random / Matched: **+0.4017 / +0.5617 / -0.7783**
- 勝率 vs Champion / Random / Matched: **50.0% / 50.0% / 50.0%**
- raw e-value vs Champion: **1.1137**
- raw e-value vs Random: **1.1591**
- raw e-value vs Matched: **0.7913**
- family-adjusted intersection e-value: **0.1401** / threshold **20.0000**
- 現block必要raw e-value: **120.00**
- Random reference valid: **YES**
- Matched reference valid: **YES**

## Matched Permutation Ensemble

- Ensemble版: **matched-permutation-ensemble-v1**
- Ensemble size: **32**
- Promotionで使用: **YES**
- 第708回事前凍結: **YES**
- Ensemble凍結日時(JST): **2026-12-12T07:04:35+09:00**
- member 0（旧single comparator）凍結日時(JST): **2026-12-12T07:04:35+09:00**
- Null構造: **32個の共通数字ラベル置換。各memberは5口のticket overlap / union coverage / portfolio geometryを元Challengerと同一に保持**
- 集約方法: **32 memberのportfolio score平均を1回のMatched Ensemble基準scoreとして使用**
- 旧single Matched: **監査・telemetry用として保持。Production昇格のMatchedゲートはEnsemble平均を使用**
- Ensemble trusted OOS: **6/8回**
- 平均score差 vs Matched Ensemble: **-0.6317**
- 勝率 vs Matched Ensemble: **16.7%**
- raw e-value vs Matched Ensemble: **0.8406**
- family-adjusted intersection e-value: **0.1401** / threshold **20.0000**
- Holdout Ensemble進捗: **14/26 trusted draws**
- Holdout平均score差 vs Matched Ensemble: **-0.2549**
- Holdout勝率 vs Matched Ensemble: **28.6%**
- Holdout e-value vs Matched Ensemble: **0.8426**
- Holdout Ensemble凍結: **YES**

### Ensemble Rank Diagnostics

- Rank診断版: **matched-ensemble-rank-diagnostics-v1**
- 定義: **percentileはnull内mid-rank、MC p=(1 + #null score ≥ Challenger score)/(32 + 1)**
- Rank診断用途: **diagnostic only（Production昇格判定には未使用。sequential e-processを維持）**
- 単回Monte-Carlo permutation p最小値: **0.0303** (= 1/33)
- Rank診断 trusted OOS: **6/8回**
- 直近(第707回) percentile / MC p: **42.19% / 0.6667**
- 直近 observed+null rank: **19.5/33位相当** (null below/equal/above = 11/5/16)
- trusted平均 percentile / 単回MC p平均: **34.90% / 0.7020**
- Holdout Rank診断: **14/26 trusted draws**
- Holdout直近(第707回) percentile / MC p / rank: **9.38% / 0.9697 / 30.0/33位相当**
- Holdout平均 percentile / 単回MC p平均: **47.54% / 0.5736**

### Ensemble Score Vector Audit

- Score vector監査版: **matched-ensemble-score-vector-audit-v1**
- Hash: **sha256**
- canonical float: **.17g binary64 round-trip decimal string**
- 用途: **diagnostic only。Promotion e-process / 閾値は変更しない**
- Formal 32-member reference SHA-256事前確定: **YES**
- Formal reference SHA-256: **5132ca3b502ac572199477d8ea5db9aca85e40773309e6deb94d2372a6070c56**
- Holdout 32-member reference SHA-256事前確定: **YES**
- Holdout reference SHA-256: **32cc1fe25b6914c2b25470717b73fb6bf578842e859172083da688a5cb2ffcc6**
- Formal score vector audit status: **active**
- 直近score vector: **第707回 / SHA-256 8d17d1c2ce2096f11899989655993b41645fa7b235fe1b55e6cff3b93bbac365**
- 直近audit record SHA-256: **a1f7aedc21e14618a530cd3ccca0a1d2ac518323092d9fd4b17a82c565051c54**
- 直近rank/p replay一致: **YES**
- Holdout直近score vector SHA-256: **f6946b89d86970fced0094b5e9475524b10fba1268a4cc92201f754919230d5d**
- Holdout直近rank/p replay一致: **YES**

## Fixed Prospective Holdout

- 状態: **active**
- 固定モデル: **global-g00001-c01-2ac3662ad1**
- 進捗: **14/26 trusted draws** / Matched **14/26**
- 現在の事前凍結対象回: **第708回**
- 平均score差 vs Champion / Random / Matched: **-0.0650 / -0.0771 / -0.5000**
- 勝率 vs Champion / Random / Matched: **42.9% / 50.0% / 35.7%**
- e-value vs Champion / Random / Matched: **0.9277 / 0.9082 / 0.6963**
- Matched reference frozen: **YES**
- 用途: **26 trusted draws固定のprospective診断。途中でconfig変更しない**

## Continuous Runtime

- 最新1回の研究実行時間: **643秒**
- 直近20回平均: **609.3秒**
- 累積実測回数: **9650回**
- 実行方式: **終了後、待ち時間なしで次の研究世代へ**
- Git checkpoint: **10世代ごと、または重要イベント発生時**

## Fixed Future OOS Evidence Claim

- Claim status: **not_confirmed_holdout_incomplete**
- 進捗: **14/26 trusted** / Matched **14/26**
- Protocol lock verified: **True**
- Confirmation policy preregistered before first outcome: **False**
- vs Random: mean delta **-0.0771** / win **50.0%** / e **0.9082**
- vs Matched Ensemble(32): mean delta **-0.2549** / win **28.6%** / e **0.8426**
- 26/26完了前は confirmed を出さない。
