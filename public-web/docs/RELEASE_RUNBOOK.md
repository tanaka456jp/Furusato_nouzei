# WEB版の公開・更新・停止・復旧手順

現時点の判定は `RELEASE=HOLD`。実施前に[正式公開判定](RELEASE_ACCEPTANCE.md)で、承認者、承認日時、対象コミット、対象ドメインとホスト、配布物SHA-256、停止・復旧責任者を確認する。運営者名、連絡先、利用規約・プライバシーポリシーの適用日と配信ログの扱いは正式公開時の値を使用する。

## パッケージの確認

1. 承認対象のフルSHAのソースとCIを照合する。PRの検証用マージSHAとpushの実機検証SHAはそれぞれ記録する。配信候補は実機を含む受入対象と同一ビルドで照合する。
2. CIの配布候補を取得し、ZIPのSHA-256をGitHubのartifact digestおよび承認記録と照合する。展開後は `dist/` の全ファイル名、サイズ、SHA-256を検証する。Windowsでは次のコマンドで配布候補の出力を採取できる。

   ```powershell
   $dist = (Resolve-Path -LiteralPath '.\public-web\dist').Path
   Get-ChildItem -LiteralPath $dist -Recurse -Force -File |
     Sort-Object FullName |
     ForEach-Object {
       [pscustomobject]@{
         Path = $_.FullName.Substring($dist.Length + 1).Replace('\', '/')
         Bytes = $_.Length
         SHA256 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
       }
     } | ConvertTo-Json
   ```

3. `index.html`、説明と規約・プライバシーの各ページ、計算とOCR/PDFの静的資産、言語モデル、ライセンス、ヘッダー・検索制御ファイルが揃っていることを確認する。配信用のルートは承認済みの `dist/` に限定する。`qa-fixtures`、`__qa`、ローカル測定キット、秘密情報、原票や利用者の計算記録は配信ルートから除外する。復旧用の前回承認ZIP・ハッシュ・設定記録はローカルの保護領域にも保存する。

## 公開・更新

1. 対象ホストの権限、利用するドメイン、専用プロジェクト、HTTPS、配信ログの取得範囲と保存先を照合する。公開直前に未承認のホストやコミットが指定されている場合は公開判定を保留する。
2. 承認済みの静的配布物を対象の本番プロジェクトに反映する。Cloudflare PagesのDirect Uploadを正式採用した場合は、ダッシュボードの対象プロジェクトと本番環境を確認して配布候補の静的資産だけをアップロードする。既存のGit連携方式を採用した場合は、そのプロジェクトの承認対象SHAのデプロイ記録を照合する。[Cloudflare Pages Direct Upload](https://developers.cloudflare.com/pages/get-started/direct-upload/)
3. 新規ブラウザーセッションで本番URLと対象ホスト名のTLSを確認し、HTTPからHTTPSへの挙動、CSP・フレーム保護・MIME保護・Referrer-Policy・Permissions-Policy、承認済みの検索制御設定を実レスポンスで確認する。Pagesの `_headers` を使う場合はルートと静的ファイルの応答を照合する。[Cloudflare Pagesのヘッダー](https://developers.cloudflare.com/pages/configuration/headers/)
4. 固定合成データだけで手入力、電子PDF、画像系OCR、転記前確認、混在一括、CSV・印刷、ネットワーク外部要求を確認する。専用の合成試験ルートが本番に露出していないこと、各参照ファイルの本文ハッシュが承認済み配布物と一致することを確かめる。公開URL、配信ID、SHA、日時、確認結果を判定書に追記する。
5. 更新では現在の配信IDと復旧先を記録してから、上記の確認を新しいSHAで繰り返す。制度改正は[年分の追加・改正時の確認事項](RELEASE_ACCEPTANCE.md#年分の追加改正時)に従う。広告・検索制御・クラウド構成の変更は各承認の範囲で実施する。

## 停止・復旧

1. 誤計算、誤転記、個人情報の意図しない送信、配信整合性不一致が判明した場合は、時刻、配信ID、影響した機能、合成再現の結果を記録する。調査の証拠は固定合成ケースと機密情報を含まない記録に限定する。
2. 計算機全体を止める場合は、承認・訓練済みのホスト側の停止手順を使用する。停止画面を配信する方式では入力・OCR・配布ファイルを持たない承認済み停止用パッケージを選び、主要URL・別名・既知の資産URLで旧アプリの取得可否を確認する。公開前に使用する経路とテスト結果を判定書に記録する。
3. 安全な旧版がある場合は承認済み版に戻す。Cloudflare Pagesでは対象の `Deployments` で保存中の前回成功本番デプロイを指定してロールバックする。ホスト側に残っていない場合は、保存していた前回承認パッケージのハッシュを照合して再配信する。[Cloudflare Pagesのロールバック](https://developers.cloudflare.com/pages/configuration/rollbacks/)
4. 復旧したバージョンを新規セッションで読み込み、HTTPS、ヘッダー、配布物ハッシュ、ネットワーク、合成正常・異常系を確認する。配信ID、復旧SHA、責任者、確認日時と残課題を記録する。
