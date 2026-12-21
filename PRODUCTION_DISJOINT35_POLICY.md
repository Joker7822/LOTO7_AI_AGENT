# Production 5口・35数字完全重複なしポリシー

施行対象：**第702回（2026-11-06）以降に新規発行するProduction予測**。
反映日：2026-10-31 JST。

## 第709回からの本番方式（2026年12月21日決定）

未発行の対象回に `pair-ridge-fixed-v1` を適用する。第709回の抽せん予定日は2026年12月25日。発行済みの5口には手を加えない。

1. `production_subset32` で従来の順位を作る。過去104回のうち、1等の口数と金額が両方「該当なし」の回と初期配置が完全一致した場合に限り、一様順位で1回だけ再計算する。入力不備や再度の衝突では停止する。
2. 既存のv4で5口の配置を作り、`audit_ledger.append_current_predictions` の検証を一時領域で行う。入力履歴、順位、配置、金額と購入に関する制約を確認する。この時点の候補は正式台帳に追加しない。
3. `production_pair_ridge` が直前回までの本数字・ボーナス数字から除外候補666組を比較する。残す35数字のうち共通する数字は口を動かさず、必要な0〜2数字だけを入れ替える。交換後にv4を再実行しない。
4. `production_pair_fixed35` が履歴を再読込し、選択、交換後の配置、発行可能時間、対象回の未発行状態を確認する。`weekly_production_prediction` から最終5口だけを新しい予測IDで台帳に追記する。1口7数字、全5口で35数字の重複なし。
5. `production_pair_evidence` は交換を逆にたどり、元の5口と発行した5口の両方をハッシュで照合する。通常発行、再表示、監視、リモート台帳照合で同じ証拠を使う。

既存の `production_rank_*` と `prediction_ranking.csv` は交換前の点数と順位。最終的な使用数字は `production_final_selected_numbers`、除外数字は `production_final_excluded_numbers` と `production_pair_fixed.excluded` を参照する。発行モデルの識別子は「順位モデル+pair-ridge-fixed-v1+従来のv4配置方式」。正式発行の判定には `weekly_production_prediction_state.json` と `predictions.csv` の一致が必要。

第125〜708回（2015年9月4日〜2026年12月18日）の再計算では、5口中1口以上の当せんが従来の復旧版111回、今回の配置維持版115回、交換後の再配置版94回。直近104回は順に19回、16回、13回だった。今回は運用者の指定による切り替えで、将来の優位性は未確認。Champion、事前登録済みの研究、既存の発行記録、購入設定は変えない。

第702〜704回に使用した方式は回号ごとの一様シャッフル。第705回は賞金学習v2、第706回以降はv4が配置の基準である。過去の台帳は保存されたモデルで検証する。

## 発行の前提
* 新規発行は金曜日13:00以上17:00未満 JSTのみ許可（13:00–15:00が標準の目標枠）。安全なpushのため16:59以降は新規pushを開始しない。13:00〜16:45の15分間隔で未発行を監視し、17:01の最終監査で未発行を検出する。17:00以降の新規発行は禁止。既存の正式発行予測の再表示は新規発行ではない。
* 前回抽せんの独立2ソース検証、ソースCSVのSHA256整合が必須。
* 既発行の同一対象回は上書き・二重発行しない。
* モデルChampionの更新は別の将来OOS昇格ルールのみ。過去再予測の成績は昇格根拠とならない。

## 確認方法

```bash
python -m pytest -q tests/test_production_pair_fixed35.py tests/test_production_ticket_geometry35.py tests/test_weekly_production_schedule.py tests/test_production_publication_status.py
python production_ticket_geometry35.py --verify-canonical --out-dir loto7_agent_output
```

新しい発行回の確認には監視処理の `VERIFIED_PUBLISHED` と対象回を照合する。時間外のスキップや過去回の検証成功を次回の発行成功として扱わない。
