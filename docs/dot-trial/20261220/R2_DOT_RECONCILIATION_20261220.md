# ふるさと納税Excel R2とドッツの差分を1候補に整理（審査専用）

- 17:24 JST枠。既存候補 `review/excel-dots-four-mode-20261220-r2@`8a4a28a9987be6177aae279d300b752f7b98cd88、ドッツ側 `4bd26ddd628504d2680bcd52e8778c7c61c43d09`、共通祖先 `b86d60d8d498a76c8dfdd3884ae46e82923d5223`。両側16対6コミット、非切断Gitツリー。双方が変更した3パスのうち事前証跡収集器とZIP説明は同一なので移さない。相違する試験fixtureはparity開始中を示す `status: in_progress` と `conclusion: null` の一行のみ。
- [R2基点の限定パッチ](R2_DOT_RECONCILIATION.patch) は差分8ファイルのみ。事前票の実パリティ照合器・対応する回帰／fixture、およびReaderと関係4試験を一緒に適用。R2の2箇所の `$HOME` 修正、4モード側の変更、事前票の保存・読戻し手順を上書きしない。R2のWorkflow blob `115d33631cb60498f6779e15362f06215c208f0d` は別作業コピー再適用でバイト同一。パッチSHA-256 `affc2d427b3194cd5108fbf3f2bea828e5d6c6a8d71698bc03aa90552521f31c`。
- Linux：事前票とメタデータ照合27、R2 Workflow静的10、Reader合成76の計113件合格。fixtureを移さず照合器だけを入れる場合は1件が `PARITY_STEP_NOT_OBSERVED_EXECUTING` となることも再現。内部GPT-6.2 Astra／Ultra指定の独立確認で3ツリー・1行差分・R2の安全境界を照合。実バックエンド・個別利用枠は未確認。Readerの新規4試験はローカル回帰であり、R2 CIへの新規登録を主張しない。
- R2では事前票保存・読戻しとparity開始が別step。保存済みでもreadback失敗などによりparityが始まらなければ、parityと結び付ける照合はHOLD。事前票自体が不在とは判定しない。票の保存診断が必要になった場合は別の読取り照合とする。
- 正式PR #9は `4c1c45cb0fe0a4ad3c044c736528b02a88dcb74f`、main・R2・第1候補は不変更。R2固定SHAでActions 0件。今回のパッチは独立枝の記録であり、製品候補への反映や新規Workflow起動ではない。次は固定候補が承認された場合だけPC①で一度、既存手順のハッシュ保存・同一試行の読戻し・Excel比較を順に確認。Reader EXE、Windows、実Excel、実資料、正式配布は未実施／HOLD。
