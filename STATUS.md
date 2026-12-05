# LOTO7 AI Agent Status

- 更新日時 (JST): **2026-12-05T20:24:57+09:00**
- 最新取得回: **第706回 / 2026-12-04**
- 最新Production対象: **第707回（未発行）**
- 未照合予測: **0口**
- モデル: **baseline-5fdb8dc2ad+production-ai-ranked35-roi-cooccurrence-v4**
- データSHA256: `59aa4f632d8bd05225e7bbaa3d98c6d97c39fedc0dd14ff4b647bd963c7072b6`
- ソース検証: **verified_two_result_sources**
- 取得状態: **ok**

> Productionの凍結は金曜13:00〜15:00 JSTのProduction publisher系統のみが行います。通常checkpointは既存の凍結台帳を照合・表示するだけです。

## Continuous Research v4

- 研究世代: **7446**
- Production Champion: **baseline-5fdb8dc2ad**
- 最新Research Winner: **signal-g06845-c01-6183c9b064**
- 候補プール: **16モデル**
- 累積研究評価数: **52121**
- 過去データの研究スコアから本番昇格: **無効（禁止）**
- 現在ソース検証: **verified_two_result_sources**
- 本番昇格に利用可能なソース: **YES**

## Research Signal / Portfolio Separation

- Signal分離評価: **初回再評価待ち**

## Historical Replay Accuracy

- 評価回数: **606回** (101〜706)
- Top7平均本数字一致: **1.3647** / random **1.3243**
- Top7近似両側p: **0.293546** / 判定 **not_confirmed**
- 5口平均最大一致: **2.2442** / random **2.4247**
- 5口平均score差 vs random: **-0.1978**
- 3個以上一致券あり: **36.5%** / random **42.9%**
- 4個以上一致券あり: **7.1%** / random **6.8%**
- 何らかの等級当選があった回: **16.50%**
- 用途: **過去回の精度確認専用。v4 Champion昇格の未来OOS証拠には使用しない**

## Historical Reconciliation

- 独立再照合: **606回 / 3030口**
- 当選口数: **127口** (4.191%)
- 参考購入額: **909,000円**
- 公表当選額ベース参考払戻: **175,900円**
- 参考回収率: **19.35%**
- 予測側実績とloto7.csvの不一致: **0件**

## Nested Champion / Research / Random

- Nested評価回数: **120回** (587〜706)
- 平均score Champion / Research / Random: **2.5438 / 2.6234 / 2.7672**
- Research差 vs Champion: **+0.0797** (95% CI -0.1057〜+0.2543)
- Research差 vs Random: **-0.1437** (95% CI -0.3610〜+0.0797)
- Research勝率 vs Champion / Random: **43.3% / 35.0%**
- 選択方法: **各対象回より前の成績のみで事前定義モデルから選択**

## Formal Challenger

- Formal Challenger: **evo-g04766-c01-a63936bd65**
- block id: **e48bc9ec5d6c52c5**
- strict block index: **2**
- block開始対象回: **第702回**
- trusted Future OOS: **5/8回**
- family weight: **0.16666667**
- 必要raw e-value: **120.00**
- 現在の凍結対象回: **第707回**
- Promotion候補数: **1**
- ポリシー: **同一Challengerを8 trusted drawsまで固定し、Champion・事前凍結Random・32-member geometry-matched permutation ensembleの全てに勝つことを要求**

## Strict Future OOS Governance

- ガバナンス版: **strict-oos-governance-v1**
- Matched null版: **matched-permutation-null-v1**
- 凍結済みshadow対象回: **第707回**
- Promotion対象shadow候補数: **1**
- 最終OOS採点回: **706**
- 累積Champion昇格数: **0**
- Uniform Random凍結: **YES** / Matched凍結: **YES**
- strict昇格条件: **8 paired trusted draws / adjusted e-value ≥ 20 / 平均score差 ≥ +0.05 / 勝率 ≥ 55% をChampion・Random・Matched Ensemble(32)の全てで満たす**
- Formal OOS候補: **evo-g04766-c01-a63936bd65**
- Champion比較 trusted: **5回** / Random比較 trusted: **5回** / Matched比較 trusted: **5回**
- 平均score差 vs Champion / Random / Matched: **+0.4780 / +0.6780 / -1.1420**
- 勝率 vs Champion / Random / Matched: **40.0% / 60.0% / 40.0%**
- raw e-value vs Champion: **1.1126**
- raw e-value vs Random: **1.1602**
- raw e-value vs Matched: **0.7596**
- family-adjusted intersection e-value: **0.1423** / threshold **20.0000**
- 現block必要raw e-value: **120.00**
- Random reference valid: **YES**
- Matched reference valid: **YES**

## Matched Permutation Ensemble

- Ensemble版: **matched-permutation-ensemble-v1**
- Ensemble size: **32**
- Promotionで使用: **YES**
- 第707回事前凍結: **YES**
- Ensemble凍結日時(JST): **2026-12-04T23:11:55+09:00**
- member 0（旧single comparator）凍結日時(JST): **2026-12-04T23:11:55+09:00**
- Null構造: **32個の共通数字ラベル置換。各memberは5口のticket overlap / union coverage / portfolio geometryを元Challengerと同一に保持**
- 集約方法: **32 memberのportfolio score平均を1回のMatched Ensemble基準scoreとして使用**
- 旧single Matched: **監査・telemetry用として保持。Production昇格のMatchedゲートはEnsemble平均を使用**
- Ensemble trusted OOS: **5/8回**
- 平均score差 vs Matched Ensemble: **-0.6839**
- 勝率 vs Matched Ensemble: **20.0%**
- raw e-value vs Matched Ensemble: **0.8541**
- family-adjusted intersection e-value: **0.1423** / threshold **20.0000**
- Holdout Ensemble進捗: **13/26 trusted draws**
- Holdout平均score差 vs Matched Ensemble: **-0.1719**
- Holdout勝率 vs Matched Ensemble: **30.8%**
- Holdout e-value vs Matched Ensemble: **0.8943**
- Holdout Ensemble凍結: **YES**

### Ensemble Rank Diagnostics

- Rank診断版: **matched-ensemble-rank-diagnostics-v1**
- 定義: **percentileはnull内mid-rank、MC p=(1 + #null score ≥ Challenger score)/(32 + 1)**
- Rank診断用途: **diagnostic only（Production昇格判定には未使用。sequential e-processを維持）**
- 単回Monte-Carlo permutation p最小値: **0.0303** (= 1/33)
- Rank診断 trusted OOS: **5/8回**
- 直近(第706回) percentile / MC p: **50.00% / 0.5455**
- 直近 observed+null rank: **17.0/33位相当** (null below/equal/above = 15/2/15)
- trusted平均 percentile / 単回MC p平均: **33.44% / 0.7091**
- Holdout Rank診断: **13/26 trusted draws**
- Holdout直近(第706回) percentile / MC p / rank: **56.25% / 0.5455 / 15.0/33位相当**
- Holdout平均 percentile / 単回MC p平均: **50.48% / 0.5431**

### Ensemble Score Vector Audit

- Score vector監査版: **matched-ensemble-score-vector-audit-v1**
- Hash: **sha256**
- canonical float: **.17g binary64 round-trip decimal string**
- 用途: **diagnostic only。Promotion e-process / 閾値は変更しない**
- Formal 32-member reference SHA-256事前確定: **YES**
- Formal reference SHA-256: **03077a7bd23d9fb502ee8143b74dd8a0390adc8042cc1e2017cc57e3583bcd32**
- Holdout 32-member reference SHA-256事前確定: **YES**
- Holdout reference SHA-256: **ee9aec825849907d315883d0f5cdd59664b36347489c7b5fb116ef37f6c43491**
- Formal score vector audit status: **active**
- 直近score vector: **第706回 / SHA-256 bbc765329160ba1070e323cc0b94fbb49eea29e6db3f561988af8d9d82d35c16**
- 直近audit record SHA-256: **ca745ff2d30e1a6542eba38da0485f67b423f5b5388635d95a19c567dacec4a0**
- 直近rank/p replay一致: **YES**
- Holdout直近score vector SHA-256: **4c39700c9d4dfa9a9f0be7726926274af563e84c6d5fc4d0f52afbcf74c5496e**
- Holdout直近rank/p replay一致: **YES**

## Fixed Prospective Holdout

- 状態: **active**
- 固定モデル: **global-g00001-c01-2ac3662ad1**
- 進捗: **13/26 trusted draws** / Matched **13/26**
- 現在の事前凍結対象回: **第707回**
- 平均score差 vs Champion / Random / Matched: **+0.0115 / +0.0015 / -0.5385**
- 勝率 vs Champion / Random / Matched: **46.2% / 53.8% / 38.5%**
- e-value vs Champion / Random / Matched: **0.9738 / 0.9546 / 0.6963**
- Matched reference frozen: **YES**
- 用途: **26 trusted draws固定のprospective診断。途中でconfig変更しない**

## Continuous Runtime

- 最新1回の研究実行時間: **1389秒**
- 直近20回平均: **1018.3秒**
- 累積実測回数: **9283回**
- 実行方式: **終了後、待ち時間なしで次の研究世代へ**
- Git checkpoint: **10世代ごと、または重要イベント発生時**

## Fixed Future OOS Evidence Claim

- Claim status: **not_confirmed_holdout_incomplete**
- 進捗: **13/26 trusted** / Matched **13/26**
- Protocol lock verified: **True**
- Confirmation policy preregistered before first outcome: **False**
- vs Random: mean delta **+0.0015** / win **53.8%** / e **0.9546**
- vs Matched Ensemble(32): mean delta **-0.1719** / win **30.8%** / e **0.8943**
- 26/26完了前は confirmed を出さない。
