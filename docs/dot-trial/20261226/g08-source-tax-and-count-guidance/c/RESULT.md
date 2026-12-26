# C: 原票の人数欄に関するHOLDの解消案内
固定基準: 76fce3b3d3fc6671951fd29a2cdafbdbb1e06b6f。Linux・合成データのみ。

**再現**: 固定ソースは単票の未帰属人数・G20欄の読取不確実性、2名横並びの16歳未満欄の不確実性を正しく保留する一方、通常取込では AUTO_SOURCE_HOLD、編集後の再計算では EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW とだけ表示し、原票のどこを確認すべきか分からなかった。

**変更**: 原票の見出しと数字の帰属を確認する案内と、G20欄が読めないと判定済みの場合の案内を分離。前者の数字を16歳未満人数とは断定しない。後者は原票の「16歳未満の扶養親族の数」を示し、空欄を0人と決めず、明瞭なPDF再取込または個別確認を促す。独立した不明警告を隠さない。2コードはPython出力とVBA読込の双方でHOLD専用。原票・課税モデル・人数認定・額・操作権限は変更しない。Excel画面の実動作・クリック数または実際の解消は未測定。

**回帰**: 追加5メソッド＋既存37メソッド=42/42 Linux PASS。旧版で新5メソッドがすべて失敗（subtest含む17 assertion failures・VBA表示項目なし1 error）。本物のPDFテキスト経路で架空の単票5人＋横並び8人を処理し、実ファイルによる取込TSV・編集TSV・再計算出力で検証。編集で0人・1人を入力した場合も不正な解除なし。4条件それぞれ13行55列715セル全数比較、6件の理由だけ変更（2件所属欄不明、4件G20）。7件の非HOLDと6件のHOLD・額・氏名識別・元の警告・全試算列は従前通り。全4条件で2,860セル中理由24セルのみが異なる。悪い行が後続正常者を止めない。VBAはソース静的のみ。

- original/ および product/: 元の2ファイル、変更後2ファイルと新規テスト。
- COUNT_HOLD_GUIDANCE.patch SHA256 0591686e255aeaebf6174f25dc8e7e0cb0df453d42fd3e142d2b95ef235d1259。固定基準の作業コピーで patch --dry-run --fuzz=0 成功。
- base git blobs: tools/bulk_salary_only.py 16f9842ac7ecac173c2cdcf04ebc01b904a9ec11; vba/TaxLawUpdater.bas 1822c65c43fd7e8fc1401bcdf2743e821b9a5351.
- candidate: tools/bulk_salary_only.py 1550f9d76e13923b1c3c7e9be205e19acb217412; vba/TaxLawUpdater.bas a4f96a5c0c33cc22fede6b374d704d188dac0488; new tools/test_pdf_count_hold_guidance.py 50e4591320d75b6e31df99121b891e16fd483f72.
- tests: cd stage/tools && python -m unittest -v test_pdf_count_hold_guidance test_native_hold_reason_labels test_batch_manual_edit test_edit_year_order_diagnostic （test-after.log）。旧版は新5件のみ（test-before.log）。
- comparison.json: 各条件の差分。再現は c/ で PYTHONPATH="$PWD/baseline/tools" python compare_snapshots.py >baseline.json 、stage/tools で candidate.json を同様に生成後 python verify_diff.py。いずれも架空の源泉票で実施。公開用の証跡には架空の個別行でなく集計 comparison.json を推奨。
- 固定SHAは基準のもの、CからのGitHub書込・PC/Runner/Windows・実票11人・Excel操作・税額精度・本番採用は未実施。新しい正式版・実機合格を主張しない。
