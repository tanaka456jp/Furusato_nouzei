# 給与所得控除後の金額と年間給与の照合（R7/R8・850万円以下）

設計基点 `63a540832e159cfa71fe17bbb13e82b60d2bac1d`。再適用先 `9cde9581ed58c4306ea27a17266ab68b72b5333a`。実装・テスト3ファイルの審査済み差分 SHA-256 `52cc6a7e619e78402b0433aeea4be6ee737d9d7206beb2c09a70bcaf7be79e73`。配布用ファイル、PDF読取コード、税率表、正式仕様に変更なし。

## 原因と変更
R8の合成入力（給与174万円、他の所得なし、社保10万円、国税基礎控除104万円、控除合計114万円、源泉0円）で、本来の給与所得G05は100万円。旧コードはG05だけ105万円でも、源泉税0がどちらのケースでも一致することから、対象年指定一括の参考額を**11,000円から13,000円**にしていた。単純一括で正しく停止した結果も、後から行う自動参考額計算が塗り替えていた。

給与年分の法定表をG04支払金額に適用し、G05と円単位で照合する。本人の通常の給与だけを扱う仮定における給与収入850万円以下は、年末調整の子ども・特別障害者等の所得金額調整控除の対象ではない。この範囲でG73に0でない額や不正型がある場合も、推測訂正せず既存の給与所得確認コードで保留する。前年度票を投影する際にも、G05の照合は寄附年ではなく原票年の表を使う。G05が一致しても無条件に合格とはせず、従来の原票のG46・社会保険料・源泉税額・家族・住宅などの判定はそのまま。正式な寄附上限ではない。

架空例は正しい100万円で従前の参考11,000円、誤った105万円のみ金額のないHOLD。他の正常者の計算は止めない。13,000円を注意表示付きで残したり、誤数値を自動修正したりしない。実際の11名にこの誤りがあったという意味ではない。

## 検証証跡
- 固定親に3ファイルを再適用し、独立審査対象と各ファイルがバイト単位で一致。Linux合成100/100：既存の8モジュール79、給与・寄附oracle既存14、直前の住民税基礎控除2、新規G05の5。テストを通すために従来のfixtureや期待値は変更していない。
- 再実行：`cd tools && python -B -m unittest -v test_source_salary_fifth_table test_oracle_resident_basic_tiers test_salary_donation_oracle test_source_basic_reference test_automatic_slip_reference test_audit_salary_filing test_batch_mortgage_one_stop test_r8_mixed_general_life test_insurance_deductions test_reconcile_salary_only_from_slip test_r8_personal_source_comparison`。
- 作成側が国税庁の年末調整用の表に実際に載っている固定金額行を照合。R7の1,175区間（190万円以上660万円未満）、R8の1,103区間（219.1万円以上660万円未満）の両端計4,556点が原表どおり。これらのG05正値・±1円、当年・対応する翌年、合わせて20,718判定が期待どおり。これとは別に製品CLIから架空JSONを読み込み実TSVまで確認した12件（正3、無額保留9）。
- 別担当Dで給与表境界9,654件、機能1,329件、PDFiumで合成PDF12行とTSV連携を検証したとの報告。指定範囲の独立審査=REVIEWED。数字を作者試験と単純合算しない。
- 一次資料：[国税庁 令和7年分の表](https://www.nta.go.jp/publication/pamph/gensen/nencho2025/pdf/114.pdf)、[令和8年分の表](https://www.nta.go.jp/publication/pamph/gensen/nencho2026/pdf/114.pdf)、[No.1410 給与所得控除](https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1410.htm)、[No.1411 所得金額調整控除](https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1411.htm)、[令和8年度改正Q&A](https://www.nta.go.jp/users/gensen/2026kiso/pdf/0026005-024.pdf)。
- 限界：正規の年末調整の給与だけが対象。R8の施行日前に死亡・国外転出等で最後の給与支払が終わった場合などは、旧表適用の可能性があり個別確認であって原票誤記とは断定しない。給与850万円超のG05とG73、年金との調整、別所得・所得控除の網羅、手編集仮説の原票確認、OCRの完全性、税額や上限の最終確定は対象外。HOLDはこの給与モデルと照合できないという意味。単票JSONには確認理由を保存するが、単票Excel橋渡しのHOLD行の理由明細は従来仕様のまま。対象年指定一括では既存の日本語確認理由を使用する。
- 実票11名・Windows/PC①・Excel再計算・WEB・正式PR/配布はNOT_RUN。既存固定親の専用枝のみに保存し、PDF担当その他の未確定成果を含めない。GPT-6.2 Astra/Ultra指定、実バックエンド・利用枠未計測。外部委任・追加課金の操作なし。
