# 統合Excelの事前記録とGitHubジョブ番号の照合（独立試作）

[GitHubの変数仕様](https://docs.github.com/en/actions/reference/workflows-and-actions/variables)によると `GITHUB_JOB` は論理キー。このWorkflowの場合は `excel` で、受入照合器に渡す数値ジョブIDではない。[実行回別のジョブAPI](https://docs.github.com/en/rest/actions/workflow-jobs#list-jobs-for-a-workflow-run-attempt)をRunnerの外から読取り、独立して採取した事前メタデータに対応付ける。Runnerへの新規アクセス権も、ブック自体の公開も不要。別のPR、Workflow、実行回、ハッシュ不一致、曖昧なジョブ・ステップ、欠けた一覧は拒否。最初の100件で完結しない一覧は本試作対象外。

既存のPR #9実行 `50263773882` の第1回を読み取り、5ジョブから統合比較の名前が一意な `excel` を確認。数値ID `155029962784`、統合比較ステップ番号8は **FAIL**、Reader側のゲートはスキップ。8は今回の観測値にすぎず、将来はステップ名の一意性で照合する。この過去実行で独立に採取された事前ハッシュは確認できず、過去の証跡は生成も補完もしない。

事前には `bind` が両合成フィクスチャに同じ統合候補ハッシュを入れるが、現行Workflowの診断保存にその手順からの別メタデータ出力はない。将来は統合比較前に最小メタデータだけを別途確保し、APIを読んだ側が取得先URL・HTTP結果・次ページの有無を実測して記録する。入力ファイルのこれらの記述は第三者による真正性証明ではない。実際の採取・Workflow変更・Runner起動は本試作に含めない。既存の受入照合器は無変更で、Windows・署名・配布条件を緩めない。

再現は当該フォルダで `python -B -m unittest -v test_join_pretest_jobs`。Linux合成11件。実行回やPRの相違、リンク次頁、別候補、重複、CLI入力異常を拒否し、合成の正例は既存照合器と結合してもリリース **HOLD**、真正性は未検証。内部1体の設計審査でURLと取得条件の明示を指摘され追加した。固定差分レビューは別に記録する。
