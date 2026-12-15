# スマートフォン実機・ローカル動作試験（合成原票専用）

正式公開ではありません。GitHub ActionsのMOBILE_LOCAL_QA成果物をPCへダウンロードし、展開します。Node.js 22以上を使用します（既にある場合は再インストール不要）。npm installは不要です。

1. PowerShellで展開先を開き、`node scripts/verify-mobile-package.cjs --verify` を実行。PASSのbuildSha・runIdをダウンロード元のActionsと照合する。不一致・FAIL時は中止。SHA-256は同梱内容の整合性検査で、電子署名や実原票の識別ではない。続いて `node scripts/serve-review.cjs --root dist` を実行し、PCブラウザで表示された127.0.0.1のURLを開く。
2. iPhone/Androidを同じ信頼できる家庭内・事務所内Wi-Fiに接続。PCの `ipconfig` でWi-FiのプライベートIPv4を確認する。
3. PC側のサーバーをCtrl+Cで停止し、例として `node scripts/serve-review.cjs --root dist --lan-synthetic-only 192.168.1.10` を実行する（IPは実際のPCアドレスに置換）。
4. スマートフォンのSafari/Chromeで表示されたURLを開く。接続できない場合は組織の管理者に確認する。ファイアウォールを無効化したり、ルーターのポート転送、公開トンネルを設定しない。
5. OCR_QUALITY_ACCEPTANCE.mdのM01〜M08を合成原票で実施し、試験後Ctrl+Cで停止する。

LAN HTTPは暗号化されない。**実原票・実際の氏名・金額を使用しない**。このサーバーは静的ファイルのGET/HEADのみ許可し、アップロードAPI、外部通信処理、アクセスログを実装しない。ブラウザ・OS・ネットワーク機器側の記録や盗聴を防ぐ機能ではない。HTTPのためブラウザの安全なコンテキストを要する機能が利用できない可能性がある。物理端末の正式受入と実原票検証は別途、承認済みの安全な環境で行う。

既定はPC内のみに限定し、LAN接続は明示指定したRFC1918のIPv4だけにバインドする。ルーターやファイアウォール設定は変更しない。サーバーは公開ホスティング用途ではない。NO DEPLOY / NO ADS / RELEASE HOLD。


## 同梱ファイルと期待結果

`qa-fixtures/` の01～05は完全合成の**負例**（源泉徴収票ではない）です。06～37も完全合成です。実在の原票を加工しておらず、正しい金額候補の取得率を測る資料ではありません。端末へコピーするときも実原票は混ぜないでください。

| ファイル | 試験内容 | 期待結果 |
|---|---|---|
| 01-electronic-not-slip.pdf | 電子PDF・文字層あり | HOLD・転記不可 |
| 02-scan-not-slip.pdf | 画像だけの1ページPDF | HOLD・転記不可 |
| 03-photo-not-slip.png | 合成PNG（1100×800） | HOLD・転記不可 |
| 04-batch-20-pages.pdf | 20ページの画像PDF | 各行HOLD・途中取消し可能 |
| 05-blank.pdf | 白紙の画像PDF | HOLD・転記不可 |

M02は02または03を10回、M03は02から03に変更して試験。M05は04を使い、長時間かかるときは途中消去・再試行を優先する。単票で04を選択した場合もページ数超過で拒否されることを確認する。

### 架空の手入力による正常系

新規入力（原票選択なし）で所得年2026、給与収入7,000,000円、社会保険料1,000,000円、標準市町村、ワンストップ、その他条件なしとする。適用条件の確認前はHOLD、確認後の期待参考上限は109,000円、住民税所得割は374,500円（既存の合成回帰値）。給与の変更、入力クリア、ページ離脱・復帰後は古い109,000円が表示・印刷されないことを確認する。正常系のOCR・CSVも下記合成原票で別途測定する。実原票精度の受入完了とはしない。

結果記録は機種・OS/ブラウザ版・ビルドSHA・M番号・PASS/HOLD/FAIL/未実施と所要時間に限定する。架空の正常系でも実際の税額・納付額の証明にはならない。

### 正常系追加ファイル

- 06-positive-electronic.pdf：令和8年分、重要4金額を正しく記載した架空の簡略帳票。年分2026・給与収入7,000,000・給与所得5,200,000・所得控除1,670,000・社会保険料1,000,000が候補。原票確認前は転記不可、確認後も適用条件確認と自治体区分選択が必要。標準市町村・ワンストップでは109,000円が期待値。
- 07-positive-mixed-batch.pdf：1ページ目は正常系、2ページ目は支払金額欄を重複させた矛盾原票。1ページ目のみ確認後109,000円、2ページ目はHOLD。CSVの2ページ目の寄附上限額は空欄。
- 08-positive-image.png：06を画像化した試験用サンプル。実際の画像OCRで候補取得できるかは端末で測定し、HOLDでも安全停止として記録する。公式帳票の画像認識率を証明するものではない。

この3ファイルは簡略化された架空資料であり、実際の源泉徴収票ではない。画像・PDFに「架空の試験用資料　提出・申告には使用不可」と記載。独立した実原票の精度統計には含めない。生成は `scripts/make-positive-fixtures.py`、PyMuPDFとfonttoolsおよびインストール済みNoto Sans CJKフォントを使用する。CIでは合成資料だけを生成する。

09-positive-lines.png は同じ架空金額をカンマなしの整数で項目名と同一行に印刷した追加合成画像。08は変更しない。漢字・かな同士の空白を除いて正確な項目名・表題を照合するが、数字間の空白やピリオドを補正して金額として扱わない。原画像・コントラスト補正画像の一致と原票確認は必須。09の結果を実原票精度と混同しない。08/09はPC①で完全一致候補と109,000円を確認済み。物理iPhoneの結果は未確認。


### 10～24の追加帳票（すべて合成）

| ファイル | 期待値・検証内容 |
|---|---|
| 10-bilingual-varied.png | 2025年・6,431,200／4,704,960／1,389,240／824,600円（4金額の転記照合のみ、税額は確定しない） |
| 11-bilingual-printed-period.png | 実ピリオド印字、HOLD |
| 12-bilingual-printed-minus.png | 負号、HOLD |
| 13-bilingual-duplicate-label.png | 重複欄、HOLD |
| 14-bilingual-conflicting-year.png | 年分競合、HOLD |
| 15-bilingual-jpeg.jpg | 2026年・7,000,000／5,200,000／1,670,000／1,000,000円。PC①で完全一致・109,000円 |
| 16-bilingual-low-contrast.png | 15と同じ正解、PC①で109,000円 |
| 17-bilingual-raster.pdf | 15と同じ正解、PC①で完全一致・109,000円 |
| 18-bilingual-raster-mixed.pdf | 1ページ目は17と同じ正常系、2ページ目はピリオド印字。PC①で正常行109,000円、負例HOLD・CSV空欄 |
| 19-bilingual-previous-year.png | 2025年・5,000,000／3,560,000／1,430,000／750,000円。2026年見込額確認後57,000円、PC①成功 |
| 20-raster-period.pdf | ピリオド印字、HOLD |
| 21-raster-minus.pdf | 負号、HOLD |
| 22-raster-duplicate.pdf | 重複欄、HOLD |
| 23-raster-year-conflict.pdf | 年分競合、HOLD |
| 24-raster-prior-year.pdf | 19と同じ正解、画像PDF。PC①で完全一致・翌年試算57,000円（物理iPhone未受入） |

金額は支払金額／給与所得控除後／所得控除合計／社会保険料等の順。対象年2026、標準市町村、ワンストップ、その他条件なしの合成例。正常資料のHOLDは認識失敗として記録し、安全性合格と認識合格を区別する。年分・4金額が一つでも誤ったまま転記可能ならFAIL。負例が転記可能になった場合もFAIL。確認前に転記・限度額を表示しないことを確認する。

### iPhone試験の記録

- M01: 06、08、09、10、15、16、17、19、24、29、30～33。正常資料の認識結果（EXACT/HOLD/WRONG）と所要時間を別々に記録。
- M02～M03: 03の連続読取、08の途中で06への差替え、読取再開。
- M04: 19を2026年対象で試算し、見込額確認前HOLD、確認後57,000円。原票年2025・試算年2026・住民税2027年度を確認。年分変更で旧結果を失効。
- M05: 04と07・18。一括の正常/異常を分離、CSV負例の限度額空欄を確認。
- M06～M08: 履歴・タブ復帰、縦横回転、文字拡大、印刷画面とCSV保存を確認。11～14、20～23、25～28、34～37もHOLD確認。端末でメモリを取得できなければ未計測と記録。
- 機種、OS/Safari版、ビルドSHA、M番号、合成ファイル番号、認識/安全性の判定、秒数のみを記録。スクリーンショットは合成画面のみ。通知・他アプリ・実データを含めない。
- Android実機は所有者指示により省略（NOT_TESTED）。Windows/Linux WebKit・狭幅エミュレーションで物理iPhoneの代用合格としない。

実機検証を開始する前に、対象CIの成功とビルドSHAを確認してください。未受入の研究設定は製品に混ぜません。公開・実原票使用の許可ではありません。

### 25～29のJPEG（製品側合成受入済み）

25はピリオド、26は負号、27は重複欄、28は年分競合（HOLD必須）。29は19と同じ2025年正常金額、2026年見込額確認後57,000円。すべて架空。PC①の製品経路で、条件を満たすJPEGの固定1.18倍描画および画像PDFの固定2倍描画を受入済み。物理iPhoneの結果ではない。

### 直近の実機証拠

[CI #46141086383](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46141086383)（SHA 0a54ff4c71d931f6b6400a2df34b63b63f64fa78）全4ジョブSUCCESS。PC① headless Edgeで15/16/17/19/24/29完全一致、18混在正常行109,000円と異常行HOLD、29の翌年57,000円と360px画面を確認。最新パッケージのSHAと同一とは限らない。物理iPhoneはNOT_TESTED。

### 記録テンプレート（合成のみ）

ビルドSHA／CI Run ID：
機種／iOS／Safari版：
M01～M08の各M番号ごとに、合成ファイル番号、認識（EXACT/HOLD/WRONG/NOT_TESTED）、安全性（PASS/FAIL/NOT_TESTED）、秒数を記録。未実施をPASSにしない。メモリ未取得は未計測。スクリーンショットは合成画面のみ。実際の氏名・金額・原票・個人端末の通知は記録しない。

### 30～37 薄い印字の合成資料（2026-12-01追加）

既存08/09/10/19/11/12/13/14の固定合成PNGを、RGB各成分170～255の範囲に変換した派生資料。実原票を使わない。PC① Edge・Linux WebKitで従来のブラウザ内変換による正常4/4、異常4/4 HOLDを確認済み（[Run #46424036313](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46424036313)）。今回から同じ画像をファイルとして同梱し、CIで従来の変換との全画素一致および製品経路を検証する。新パッケージCIは未確認。物理iPhoneは未実施。

| 番号 | 元資料 | 期待結果 |
|---|---|---|
| 30 | 08 | 年分・4金額完全一致 |
| 31 | 09 | 年分・4金額完全一致 |
| 32 | 10 | 年分・4金額完全一致 |
| 33 | 19 | 年分・4金額完全一致 |
| 34 | 11 | HOLD・転記不可 |
| 35 | 12 | HOLD・転記不可 |
| 36 | 13 | HOLD・転記不可 |
| 37 | 14 | HOLD・転記不可 |

正常のHOLDは認識失敗として記録し、異常の転記可能はFAIL。派生画像は独立実原票の統計に加算しない。スマートフォンへのコピーはこの固定合成ファイルだけを使用する。NO DEPLOY / NO ADS / RELEASE HOLD。

### 2026-12-01 37件パッケージ受入とWindows互換性修正

[Run #46528324053](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46528324053) at 22127e108707: 静的・Windows hosted・WebKit SUCCESS。37資料・93ファイルの整合性、WebKitで派生画像の全画素一致、正常14/14、異常16/16 HOLD、誤転記0・外部通信0をログ確認。PC1 job 142236122722 はパッケージ検証成功後、Windows PowerShell 5.1による node -e 内の引用符消失で構文エラー、OCR未実行。CI専用 --verify-ci を追加し、環境変数のSHAとrun IDを検証スクリプト内部で照合する。Linux・Windowsで共通の引数を使用し、欠落・不正・不一致の拒否試験を追加。手動 --verify は従来どおり。新CI・物理iPhone・PC2未受入、公開HOLD。

### iPhone合成試験の集計（2026-12-01）

リポジトリの `public-web/quality/score-mobile-synthetic.cjs` は固定正常14・異常16資料とM01～M08の自己申告記録専用。今回以降のモバイルZIPに `quality/score-mobile-synthetic.cjs` と全項目NOT_TESTEDの `MOBILE_QA_REPORT_TEMPLATE.json` を同梱する。先に `node scripts/verify-mobile-package.cjs --verify` を実行する。テンプレートは上書きせず別ファイルへコピーし、各行を実測した結果のみ記入する。PowerShell 5.1では展開先で `$m = Get-Content -Raw MOBILE_QA_MANIFEST.json | ConvertFrom-Json`、`Copy-Item MOBILE_QA_REPORT_TEMPLATE.json report.json`（既存report.jsonがない場合のみ）、編集後 `Get-Content -Raw report.json | node quality/score-mobile-synthetic.cjs --score $m.buildSha $m.runId`。テンプレート自体を編集するとパッケージ検証が失敗する。SHA/run IDは実際に使用したパッケージのmanifestから照合する。未実施、正常HOLD、誤候補、異常候補、操作失敗を区別し、全38項目の報告合格でも物理端末の真正性や独立実原票精度を認定しない。M01～M08は上記手順全体を実施した場合のみPASS。機種・OS・ブラウザ版の記録は従来どおり別にローカル保管。原票・金額・氏名・端末ID等の入力を禁止。製品・公開判定に使用しない。

### 2026-12-01 PC1実機受入完了・集計機能同梱

[Run #46535106271](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46535106271) SHA 0f60a9a1d8a4a24b284f15112c2f900761024dd0 全4 SUCCESS。PC1 job 142259877265 で新 --verify-ci が成功（37資料、93ファイル）、通常10/10・薄印字4/4、負例16/16 HOLD、誤転記0・外部通信0。artifact 15435197938 の result.json SHA一致・PASS、Edge 158.0.4370.45、OS 10.0.26300。16-format-review、25-jpeg-product-hold、18-raster-batch-rows、29-forecast-confirmed-360、medical-manual-details-360、batch-cancelled の6画面を目視（薄印字の専用画面なし）。PR 4bed06c67da9 の5ワークフローSUCCESS。今回から集計CLIと未実施テンプレートの2ファイルをmanifestに追加し、テンプレートの内容・SHA/run ID一致を検査する。合計95ファイルを想定、新CI未確認。PC2は旧Run #46434087705 割当待ち、旧SHAは互換性修正前。物理iPhone未受入、独立実原票未評価、公開HOLD。

### Excelでの合成試験記録（2026-12-01）

[Run #46541928234](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46541928234) SHA 747cf7f3fc79ebb6ab63edb0cce7f23e611708a0 は全4 SUCCESS、PC1 job 142283504822 で95ファイル・37資料、正常14/14、異常16/16 HOLD、外部通信0・誤転記0を確認。artifact 15436752453 を取得して全95 SHA256、manifest/テンプレート照合、誤SHA拒否を独立再検証。物理iPhoneの実測は未実施。

Node 22で展開先から `$m = Get-Content -Raw MOBILE_QA_MANIFEST.json | ConvertFrom-Json` を実行。JSONに代えて `node quality/score-mobile-synthetic.cjs --template-csv $m.buildSha $m.runId | Set-Content -Encoding ASCII report.csv` （新規ファイルのみ）でExcel用CSVを作成できる。Excelで開き、実測後にrecognition/safety/seconds/operationのみを編集。build/run/id/expectedと見出しは固定、金額や氏名などは入力しない。CSV UTF-8（カンマ区切り）で保存し、`Get-Content -Raw report.csv | node quality/score-mobile-synthetic.cjs --score-csv $m.buildSha $m.runId` で集計する。初期状態はINCOMPLETE、すべての実測が合格の場合のみREPORTED_SYNTHETIC_PASS。UTF-8 BOM・CRLF/LFに対応、自由記述・数式・不正値・重複・欠落・別ビルドを拒否する。従来JSON経路も維持。新CI未確認、公開HOLD。

### 自動試験の開発版（2026-12-01）

スマートフォンでの手作業を減らすため、合成試験専用の `/mobile-auto.html` を実装。製品distは不変更、既定サーバーでは404。新パッケージの整合性検証後に、従来のLAN起動コマンドの末尾へ `--mobile-auto` を追加すると、自動試験専用URLが表示される。SafariでそのURLを開き「自動検証を開始」を押す。固定合成30件（正常14、異常16）の原票選択、OCR、確認前未転記、正常候補の年分・4金額一致、異常HOLDを順次試験し、結果JSONを端末に保存できる。実際の原票選択画面は非表示。HTTPは暗号化されないため実原票禁止。途中停止は現資料の終了後。画面を開いたままにする。File/DataTransferが使えない端末やタイムアウト時は手動試験へ切替。自動結果には機種証明・M02～M08の操作受入・実原票精度を含めない。Linux WebKitで全30件、既定ルート拒否・任意ファイル拒否・POST拒否・外部通信0を検証するCIを追加。新CI未確認、物理iPhone未受入、公開HOLD。

### 一括試算の自動確認（2026-12-01）

自動検証を単票30件に加え、固定混在PDF 07（電子）と18（画像）に拡張。両方について原票年と4金額、確認前の空欄、異常行の確認禁止、正常行の確認後109,000円・異常行空欄、給与入力変更による金額失効・CSV出力禁止、一覧消去を実際の製品イベントで検査する。自動結果v2には単票・一括の件数を別々に保持する。CSVファイル保存や物理印刷・回転・手動操作の合格は認定しない。旧自動版CI実行中につき新旧とも実ブラウザ受入未完了、公開HOLD。

### 連続自動検証のブラウザ終了対策（2026-12-01）

[Run #46550061974](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46550061974) のLinux WebKit job 142311401952で従来個別試験は正常14/14、負例16/16 HOLD、誤転記0・外部通信0。しかし連続自動ページの試験は約67秒後にpage/context/browser closedで失敗した。メモリ蓄積は原因候補であり、OSのOOMを確認したわけではない。対策として各資料の完了ごとにページを再読み込みし、合成結果の固定スキーマ・順序・SHA/run IDのみを専用ページのsessionStorageに一時保持する。READYのみ自動継続、ACTIVEで予期せぬ再読込時はINCOMPLETE（INTERRUPTED）、完了・停止時は消去。実原票・OCRテキスト・金額は保存しない。製品ページは変更しない。結果v3のCIで32回以上のナビゲーション、全30+2件、終了時記録消去、ACTIVE中断を検査する。原因確定・対策の実ブラウザ効果は新CIまで未確認、物理iPhone未受入。公開HOLD。

### 2026-12-01 自動検証の受入とPC起動簡略化

[Run #46551160909](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46551160909) のWebKit job 142315263952のログ本文でチェックポイント30+2、正常14/14、異常16/16 HOLD、一括2/2、外部要求0を確認。PR HEAD 456fe4d0dbdb、実際のPRマージ検証SHA 78ed4baf0a3540331f6c4e884232a043f49d92ce。artifact 15441188154 の96ファイルSHA256・全NOT_TESTEDテンプレート・製品distに検証コードが含まれないことを独立照合。物理iPhone未実施、PC1のこのSHAはSKIPPED。定期タスクは既存修正を確認（新規コミットなし）。

新パッケージではWindows PCで `START_MOBILE_QA.cmd` をダブルクリックし、同一の信頼済みLANのプライベートIPv4を番号で明示選択、YESと入力するとパッケージ整合性を検証して専用URLを表示する。Node.js 22以上が必要。ネットワーク選択を自動推定しない。ファイアウォール・ルーター設定は変更しない。Safariで表示URLを開き、開始ボタンを押す。作業後PCのウィンドウでCtrl+C。新起動スクリプトは合成専用、実原票禁止、公開HOLD。今回追加した2ファイルもmanifestの対象（98ファイル予定）。実機ランチャー起動と新CIは未確認。

### 2026-12-01 ランチャー同梱版受入と改行コード修正

[Run #46559622932](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46559622932) HEAD 02fa6147f7df7ab92753fcf70fead4254b9a67db の全4ジョブSUCCESS。Linux WebKit自動単票30/30、一括2/2、外部要求0。PC1 job 142344186513 は通常10/10・薄印字4/4、異常16/16 HOLD、誤転記0、画面受入PASS。artifact 15444897781 の98ファイル・37資料、SHA/run IDを独立展開・検証済み。起動CLIの取消しをNode22のLinux隔離環境で確認（Windows cmdの対話・物理iPhoneは未確認）。別のGAS回帰 Run #46559629093 job 142343456018 はWindowsのdetached checkoutで START_MOBILE_QA.cmd のローカル変更判定により停止。ルートの既存 .gitattributes は *.cmd text eol=crlf、GitオブジェクトにCRLFを直接登録したことが原因。隔離Git環境で core.autocrlf=true と同じ属性を用いて元のCRLF blobによる変更判定・checkout拒否を再現。LF blobへ正規化した後、Windows向けCRLF checkout・clean status・ブランチ切替を確認した。起動処理は変更せず、GAS/Excel/属性設定・安全ガードは変更しない。修正後のCIは未確認。公開HOLD。

### 2026-12-01 改行修正後CIとWindows起動確認

HEAD 0433b3a8a99a のPR4ワークフローSUCCESS。GAS Run #46562193780 Windows detached checkout guard PASS。WEB Run #46562193709 WebKit job 142352923284 のログ本文で単票30、一括2、外部要求0、98ファイル整合性を確認。artifact 15446980183 のPRマージSHA c3c367adb48c9ed4ded88a51dbacefa0c1c10e14 とrun IDを照合し、全98ファイルのSHA256・サイズ・余剰欠落なし・distにmobile-autoなしを独立検証。Node 22.16.0のLinux環境で --verify-ci と起動CLIの終了コード0・取消し/候補なしを確認。cmdは展開物でCRLF13行。物理Windowsでのcmd取消し試験を既存trusted push物理CIに追加し、標準入力空行で終了、LAN起動なし・ログにローカルIPを含めないことを検査する。新CI未確認。PC上でのLAN接続許可・物理iPhone受入は利用者の操作が必要。合成のみ。公開HOLD。

### 2026-12-01 連続自動検証の再発調査

HEAD 9154a7ea1f9c のPR全4成功。trusted push Run #46563319973 のPC1 job 142356761456 で起動cmdの安全取消しステップSUCCESS（LAN非起動）、残り画面試験実行中。WebKit job 142356761491 は通常個別OCR正常14/14、異常16/16 HOLD、外部要求0だが連続自動検証で正常33がHOLD、18件終了後の次資料20で180秒待機しFAIL。正常13/14（未成功1）、異常4/16、残り未実施。原因は未確定。新対策: 各処理終了後750msの解放待ち、資料開始ID・正常HOLDの固定区分・失敗IDと固定エラー分類を記録。取得失敗をOCRのHOLDと混同しない。リトライによる成功への置換なし。固定合成503注入回帰を追加。実原票/OCR文字列/金額/任意例外文は記録しない。実機iPhoneへの依頼は安定性確認後。製品コード不変。新CI未確認。公開HOLD。

### 2026-12-01 自動試験JSONの独立再集計

自動ページの結果v3（failedFixture追加済みの版）を既存のスコアCLIで独立検査できるようにした。展開した検証パッケージで `$m = Get-Content -Raw MOBILE_QA_MANIFEST.json | ConvertFrom-Json`、`Get-Content -Raw mobile-auto-synthetic-result.json | node quality/score-mobile-synthetic.cjs --score-auto $m.buildSha $m.runId`。固定順序30+2、年分・4金額照合の報告結果、SHA/run、集計値・中断/失敗状態を再照合。既に正常HOLD等が観測された中断は独立集計FAIL。余分な項目や自由記述、別ビルド、不正件数、順序/重複/欠落、物理端末認定の偽装を拒否する。CLIは物理端末の真正性や実原票精度を認定しない。実ブラウザCIで実出力の正常・中断・503取得失敗もスコアと照合する。旧CI実行中、実機iPhone未実施、公開HOLD。

### 2026-12-01 別LANのiPhone向けHTTPS専用候補（ユーザー承認済み）

LAN接続不可のため、正式版と分離した固定合成32資料専用の静的配信用候補を作成する。現行main・Excel/GAS・製品distは変更しない。通常の製品HTML、入力UIへのリンク、実原票、収集API、広告、解析タグは配信しない。既存の実製品ハンドラは非表示/inertのDOMで固定資料を自動試験するためのみ利用する。CSP metaとホスト用_headers、noindex/robots、404を同梱。GitHub Pagesのサブパスにも相対URLで対応する。公開はこの合成専用成果物のみに限定され、税務計算正式公開はHOLD。公開URL・HTTPSヘッダー・外部通信・自動32件はホスト上で別途検証する。GitHub Pagesは現時点has_pages=false、管理用APIは利用できない。専用ホスト接続・設定が必要。新CI未確認、未デプロイ。

静的候補の回帰: 同じビルドのパッケージから一時ディレクトリに再生成、マニフェスト全ファイル照合、サブパスで通常ページ/原資料の不在、JS無効時にも入力UI不可視、32資料の自動実行・外部要求0・JSONダウンロードをWebKitで検証する。ローカル検証サーバーであり物理iPhone・実際のHTTPSホストの認定ではない。実際の外部配信は専用プロジェクトのみで、ホスト設定・URL・ヘッダー確認後に案内する。


## 実配信後の静的HTTPS照合（未受入）

`scripts/audit-remote-mobile-https.cjs` は、独立検査済みCI ZIPから得た `QA_SITE_MANIFEST.json` とそのSHA-256、CIの実build SHA・run IDを使用し、検証専用Vercelホストのルート、配信ファイル、7セキュリティヘッダー、固定資料のMIME、禁止7パスの404を読み取り専用GETで照合する。ホスティング設定ファイル3件はHTTP取得対象外。公開URLは所有者が専用プロジェクトのデプロイ記録から確認したものを使用すること。実際のHTTPS照合・外部通信とワンクリック試験・JSON保存・物理iPhoneは別工程で、静的照合PASSのみで公開受入としない。ローカルアダプタ試験では本物のHTTPSを主張しない。

`node public-web/scripts/audit-remote-mobile-https.cjs URL BUILD_SHA RUN_ID MANIFEST_FILE MANIFEST_SHA256`


## 2026-12-01 HTTPS配信・利用者提出の自動合成試験結果

専用Vercel検証サイトの実配信READYを確認。配信対象は合成専用CI #46587919196、build SHA 53feddb7cd04a93d404f04702cd59f9e9b4e601d。配信ソース87ファイル、HTTPS応答200、7セキュリティヘッダー、禁止7パス404をVercel経由で確認。利用者が返送した自動試験JSON（v3）を独立再集計し、配信build/run ID、固定順序30単票＋2一括、各行の期待値・認識・安全性、全件完了を確認。通常正常10/10、薄印字4/4、異常16/16 HOLD、一括2/2 PASS、誤転記0、安全失敗0。個別処理時間合計67.715秒（待機・ページ遷移を除く）、単票中央値2.124秒、最大2.794秒。利用者提供の実行報告であり、JSON自体の physicalDeviceVerified=false、manualOperations=NOT_TESTED、accuracyCertified=false、independentRealSlips=0 を維持。機種・OS・Safari版の本人確認、M01～M08手動受入、実際の外部通信監視、独立実原票精度は未確定。原本JSON、個人情報、端末IDはGitHubへ送信しない。正式公開HOLD。配信済みビルドの証拠と最新PR CIの証拠を区別する。


## 2026-12-01 ワーカー停止対策後の受入・検査強化

[Run #46640295760](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46640295760) HEAD 5b1d1b09686a / merge SHA 57c6cafcd766abd5864e74972c12f0292c67143d。ホスト4ジョブSUCCESS、物理Windows SKIP。ログでDOM停止対策、ローカル・独立配信の各正常14/14、異常16/16、一括2/2、外部通信0、oom_kill 0、静的照合83資産・禁止7パスPASSを確認。配信用artifact 15484517903の実ZIP SHA256 4a73b8866877130565875340095f3e04b060f40be7c8673a6eb6094e5555dbd9、86ファイル・32合成資料・ビルド/run IDを独立照合。配信済み旧ビルドは置換しない。次の検査強化ではワーカー例外・読み取り失敗を異常資料の正しいHOLDとして合格集計しない。実ブラウザ故障注入回帰では既知の合格行を試験用チェックポイントに再利用し、負例11で起動例外を発生させFAIL・異常HOLD0・原文非記録を確認する。故障注入の前置行は追加認識実績ではない。新CI未確認。製品計算・OCR認識条件を変更しない。公開HOLD。


## 2026-12-01 負例故障注入の受入・一括PDF検査拡張

[Run #46650111146](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46650111146) HEAD 8e08630d2b13 / merge SHA edacdd01860d7fe6fea98f73954a401dc48b13fa。ホスト4ジョブSUCCESS、物理Windows SKIP。job 142652724838 の実ログで単票故障注入 WEB_MOBILE_NEGATIVE_WORKER_FAILURE_NOT_HOLD_PASS、通常10/10・薄印字4/4、負例16/16、一括2/2、外部要求0を確認。独立配信 job 142652724866 も正常14/14、異常16/16、一括2/2、外部要求0、32ナビゲーション。両WebKit oom_kill 0。2コミット連続全ホスト成功は長期安定性の確証ではない。一括PDFでは既存batch.jsがreadPage例外を「読取不能：手入力・原票確認が必要」とするため、検証側で内容矛盾HOLDと区別する。混在電子PDF07の第2ページだけ読取例外を注入し、合格済み単票行を故障試験用checkpointに再利用、集計FAIL・原文非記録を検査する。前置行は追加OCR実績ではない。製品計算・認識条件・配信済みサイト不変更、新CI未確認、公開HOLD。


## 2026-12-01 最新物理Edge受入チェックポイント

PR #6のHEAD 586fed7314b4 に対する Run #46654224045 は静的・Windows hosted合格、WebKit2ジョブ実行中（新変更時点）。過去PC1 job 142356761456 SUCCESS、専用PC2旧 Run #46434087705 job 141902456672 は依然queued（旧SHA）。専用PC2の重複起動は行わない。最新開発の信頼済みbranch pushでは既存shared Windowsラベルを利用し、静的・Windows hosted・ローカルWebKit・独立配信WebKitの全合格後のみ物理Windowsジョブを起動するよう依存関係を強化する。最新のHTTPS監査スクリプト・remote試験のsyntax gateも追加。PRから私有PC実行禁止、既存の権限・ラベル・固定合成資料のみ・配信済み版不変。今回のCIおよび物理受入は未確認。公開HOLD。


## 2026-12-01 WebKit独立検証の追加分離

Run #46654224045: ローカルjob 142667300900 は正常14/14後、負例12でFAIL（詳細READ_FAILUREはコンソール許可リスト漏れのため未採取）。独立配信job成功。Run #46654742304: ローカルjob 142669082763 通常10/10・薄印字3/4、19のfaint変種がHOLD、負例16件安全停止・誤転記0・oom_kill 0。独立配信job 142669082804 正常14/14、異常16/16、一括2/2、外部通信0。原因は未確定。ローカル連続自動ハーネス（故障注入含む）を形式別OCR試験から別CIコンテナに分離。既存の全試験と合格基準を保持し、物理Windowsは全5ホストジョブ合格後のみ。固定READ_FAILUREログと形式別HOLD詳細を追加、任意OCR文字列・個人情報は記録しない。認識式、税額式、配信済みサイト不変。新CI未確認。公開HOLD。


## 2026-12-01 分離後の全ホスト受入

[Run #46655814851](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46655814851) HEAD 8b1f50288769 / merge SHA 2256362487a2c687d43083c16d6b782ba5b99446 はホスト5ジョブSUCCESS、物理Windows SKIP（PR）。WebKit3ジョブの個別ログで通常10/10・薄印字4/4・異常16/16、一括2/2、ローカルの単票・一括故障注入PASS、独立配信32ナビゲーション、外部通信0、oom_kill 0を確認。最新配信用artifact 15491664166 のZIP実体SHA256 64197ea3b082844f09bff2d2c4b116f04b3af902fca2d7f9972146b78bbba433、manifest SHA256 70a97ef1a6277b98218d2ccbe0c2a3b87b66543fe374e3a8dcab10a46c1ab499、86ファイルのサイズ・ハッシュ、固定32資料、HTML2件、7ヘッダーを独立照合。配信済み旧ビルド維持。信頼済みpushの物理ジョブの新結果はPR専用取得APIでは未確認。重複実機ジョブの起動を避ける。長期安定性・物理端末最終受入・実原票精度未確定。公開HOLD。


## 2026-12-02 WebKit認識拒否の再発・v7例外経路の分離

Run #46728779603 HEAD 04be100a641e / merge 6b4e496655a28c26947d0b4f2cb30f4b32eaf6ab。静的（原票重複検査含む）・hosted Edge・独立local mobile成功、remote job 142934900933 は正常16で OCR_WORKER_RECOGNIZE、format job 142934901075 は前年JPEG29で同コード・695ms。oom_kill 0、操作期限超過ではない。根本原因未確定。[Tesseract v7.0.0 createWorker.js](https://raw.githubusercontent.com/naptha/tesseract.js/v7.0.0/src/createWorker.js) はrejectメッセージ時のjob promise拒否に加えerrorHandler未指定時の重複throwを行う。[loadImage.js](https://raw.githubusercontent.com/naptha/tesseract.js/v7.0.0/src/worker/browser/loadImage.js) のFileReader失敗と [setImage.js](https://raw.githubusercontent.com/naptha/tesseract.js/v7.0.0/src/worker-script/utils/setImage.js) の画像読込拒否を区別する固定コードを追加。原文・スタック・画像は出力しない。errorHandlerは重複throwのみ抑え、job promise拒否、HOLD、期限、終了処理を維持。既知5種の合成故障試験を追加。認識条件・合格基準・税額式・配信済みサイトは不変更。新CI未確認。公開HOLD。


## 2026-12-02 認識段階の診断・障害ワーカー再利用防止

Run #46803572092 HEAD 1066007a80ea / merge 0d71dc24e630af5f138d9379fff8e56169ef2213。static、hosted Edge、独立local・remote mobile成功（remote 14正例・16負例・2一括、外部通信0）。形式別job 143196706089は正常09 PNG、1381ms、OCR_WORKER_RECOGNIZE、oom_kill 0。既知画像読込・runtime分類外で原因未確定。認識呼出しを固定9段階で識別し、失敗時のセッションに固定エラーのみを保持。補助grid等のcatch後にもensureCurrentで認識失敗を再送出し、同じ異常workerを再利用しない。正常・補正読取の故障注入、終了1回、転記禁止、明示的な新読取で診断消去と再確認をテスト追加。任意例外、画像、OCR文字列の記録なし。診断は単票DOM内と固定合成形式別CIログのみ。認識アルゴリズム、税額式、配信済み版、合格基準不変更。新CI未確認。公開HOLD。


## 2026-12-02 段階診断後の全ホスト合格・終了拒否の安全停止

Run #46851742137 HEAD a2128f355194 / merge 16d7f9934bd53b83e3936cd2c78612c614712307。個別5 hosted jobs SUCCESS、物理Windows SKIP。形式別通常10/10、薄印字4/4、異常16/16、混在PDF PASS。独立local/remote各14正例・16負例・2一括、故障注入単票・一括PASS、外部通信0、oom_kill 0。原画像・補正認識故障のDOM回帰PASS。根本原因・長期安定性未確定。配信用artifact 15589451939 ZIP実体SHA256 d2e30093fbf8fd2a13b7cac7958d8b3a1e41fd6f07021091aaadce63414180c5、manifest SHA256 ac89ff46406e8b08d8013f4ec90c95bc2a7860a43e13312bc90f6c1df42ea50e、86ファイル全件サイズ・ハッシュ、固定32資料、HTML2件、build/run、Vercel設定7ヘッダー、robots拒否を独立検査。HTTPS実ホスト全資産照合ではない。配信済み旧版不変更。terminate拒否でも安全な終了の確認不能として同一ページ再起動禁止。既存終了拒否・canvas解放回帰を独立DOMに移し、別ファイル選択後もworker起動1回、終了1回、転記禁止を確認する試験を追加。自動ハーネスにも固定9段階ログを追加、原文非出力。認識条件・税額式・基準変更なし。新CI未確認、公開HOLD。


## 2026-12-02 終了拒否試験のスコープ回帰修復

Run #46855917124 HEAD 15606a6d1297 / merge 51e83cbcc6b99e5730218ba8253532f4214c2031。static job 143372295166 は test-ocr-dom.cjs:624 の originalWorkerFactory 未定義で失敗、hosted Edge成功、後続WebKit・物理Windows SKIP。他3ワークフロー成功。終了拒否試験を別DOMに移した際に通常の起動・認識失敗試験が旧ローカル変数を参照した回帰。各故障試験で現factoryを捕捉しfinallyで復元、通常factoryとの同一性assertを追加。製品コード・認識条件・税額式・試験基準は不変。新CI未確認、公開HOLD。


## 2026-12-02 通常認識段階の障害・明示的PNG転送

Run #46856641204 HEAD 753c1393265d / merge a8792076100552b9d9349232cef118e125308d11。static DOM・終了拒否lockout PASS、hosted Edge・format・remote成功、local mobile job 143375867042 は17 raster PDF ORIGINALでOCR_WORKER_RECOGNIZE（正例6完了、外部送信の証拠なし、oom_kill 0）。[Tesseract v7 loadImage](https://raw.githubusercontent.com/naptha/tesseract.js/v7.0.0/src/worker/browser/loadImage.js) のCanvas経路はtoBlob内async FileReader、Uint8Array経路は直接byte変換。[createWorker](https://raw.githubusercontent.com/naptha/tesseract.js/v7.0.0/src/createWorker.js) はloadImage後recognize jobを送信する。今回、同じlossless PNGを明示的に生成・サイズ/MIME/signature/寸法検証しUint8Arrayで渡す。10M画素、64MiB上限、操作期限内、cancel/timeout後の遅延送信禁止。PNG変換失敗専用固定コード、4種異常と遅延cancelのDOM回帰、既存region mockも更新。原因がこの経路にあるという確証はない。旧配信不変、認識パス/合格基準/税額式は維持、新CI未確認、公開HOLD。


## 2026-12-02 PNG転送後の一括ページ読取障害

Run #46876788016 HEAD b2dd8b55aa5a / merge e14cb8f8ee9569caf23fff3b86e46192299a590c。static/hosted Edge/local mobile/remote mobile SUCCESS、物理SKIP。format job 143446308547 は単票30件終了後に混在18の reader failure assertion でFAIL。local/remote各14正例・16負例・2一括、外部通信0、oom_kill 0。失敗ページ・処理段階は旧batch.jsのcatchで失われたため根本原因未確定。ページ読取例外を固定stage/phaseに変換し、DOM行に保持、BILINGUAL_RECHECK_FAILEDも読取不能として区別。合成ハーネス・形式別試験に固定ページ番号/コードのみ出力、任意例外文は記録しない。正常行は従来通り個別確認、失敗行HOLDと金額未表示、再読取による古い診断消去を回帰で検証。認識条件・税額式・公開済み版・合格基準不変。新CI未確認、公開HOLD。


## 2026-12-09 引継ぎ時点の証跡区分

GitHubのRun #48033965154のジョブ一覧を直接確認（15 SUCCESS、任意旧WebKit研究1 SKIP、物理Windows Edge成功）。対象HEAD b36493d6156872c60567f22220b93127c9186fd1。所有者の引継ぎ報告では既存合成専用Vercel配信81/81照合およびiPhone Safari自動32件PASS（正例14/14、負例16/16、一括2/2、誤転記候補・安全性違反0）。今回、提出JSON原本の再取得・物理端末・実際のHTTPS応答の独立再検証は未実施。manualOperations=NOT_TESTED、physicalDeviceVerified=false、accuracyCertified=false、independentRealSlips=0を維持。M01～M08の手動受入、正式公開はHOLD。同一ビルドの自動試験を無理由で再実行しない。配信済み検証サイトを更新しない。


## 2026-12-09 M07 狭幅・横幅切替の自動化追加

既存の混在一括の合成2行を再利用し、844×390から390×844に戻す際の計算結果・確認状態の保持、計算/CSV/印刷/消去ボタンの可視性と水平表示領域を実ブラウザで検査する。新規OCRの繰り返しは不要。CSS viewport変更であり物理iPhoneの回転やSafari OS画面を合格扱いしない。既存M02/M03/M05/M08のPC1・DOM検査を維持。配信済み合成サイト不変、新CI未確認、公開HOLD。


## 2026-12-09 連続WebKit障害の再発と確定負例の早期終了

Run #48177851274: static job 147872563790 で所得割調整探索16件、住宅研究20件、縦横viewport試験PASS。hosted Edge、他のWebKit比較を含め13ジョブSUCCESS、local mobile job 147873593672 は正例14/14・負例8/16後のJPEG25で OCR_WORKER_RECOGNIZE_RUNTIME / BILINGUAL_CROP、oom_kill 0、誤転記候補0。一括未実施、物理Windows SKIP、任意研究SKIP。根本原因未確定。固定128MiB、OCRモデル、入力画像、認識パラメータ、肯定条件は変更しない。英語cropの完了結果が既存の金額・桁列・信頼度・2回一致条件のいずれかを満たさない時点で後続cropを省略する（同じ述語を最終判定にも使用）。正例は従来通り8回必須。worker失敗・取消し・期限超過は内容HOLDとして集計しない。単体・DOM回帰追加、新CI未確認。正式公開HOLD、既存配信サイト不変。
