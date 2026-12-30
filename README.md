# LOTO7 AI Agent v4 — Continuous Research + Future OOS Governance

LOTO7履歴を使って研究モデルを**待ち時間なしで連続探索**しつつ、Production Championの昇格は**未来の抽せん結果で事前凍結したshadow候補を評価した時だけ**許可する構成です。

> 予測は当せんを保証しません。過去データを大量に探索して良く見えたモデルを、そのまま本番採用しないことを最優先にしています。

## 第709回以降の本番5口（2026年12月24日更新）

運用者の指定で、未発行の回から案A `pair-ridge-bonus-v2` を採用します。6等のボーナス数字も考慮して除外する2数字を選び、全5口で異なる35数字を使います。正式発行は従来と同じ5口です。

過去584回での当せん回数は案Aと従来方式がともに115回でした。将来の改善は確認できていません。第709〜734回は、従来方式と交換前の結果も正式発行時に比較用に固定し、抽せん後に照合します。

[本番方式と検証手順](PRODUCTION_DISJOINT35_POLICY.md) ｜ [比較状況](STATUS.md) ｜ [最新の正式発行状況](loto7_agent_output/latest_prediction.txt)

### 本番・案Aの除外2数字を自動照合（2026年12月30日導入）

正式発行は重複なしの5口・35数字を継続します。[公開画面](https://joker7822.github.io/LOTO7_AI_AGENT/#production-exclusion)と[累積レポート](loto7_agent_output/prediction_results.txt)では、案Aが除外した2数字に本数字が何個含まれたか、同じ回に6等以上が当たったかを別々に集計します。

第709回（2026年12月25日）は本数字7個がすべて残り、5口はすべて落選しました。この回は導入時に結果が分かっていたため、第710回以降の成績も分けて表示します。集計が予測を変更することはありません。

[無作為選択との比較方法と運用条件](PRODUCTION_DISJOINT35_POLICY.md#本番での除外2数字の照合) ｜ [集計コード](production_exclusion.py)

### 5口で使う数字の重複と当せん確率（2026年12月30日集計）

[9配置の比較・35数字が上限になる理由](research/overlap_study.md) ｜ [理論計算](research/overlap_probability.py) ｜ [過去再現](research/overlap_study.py)

公平で各回が独立した抽せんでは、5口のうち1口以上が6等以上に当たる確率は、重複のない35数字で最大の約18.97%です。20数字に絞って少数の数字を集中して共有すると、2口以上の同時当せんは約0.16%から約3.39%に上がりますが、1口以上の当せんは約14.37%に下がります。

第125〜708回の584回で、案Aの参考払戻額は171,900円でした。重複を含む8配置はいずれもそれを下回りました。本番の5口と事前登録済みの将来検証は維持します。

### 当せん回数と回収率の比較（2026年12月30日集計）

[7方式の検証結果と払戻差の内訳](research/layout_hit_cash.md) ｜ [再現コード](research/layout_hit_cash.py)

第125〜708回の584回を、毎回同じ35数字・5口で再現しました。比較費用は各方式とも876,000円です。
案Aは115回当せんし、参考払戻額は171,900円（回収率19.62%）でした。
5等以上を学習して2口間で最大1個ずつ交換する方式は122回、187,400円（21.39%）でした。差が最も大きかった第333回を除いても案A比で8,000円多い一方、直近104回の差は700円でした。

当落と払戻額を同じ重みで学習した新方式（最大1個ずつ）は120回、167,800円（19.16%）で、当せん回数が増えても払戻額は減りました。いずれも当時の公表額を使った仮想集計です。全方式が赤字で、将来の優位性は未確認です。本番と第710〜734回の事前登録は維持します。

### 同じ35数字を5口にどう配るか（2026年12月30日集計）

[落選の内訳と8方式の比較](research/multi_swap_study.md) ｜ [再現コード](research/multi_swap_study.py)

第125〜708回の584回で、案Aが本数字を7個とも含んだのは384回です。そのうち全口落選した291回を調べると、170回は各口で最多2個一致、121回は3個一致した口にボーナス数字がありませんでした。同じ35数字を無作為に配る場合の落選期待回数は約298.8回です。

2口の間で最大2個ずつ入れ替え、5等以上を学習したリッジ回帰の成績は、6等以上が126回（案Aは115回）、5等以上が47回（案Aは48回）でした。6等以上の新たな当せん35回に対し、案Aで当たっていた24回を失いました。複数の方式を比較した後の結果で、将来の改善は未確認です。本番は案Aを維持します。

[第710〜734回の比較方法を事前登録](research/multi_swap_oos/README.md)しました。正式発行された案Aを基準に同じ35数字を使い、全25回の照合後に集計します。第709回は学習にだけ使用します。読み取り専用の照合コマンドは `python -m research.multi_swap_prospective` です。

### 除外2数字の研究（2026年12月30日更新）

[7方式の比較と全666候補の検証](research/fixed_pair_study.md) ｜ [再現コード](research/fixed_pair_study.py)

第125〜708回の584回を対象に、各回で交換前の5口を共通にして除外する2数字を比較しました。
6等以上の回数は案Aが115回、固定5口の当落を学習する方式が113回でした。
案Aの落選469回のうち325回は、本番の交換手順では666候補全てが落選しました。
本数字を全て残す回数が最多の方式も6等以上は107回にとどまりました。今回の研究から本番の変更は行いません。

### 配置の研究（2026年12月30日更新）

[配置の検証結果と計算方法](research/layout_swap_replay.md) ｜ [正式発行後の照合](loto7_agent_output/prediction_results.txt)

第125〜708回（2015年9月4日〜2026年12月18日）は、各回の直前までの履歴から案Aの最終5口を再現します。
`python -m research.layout_swap_replay` で再計算できます。回号を種とする無作為配置との比較には `--random-control` を指定します。
第709回以降の正式発行分は別集計とし、案Aの選択判断に旧モデルや過去再現の成績を加えません。

| 同じ584回・同じ案Aの初期配置 | 交換方式を選択した回 | 6等以上 | 5等以上 | 4等以上 |
|---|---:|---:|---:|---:|
| 元の配置を維持 | 0 | 115 | 48 | 4 |
| [旧選択ルール](https://github.com/Joker7822/LOTO7_AI_AGENT/blob/1317538f78b30ca82a393d68f1e1a011914b31e6/research/layout_swap_replay.py#L146-L169) | 35 | 115 | 46 | 4 |
| 新選択ルール | 0 | 115 | 48 | 4 |

6等以上が1口でも当たる回を主指標に変更しました。旧ルールと比べて5等以上の取りこぼしが2回減り、案Aを維持した場合と同じ成績になりました。
この比較は探索的な再計算です。本番の発行方法、購入設定、事前記録を使う第709〜734回の検証は変更していません。

## 新モデル ROI-cash v2 を新規Productionに採用（2026年11月22日）

[モデル採用・監査・発行条件・高配当依存の全記録](ROI_CASH_V2_PRODUCTION_ADOPTION.md)

明示的な指定により、**第705回以降の未発行**のProduction 5口への組合せ配置は
`production-ai-ranked35-roi-cash-v2` を使用します。既発行分を再学習・再発行しません。
元のChampionは変えず、公表済みの過去賞金を用いるv2モデルのみを配置に使います。
本番発行直前に同じデータを別途再学習して5口、出典SHA、構成の完全一致を必須にします。

**将来の回収率上昇や予測力は未確認**です。過去の87.47%という回収率は
単発の705,400円に強く依存し、総額でもマイナス132,100円でした。
これは統計的な未来OOS合格ではなく**ユーザー指定の運用ポリシー切替**です。
購入自動化・予算上限解除・抽せん前に確定済みの予測改変は行いません。

## 回収率最優先の全体改修（2026年11月22日）

- [全体設計・回収率主指標・Strict-Pastエージェント・発行済み予測の別監査](ROI_FIRST_SYSTEM.md)
- `roi_first_governance.py` は第2回からの仮想払戻率を計算し、期間別の悪化と配当の偏りを表示します。
- `roi_online_selector.py` は過去に確定した払戻だけで方針を選び、先読みなしの研究用リプレイを生成します。本番の5口は変更しません。
- `roi_operational_risk.py` は仮想購入費、4/13回損益、未確認の将来期待ROIを明示します。自動購入は行いません。
- `research/roi_issued_financial_audit.py` は**正式に発行した予測だけ**の事後照合を別会計にします。実購入実績ではありません。
- 第705回以降の新規本番発行は引き続き承認済みChampion＋組合せAIの5口35数字。厳密な凍結再計算、ROIガード、既発行不変を維持します。

## 予測指標の分離レポートとActions負荷の整理

- [一致数・ランダム対照・確率校正関連・参考払戻の4区分と運用方針](PREDICTION_EVALUATION_AND_WORKFLOWS.md)
- python evaluation_scorecard.py --format markdown で、既存の履歴・将来校正・照合済み参考払戻を読み取り専用で集計します。
- python workflow_inventory.py で49個のGitHub Actionsのcron・依存関係を棚卸しできます。
- ブラウザ監視の定期スナップショットは30分間隔、結果照合とProduction発行のみ即時通知を残します。将来予測の精度改善や実現収益を主張しません。

## v4の基本構造

### 1. Continuous Research

- 研究Winnerを次世代の親に継承
- 1世代あたり局所変異と大域random restartを混在
- 30 / 60 / 120回窓で研究スコアを比較
- 上位モデルを `candidate_pool.json` に保存
- 研究予測5通りは各世代で更新
- 研究終了後はsleepせず次世代へ進む

過去データの研究スコアは**探索順位専用**です。Production Champion昇格には使いません。

### 2. Frozen Shadow Models

新しい抽せん結果を取り込んだ時点で、次回用のshadow候補を最大6モデル選び、各モデルの5通りを事前凍結します。

- `loto7_agent_output/shadow_registry.json`
- Championの5通りも同時に凍結
- 同じ対象回について後から書き換えない

### 3. Future OOS Evaluation

次の抽せん結果が取得されたら、凍結済みshadowとChampionを**実際に未知だった未来の結果**で比較します。

- `loto7_agent_output/shadow_oos_results.csv` — append-only OOS結果
- `loto7_agent_output/oos_candidate_state.json` — 累積OOS証拠

単一ソースしか検証できない抽せん結果は記録には残しますが、Champion昇格の統計証拠には数えません。

### 4. Production Promotion

Production Championの昇格条件は以下です。

- 信頼済み未来OOS: 8回以上
- anytime-valid e-process の e-value: 20以上
- Championに対する平均複合score差: +0.05以上
- OOS勝率: 55%以上
- 直近の抽せん結果が `verified_two_result_sources`

過去30/60/120回バックテストの結果だけでは**昇格しません**。

## 過去回の回別予測・精度確認

`historical_replay.py` は、過去の各抽せん回を順番に再生して精度を確認します。

- 第101回以降を標準評価対象とする
- 対象回 `t` の予測時には **`t` より前の履歴だけ**を使用
- 対象回の当選結果は5口を固定した後にだけ照合
- 固定baseline設定を使うため、研究Winnerを後から過去へ当てはめるselection leakageを避ける
- Top7の平均本数字一致数を理論random平均と比較
- 5口ポートフォリオの最大一致数、平均一致数、3個以上/4個以上一致率、複合scoreを評価
- 各回32個のrandom 5口ポートフォリオと同条件比較
- 1〜6等の等級も回別・口別に記録

出力:

- `loto7_agent_output/historical_round_predictions.csv` — 各回×5口の予測と一次照合
- `loto7_agent_output/historical_round_accuracy.csv` — 各回のTop7/5口精度とrandom比較
- `loto7_agent_output/historical_replay_summary.json` — 累積指標
- `loto7_agent_output/historical_accuracy_report.md` — 人間向け精度レポート

### 過去予測の独立照合

`historical_reconcile.py` は `historical_round_predictions.csv` に埋め込まれた実績値をそのまま信用せず、`loto7.csv` を別に読み直して各予測を再照合します。

- 基準回 / 対象回 / 予測5口を追跡
- 本数字・ボーナス数字の一致数を再計算
- 1〜6等を再判定
- 各回で公表された1口あたり当選金額を参照
- 1口300円として参考購入額・参考差引を記録
- replay側に埋め込まれた実績と `loto7.csv` が不一致ならfail closed
- 金額は過去の公表配当を使う参考値で、実際に購入していた場合の実現損益とは区別

追加出力:

- `loto7_agent_output/historical_reconciliation.csv` — 1口単位の独立照合台帳
- `loto7_agent_output/historical_reconciliation_summary.json` — 照合・等級・参考金額集計
- `loto7_agent_output/historical_reconciliation_report.md` — 人間向け照合レポート

### Nested Champion / Research / Random比較

`nested_replay.py` は、現在のResearch Winnerを過去へ後付けせず、v2時点で事前定義されていた `baseline / stable / balanced / adaptive` の4モデルから、各対象回より**前に確定していた予測成績だけ**でResearchモデルを選びます。

標準では直近120回を対象に、次の3者を同条件で比較します。

- Champion reference: baseline
- Nested Research selector: 過去時点で選ばれた事前定義モデル
- Random reference: 各回32個のrandom 5口ポートフォリオ平均

評価指標は平均最大一致、1口平均一致、3個以上/4個以上一致回率、複合score、ResearchのChampion/Randomに対するscore差、回別勝率、deterministic bootstrap 95%信頼区間です。

出力:

- `loto7_agent_output/nested_replay_rounds.csv`
- `loto7_agent_output/nested_replay_summary.json`
- `loto7_agent_output/nested_replay_report.md`

historical replay / reconciliation / nested replayはすべて**精度確認用の診断**です。v4 Production Championの昇格条件である未来OOS証拠には加算しません。

`loto7.csv` または関連予測ファイルのSHA・評価条件が変わった時だけ再計算し、同じデータではcache判定でスキップします。

## GitHub Actions構成

`.github/workflows/` には多数のworkflowがあります（2026-10-31時点で49本）。workflow数は変更され得るため、現行の全件は [`.github/workflows/`](.github/workflows/) を参照してください。継続研究とCIの中核は次の2本です。

- `.github/workflows/continuous_loto7_v4.yml` — 継続研究・OOS評価・過去回精度replay・独立照合・nested比較・監査
- `.github/workflows/ci.yml` — コード変更時のcompile / pytest / retired-integration guard

補助・診断・本番運用workflowとして、以下も存在します。

- `.github/workflows/champion_calibration_oos.yml`
- `.github/workflows/champion_ranking_calibration.yml`
- `.github/workflows/friday_result_check_watchdog.yml`
- `.github/workflows/joint_set_research.yml`
- `.github/workflows/publish_production_now.yml`
- `.github/workflows/signal_expert_attribution_oos.yml`
- `.github/workflows/signal_meta_research.yml`
- `.github/workflows/strict_oos_bootstrap.yml`
- `.github/workflows/weekly_production_publisher.yml` — 金曜13:17 JSTの通常Production発行。遅延時も17:00未満に限り復旧可能（push開始は16:59未満）
- `.github/workflows/weekly_production_fallback.yml` — 金曜14:23 JSTのProduction fallback。17:00 JST以降の新規freezeは禁止

旧v3の `weekly_loto7.yml` と、一回性の `start_continuous_now.yml` は削除しています。

`Continuous LOTO7 Research v4` は1ランナー内で約4時間研究を繰り返し、正常終了時に次のランナーを起動します。毎日02:00 JSTのスケジュールは回復用です。

公開結果サイトへのアクセスは研究世代ごとには行わず、通常は最大1時間間隔です。金曜日20〜21時台は新結果待ちのため10分間隔・最大90分再試行します。


## Production 5-ticket geometry (effective only for new rounds >= 702)

The canonical Friday Production publisher uses **five nonoverlapping
uniformly sampled 7-number tickets (35 distinct labels)** starting **only
for new, never-before-frozen draw #702 and later**. The 2026-10-30 #701
publisher path and all already-issued immutable ledger predictions continue
unchanged. Existing Champion configuration, preregistered #701 geometry
research and all strict Future-OOS freeze/grade ledgers are protected.

- Policy: `production-disjoint35-layout-v1`, implemented in
  `production_ticket_geometry35.py`, called from
  `weekly_production_prediction.py` **only after its existing frozen-ledger
  early return**. The candidate ticket CSV is a mutable output view; actual
  Production evidence is the existing append-only `predictions.csv`.
- Generation: seeded unbiased permutation of the 37 labels, partition
  the first 35 into five seven-number tickets. Each ticket is unique and
  tickets have **zero** interticket number overlap.
- Preconditions: Friday **13:00 inclusive to 17:00 exclusive JST** publication gate (push must start before 16:59 JST),
  target >= 702, fresh latest-draw CSV hash, matching secondary
  independently verified result source, and existing ledger not frozen.
  Failure stops new publication; it never rewrites a past prediction.
- Model accounting: prediction `model_version` includes **Champion
  signal identity + separate ticket-geometry policy version**, without
  changing `model_champion.json` or using this policy as Champion/OOS
  promotion evidence. An existing shadow Champion's research tickets
  may have different geometry and are NOT presented as evaluations of this
  new Production ticket layout.
- Selection: under a fair 7-of-37 model the exact composite expectation
  of the 35-number disjoint layout (~2.95215) exceeds that of an anchor
  shared by two tickets (~2.94171). The previously observed historical
  random-anchor high score is not a future-predictive edge. This is a
  **coverage optimization, not a number prediction breakthrough**.
  First-prize odds for five distinct tickets stay at
  `5/C(37,7)`; winning/profit is **not guaranteed**.

## Production source snapshot / fixed holdout

### Production source snapshot

金曜13:00以上17:00未満 JSTのProduction publisherは `fetch_validate.py --production-snapshot` を使用します。
このモードは**直前の確定済み抽せん回を2ソースで検証**しますが、当日のまだ存在しない抽せん結果をfreshness要件として要求しません。
通常発行は金曜13:00〜15:00 JSTを目標にします。遅延時は13:00〜16:45 JSTに15分間隔の監視および研究完了イベントから復旧を試みます。
新規発行の期限は17:00 JST（17:00未満）です。安全なpushのため16:59 JST以降は新規pushを開始しません。17:00以降は新規発行せず、17:01の最終監査で未発行を検出します。正式発行の成功判定はリモートの正規台帳による照合です。既存の正式発行予測の再表示は新規発行と区別します。

### Fixed Future OOS holdout

26 trusted drawsの固定holdoutは途中でリセットしません。
`locked_candidate_version`、`locked_config`、開始回、26回horizon、confirmation policyをcanonical JSON化し、
SHA-256を `future_holdout_state.json` の `protocol_lock_sha256` に固定します。
途中変更を検知すると `invalid_protocol_drift` となり、holdout採点を継続しません。

`future_holdout_evidence.py` はRandomと32-member Matched Ensembleを別々に追跡します。
**26/26 trusted drawsが完了するまでは必ず `not_confirmed_holdout_incomplete`** とし、
完了後に両比較が既存Production閾値（平均score差 >= +0.05、勝率 >= 55%、e-value telemetry >= 20）をすべて満たした場合だけ
`confirmed_operational_future_oos_edge` とします。
これは運用上のprospective confirmation ruleであり、portfolio e-processの数学的妥当性そのものを証明する主張ではありません。また、既存の固定holdoutでは `confirmation_policy_registered_at_trusted_draws=4`（結果4回を確認後に最終確認ルールが登録）と記録されています。そのため**26回に達しても、このholdoutを「最初の結果より前に確認ルールを登録した厳密な確認的証拠」とは主張しません**。結果は診断として保持し、固定台帳はリセットしません。

## Git checkpointとCI負荷

研究計算は連続しますが、Gitへは原則**10世代ごと**にcheckpointします。新データ取得・OOS採点・shadow凍結・Champion昇格など重要イベント時は即checkpointします。

CIは以下の変更時だけ起動します。

- Pythonコード
- `tests/**`
- `requirements.txt`
- workflow定義

`STATUS.md` や `loto7_agent_output/**` だけの自動checkpointではCIを起動しません。

## 主な出力

### Production

- `loto7_agent_output/model_champion.json`
- `loto7_agent_output/candidate_tickets.csv`
- `loto7_agent_output/latest_prediction.txt`
- `loto7_agent_output/predictions.csv` — append-only

### Research

- `loto7_agent_output/v4_research_state.json`
- `loto7_agent_output/candidate_pool.json`
- `loto7_agent_output/v4_research_evaluation.json`
- `loto7_agent_output/research_candidate_tickets.csv`
- `loto7_agent_output/latest_research_prediction.txt`

### Historical Accuracy / Reconciliation / Nested

- `loto7_agent_output/historical_round_predictions.csv`
- `loto7_agent_output/historical_round_accuracy.csv`
- `loto7_agent_output/historical_replay_summary.json`
- `loto7_agent_output/historical_accuracy_report.md`
- `loto7_agent_output/historical_reconciliation.csv`
- `loto7_agent_output/historical_reconciliation_summary.json`
- `loto7_agent_output/historical_reconciliation_report.md`
- `loto7_agent_output/nested_replay_rounds.csv`
- `loto7_agent_output/nested_replay_summary.json`
- `loto7_agent_output/nested_replay_report.md`

### Future OOS Governance

- `loto7_agent_output/shadow_registry.json`
- `loto7_agent_output/shadow_oos_results.csv`
- `loto7_agent_output/oos_candidate_state.json`

### Audit / Runtime

- `loto7_agent_output/actual_results.csv`
- `loto7_agent_output/reconciliation.csv`
- `loto7_agent_output/prediction_results.txt`
- `loto7_agent_output/execution_metrics.csv`
- `STATUS.md`

## データ取得・検証

- 主取得元: 楽天×宝くじ ロト7バックナンバー
- 優先クロスチェック元: みずほ銀行 当せん番号案内
- フォールバッククロスチェック元: 楽天銀行 当せん番号案内 / 埋め込みbacknumber
- スケジュール確認: 宝くじ公式サイト

みずほ側が取得できない場合は楽天銀行側を試し、対象回・本数字・ボーナス数字・取得できる場合は抽せん日まで一致した時だけ `verified_two_result_sources` とします。解析可能な第2ソースが主取得元と食い違った場合はfail closedです。どちらの第2ソースも機械解析できない場合は `degraded_single_result_source` とし、研究は継続しますがProduction昇格用OOS証拠には数えません。

詳細は `VALIDATION.md` を参照してください。

## ローカル検証

```bash
python -m pip install -r requirements.txt
python -m pip install pytest
python -m compileall -q .
python -m pytest -q

python fetch_validate.py --csv loto7.csv --max-attempts 1 --interval-seconds 0
python historical_replay.py --csv loto7.csv --out-dir loto7_agent_output --if-stale
python historical_reconcile.py \
  --predictions loto7_agent_output/historical_round_predictions.csv \
  --loto-csv loto7.csv \
  --out-dir loto7_agent_output \
  --if-stale
python nested_replay.py --csv loto7.csv --out-dir loto7_agent_output --last-n 120 --if-stale
python loto7_v4_runner.py --csv loto7.csv --out-dir loto7_agent_output
python audit_ledger.py \
  --loto-csv loto7.csv \
  --tickets-csv loto7_agent_output/candidate_tickets.csv \
  --out-dir loto7_agent_output \
  --status-md STATUS.md
python prediction_report.py --loto-csv loto7.csv --out-dir loto7_agent_output
python v4_status.py
```

### 台帳と集計の分離（2026年12月30日）

R25の事前登録対象である `audit_ledger.py` は登録時の内容を維持します。台帳照合を終えたら `python prediction_report.py` で等級別成績、落選内訳、除外数字、配置比較を含む `prediction_results.txt` を生成します。集計は照合済みCSVを読み取り、台帳と事前記録を更新しません。

R25の検証は `python -m research.r25_prospective --mode verify` で行います。第708〜733回の固定期間で事前記録が欠けた回は欠測のまま扱い、結果判明後の補完や期間延長は行いません。

## 注意

ロト7は確率的な抽せんです。バックテスト改善や研究世代数の増加は、将来の当せんを保証しません。v4は、探索量を増やすことよりも**未来OOSで再現した改善だけを本番採用する**ことを重視しています。


## 🌐 AIエージェントのブラウザダッシュボード

学習世代、検証済み抽せん、3つの将来検証、5つの監査役、対応事項をスマートフォンからも確認できる読み取り専用画面を追加しました。

- 画面URL（GitHub Pagesを有効化後）: https://joker7822.github.io/LOTO7_AI_AGENT/
- [GitHub Pagesの初期設定・操作手順](docs/README.md) — 初回のみ Settings → Pages → Deploy from a branch → main /docs を設定します。
- 状態JSONは公開mainから2分ごとに更新されます（CDN反映には時間差があります）。本番予測番号・秘密情報は公開画面に表示しません。
- 過去研究の比較と将来の独立検証は明確に区別し、精度向上が証明されたと誤表示しません。


## 高度な統計検証ラボ

複数モデルの選択バイアスを含む公平抽せん実験、時系列ブロック再標本化、未来の事前凍結予測に対する厳密な逐次e値を追加しました。過去研究と本当の未来の証拠を区別します。

- [統計と安全上の設計](ADVANCED_VALIDATION_LAB.md)
- [統合ブラウザダッシュボード](https://joker7822.github.io/LOTO7_AI_AGENT/)
- 既存のProduction・Champion・登録済み将来検証の台帳には変更しません。


## 自律研究とオンライン文献検索

研究エージェントが1時間ごとに既存の研究・将来検証・ソース状態を監査し、6つの重点作業を巡回します。約6サイクルに1回、[Crossref公式API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)（取得できない場合はOpenAlex）で予測校正や逐次統計検定などの新しい公開論文を検索し、書誌メタデータだけを未検証の研究候補として保存します。

- [常時活動と文献検索の設計・安全ルール](ALWAYS_ON_ACCURACY_RESEARCH.md)
- [ブラウザダッシュボード](https://joker7822.github.io/LOTO7_AI_AGENT/)

登録済み将来検証・Production・Championは変更しません。毎時の実行はGitHub Actionsのベストエフォートで、実行遅延とネットワーク障害は可視化します。


## 第20回以降の全回・自動ウォークフォワード再検証

**モデル更新・コード変更・抽せんデータ追加など、mainの全更新時**に
第20回から最新の独立検証済み回まで再予測する
`round20_change_replay.py` と専用GitHub Actionsを追加しました。
定期実行は**毎日09:25 JST頃**。現行Champion、35数字方式、
Top1を2口だけ共有する34数字方式を同じ対象回で比較し、
自律学習済みの研究ソースが存在すれば別枠で参考評価します。

既存モデルは直前20回以上を必要とするため、第20回は
**19回分の一様コールドスタート**、第21回から学習モデルを利用します。
過去の全回を現在のモデルで再計算した結果は、真の将来OOSとは
明確に区別し、ProductionやChampionを自動変更しません。

[詳細・出力形式・科学的制限](ROUND20_CHANGE_REPLAY.md)。

## 自律学習・研究用ソース自己改変・将来OOSでの自動昇格

既存の自律進化ラボの**独立照合済み学習履歴**を、
自律的に書き換わる研究用Pythonソースへ変換する
`autonomous_self_rewrite.py` を追加しました。
学習候補の統計値は再計算し、GitHub Actionsが研究専用の
`research/autonomous_generated/` の2ファイルに限って自動コミットします。

本番Championの将来OOSに基づく**自動昇格**は、既存の厳格な
Champion・Random・32組のPermutation Ensemble対照条件を維持します。
研究で自己生成したコードは直接本番に読み込ませません。
詳しくは [AUTONOMOUS_SELF_REWRITE.md](AUTONOMOUS_SELF_REWRITE.md)。

## 高度な研究意思決定コア（4専門エージェント横断）

既存のデータ照合、校正、未来OOS、文献審査の4専門エージェントを
**一つの証拠グラフ・矛盾検出・依存関係付きタスク計画**へ統合する
`research_intelligence_core.py` を追加しました。GitHub Actionsの
定期実行で、最新の根拠SHA256、研究判断上位3件、先行条件・担当を
機械可読なJSONとMarkdownとして生成します。

独立照合が失敗した抽せんは多数決で信頼済みに格上げせず、
過去スコアやDOI情報だけでChampionを自動変更しません。
これは**根拠付きの研究判断の高度化**であり、LOTO7当せん数字を
高精度に予測できるようになったという主張ではありません。

詳細: [研究知能コアの構造と安全性](RESEARCH_INTELLIGENCE_CORE.md)。

## 自律研究の優先アクション・データ品質の自動改善

監査済み研究優先キューに基づき、**書誌情報が不一致・未確認・片側確認のみ**
の論文をCrossref/OpenAlexで優先再照合します（最大3件/回のうち
1件を優先、残りは全件巡回）。旧キューのSHA不一致なら信頼せず停止します。

また**4時間ごと**に第1回からの抽せんデータを、数字・抽せん回・日付・
独立2ソース・研究科学レポートのSHAで監査します。
公式の第701回抽せん**前**は第700回が最新でも正常として扱い、
実際の公表遅延や統計レポートの更新遅延だけを検出します。
既存の安全な復旧ワークフローのみ自動起動し、4時間の重複起動制限をかけます。

[自律研究の優先アクション・データ品質の自動改善](AUTONOMOUS_RESEARCH_PRIORITY_QUALITY.md)

## 「要確認事項」を自動調査・研究側で改善

ダッシュボードの警告を監査し、整数オーバーフローなどの
**修正可能な原因は別バージョンの研究用コードで改善・比較検証**します。
今回の `pair_context` 旧int8問題には
`pair-context-wide-int-v2-research-only` を実装し、
最新120回の過去予測比較とSHA付きの修復レポートを自動生成します。

26回の事前登録将来OOSがまだ7/26回という「要確認」は
正常な**結果待ち**であり、事後予測や自動昇格で解消したように
見せません。Productionのモデルは変更せず、警告も隠しません。

[自動改善の監査レポートと仕組み](WATCH_AUTO_IMPROVEMENT.md)

## 研究サイクル更新遅延の自動復旧

第700回の抽せん結果に対し高度科学レポートが第699回に残っていた
データSHA不一致を検出・修復する連携を追加しました。登録済み
高度統計検証を**3時間ごと**に実施し、成功したら
**自律研究監査を再開**します。原因はGitHub Actionsの実行概要に
表示し、研究予算800/800や第701回凍結予測を変更しません。

[原因・復旧手順・安全性](RESEARCH_CYCLE_RECOVERY.md)

## 新着研究を2時間ごとに自動収集・照合し、研究判断に活用

CrossrefとOpenAlexの検索APIで最新180日分の論文候補を
**2時間ごとに新規発見**し、DOI/タイトル/発行年を
両サービスの詳細情報で独立照合する
`frequent_online_research_feed.py` を追加しました。
新着候補から生じた**人間による方法論レビュー課題**だけを
統合研究知能コアに反映します。未確認候補は自動採用しません。

[頻繁なオンライン収集・検証・実用化の運用手順](FREQUENT_ONLINE_RESEARCH_FEED.md)

## オンライン研究文献をCrossref・OpenAlexで自動巡回照合

オンライン論文の検証を**全候補に届く巡回型**へ強化しました。
独立API2社でDOI・タイトル・発行年を検査し、
未照合/不一致/2ソース一致/過去の一致を区別して保存します。
6時間ごとに3件ずつ検証し、16件なら約6サイクルで全候補を巡回します。
研究レポートが古くても書誌照合だけは動作します。

- [自動検証手順と監査レポート](ONLINE_LITERATURE_AUTO_VERIFICATION.md)
- [自動検証のActions実行履歴](https://github.com/Joker7822/LOTO7_AI_AGENT/actions/workflows/online_literature_auto_verify.yml)

書誌情報の一致は査読・全文検証やLOTO7の予測能力を意味しません。
本番Champion・将来OOS・研究試行予算は変更しません。

## オンライン収集データの横断分析と安全な実用化

Crossref/OpenAlexの収集済みDOI・論文タイトル・発行年・二重ソース照合記録を
**出典SHA検証→テーマ別集計→信頼度別整理→固定の運用検証手順**へ変換する
`online_research_intelligence.py` を追加しました。

GitHub Actionsで6時間ごとに自動実行し、研究データの鮮度、未照合DOI、
研究試行予算と安全な次の作業をJSON/Markdown/CSVで提供します。
文献の全文を読んだことや予測精度向上を装わず、既存Championや
未来OOSの予測・凍結結果は書き換えません。

手順: [ONLINE_RESEARCH_INTELLIGENCE.md](ONLINE_RESEARCH_INTELLIGENCE.md)。

## 4体の専門自律研究エージェント

既存の研究コーディネータを補強するため、独立実行の専門エージェントを
**4体追加**しました。GitHub Actionsが6時間ごと（ベストエフォート）に
4つのジョブを動かし、各エージェントが監査結果をJSON/Markdownとして保存します。

- `source_sentinel`: 抽せん結果の2ソース検証、CSV SHA、研究ガード鮮度。
- `calibration_analyst`: 過去の校正、理論一様基準、統計的な限界。
- `prospective_custodian`: 26回holdout、Joint Set v2、35数字研究の未来凍結監査。
- `literature_examiner`: オンライン論文の独立照合、未承認手法の採用防止。

詳細: [専門エージェント4体の運用・制約](AUTONOMOUS_RESEARCH_SPECIALISTS.md)。

追加エージェントは**読み取り専用**です。Production・Champion・既存の
第701回凍結予測・登録済み将来OOS・研究試行予算に触れず、
予測精度の改善を自動的には認定しません。

## オンライン研究成果を運用に反映する監査

研究文献のテーマを、実際のデータ鮮度・論文根拠・厳密な事前凍結・
将来OOS・券の配置方式の品質監査につなぐ**読み取り専用の運用監査**を追加しました。

- [オンライン研究の運用監査と安全な実用化](ONLINE_RESEARCH_OPERATIONAL_AUDIT.md)
- `online_research_operational_audit.py` は毎日GitHub Actionsで運用上の
  ブロッカーと対処方針をレポート。現行データ第700回と研究レポート第699回の
  古い証跡を識別し、古い分析を本番昇格の証拠にしません。
- 本番Champion・発行済み予測・OOS台帳・研究試行予算は変更しません。
  論文の全文検証・方法論レビュー・事前登録・未知の将来成績なしに
  予測精度が向上したとは扱いません。

## AI論文レビュー・実験設計エージェント

オンライン収集したCrossref/OpenAlexの論文候補をSHA連結の活動証跡で確認し、**タイトル・DOI・発行年だけに基づく一次評価**を行います。6種類の研究テーマに分類して、仮説・公平な基準・過剰適合対策・中止条件を含む**未承認の実験計画書**を自動起案します。全文を調査した査読や、実際の実験・将来登録を自動実行する機能ではありません。

- [研究レビュー・実験設計の仕様](RESEARCH_LITERATURE_PIPELINE.md)
- 新規研究出力: research_literature_reviews.json / research_experiment_proposals.json / research_literature_review_report.md
- WAIT_FOR_NEW_DATAモードでは既存の試行予算を増やさず、Production・Champion・既存Future-OOSを変更しません。

## 研究論文の検証と限定的な自己修復

毎時の研究エージェントに、[論文のDOI・年・タイトルをCrossref/OpenAlexで照合し、公平抽せんの模擬データで統計手法を点検する機能](RESEARCH_EVIDENCE_RESILIENCE.md)を追加しました。通信時の一時的な503/429などを限定回数で再試行し、壊れた**派生研究レポートだけ**を検証済み元台帳から再構築します。

論文の本文・再現実装を検証済みとは見なしません。実抽せん結果の変更、研究ガードの変更、将来登録済みFuture-OOS、Champion、Productionの無断変更、未承認コードの自動実行・マージは行いません。


## オンライン研究から実用化判断までの科学ゲート

オンラインで収集した論文候補を独立照合し、既存の512世界の公平抽せん実験を理論値と照合して、**次に何を検証すべきか**を自動整理します。論文本文の評価・実験実行・Production採用は未承認のまま維持し、既存のFuture-OOSや研究予算を保護します。

- [研究成果の実用化ゲートと検証ルール](RESEARCH_APPLICATION_GATE.md)
- [ブラウザダッシュボード](https://joker7822.github.io/LOTO7_AI_AGENT/)


## 自律研究エージェントの優先順位付け

オンライン論文レビュー・2サービス照合・公平な抽せんの合成検査・研究承認ゲートに続き、**次に何を調査すべきか**を自動的に決める研究プランナーを追加しました。抽せんの2ソース照合待ちやデータの更新遅延を優先し、同じデータを無制限に再学習することはありません。

- [自律研究の優先順位・安全ルール](RESEARCH_AUTONOMY_ORCHESTRATOR.md)
- [自律研究の状況](https://joker7822.github.io/LOTO7_AI_AGENT/)

各候補は承認前の研究作業であり、Future-OOSやProductionの内容・予測精度が改善したことを意味しません。
