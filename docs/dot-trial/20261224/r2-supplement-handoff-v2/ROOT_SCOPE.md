# 2026-12-24 ふるさと納税：年末Excel候補の最小統合引渡し
固定元R2 7320f1f5149e051a1567808cdee5595b4532a787 (tree c9a53bb9ef3210681c2197449dce363dac3a893e) は Run51501393571/job159160577786 Linux SUCCESS、実Excel/実11名/配布ではない。専用固定3cdb39e60a2cb2557da641af090aab389a69d985。共通祖先69db567792ee09b415c406df16c707a2bcea588f、D確認済み。
## 引き渡し
- R2元候補の現物を上書きせず、既に独立審査済みのG47同年型付き明示扶養根拠、寡婦/ひとり親mark理由表示、R8 G06不明残差の安全なHOLDを9ファイルのみで合成統合。8既存パスのR2/Common blob一致、新規test_g47一つ。研究4モジュールは未採用。手修正原票・未確認flag・他HOLD・既存税額条件を維持。
- 固定tree（GitHub immutable treeのみ、branch/commit ref未作成）150f7d24ba2545341caffd5e914ce0473187221b、元R2 384 blob→385 blob、全非対象保持。R2独自build_workbook/test_workbook/verify_excel/4モードUX、両workflow不変。INTEGRATION_HANDOFF.json に全9パス旧新SHAと合成試験入力61固定ファイルを記録。R2_SUPPLEMENT.patch SHA256 b67d1a2c50d2c38bc5289dcfb65f07ae21e30812fd5f289a3f1b4b8aa4bfc963、cold patch --fuzz=0、9/9 exact。
- D独立審査 LIMITED REVIEWED、230実合成チェック（6正、168重複構造拒否、24矛盾HOLD、32理由）。D_REVIEW.md/D_STRUCTURED.json、実使用model/backend/共通枠は未確認、指定6.2 Astra Ultra。R2の以前合格を今回候補に移さない。
## 既存プロジェクトチャットへの固定引渡し（実行依頼ではなく承認範囲を確認）
1. R2 HEADが上記元SHAのままか再取得。別コミットなら機械的に適用せず差分再審査。9パスと全非対象がINTEGRATION_HANDOFFの固定treeと一致するか検証。正式PR9に無断反映せず、既存担当による個別承認で候補作成。
2. 既存Linux経路の実checkoutを新しい固定コミットに結び付ける。従来testsのgreenだけで今回2追加testを完了扱いしない（test_g47_family_reference.py、test_native_personal_relief.pyはWorkflow個別列挙に直接入っていない）。追加testは局所で実行記録。同じ実行試験を重複起動しない。
3. Windows/Excel/VBA専用経路の入口、Apex One、PC①排他、対象固定SHA、生成ブックおよびreader hash/版、合成データ・証跡保全を既存条件で確認後に実機試験。既存4モードUI/全回帰を維持し、追加mark理由の日本語表示、HOLDで参考額/申告額なし、兄弟正常、修正→再計算、同年R8 G06内訳不足で確定額を表示しないことを観測する。既存 verify_excel の4コードのみで新ラベルを合格扱いしない。
4. 実11名は担当チャットのみPC①非公開環境で受入、原本/GitHub/クラウド送信なし。正当HOLDの解消理由と11件独立照合、Excel/Web共通結果、正式配布承認を維持。実行できない条件はHOLDのまま。
本回実機・Actions・正式PR9更新・main・正式配布・実顧客資料・外部委任・課金なし。候補treeは未参照のreview objectであって実機に配備された候補ではない。

## V2 実試験で検出した旧テスト前提（正式な10ファイル引渡し）
9-file V1で既存高額給与の test_source_salary_high_adjustment.py を unittest discover から実行すると旧R2 3/3→V1 0/3。従来テストは正のG47に家族根拠なしでAUTOを期待しており、今回の独立審査済み安全条件と矛盾。さらに従来CIは当該ファイル直呼びだが unittest.main がなく実行0。製品の安全判定は変えずテスト1ファイルのみ追加修正：未確認/欠落→HOLD・数値なし、明示under16→正しい算術と所得確認、税額不一致/不正G47/兄弟独立の既存負例を保持、mainを追加。旧V1失敗記録を保持し、修正後3/3実行成功。最終新blob616079fbfb904d401de77930d63ce22129d1127e、元060d35be9cd41173fde5472ed7a767965464bc1a。
最終V2 detached candidate tree915fcb53b68be40bed1029319af6a8fc0d3bcb71（V1 tree150f7d24は正式候補でない）。9元修正＋追加1テストのみ、384→385 files、不選択全維持。R2_SUPPLEMENT.patch SHA256 492aecbbd965600f144396132b5434788c374d2edb0cda60a0a9a2afb5293637、cold 10/10 exact。上のV1記述の9パス/tree/patchは履歴、引渡しには必ずV2 10パス/最新manifest使用。
実Linux: reader104/104（native personal16/font1含む、別計上しない）、automatic21/21、manual26/26、family5/5、high adjustment V2 3/3、別native G47 19/19・basic19/19・amount7/7、missing-font62 contrasts、年分4/4、追加discover11モジュール全成功。その他今回実行済みの項目は ROOT_SELECTED_RESULTS.json / ROOT_EXTRA_DISCOVER.json、初回引数/未配置依存による失敗は修正後実行ログのみ合格に計上、main不在の無試験終了はPASSにしない。Windows/Excel/VBA/11名/WEB/配布未実施。依存はこのLinux環境 pypdfium2 5.13.0, PyMuPDF 1.26.6, openpyxl 3.1.5, Pillow 13.0.0 であり元CIの版と同一でない。
