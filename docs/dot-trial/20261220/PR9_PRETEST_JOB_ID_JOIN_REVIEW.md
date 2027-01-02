# 事前記録のジョブID照合・固定差分の独立審査

対象 `6ac3dae2e0c5eae292dbba9e4d6d5542a849b02c`。内部1体（GPT-6.2 Astra／Ultra指定）が固定差分を静的確認。取得記録のURL・実行回・HTTP 200・次ページなし、正本PRとWorkflow、同一HEAD、Runner、ジョブとステップの一意性、既存のHOLDの維持を確認。試作範囲 **REVIEWED**。Linux合成11件、実行済み記録のみ確認、レビュアーによる再実行なし。

公式のレスポンス例で各ジョブの `run_attempt` が掲載されない場合もあり、項目欠落は安全側に拒否する。現在観測した対象の[過去実行第1回](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/50263773882/attempts/1)のジョブ一覧は5/5件が `run_attempt=1`・同じrun IDだった。別候補・将来のレスポンス保証ではなく、欠落してもURLだけを根拠に判定を緩めない。

過去の統合比較 **FAIL**、今回のWindows **NOT_RUN**、配布 **HOLD**。現行Runnerからの試験前記録の採取・本試作品の運用接続は未承認・未実施で、記録の真正性は未確認。起動や設定変更なし。外部委任0件。内部実モデル・推論設定と共通利用枠への個別影響は未確認。
