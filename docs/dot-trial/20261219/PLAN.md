# ふるさと納税限度額 Excel版 — ドッツ24時間限定開発

2026-12-19 10:09 JST開始、12-20 10:09 JST終了。作業30分おき、各回20分程度を目安、通常報告は毎時（複数案件まとめ）。連続処理・完走保証ではない。

- GitHub基準: 開発Draft PR #9 4c1c45cb0fe0a4ad3c044c736528b02a88dcb74f、main 7c502c997c2851f50398a9a2df831156c8b3ae51、既存別Draft PR #5 54669bb471211e79afc66472f9dba841ce46de6c。元枝は読取りのみ。書けるのは dots/furusato-excel-autonomous-20261219 のみ。元枝が変わったら実差分を照合し、同じ作業に書かない。
- 原本・業務データ・顧客情報を持ち込まず、合成データのみ。費用、Work/Codexへの委託、設定変更、Runner/Actions起動、リリース/本番/main統合なし。既存Windows・署名・税務・配布基準を維持。
- 途中区切りで実作業・試験件数・保留・次工程を保存。予定UTCを一意枠識別子、実開始/終了と区別。重複・遅延・競合は読戻してから中止判断。1回の試験に合格しても別の候補・別の環境には引き継がない。
- 開始時Work/Codex表示は5時間100%・週間18%。個別消費を結論付けない。

## 初回と次工程
PR #9 の実行50263773882で、合成Excel統合試験が PowerShell の予約変数 $HOME への上書きで失敗。C#や税額式ではなく試験コードだけの局所障害。対象シート参照名を $operationSheet に変更し、値の確認とCOM参照解放は維持。Linux静的回帰3件、旧版の衝突検出→修正版合格。Windows Excel比較は再実行せず、元PRの失敗を合格に変更しない。次は他の独立した試験側の差分または再発確認をソース上で調べる。

試験の記録: [初回Linuxログ](slot00-linux.log)。Windows及び正式配布は未実施。

## 独立試験: 同一Runの再試行を分離
- 統合証跡は正本SHA、GitHub run ID、run attempt、XLSMのSHAに結び付ける。前のattemptと同じrun IDでも紐付けを拒否する。給与・課税所得の両PowerShell読取側は、統合モードに限ってExcel起動前にattemptを照合する。
- Linux追試: `python tools/test_integrated_trial_pipeline.py`。非業務の空に近いブックをコードで生成し、通常版と統合版の既存シート値、合成ケース生成、対象ブックとの紐付け、旧attemptの拒否を通して確認。XLSMは無効なマクロマーカーを入れた模擬物のみ。VBAやExcel、税額計算の実機合格ではない。

## 独立試験: 試験ケースの重複とブックの同一性
同じ入力で期待値だけが異なるケースを別ケースとして数えず、住宅・比較の入力欄が欠けた場合も書込み前に停止します。独立した複数の入力条件を保ちながら、XLSMの構造検査と記録ハッシュに同一の読込み内容を使います。これは入力の完全な正しさや、ケースの期待値が正しいことを保証する検査ではありません。
- 再現：`python tools/test_integrated_fixture_binding.py` と `python tools/test_integrated_trial_pipeline.py`。試験に必要な証跡は同一SHA・run/attempt・対象ブックSHA・各試験グループの結果。別の候補や配布許可に転用しません。

## 独立試験: 実機証跡の再読込
[現行公式候補のRun 50263773882、Excelジョブ155029962784](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/50263773882/job/155029962784)では、独立source-only試験は成功していますが、統合候補XLSMの合成実Excel比較ステップは失敗です。同じジョブの他の成功を統合合格へ転用しません。
`python docs/dot-trial/20261219/inspect_integration_receipt.py docs/dot-trial/20261219/integration_step_observation_50263773882.json` で再確認できます。照合器は、成功ステップが一意であること、同一SHA・run・attempt・確認済みXLSMハッシュ、合成の範囲だけを確認し、適合しても真正性・Reader実機・配布を承認しません。今回は候補ハッシュ未確認・再実機なし。
