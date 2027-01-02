# 第2統合候補：追加回帰の接続と独立検証（正式配布HOLD）

対象コード: 2f1936140cebe299caa9dcd46dc0319425dd9a02。旧候補 d19735fdf15868c20afdb46cb93fb703c724597c。ドッツ最新 26be381ee45746015afad8ef2d8270d7e34c185c の追加1コミット（必須XLSM部品の完全性検査）を3ファイル単位で反映。収集器 blob 695be1ba8d716814432a977c56c6d070199b07cf、元回帰 blob 90b41e58710cab1bafff6e2192c5a9bcb7378b62 の一致確認。

既存Linux static jobに、4モードUI・fixture binding・stage publication・trial pipeline・PowerShell HOME変数・CI receipt・G26 native・二面社会保険・事前収集・job join・結果照合の11本を追加登録。既存のコマンドを削除せず、windows_compat以降の全ワークフロー文字列が変更前と同一であることを確認。新CI blob de8df21cdc565f3275cbedea51ffb6f4429b609b。CI未起動、実行合格の意味ではない。

## 独立Linux実行

- 前回の固定builder抜粋およびUI試験を再使用し、4/4合格（openpyxl 3.1.5）。全builderの実行ではない。
- 最新capture_integration_pretest.py と join_pretest_jobs.py を隔離一時領域に再構成し、git hash-object が上記収集器blobおよびjoin blob 9088ce2045eed4cec5b3839a163b25282769481d と一致することを確認。独立unittest 9/9合格。非実行性の合成ZIPだけを用いた。通常stored、deflate、3必須部品それぞれ空、CRC破損、同名重複、非許容BZIP2、別Runner、既存証跡非上書き、同一attempt照合と旧attempt拒否。合成サブケースを件数に重複加算しない。
- GitHubの直接git ls-remoteは名前解決に失敗。コネクタによるファイル取得と上記限定試験のみ実施。リポジトリ全回帰、Windows、実Excel、VBA、Reader EXEは今回未実行。

## 実機接続の残課題

現行PR #9の実機stepは生成/bind/比較が単一stepで、前段票の独立保存を行わない。次は隔離した実機経路において生成/bind/事前収集、前段票の別artifactへの保存、既存名のparity stepという順序を検討する。同一実checkout SHA、run/attempt、job、前後workbook hash、前段artifact保存成功を必須とし、欠落時はHOLD。既存PC1/Apex One/Reader起動の承認条件を維持。現行PR #9への反映は起動マーカーがあるため行わず、追加費用・他Runner競合・実原票外部送信なし。正式配布HOLD。