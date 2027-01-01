# Advanced Validation Laboratory — 高度な統計研究・運用監査

**目的:** 複雑な予測方法を追加することと、将来の抽せんで実際の優位性があることを区別する。過去の研究結果だけではProductionも登録済みFuture-OOSも変更しない。

## 1. 過去60回の探索済みデータに対する高度な診断

**厳密な時系列比較:** 従来4モデルと新しい5モデルの両方を、各回の結果を使わずに予測してから採点し、第640〜699回を同一のターゲットで比較します。37個の周辺確率に対するBernoulli log/Brier scoresとTop7一致数を使用します。

**モデル選択込みの帰無分布:** 32組の独立公平7-of-37の疑似履歴に両モデルを適用し、最初から学習・予測・評価を再実行します。毎回、2モデルの良い方を選んだ場合の最大平均log-scoreを帰無統計量に使います。良い方だけを選ぶバイアスを考慮した参考比較です。ただし実際の履歴は何度も探索されているため、得られたp値は**確認的な統計的証拠ではありません**。32世界ではp値の最小刻みは1/33です。

**時系列依存への頑健性:** 60回の「5モデル−4モデル」のペア差に対し、長さ4の環状ブロックを2048回再標本化して参考区間を求めます。加えて4×15回の期間別推移とCUSUM型の連続悪化指標を計算します。CUSUMもヒューリスティックであり、有意性検定ではありません。

## 2. 未知の未来結果だけの逐次eプロセス

独立登録済みの5モデル候補が**抽せん前に**保存した37次元ベクトルと、その後2ソースで検証された実結果のみを利用します。時系列・SHAチェーン・凍結日時・実採点の完全監査を先に通します。第701回の事前記録を欠く旧手順の観測数は0です。2027年1月2日から、[別途登録した第707回以降の系列](RESEARCH_CYCLE_RECOVERY.md)で研究を継続しています。第701〜706回に対する遡及採点は行いません。

各回における倍率は以下です。

    e_t = sum(p_t[n] for n in actual seven numbers) / (49/37)

ここでp_t[n]は事前凍結した周辺採用確率であり、各回で37個の合計は7です。抽せんが過去条件付きで一様な7-of-37なら、各nの抽せん率は7/37であるため、倍率の条件付き期待値は厳密に1です。37個の数字をそれぞれ独立に抽せんすると仮定する必要はありません。

E_T=product(e_t)は、この条件付き公平帰無仮説における非負のテストマルチンゲールです。初回登録で固定した単独仮説・閾値20（alpha=0.05）について、経過最大e値が閾値を超えたかを記録します。未知結果は後から追加・作成しません。**e値は当せんの保証でも他モデルとの比較でもなく、自動昇格の根拠にもなりません。**

## 3. 全システムへの接続

- advanced_validation_lab.py：学術的研究と将来の監査。事前登録コードSHAおよび実験条件が変われば停止します。
- `.github/workflows/advanced_validation_lab.yml` は3時間ごと、関連証拠の変更時、PR、手動実行時に検証します。
- 毎時の研究が `always_on_accuracy_research_state.json` に独立検証と直近60回の参考比較を保存し、監査記録に照合用のハッシュを残します。以下の旧手順のファイルは保存時点のまま維持します。
- loto7_agent_output/advanced_validation_lab_registration.json：コード・仮説・パラメータの固定
- loto7_agent_output/advanced_validation_lab_summary.json：4/5モデル比較、fair-world最大統計、bootstrap、未来の逐次e値
- loto7_agent_output/advanced_validation_lab_report.md：説明と条件
- dashboard_status_snapshot.pyとdocs：公開可能な統計指標だけを1つの状態スナップショットに統合し、ブラウザから確認します。

新しい専用workflowがGitへ書き込めるのは上記3つの研究ファイルだけです。Production、Champion、既存v2や継続学習、5モデル候補の登録・凍結履歴、公式抽せんCSVは書き換えません。

## 4. 再現テスト

    python -m pytest -q tests/test_advanced_validation_lab.py tests/test_research_cycle_provenance_recovery.py
    python research_cycle_provenance_recovery.py --repo-root .
    python -m research.accuracy_extension_recovery

32世界の公平疑似抽せんと2048ブロック再標本化はseed固定です。データSHAが同じなら履歴分析は再利用しますが、真正未来の監査とe値計算は必ず再実行します。

**重要:** 高度な研究・計算量の増加だけでロト7の将来の予測能力が向上することは保証されません。
