# 2027-01-01 13:35 JST Furu 一括入力修正の固定枠

基準専用5f86f29c3f66a2d1001ab05880753c913fc658d2、累積正式a43061d5a54ab46b1eadbc5c8a4a61b4abfc68dd、PR9最小57b06f3d8dad794203675ce13f37a72ed38c91b6。3系統から対象builder/setup/VBAのbase64を取得しgit blob一致。

問題：一括入力修正のH6固定はA～Eの可視5列とF/G非表示2列を含む。原票年、試算対象年、自治体を確認後もこれらが固定され、右の控除入力欄の可視幅を消費する。単純C6へ変える案は既存setup.ps1の「修正値で全員再計算」C4がスクロール外となるので却下。

採用：D6固定（A/B/C＝氏名、原票番号、原票年、C4の再計算、1～5行見出し）。A4一覧へ戻るリンクも固定側に留まる。D/Eは操作前に試算対象年と自治体を確認する旨を既存A2のガイドに追記して右スクロール。H4個別試算は既存も固定境界外、変更なし。入力値・列幅・書式・編集ロック・非表示F/G・ソート範囲・原票番号・税式・マスタ・VBA・setup・Workflow・操作及び出力承認は一切変更しない。

候補:
- 専用 tools/build_workbook.py 249d3c324be4bcdea9be1384c4a173f4b3cffef2
- 累積正式および最小PR9 tools/build_workbook.py 9216764401abdb9f2487f2456a6bf16dca1e798b
- 三系統新規 tools/test_batch_editor_viewport.py 9485308879b695d9a77ec3e5aa322beba80db515
- setup.ps1 a6185afdfa4636e428796cdb5fcbd30ca47ce0ab 既存3系統同一、変更なし
- VBA専用9a0d037e/正式95417642/PR9 9a7558be既存3系統別、変更なし。FreezePanes/SplitColumn上書きなしの静的確認。

実Linux合成XLSX回帰 各4/4（計12/12）、formalおよびPR9既存四モードメニュー回帰各4/4（専用親には当該既存ファイルなし）。合成100人×35列の右端スクロール保持、OOXML xSplit3 ySplit5、B/F/G保護、C4/H4の既設ボタン範囲、元値、A4戻るリンク、印刷・フィルタを確認。
独立期待値・前後比較スクリプト compare_viewports.py 8380113fda0e69c9f44a4bc8f979f6181aef6501 / compare.log b00a5f60a69fb6a3e4f6a1fc14a04ef74ca3858c。実合成XLSX前後6冊、11,025セル比較、10,500合成入力値保持、書式/ロック/リンク/列/行/印刷不変。各sheet1.xmlのpane xSplit・topLeftCellとA2文言のみ正規化すると完全一致（3/3）。元ソース差分も固定枠とA2文言だけ。名目Excel幅96DPIモデル620→386px、80%・150%モデル744→463.2px（横可視域+280.8px相当、実描画ではない）、12幅モデル確認。Excel COM、実Windows、実150%画面、実VBAボタン固定、実顧客PDF、税務・正式リリースはNOT_RUN/HOLD。合成試験で既存受入を代用しない。PC/Runner/Actions/GitHub書込/費用なし、独立審査は親側へ引き渡す。
