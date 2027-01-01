# PR #9 Windows互換試験・独立依存性レビュー
対象固定SHA 27fe85e281253269d3427e63cbf2249402ae6c94、Run 53073111665 attempt 1、Windows互換job 164344986485（2027-01-01）。GitHub Actions及び固定blobを読取専用で照合。

## 確定した実行障害・試験判定
- Windows互換ジョブ Step 4「Install workbook test dependency」は Python 3.11.9 に openpyxl==3.1.5 だけをインストールした。Step 8「Rebuild workbook and review ZIP on Windows」にて `python tools/test_withholding_reader.py` が動作し、同suiteのNativeFontProfileが別Pythonプロセスを起動。固定 test_native_font_profile.py の47行目で `import pypdfium2._library_scope as scope` が `ModuleNotFoundError: No module named 'pypdfium2'`。実ログの `Ran 51 tests ... FAILED (failures=1, skipped=14)` と一致。14スキップも合格ではない。
- NativeFontProfileは必須の別プロセス生存・否定条件確認であり、依存欠如を許容する試験ではない。通常のPDF fixture helperにはSkipTest経路があるため、依存未導入環境では実際の試験範囲も減る。
- にもかかわらずStep 8のGitHub conclusionはsuccess。該当 reader suite のあとに4本のPython呼出しが続き、末尾の test_recipient_name.py の直後だけ `$LASTEXITCODE` を確認するため先行失敗を覆い隠す。Step 8全体にはPython/Node呼出し27本、直後のexit確認がないもの13本（9本のworkbook/計算関連、4本のPDF/reader関連）。実際のログにworkbook suiteの別の失敗もある。全試験合格と扱わない。
- ジョブ最終はfailure。Step 11、verify_windows_hosted.ps1 が verify_excel.ps1 等をnative PowerShell 5.1で解析する段階にて構文例外、exit 1。Step8の誤ったsuccessはこの別失敗で結果的に覆われただけ。Excel実機受入ではない。
- 同一Run：static failure（依存インストールstepはsuccess）、document_reader SUCCESS（実行ファイル作成・証跡・artifact uploadまでsuccess）、Excel・ready_to_use_review skipped。これら別ジョブの成功でWindows互換を合格にはできない。

## 具体的提案（未実施・Workflow個別承認要）
1. `windows_compat` の既存installに、既存staticと同じピン済み `pymupdf==1.26.4 pypdfium2==5.15.2 Pillow==13.0.0` を追加する案。pypdfium2欠落が実ログで確定、fitz(PyMuPDF) は固定NativeFontProfile後段の独立fixture生成で必須。Pillowは既存static/doc_readerの比較環境を維持するための候補。Windows上のPyMuPDF 1.26.4 wheelでの動作は未確認。既存Windows document_readerではPyMuPDF 1.26.7/pypdfium2 5.15.2/Pillow 13.0.0を含むpackage build成功。そのため既存Windows成功ピンを用いる代案もあるが、どちらも新しい固定Workflowと実結果で検証。版変更・追加インストールを無断実施しない。
2. Step 8の全外部コマンドを個別の即時exit判定へ変更する。例：`python tools/test_withholding_reader.py` の直後に `if ($LASTEXITCODE -ne 0) { throw 'Offline withholding reader test failed' }`。現行末尾一括チェックだけに依存する13本すべてに各固有の理由を付け同じガード。途中の失敗を出力だけにして先へ進まない。単にreader試験をスキップ・除外・失敗許容へする案は不採用。必須依存と試験件数/skip内訳を固定証跡として確認し、ネイティブCJK欠落試験のfailなら全体failureのままにする。
3. 構文障害の修復（別担当）とこの依存/exit制御を再確認し、新規固定SHAの試験実行は個別承認及び重複防止後に一度だけ。Windows互換とPC① Excel COM実機受入を混同しない。費用0円条件を別途確認。既存Runnerの環境変更は不要な経路から優先。

## 既存・最新開発との重複確認
親SHA 3cf429b0ff336ac90959808bd2116630cc40b143 と比較。windows_compat job全ソースは完全一致。従って依存欠如・終了コードマスクは最新PDF診断コミットによる新規変更ではない。最新変更はExcel受入timeout追加2箇所とverify_excel.ps1の非モーダル診断導入。親3123行→最新4226行、PDF first-doneの重複1→3、正規表現が途切れて末尾が重複。安全な修復は別担当。以前のPDF出力、上書拒否・原本hash、home画面維持等の受入条件を保全し、重複して作業しない。

## 再現・証拠
- DEPENDENCY_EVIDENCE.json：実run/job/head/attempt・step状態・当該ログ最小抜粋。顧客データなし。
- verify_dependency_review.py/REVIEW_TEST.jsonl：固定Workflow、試験、検証スクリプト5 blobのハッシュ照合、依存一覧・13箇所の静的確認。終了コード5本のモデルでは末尾確認が先行4件の失敗を見逃し、個別確認なら0。モデル結果は実Windows試験ではない。
- workflow・PC・環境・製品ファイル未変更。インストール、Actions、Runner、GitHub書込なし。新規Windows試験 NOT_RUN。WindowsのPDF依存完全性及び実機受入はHOLD。
