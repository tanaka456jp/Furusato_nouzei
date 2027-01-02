# R2の事前票とExcel比較を別々に診断する

- 17:54 JST枠。既存の事前票・workflowの固定R2 `8a4a28a9987be6177aae279d300b752f7b98cd88`、正式PR #9 `4c1c45cb0fe0a4ad3c044c736528b02a88dcb74f` は読取りのみ。R2固定SHAで新規Actions 0。
- 旧照合はExcel比較を実際に開始した試行だけを対象とし、事前票を保存した後で読み戻しに失敗したケースも一律に照合HOLDとなる。既存の照合契約は変えず、`--capture-diagnostic` に限り、既に手元にある事前票と同一試行のジョブメタデータで、事前票生成・保存・読戻し・比較の状態を別表示。後段の起動に先行の成功がない場合は矛盾として拒否。
- この診断は事前票そのものが未回収の場合には使用できない。メタデータ上の保存step成功は、artifactの存在・真正性、実Excel・合格、出荷許可を意味しない。常にHOLDで、既存の合格判定が必要とするwitnessスキーマ・ワークブックハッシュは返さない。
- [統合候補パッチ](R2_DOT_RECONCILIATION_WITH_CAPTURE_DIAGNOSTIC.patch) は先行候補 `6638bae7a9846254a877bb694e4f5c389835850e` の8差分を含む**置き換え用**9差分。両方を重ねない。R2のWorkflowはバイト同一、Reader EXE／申告額式／配布なし。パッチSHA-256 `941eaf47b516279b9ab6af5f74edfa453aabdeec46107a8ef4110925bc8ccf3c`。
- Linux119件合格（事前票33、R2構造10、Reader76）。内部6.2 Astra／Ultra指定の独立審査で4,096合成状態の整合と既存判定の互換を確認。実バックエンド・利用枠影響は未確認。Windows、Runner、Actual Actions、Excel、正式配布は未実施／HOLD。
