# 研究サイクル更新遅延の安全な自動復旧

## 2027年1月2日の復旧

2026年10月24日の[実行記録](https://github.com/Joker7822/LOTO7_AI_AGENT/actions/runs/40087574992/job/120853530211)では、第699回を想定したテストが第700回までの履歴を読み、保存前に5件失敗しました。第701回開始の旧手順は採点を終了しました。当時の事前記録を再作成せず、第701〜706回をこの候補の将来成績から除きます。他の検証の記録はそのまま保持します。

毎時の研究では、同じ候補モデルで第707回から別途保存した[初回事前記録](loto7_agent_output/science_recovery_v2_initial.json)を起点に検証します。2系統の結果、各回の事前記録と照合履歴、次回の抽せん日、登録時のコード、研究予算を確認します。照合待ちの回を飛ばして集計することはありません。

- `original_protocol_status` は旧手順の状態です。新しい検証が進んでも旧台帳への書き込みは許可されません。
- `status` が `READY_FOR_BOUNDED_RESEARCH` なら毎時の研究が進みます。Actionsの出力では `status` が旧手順、`research_status` と `ready` が毎時の研究を表します。
- [研究状態](loto7_agent_output/always_on_accuracy_research_state.json) の `continuation.forward` が第707回からの実測、`continuation.historical_exploratory` が直近60回の参考比較です。記録と最新の監査結果が一致する場合に限って画面に表示します。
- 再計算する際は毎時の研究を実行します。旧手順の初回記録や登録済みのモデルには変更を加えません。

## 原因（2026年10月29日時点）

- 第700回の抽せんデータ・2ソース検証と研究予算ガードは、同じ
  `fa6ee78c...` SHAに更新済みです。
- しかし登録済みの高度統計検証レポート
  `advanced_validation_lab_summary.json` は
  **第699回の `5e4fa6...` SHA**のままです。
- 1時間ごとの`always_on_accuracy_research.yml`は、古い科学
  レポートを新しいデータへ流用することを拒否し、
  研究活動レポートの更新も停止していました。
- 独立した2時間ごとのオンライン論文検索は別経路なので、
  この問題が直接停止させるものではありません。
- また従来は登録済み高度統計検証が**土曜日の週1回**中心で、
  新しい検証済みデータが来ても復旧が遅れることがありました。
- GitHub Actionsの`GITHUB_TOKEN`でプッシュされたコミットは、
  通常の`push`トリガーで他のActionsを連鎖起動しません。

## 2026年10月時点の更新処理

1. **登録済み高度統計検証**：`advanced_validation_lab.yml`を
   3時間ごとのチェックへ増強。新しい信頼済みデータでは既存
   `advanced_validation_lab.py`が、元の統計手続き・コードSHA
   をチェックし、最新CSV SHAのレポートを生成します。
   同じデータSHAの歴史的32-world計算は既存のキャッシュを再利用。
2. **研究サイクル**：登録済み高度統計検証workflowが
   `success`で完了すると、`workflow_run`から
   1時間ごとの研究サイクルを追加起動します。通常の
   1時間ごとのcronも継続します。
3. **自動判断**：`research_cycle_provenance_recovery.py`が
   最新抽せん結果・2ソース照合・研究予算のデータSHA・
   高度科学レビューのデータSHAを横断比較。
   `REFRESH_REGISTERED_SCIENCE`と
   `WAIT_FOR_INDEPENDENT_SOURCE`、
   `WAIT_FOR_RESEARCH_GUARD`、
   `READY_FOR_BOUNDED_RESEARCH`を別々に記録します。
4. **活動証跡**：高度科学レビューが現在のSHAに追いついてから、
   既存のSHA連結研究journalへ新しい監査サイクルを記録します。
   完了前は更新したように見せず、GitHub Actionsのsummaryへ
   明確な停止理由を表示します。

## 安全な待機と故障の違い

`WAIT_FOR_NEW_DATA` は、新しい抽せん結果を確認するまで同一履歴の追加探索を待つ状態です。
試行数と上限は `research_cycle_guard.json` に記録されています。
一方、`always_on_accuracy_research_state.json`の監査・研究
計画・文献管理は新しいデータSHAの科学根拠が追いついた後、
学習予算とは独立して更新可能です。

この復旧は、研究予算のリセット、過去のモデル選択、
Champion自動昇格、発行済みProduction券、
第701回の凍結ベクトル・将来26回OOSの採点を**実行しません**。

## 検証

```bash
python -m pytest -q tests/test_research_cycle_provenance_recovery.py
python research_cycle_provenance_recovery.py --repo-root .
```

GitHub Actions:
- [登録済み高度統計検証](https://github.com/Joker7822/LOTO7_AI_AGENT/actions/workflows/advanced_validation_lab.yml)
- [1時間ごとの研究サイクル](https://github.com/Joker7822/LOTO7_AI_AGENT/actions/workflows/always_on_accuracy_research.yml)

GitHubスケジュールはベストエフォートで、指定時刻の実行は
保証しません。科学レポートの再計算が失敗した場合は
高信頼の古い科学結果を捏造せず、停止理由を残します。
