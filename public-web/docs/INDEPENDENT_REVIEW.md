# WEB版の独立再レビュー

2026-12-04、実装担当とは別のレビューセッションで、[Draft PR #6](https://github.com/tanaka456jp/Furusato_nouzei/pull/6) のHEAD `8847ebdc6085778a5f438b6d2f15bdef96424bbe` を固定した。レビュー対象の必須CIは **FAIL**、正式公開判定は **HOLD**。

| 対象 | 観測結果 |
|---|---|
| CIとソース | pushの旧WebKit形式で、正常の薄印字10がBILINGUAL_CROPで読取失敗しHOLD。PR検査の別マージSHAでは必須ホスト合格、WASM階層研究では両runがFAIL。旧障害の解消は未確認。[pushの旧WebKit形式job](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/47321753077/job/145003696048)、[PRのWASM研究job](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/47321759980/job/145003674893) |
| 基本操作・保護 | 手入力、原票確認、一括正常行とHOLD行、CSV、外部要求0を合成CIで確認。PC①の360px混在、前年参照57,000円、単票の未確認表示、取消・印刷CSSを先行SHA `1cda0d34512e` で閲覧。固定HEADでの対話操作・物理印刷・iPhone受入は未確認。[PC①の先行証拠](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/47282870970/artifacts/15819975685) |
| 配布候補 | 固定HEADの完全オフライン（47ファイル）、UI専用（19）、モバイル合成専用（マニフェスト込み95）の実ZIPを取得しCRCとGitHubのSHA-256を照合。UI専用にはWASMなし。[完全オフラインZIP](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/47321753077/artifacts/15832549451)、[モバイル合成ZIP](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/47321753077/artifacts/15834082719) |
| 税務・実原票 | 医療費控除の法定の5%算式を確認。申告欄の円未満処理と所得割調整の按分は未確定。合成の独立集計で全件一致の場合各765件、計4,590件を再確認。実原票の測定結果は未受入。 |

## 発見した一括操作の問題

- **HOLD表示とCSVの説明**（中）。未確認行の試算上限は空欄だが、CSVに氏名と原票の4金額が残ることを、固定ソースから生成した合成行で確認した。「HOLDの金額は空欄」との表示を修正し、画面と操作マニュアルでCSVに残る情報を明示した。
- **基本金額の入力確定で操作対象が消える**（中）。固定ソースのDOMで、給与支払金額を編集して次の確認ボタンへ移る直前に、入力欄とボタンが一覧の再描画で差し替わることを再現した。基本項目の編集後は対象行の表示だけを更新する修正を作成し、項目と確認ボタンを保持して1回のクリックで確認できるDOM回帰を追加した。実ブラウザーのTabと確認ボタンは候補CIの検査対象。

現行の画面・経路別判定は[COVERAGE.csv](COVERAGE.csv)。候補版の実機証拠と独立再レビューが揃うまで、上記を候補版の受入証拠に流用しない。

## 候補 `6ea55a1` の再レビュー

別セッションで給与支払額・氏名・試算寄附額・所得控除額・社会保険料の入力確定後に、入力欄・フォーカス・既存の基本確認ボタンが維持されることをDOMで確認した。変更後のHOLD説明はCSVの原票4金額と空欄の寄附上限額に対応している。追加の所見として、自治体選択欄の再描画でキーボードフォーカスが失われることを再現した。選択後に同じ欄へフォーカスを戻す修正を作成し、再現するDOM回帰を追加した。
