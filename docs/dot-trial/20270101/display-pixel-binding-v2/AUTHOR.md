# Furusato リリース直前の表示証跡：PNGの実画素・サンプル色数確認

固定専用 aba31870 / 正式累積 df395d636 / 現PR9 27fe85e2 / CI修復候補 d083beb7。対象 verify_release_display_matrix.py の各旧blob：専用 c7f8cae207e2befa4bbb48b46738ad3fefe3421d、正式 310f2e5ab59a77534e77da2ed0e2d2382b3416f0（d083beb7同一）。実行候補：専用 91ffad6e60a6aed96b9f7bca7e9e91902756eb11、正式 c93eb09b21d16939f19cb995e182649a685e3ae1。試験候補：専用 263cf61076eb71c836809e62da6746ddec9b33d4、正式 c07cb8a42ff8dd950a5790cd003aa05d0b7d4a63。

根本原因：現行のPNG安全判定は署名・寸法・CRC・IDATの存在と終端のみ。色数は表示JSONの自己申告値を信用する。実PNGを開かず、正常CRCで空・破損・不完全なIDATでもPASSとなり得る。固定既存合格test fixtureも各画像実色数1に対し JSON sampled_colors=8 で合格していた。実機キャプチャ生成元 probe_display_layout.ps1（専用4e3f7473c9a0e32b7aa70c97fe7c479de28aa0bb / 正式7a3a042c38fd20230c78e49f2bf0b2378b85db44）は System.Drawing.Bitmap を生成、x=5から31間隔・y=5から23間隔で GetPixel().ToArgb() の異なる値を数え、8以上でPNG保存。生成時と同じ条件を納品前に実バイトから独立に再計算すべきである。

修正：既存25MB弱・寸法上限で一度だけ読み取った同一PNGバイトを解析し、同じバイトからSHA256を算出。既知の8bit RGB/RGBA・非インターレース画像に限定し、単一IHDR、CRC、連続IDAT、正しい空IEND、後続なし、未対応critical/APNG/透過カラーキー拒否。画素数から最大展開長を計算し zlib.decompressobj.decompress(expected+1) のみ、余剰・不足・圧縮終端不完全・残り入力・後続ストリームを拒否（無制限flushなし）。フィルタ0–4を復元し、実キャプチャと同じ固定グリッドのRGBA色数が8以上かつ記載色数と完全一致、さらに白背景合成後の視認可能色数8以上を要する。完全透明のRGB差を非空画面としない。Excel/税/GUI/Workflow/Runner/承認条件/納品禁止は変更しない。文書・設定等は変更しない。

Linux試験：専用／正式の既存6テストを保持し正当な多色fixtureに訂正、新規3テストを追加、両9/9 PASS。フィルタ0–4・混合、RGB/RGBA、正常8/9色以上、完全透明、色数不一致、CRC整合済み不正zlib、短過ぎ/長過ぎ、連結/zlib末尾ゴミ、非連続IDAT、重複IHDR、不正IEND、未定義フィルタを検証。既存自動リリースmock試験も基準・候補の専用12/12・正式10/10不変。実行コマンドは unittest discover -s <branch>/tools -p test_release_display_matrix.py -v と unittest test_automated_excel_release（各branch/tools）。reproduce.pyの独立Pillow読取比較により両枝で実色数1–7の旧PASS→HOLD、8/9正常維持、独立5種類のCRC整合済み不正PNG全件旧PASS→HOLDを確認。ルートによる別のPillow実画像独立検証も実施（別証跡）。

限定：現時点で実GDI生成PNGを確認していない。既知のSystem.Drawing.Bitmap生成方式は8bit RGB/RGBA・非インターレースが期待されるが、実際の形式や色数の保存・実画面の文字可読性・Excel/Windows/納品・Runner・第三者真正性はNOT_RUN。多色画像という局所条件は「実際にExcelが当該画面を表示した」ことの真正性までは証明しない。display_review.json の検証後再読取や他のメタデータの同時差替え・保全の問題も本変更範囲外。既存の最終公開承認は引き続き必須。外部API・追加費用・PC・Runner・GitHub書込なし。

証跡：dedicated.log / formal.log / release-dedicated.log / release-formal.log、reproduce.py cf61419456cc8e8789909499d081721c4e758852、reproduce-result.json 98a0bb882abbc0288337338296f4849b59fa884f。
