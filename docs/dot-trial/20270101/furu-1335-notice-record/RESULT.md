# Windows Reader配布候補のライセンスnotice完全性（限定候補）
専用5f86f29cのcollect_reader_notices7ffcc3cb、累積正式 a43061d5／PR9最小57b06f3dの同file47741044を直接固定。現状、wheel RECORDに記載されたライセンスのパスが失われていてもis_file()でスキップし、空ファイルも本文にして出力するため、完成noticeを誤って作成できる。新候補は記載された全対象ライセンス・CPython LICENSEの実ファイル確認、空/白紙/BOMのみ拒否、1ファイルの有界読取、正常なUTF8/BOM/CP1252の本文・帰属表記・出力先上書き禁止を維持。専用だけの自治体帰属表記をそのまま保全、正式への無断移植なし。正式/最小ベースは同一。
製品専用ef447e5d352deb512a43815a445d6afd08ed28c3、正式/最小3bc91bfe3ecda2cd60b8d6d574754e23e8b3734d、共通新fixture4140217c3a843bfe07675fd4c6f7baf3d1c202cb。root実合成ファイル：各70異常差分のうち旧68不完全出力→新HOLD、2既存拒否、正常出力byte完全一致。候補4/4×2系統（9 declared×8異常、CPython7異常、正常・上書き）、専用既存notice 5/5。
実Windowsのpin環境、実ライセンスの法的完全性・真正性、ディレクトリの差替/同長変更、配布/署名/Runner実施は未確認。既存の依存metadata、税額式、マスタ、Workflow変更なし。新規取得や外部サービスなし。
参照のみ：現在Linux環境の実metadataでpypdfium2 5.13.0は19/19、Pillow 13.0.0は1/1、packaging 26.4は3/3の宣言対象が実在・nonzero。pytesseract未導入。実Windows pinned wheelと同一としない、新規インストールなし。
独立Cの多重BOM/空白混在の反証を受け、V2ではその内容のみのファイルも拒否。真正な文字列はdecode後の元本文を変更しない。メモリは各ファイル有界、合計payload従前上限、累積pre-join memoryと実法的完全性は別。
V2は独立Cの実PathDistribution RECORDで16 missing/danglingの見落とし（Distribution.filesが欠損を事前除外）→不採用。V3はRECORD生CSVの対象entryから厳密に選定し、欠損/重複/構造不正/非canonical/drive/制御文字等を拒否。通常非licenseの../Scripts相対entry保持。独立C実PathDistribution各176（120 actual file+56 record）旧107誤→0、27旧HOLD、42正常byte保持、独立ded9/9 formal4/4。raw RECORD read_textの事前実体化・総メモリ、ファイル差替え/シンボリックリンク/Windows path同一性、法的完全性は保証外。
