# 実原票のローカル測定補助（承認前は合成のみ）

このツールはOCRを実行しない。画面の転記前候補と、二人による独立した原票確認結果を入力し、重複排除・匿名集計を補助する。実原票利用は別途承認が必要。CI/GitHub/Artifacts/相談チャット、クラウド同期フォルダに実原票・真値・候補・HMAC鍵を送らない。LAN HTTPの合成QAサーバーでは実原票を使用しない。

Node.js 22以上。所有者の管理下で、暗号化・アクセス制御・非同期保存先を確認済みの**リポジトリ外**の空フォルダを用意。例の場所は架空。ファイル権限0o600はWindows ACLを設定するものではない。

~~~powershell
node public-web/quality/private-records.cjs init "D:\PrivateBenchmark"
~~~

既存鍵・記録は上書きしない。benchmark.keyを保持する。同じ原票を別名保存してもHMACで重複を拒否する。原票台帳で各原票に無作為UUID v4を一度だけ割り当て、再スキャン・再撮影・端末変更時は同じoriginalIdを使う。原票IDを別ドメインのHMACに変換し、ファイルHMACとは別に全形式・端末横断で重複を拒否する。氏名・税額・ファイル名をIDに使用しない。原票台帳は保護環境内のみ。IDを付け替えた同一原票を機械だけで認定できるものではないため、独立した台帳監査も必要。旧記録で原票IDの証拠がないものは記述統計のみ（v6の統計目標未達）。旧記録の自動補完や削除は行わない。

原票ファイルと一件のdraft.jsonを同じ保護フォルダに置く。以下は架空の構造例（実際の測定SHAに置換）。sourceKindは合成ならsynthetic。別の人が独立に転記したsecondEntryを記入する。HOLDならresultは {"eligibleForManualTransfer":false} のみ。候補は本人による修正前の値を記録する。

~~~json
{
  "format":"digital-pdf",
  "device":"windows-edge",
  "sourceKind":"synthetic",
  "buildSha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "originalId":"00000000-0000-4000-8000-000000000001",
  "truth":{"year":2026,"salaryGross":7000000,"salaryIncomeReference":5200000,"deductionsReference":1670000,"socialInsurance":1000000},
  "secondEntry":{"year":2026,"salaryGross":7000000,"salaryIncomeReference":5200000,"deductionsReference":1670000,"socialInsurance":1000000},
  "result":{"eligibleForManualTransfer":true,"year":2026,"candidates":{"salaryGross":7000000,"salaryIncomeReference":5200000,"deductionsReference":1670000,"socialInsurance":1000000}}
}
~~~

~~~powershell
node public-web/quality/private-records.cjs add "D:\PrivateBenchmark" "fixture.pdf" "draft.json"
node public-web/quality/private-records.cjs score "D:\PrivateBenchmark"
~~~

formatはdigital-pdf / scan-pdf / photo、deviceはwindows-edge / iphone-safari / android-chrome / other。単一原票ファイル8MiB以下、PDF/PNG/JPEG。複数ページや同一原票の異なる画像は別件としない。入力値と独立照合を厳密検査するが、真の出典、実機・SHAの真正性や別人による確認を自動認定しない。記録は個別の税額を含む秘密データ。出力される集計は個別値を含まないが、共有は別途確認する。途中異常でbenchmark.lockまたはrecords.pending.jsonが残った場合、他プロセスがないことと原本の保全を確認してから管理者が復旧する。自動削除しない。実原票精度・正式公開はHOLD。


## 測定補助ツール専用ZIP（2026-11-29）

Actionsの Private benchmark toolkit (PUBLIC CODE ONLY) にある Furusato_PRIVATE_BENCHMARK_TOOLKIT 成果物は、公開コード・手順書・合成セルフテスト5ファイルとハッシュ目録だけを含む。展開先で以下を実行（Node.js 22以上、npm install不要）。

~~~powershell
node public-web/quality/verify-private-kit.cjs --verify
node public-web/tests/test-private-records.cjs
~~~

前者のtoolingSha・runIdを配布元Actionsと照合。後者は一時フォルダの架空データのみを生成し消去する。実原票・記録・鍵はZIPに含まない。toolingShaは測定補助ツールの版であり、draft.jsonのbuildShaには**実際に測定したOCRビルドのSHA**を入れる。両者を混同しない。目録は整合性検査であり署名ではない。展開フォルダに私的記録を置かない。実原票利用は別途承認された保護環境のみ。合成セルフテスト成功は実精度の証明ではない。

原票IDは例示値を使い回さず、保護環境で `node -e "console.log(require('node:crypto').randomUUID())"` により発行して原票台帳に登録する。実測の先頭から同一キー・単一台帳で管理し、集計に原票ID・HMAC・個別値は含めない。旧v5集計とv6の独立性条件は区別する。旧記録の変換には所有者による原票台帳の独立照合が必要。合成テストは独立実原票数に加算しない。


## 6区分の不足件数計画（2026-12-04）

~~~powershell
node public-web/quality/private-records.cjs plan "D:\PrivateBenchmark" "<実際に測定するOCRビルドの40桁SHA>"
~~~

空の記録庫でも実行可能。Windows Edge / iPhone Safari × 電子PDF / スキャンPDF / 写真の6区分について、現記録から同じ検証済み集計ロジックで、将来の追加原票がすべて完全一致した場合の最低追加件数を求める。空なら765件×6=4590件。HOLDは失敗として残す。95% Wilson下限99.5%以上（4金額と所得年・4金額の完全一致の両基準）、誤転記候補0、独立実原票・原票ID・単一の指定ビルドが必須。区分外の誤転記も停止。混在ビルド・独立照合不足・重複等を追加件数だけで解消できると扱わない。記録上限100000件を全区分合計で適用する。計画は保証・認定ではなく、将来の誤読で必要件数は増える。Android実機は未試験。CLIは従来通りCI拒否、個別値・鍵・指紋は出力せず、記録庫を更新しない。実原票利用・共有は別途承認。RELEASE=HOLD。


## 実原票測定対象ビルドの固定（2026-12-04）

実原票使用が別途承認された後、測定対象製品の実際の40桁ビルドSHAを独立確認し、保護された記録庫を初期化した後、以下で一度だけ固定する。

~~~powershell
node public-web/quality/private-records.cjs pin "D:\PrivateBenchmark" "<測定対象OCRビルドSHA>"
~~~

measurement-build.json はローカルの固定記録であり署名・実機証明ではない。ツールキットのtoolingShaではなく実際のOCRビルドを指定する。既存の実原票記録に対しては同一ビルドかつ実原票のみであることを検査する。固定前のreal追加、別ビルド追加、固定後のsynthetic追加、再固定、異なるSHAのplanを拒否する。旧合成記録庫を実原票記録庫に変更しない。未固定の旧記録は従来通り記述集計可能だが、新規実原票追加前に固定が必要。異なるビルドの測定は別記録庫で管理し、旧結果を新ビルドの証拠にしない。固定ファイルを手作業で変更・削除して再利用しない。所有者による出典・端末・ビルド監査と実原票利用承認は別途必要。CIは架空データのみ、RELEASE=HOLD。

固定ファイルを紛失した記録庫に既存real記録がある場合は、syntheticを含む全追加を拒否する。管理者が原票台帳・既存記録・対象SHA・バックアップを独立照合した場合に限り、既存real記録と同一SHAのpinを再作成できる。別SHAは拒否する。空記録庫の固定ファイル削除や意図的な記録改変を検出する仕組みではない。保護環境でファイルを保全すること。


## 旧集計CLIの利用禁止（2026-12-05）

旧 `public-web/scripts/ocr-accuracy-metrics.cjs` のCLIは廃止。リポジトリ内の `.private/ocr-benchmark` に実原票や真値を保存しない。既存合成集計テストの内部関数は独立性やビルド固定の受入根拠ではない。保護記録庫の現行手順のみ使用する。
