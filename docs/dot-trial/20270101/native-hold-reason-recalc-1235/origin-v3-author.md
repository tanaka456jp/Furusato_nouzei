# Furusato 新規原票照合 SRC2 V3 — 個別試算で別人氏名を巻き込まない

## 固定候補・差戻し
- リポジトリ tanaka456jp/Furusato_nouzei。専用 aba31870（VBA9a0d037ef07ec32a19e5f74155cc047e5e91bd18）、正式Draft PR9 27fe85e281253269d3427e63cbf2249402ae6c94（VBA9a7558be2a70034c950aac1d76a81225e9ed7c5d）。本変更は前回実験HOLD **f727ed1b42bcee6cc1a5e0a7fe3b5a20d9c79b0f** のみを直接親にする（VBA1c495084c367cd4a8cc82c739e65d6a960ed45ab/試験63f745f75f49983a5730691fc200534bc4c9529a、GitHubから直接照合）。専用本線/正式本線への移植なし。
- V2では新規SRC2保存後の個別試算も全人口に対してCheckBatchEditorIdentityを呼び、対象者のページと警告が正しく、対象者氏名が有効なのに別人の編集氏名が空白/無効/数式の場合に一律停止する。旧個別試算は選択行のみ名前を検査する。独立C/Dの差戻しに従い境界を限定修正。

## 修正
- V3 VBA **d4e719d5f87a7f5c429e4294d9b5494538934335**。全人口の検査はCheckBatchEditorPage（ページ範囲、物理行=row=page+5、両Bセルの数式禁止/数値/値一致）に限定。SRC2_BATCH人数、欠落・余剰・連続性、X数式・値存在の既存検査は維持。
- CheckBatchEditorIdentityは上記page helperを通り、その行の氏名数式・既存EncodeRecipientForBatchを従来どおり検査。個別はBatchPersonRowの選択行、bulk送出/返却は各行に既存の完全Identityを残す。メッセージもpage helperは原票番号数式のみに限定。
- 選択行のwarning/format/page照合、bulk全行の照合・返却名一致、旧SRC1/無印互換、X4件数・X6:X105初回保存/クリア/差戻し/コピー残留検査、入力制約、税額式、法令マスタは不変。V2へ逆差分完全一致、11既存処理バイト一致。
- 更新試験 tools/test_vba_source_origin_binding.py **55e7127f9b3a379b76256a3fa4f9a314dea760dc**。追加 tools/test_vba_source_origin_sibling_scope.py **124a9e2c22711660d959830d89b257e970650150**。

## 実行済み
- V2固定GitHubの既存Python/試験58ファイルとのハッシュ照合。Linux source/model＋CLI 4/4、既存test_batch_manual_edit.py 31/31 PASS。
- 独立生成の架空6ページPDFを固定 reader CLI で新規実読取（PDFium、生成PyMuPDF）。前回のHOLD、HOLD、仮41,000円、仮33,000円、HOLD、HOLDを再現。名前の編集状態は有効・空白・長過ぎ・未判読表示・数式を混在させたモデル。V2全6選択停止（うち正常名3行は誤停止）→V3有効対象3のみ通過、無効対象3およびbulk停止。これは税計算/実Excel合格認証ではない。
- 単一対象×他行含む異常名矩陣144条件でV2誤停止120復帰、対象無効24は拒否、bulk全条件拒否維持。頁/数式/X欠落・数式252条件は引き続き全体停止。旧SRC1/無印の対象氏名検査とbulk判定を保持。
- 実固定Pythonバッチ再計算CLIで第1行の真の元資料warningを保つ→HOLD（MORTGAGE_DEDUCTION_DETAIL_REVIEW）、消去/隣人から複製→偽の仮41,000円を再現（本来V3が選択時SRC2照合で阻止する条件。VBA実行は未実施）。合成PDF原本hash不変。
- 記録 RESULT.json a9d786a34b13681fe0faccdbd248907d42df0a9b、RESULT_origin.log f56f62c62d280a0427bf099007321ce0109c75e0、RESULT_existing.log 8e8c7bd9895995ed0a47e340f4daf4861f76ca5e、PINNED_DEPENDENCIES.json a24c182c579930caeba306b62540668c02a03546。
- 別の内部独立審査Cが旧候補ff58b29eについて実PDF4ページ＋モデル584条件を実行、最終d4e719d5へ再照合依頼済。実際の独立審査結果は統括で記録。指定6.2 Astra Ultra、実バックエンド・利用枠は未確認。

## HOLDと次工程
実VBA構文、PC① Excel保存再起動/旧保存/個別操作/実際の名前・頁エラー/全行再計算/ソート/原票保護/実11名/WEB/WindowsはNOT_RUN。人口モデルはExcelセルの数値強制変換・実Formula・正当な全Unicode氏名の再現ではない。SRC2全体/原票由来署名・別PDF同一番号問題は独立して残存。正式採用HOLDを維持し、実験候補保存のみ。既存PC/Runner/Workflow/Actions/GitHub書込み、実顧客資料、課金・外部委任は一切実施せず。
