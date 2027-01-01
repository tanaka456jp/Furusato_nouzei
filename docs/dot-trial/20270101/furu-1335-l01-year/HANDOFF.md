# 一人分源泉徴収票 L01年度欄の局所整合性 V2 (2027-01-01 13:35 JST)
## 原因と変更
GitHub固定 dedicated5f86f29c/formal累積a43061d5/実PR9 57b06f3d のreaderを同一基準で個別取得し、blob SHA照合。detect_year() は全頁の令和年分とL01近傍の緩い組合せを集約するため、印刷年欄の空白・文字破損・別文字混入・二重数字・重なりがあっても欄外の参照年で年を確定できた。合成一人票で旧年2026、警告なしREADY、原票内容REGULAR/一括参考34,000円を再現。ラベルfallbackの同じ問題も確認。
狭義V2: native PDF_TEXT/PDF_PAGE_SELECTED の一人票で上部に独立L01語が実際に抽出される場合にのみ、既存候補年度と局所の語が連続・順序・行間隔・境界で一致することをveto確認。年候補を新たに採用しない。全角/ゼロ詰め/まとまった語/既知源泉徴収票タイトル連結と分離を許容。途中の不明語、重なり、二重の年断片、複数L01等は年Noneにし、既存YEAR_NOT_APPROVEDによりHOLD。コード／ラベルfallback双方へ適用。L01なし、二面票dict経路、OCR、構造化JSON/CSV、税計算・税制マスタ、個々の数値・原票形式、既存警告項目は変更しない。
## 固定成果物
- dedicated reader ab6495d4bd8f234c0941f083467acecd90cf2311、base f4ec3b3ffc4238596fb2835f9084547d21393811。
- formal reader 708e89e42958b56c58ad6bc5afcae4a26a5608bd、base c875182d91c46639c1061717e768e53b1ab977f7。
- PR9 reader 1f69b90a234c337d6249e24e6fb8ce0f4b0a0404、base 86cb56b5c075ec1037cca6da56e75876fb0ef782。
- 共通新規 tools/test_native_l01_year.py 7e17e962ddefe2bcfc862d63732f65ca85008992。各系統 tools/test_withholding_reader.py の直接起動用load_testsのpattern=None節にimport/append2行のみ追加。専用 b9074c8464c20fcd961186832aa023db592e9b3a、formal/PR9 7df2b237d34139cf0c3c14a8bb04e76f08d0994d。Workflow不変更。
## 実行結果
- 実fitz組版＋既存PDFium/reader/bulk/bridgeで17種類×3枝を旧新比較（51条件）。旧誤READY/PROVISIONAL34,000円6例×3→18件すべて年None、REQUIRES_REVIEW、HOLD、額なし、年bridge空。正常及び従来HOLD11例×3=33全結果同一。全ケース源泉・支払・控除など6値同一。空、破損、介在文字、同年数字の重複、重なり、ラベルfallback。DIFFERENTIAL.jsonは数値・合否・固定SHAのみの合成証跡。
- 新規3/3テスト×3枝、既存年3/3×3枝。既存reader/two-up 50/50×3枝、初回隔離環境の不足依存を追加する前は4失敗（2 VBAファイル未配置＋2 PAGE_READ_ERROR）；GitHub固定SHA一致の依存を別途揃えた安全な再実行で各50/50。初回ログEXISTING_FULL_V2.log、成功ログEXISTING_FULL_V2_RETRY.logを分離保持。
- 親独立実PDF8条件でも、3正常34,000円維持、2従来HOLD維持、3誤34,000円→HOLDと報告。独立審査及び採用判断は親担当。
## 残存条件
抽出された独立L01語の局所文字・座標整合性のみ。L01欠落/文字化けで独立語が存在しない場合、不可視レイヤ・白塗り・非印刷、別人二面票、任意PDF本体の真正性、Windows/Excel実機/formal実源泉11名、最終税額及び納品は未検証。既存税・品質条件や手動再確認要件を緩和しない。実顧客データ・追加料金・PC/Runner/Actions/GitHub書込・外部委任なし。モデル指定内部6.2 Astra Ultra、実バックエンド/利用枠未確認。候補の採用・GitHub反映は親が行う。
