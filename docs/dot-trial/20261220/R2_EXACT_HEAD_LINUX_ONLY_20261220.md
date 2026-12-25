# R2固定SHAの実行証跡とPR #9の境界

- R2 `72fd8b3a8f7ff1102fae05d2bbd6b49c3decd076`。既存の [Run 50606164321](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/50606164321) attempt 1 は成功。job 156151838168 は Ubuntu の static 1件。`actions/checkout` は `github.sha` を明示、最後に `git rev-parse HEAD` と `GITHUB_SHA` の一致を検査。PowerShell構文検査も成功、artifact 0。ドッツはこの実行を起動していない。
- 対象は新設の `.github/workflows/r2-linux-regression.yml`（blob `20f20c4429e7b32a87b28c5bea81e29b27c95ea9`）。同じ候補の `workbook.yml` のWindows/Reader/Excelジョブはこのrunにない。合成入力の検証・静的構文のみ。Excel COM、源泉徴収票Readerの実機・外部データ、ハッシュ付きPR #9事前票、製品受入・署名・配布は未確認。
- 専用枝 `5e00e2aa3d70ccc28573870be8517ecf82fd9d54` とR2で事前票生成と照合、診断記録、Readerソースのblobが同一。旧8a4a28a候補用の統合パッチを新R2に重ねる必要はない。
- 正式開発のDraft PR #9のHEADは `4c1c45cb0fe0a4ad3c044c736528b02a88dcb74f` のまま。GitHub比較でR2はこのHEADの子孫だが83コミット・118ファイル先行。機械的に反映しない。PR #9には既にWindows Excel試験のopt-inがあり、head更新（synchronize）は単なるコード保存ではない。Workbook checks内の事前票保存／読戻しは成功経路かつPR #9イベントに限定され、R2 Linux成功で代用しない。
- 次：正式候補への差分を製品・検証・Workflowや一時記録に分けて審査。固定SHAと既存隔離・排他・Apex One・試験対象の承認を確定するまで、PR更新・Windows試験・再実行はしない。旧 `$HOME` 失敗は旧PR HEADの実測で、新R2の実機結果とは区別する。
