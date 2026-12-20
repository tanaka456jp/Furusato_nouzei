# 統合Excel事前証跡の接続（REVIEW HOLD）

対象ソース 871fc33401717ec63a4482700af6596b13c9c51a。元候補 dd8a8ee50121090ec7cf7e98bd591445b6dd4011。ドッツ 26be381ee45746015afad8ef2d8270d7e34c185c の事前票収集器を利用。旧実機Run 50263773882 はFAILのまま。正式PR #9・main・ドッツ枝は未変更。

## 変更

従来の統合Excel stepを、(1) 既存の合成XLSM生成・bind・事前収集、(2) 別artifactへの非上書き保存、(3) 同一run/attemptのartifactの再取得、(4) 既存名のExcel parityに分離。すべて既存PR #9条件・success()で限定。保存するのは合成XLSMのハッシュと試験識別子のJSONだけ、XLSM本体・顧客データ・入力値は送信しない。artifactは7日保持。

取得失敗・保存ID欠落・ローカル票と取得票のSHA-256不一致・HEAD/run/attempt/job/role不一致・XLSM変更・既存ExcelプロセスをHOLD。比較前・給与比較後/課税所得比較前・最終比較後のブックハッシュ確認。既存parity step名・後段receipt schema、既存のPC1限定、Apex Oneゲート、署名、Reader起動、配布条件は維持。事前票の独立照合器は別取得のActionsメタデータを要求し、PR経路の後続Apex One HOLDは実機job全体の合格に読み替えない。

## 今回の限定検証

新workflow blob 115d33631cb60498f6779e15362f06215c208f0d、静的回帰コード blob f02bd8abd5b93db9affa78b35258ed2f63315547。GitHubから取得した固定workflow全文に対し、登録したJavaScript回帰コードの同一純関数をV8で実行。正常構造1件＋改変拒否9件＝10/10期待結果。失敗無視、欠落許容、フォルダ全体アップロード、再取得省略、取得票ハッシュ検査省略、attempt照合省略、初回/途中のブックハッシュ検査省略、release HOLD解除を検出。統合step以外のworkflow文字列は変更前と同一（静的テスト登録1行を除く）。既存Linux CIにテストを登録。

この試験は文字列による静的契約・改変検出でありYAML/PowerShell実行・Windows実機・artifact転送の動作合格ではない。PC1側のupload/download v4通信可否、Excel・VBA、全回帰、Reader EXE、署名、真正な事前発行と独立Actions照合は未検証。既存PRの起動マーカーを変更せず候補枝でのみ実装。新規Actionsなし。正式配布HOLD。