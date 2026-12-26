# 編集後も原票の確認箇所を表示（Linux・合成のみ）
専用候補 6d815be1875ae8a7aefd6bfdc0f40662c318fbf7。対象元 batch_manual_edit.py blob 26bd07f5a23dbad91a6ec0938ee6f87125d20f9d、既存の読取診断分類 bulk_salary_only.py 9c14c30a4832f77a2c746f914a4a03c7bb75f920。提案製品ファイル 0cfa7bf7eee0b030842f3eb14b9e1d1c79842040、試験 57c7ff9d4517175f97835446158b071ab59bd1aa、パッチ 3c4fe443650521d880559851cb11f07f9fab9fcb（Git blob、コミットではない）。
- 原因：原票の警告を検出した手修正計算は、税額計算前に停止する点は正しいが、警告と無関係の「源泉税／控除不一致」と同じ理由を報告していた。
- 変更：この停止だけを区別し、既存のPDF診断分類とVBA表示を再利用。手修正TSVが大文字化した正式な警告名のみを復元する。未知の単独警告と非PDFは従来どおり、不明警告との複合は既存の複数理由表示とする。原票控除照合の先行HOLD、再取込、税計算・申告額・上限・許可条件は変更しない。
- 固定元では新規CLIテストの9小条件で表示不一致。修正後、当該モジュール29テスト全合格（28既存＋1新規）。新規は12行一括・同一正常行との照合・再読込・2回目再計算まで実行。原票・警告・編集可能な値及びHOLD行の限度額欄を確認。
- さらにmockなしで架空3名の3ページPDFを新規生成。PDFiumで原票読込し、実際の二つの製品CLIで原票→編集TSV→再計算を実行。原版では寡婦欄・ひとり親欄2行とも誤った汎用診断に、修正版では原票の確認箇所を保持。2行はどちらもHOLD（上限額なし）、正常な中央行は従前と完全一致のPROVISIONAL。3名とも理由以外の全列が一致。合成源泉票・編集原本は一時領域のみで試験終了時に除去。
- 証跡：BASELINE.txt、REGRESSION.txt、PDF_OLD.json、PDF_NEW.json、PDF_ROUNDTRIP.py。実行例は Python で stage/tools から python -m unittest -v test_batch_manual_edit、PDFは python PDF_ROUNDTRIP.py stage。実機、画面/Excel VBA、実11名、全税制、Web、正式統合・公開は未実施。この変更にHOLD解除はない。GitHubへの保存・独立審査判定は統括側で個別管理。
