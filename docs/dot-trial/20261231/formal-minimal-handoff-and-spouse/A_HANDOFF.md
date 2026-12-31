# 固定PR9向け特定親族欄の限定候補（正式反映前）
基点：3cf429b0ff336ac90959808bd2116630cc40b143。適用元比較：974119f0ead2693955f65e7e4000c47afa5a207a。元の専用SHA 32aff3172349d0af97b01d5df70589b49f10f407。対象は文字を埋め込んだ単票のG72・G74と補助欄G73。9経路の内訳は製品Python4＋VBA1＋合成試験4。製品・試験の全blobは別紙のマップ。原票画像、顧客入力、実取引ファイルを使用しない。地震保険料計算、C7詳細画面、ZIP生成、配布設定、Workflowは入れない。
- 原票の判読できない欄を「記載なし」として進めない。明示的なゼロと欄の空白を分離。G73は16歳未満人数ではない。G73の正数や判読困難な値を計算欄に推定入力しない。
- G72/G74の読取難だけなら、Excel側に「人数（G72）・特定親族特別控除額（G74）を原票で確認。明瞭なPDFを再取込するか個別確認」と表示するソース差分。ほかの重要な未確定要件に優先表示しない。この新理由を数値回答に付けることは出力側・VBA受取側双方が拒否する。G73専用の案内追加ではない。
- **以前に取り込んだTSV／明細を再計算するだけでは修正が効かない。受入・利用前に原本PDFから新規に再取込する。** 旧明細に未記録の証跡を後から推測してはいけない。独立試験の同じ43件にて旧TSV再計算では19件の旧34,000円が残る。
## 再現
Python: toolsへ移動して次を実行。既存PR9のCIは新規試験モジュールを自動列挙しないため別途実行・結果照合が必要。既存のActions起動、Workflow変更は伴わない。
```
python -m unittest -v test_native_special_relative_boxes test_native_g73_subordinate_count test_native_g73_render_fence test_native_special_relative_diagnostic
python -m unittest -v test_native_hold_reason_labels test_batch_manual_edit test_automatic_slip_reference test_zero_source_tax_readiness test_batch_mortgage_one_stop test_source_basic_reference
```
- 新規9/9（104.332秒）、既存6モジュール67/67（4.785秒）、いずれもLinux実行、スキップなし。区別：Pythonの実入出力、合成PDFium、VBAソース上の契約であり、実Excel・VBAコンパイルや製品合格を示さない。
- Linux環境：Python3.12.16、pypdfium2 5.13.0、Pillow13.0.0、PyMuPDF1.26.6。PC①製品パッケージ固定条件のpypdfium2 5.15.2／PyMuPDF1.26.7とは異なる。
- 独立検証C：異なる合成43ページで、修正版と累積候補の初回・無編集再計算の状態／金額／理由／警告は一致。旧版で34,000円とした初回21件および再計算19件は修正版では金額なしのHOLD。20正常対照は各工程で旧版と同額。144理由条件・12出力条件も確認。実データのHOLD件数や金額からの推論ではない。
## 未検証・引渡し
印字の完全な真正性、特殊なレンダリング、OCR、全税額・WEB版一致、Windows既定依存版、PC①のExcel実機、11名の非公開受入はこの変更で合格しない。PR9や正式版へは自動で反映しない。固定候補と基点を再照合し、旧明細の原本再取込を明示して既存承認経路の実機試験へ。失敗済みRun 52764198983の別原因は本候補の証明対象外。
