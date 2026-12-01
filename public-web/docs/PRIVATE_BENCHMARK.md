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
