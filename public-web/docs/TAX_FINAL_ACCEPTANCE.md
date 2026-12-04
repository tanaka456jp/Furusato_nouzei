# WEB税額計算 最終受入証拠一覧

2026-11-28 / Draft PR #6 / 検証記録のみ・公開承認ではない

## 受入基準

対象は2025年分・2026年分の単一給与、給与収入2,000万円以下、確認済みの控除・標準税率区分。2027年分以降は対象外。正式判定はHOLD。以下は合成データの自動検証証拠であり、税理士による法令の最終承認、実際の確定申告結果、実原票OCR精度の証明ではない。

## 確認済みの回帰証拠

Run #46145706360 / static job #140981183236 / SHA be2817796a6fc440ae0831fafe53225fa1790164 のログ。税額オラクル群と単票年分試験は成功。ジョブ全体は後続のbatchテストの初期化順序エラーによりFAIL。全体合格と区別する。

| 項目 | 確認済みの主な件数 | 残る条件 |
|---|---:|---|
| 基礎控除・給与所得控除・税率 | 年度別法定境界試験PASS | 最新法令の最終照合 |
| Excel既存証拠 | 基本41件、追加控除10件、所得調整16件、前年見込2件 | 新規Excel COM未実行、自治体別・確定申告の一致を保証しない |
| 家族控除 | 218 | 適用事実・原票との整合 |
| 保険料控除 | 691 | 契約・控除区分・適用事実 |
| その他所得控除 | 正常175、HOLD101 | 適用事実、人的控除差 |
| ひとり親 | 72 + 432 + 648 + 72 | 2027年改正は未対応 |
| 所得金額調整・高額給与 | 高額44/352、上位100/800 | 2,000万円超等は対象外 |
| 医療費控除 | 1120 + 1440 + 114 | 国税庁の控除欄端数処理は未確認、課税所得の等価性のみ確認 |
| 住宅ローン控除 | 1800 | 原票照合・継続条件、将来残高変動なし |
| 所得割調整措置 | 統合140、製品HOLD44、受入24 | 按分時の中間端数未確定。製品ではHOLD維持 |
| 確定申告任意寄附額 | 2048密集境界、非単調4 | 年税額差のみ、現実の納付・還付額ではない |
| 年分改変・印刷・CSV | 単票・一括PASS | 2027年以降は未対応 |

件数は検証群の重複があるため合算しない。過去ログ内のuiIntegrated等は各試験の性質を示し、最新UI全体の受入を保証しない。

## 最終受入に必要な未完了事項

- 全テスト成功を最新コミットで確認。PC1 headless Edgeの合成実機証拠は該当SHA限定。2026-12-03所有者承認によりPC2は必須範囲外（NOT_TESTED、合格扱いしない）。物理iPhoneは未受入。Android物理試験は指示によりNOT_TESTED。
- 所得割調整措置は中間端数の根拠確定まで安全停止とする。限定対応範囲での公開可否は所有者が別途判断する。
- 一次資料・対応範囲・適用年・税額の専門家最終確認を記録する。実原票は承認済みローカル環境のみ。GitHub/Actions/Artifactsへ送らない。
- OCR精度99.5%以上（独立原票、所得年と4金額の完全一致、HOLDを成功としない、誤転記候補ゼロ）を未実証。
- 配信環境・責任主体・規約・広告・SEO等の受入は別工程。公開・デプロイ・広告有効化は別途明示承認を要する。

## 証拠リンク

- [直近税額ログ](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46145706360/job/140981183236)
- [直近全4ジョブ成功・PC1](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46141086383)
- [公開前受入記録](./RELEASE_ACCEPTANCE.md)

## 2026-11-29 更新

[Run #46145892286](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46145892286) と [Run #46146075464](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46146075464) は全4ジョブSUCCESS。後者は配布したモバイル検証ZIPと同一の信頼済みpush SHA 714fcf467fef04caeb9bb5af50c4935825d54b84。[PR Run #46168599558](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46168599558)（PR head 84d668cb969a029d893a3aef35aff7ad6ccae571、CI merge SHA 0bb0204534fe3e9ed9ddae54cf5ed8ef96ad1ce0）はホスト3ジョブSUCCESS、PC1意図的にSKIP。ログで税額オラクル群、年分防止、限定OCR採点、合成ZIP検証を確認。製品側最終承認や実原票精度を意味しない。今回の変更は非製品の採点・試験・文書のみ、最新CIは未確認。

## 2026-11-29 公的資料・実装の再照合（限定監査）

対象 head 1a5540142fadc91c3e0ff0f7e7c85f332d0750aa。公開資料の版・施行日を区別し、年末年間試算以外へ拡張しない。

| 論点 | 照合した資料 | コードとの照合・残課題 |
|---|---|---|
| R8所得税の施行 | [国税庁 R8基礎控除等改正](https://www.nta.go.jp/users/gensen/2026kiso/index.htm) | 原則2026-12-01施行、2026年分適用。11月まで月次源泉事務変更なし。年間試算専用で途中死亡・出国準確定・非居住者対象外。単票・一括・about・terms・READMEに明示。申告類型の自動識別はなく本人確認を要する。 |
| R7/R8給与・扶養・勤労学生 | [長野市 R9年度改正](https://www.city.nagano.nagano.jp/n062000/contents/p005572.html)、[国税庁 No.1177](https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1177.htm)、[No.1195](https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1195.htm) | R8所得の住民税R9年度最低保障74万、扶養等62万、学生89万、特定親族上限123万・配偶者特別133万。family-deductions.js 年度閾値、既存境界試験と整合。自治体の概要表は給与所得の法定細区分表の代用不可。 |
| 調整控除・特例控除 | [調布市 調整控除](https://www.city.chofu.lg.jp/030010/p014042.html)、[寄附金税額控除](https://www.city.chofu.lg.jp/030010/p014041.html) | 200万境界、5%・最低2500円、基礎人的差5万、父1万母5万、扶養・配偶者差を family-tax / family-deductions と照合。特例割合84.895/79.79/69.58/66.517/56.307%及び調整控除後20%上限、基礎控除48万超加算調整と一致。2027寄附改正は対象外。中間端数の法的確定は別課題。 |
| 住宅ローン | [財務省 R8大綱](https://www.mof.go.jp/tax_policy/tax_reform/outline/fy2026/08taikou_01.htm)、[長野市 R9年度改正](https://www.city.nagano.nagano.jp/n062000/contents/p005572.html) | R8以降入居の住民税5%・97500上限。既存 mortgageContext の入居年別分岐と整合。製品UIは継続・原票照合済みのみ、初年度は対象外。所得税0円ケースHOLD維持。 |

国税庁No.1199の取得本文にR7時点の旧表が残る経路があったため、R8の最新表の最終承認をこの取得だけで行わない。No.1140も更新版検索結果と旧取得本文の差があり、R8生命保険の最終条文照合は継続。所得割調整措置、医療費控除欄端数、自治体ごとの非標準税率、原票精度、物理iPhone、専門家最終承認は未完了。税額式の変更なし。新CIは未確認。RELEASE HOLD。

## 2026-11-29 生命保険料控除の申告書照合

[国税庁 令和8年分保険料控除申告書（表裏）](https://www.nta.go.jp/taxes/tetsuzuki/shinsei/annai/gensen/pdf/2026bun_04.pdf) の両ページを画像でも確認。計算式I（通常新契約）、II（23歳未満扶養特例）、III（旧契約）、一般の控除額欄、介護医療・年金欄、合計12万円、円未満切上げが insurance-deductions.js と一致。旧契約単独5万円も維持。裏面の注意4と [措通41の15の5-1](https://www.nta.go.jp/law/tsutatsu/kobetsu/shotoku/sochiho/801226/sinkoku/57/41/15_5.htm) は共働き夫婦双方の特例適用を認める（扶養控除の重複適用ではない）。同申告書裏面の62万円以下、国税庁の[令和8年度基礎控除改正](https://www.nta.go.jp/users/gensen/2026kiso/index.htm) と年度別所得要件を照合。住民税は[札幌市税額算出方法](https://www.city.sapporo.jp/citytax/syurui/shiminzei/kojin_zeigaku.html) の新2.8万・旧3.5万・合計7万の従来枠。2027年特例延長は[財務省R8大綱](https://www.mof.go.jp/tax_policy/tax_reform/outline/fy2026/08taikou_01.htm) に記載されるが製品対象外。国税庁No.1140の取得経路による新旧混在を避け、年度明示の申告書を根拠とした。55件の直接照合試験追加、数式変更なし、CI未確認。個別契約資格・保険料の配当控除・二重契約選択・専門家最終承認は引き続き必要。

## 2026-11-29 端数監査の追記・試算表示の明確化

PR Run [#46216479466](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46216479466) at d5f5a35b83ab: hosted 3 jobs SUCCESS, PC1 SKIP. 静的ログ job 141201650411 で所得割調整措置の中間端数反例12件、生命保険55件、医療費課税所得等価性試験の成功を確認。反例は仮想の端数方式の比較であり、法定税額の確定例ではない。

[国税庁 No.1120](https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1120.htm) と [作成コーナーR7説明](https://www.keisan.nta.go.jp/r7yokuaru_sp/cat2/cat22/cat221/scid054.html) は5%足切を示すが、所得税控除欄の円未満処理を明示しない。[豊中市](https://www.city.toyonaka.osaka.jp/kurashi/sizei/kojin/gimusyatokeisan/syotokukoujyo.html) は住民税控除額の円未満切上げを明示。単票・一括・CSVで医療費控除額を試算用、足切額を計算用と明示し、申告書転記額ではない旨を画面表示。数式、CSVの列順・値、HOLD条件は変更しない（CSV見出し2項目のみ変更）。

[板橋区](https://www.city.itabashi.tokyo.jp/tetsuduki/zei/kuminzei/1001751.html) の最終100円未満切捨ては中間按分端数を定めない。[デジタル庁データ要件・連携要件](https://www.digital.go.jp/policies/local_governments/specification) で個人住民税第11.0版（2026-09-30）の所在を確認したがZIP内部は未確認。[令和8年総務省令51号](https://laws.e-gov.go.jp/law/508M60000008051) は税額計算機能を要求するが中間端数の確証にはならない。製品HOLD継続。新CI・物理PC1は未確認。

## 2026-11-29 PC1表示受入と標準仕様調査

SHA 20cff2a36640013b65d65b052cd6a9b5e5312d08、push Run [#46218840782](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46218840782) 全4ジョブSUCCESS、PR Run #46218844140 ホスト3 SUCCESS / PC1 SKIP。PC1 job 141209143978 (PC1-Furusato-Excel / PC159N)、artifact 15293401533 の result.json が同SHA、外部通信0。18-raster-batch-rows.png の医療費試算用・転記不可注意文と109000/HOLD、29-forecast-confirmed-360.png の2025原票/2026所得/2027住民税57000を目視確認。医療費入力状態の専用画面は未取得だったため、手入力単票・印刷CSS・混在一括CSVの物理Edge試験を追加。新CI未確認。

[デジタル庁標準仕様一覧](https://www.digital.go.jp/policies/local_governments/specification) 検索表示は11.0版(2026-09-30)、取得本文は10.0版(2026-02-27)の旧キャッシュ。10.0版ZIP取得はunsupported content-type、[総務省税務標準仕様](https://www.soumu.go.jp/main_sosiki/kenkyu/zeimu_hyojunka/index.html) は取得不可。11.0版ZIP内部未確認。[東京都北区](https://www.city.kita.lg.jp/living/tax/1001899/1001911/1026301.html) 2026-07-17と[名古屋市](https://www.city.nagoya.jp/kurashi/zeikin/1037356/1011880/1011883/1034714.html) は調整措置の総額算式を再確認できるが中間按分端数は明示しない。既存製品HOLDと数式を維持。個別の税務課照会・専門家承認を要する。実原票の使用なし。

## 2026-11-29 医療費専用PC1受入・住宅ローン按分端数監査

push Run [#46227497249](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46227497249) SHA 34f14f8708d8 全4 SUCCESS、PC1 job 141236101605、artifact 15297406299 result SHA一致・外部通信0。SYNTHETIC_MEDICAL_SINGLE_AND_PRINT_LABELS_PASS / SYNTHETIC_MEDICAL_BATCH_AND_CSV_LABELS_PASS をログ確認。medical-manual-details-360、medical-print-css、medical-batch-result-viewport の目視確認: 200000円控除、100000円足切、転記不可、33000円参考上限・1972円自己負担、混在HOLD非表示。印刷CSSは物理印刷の証拠ではない。

[神奈川県税務取扱通達 10(1)(5)(6)](https://www.pref.kanagawa.jp/documents/6455/2_1.pdf) PDF8–9ページを目視し、県民税寄附金控除・住宅控除・申告特例控除の円未満切上げを確認。ただし同項に所得割調整措置（法附則3条の3）は列挙されず、同措置の中間按分端数は未確定。[豊中市税額控除](https://www.city.toyonaka.osaka.jp/kurashi/sizei/kojin/gimusyatokeisan/zeigakukoujyo.html) は住宅ローン控除の市民税3/5を切捨て、府民税2/5を切上げと明記。従来の有理数按分後100円切捨てとは税額差が出る条件がある。全国・指定都市への一般化は未承認。製品では按分切捨て／切上げで最終所得割額が異なる場合だけ、寄附前・寄附後ともHOLDとする。差がない場合の既存計算、研究用経路、前年住宅残高注記を維持。新規合成回帰16 HOLD / 20 既存処理維持、CI未確認。RELEASE HOLD。

## 2026-11-29 住宅ローン控除可能額の原票整合性

PR Run [#46233796097](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46233796097) at 242216e2d4b4: hosted 3 SUCCESS, PC1 SKIP。job 141255221724 のログで按分端数36件（16 HOLD/20従来維持）、住宅ローン独立1800件、高額給与住宅576試行、所得割調整端数反例12件PASS確認。

[国税庁 No.1211-1](https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1211-1.htm)、[No.1212](https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1212.htm)、[No.1214](https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1214.htm) は通常の控除額算定で100円未満切捨てを明示。対象範囲の年末調整済み単一継続住宅控除ではG36（記載なしはG29から推定）の満額が100円単位であることを確認する。G29が算出所得税額に制限されるケースはG36が100円単位ならG29の100円単位を要求しない。異例の原票は丸めずHOLD。単票・一括・CSV非表示の回帰を追加。既存按分HOLDと研究用経路は維持し、全国共通の按分端数確定とはしない。[横浜市R8税額控除](https://www.city.yokohama.lg.jp/kurashi/koseki-zei-hoken/zeikin/y-shizei/kojin-shiminzei-kenminzei/kojin-shiminzei-shosai/zeigakukoujoR8.html) は指定都市の5分の1按分を示すが中間端数までは確認できず。総務省通達PDF 001071661.pdf は取得不可。新CI未確認、実原票不使用、RELEASE HOLD。

## 2026-11-29 通常の住宅ローン控除按分の端数不存在（限定範囲）

PR Run [#46243123525](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46243123525) at b73043d939a5 hosted three SUCCESS / PC1 SKIP。job 141284182524 で住宅独立1800件・按分36件・高額住宅576試行のログ確認。新規原票精度検査の単票・一括回帰も静的ジョブ合格。

[国税庁 No.2260](https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/2260.htm) の課税所得千円未満切捨て、税率・速算控除額から対応範囲の算出所得税額は10円単位。[No.1211-1](https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1211-1.htm) の通常の控除可能額は100円単位。[横浜市令和8年度以降税額控除](https://www.city.yokohama.lg.jp/kurashi/koseki-zei-hoken/zeikin/y-shizei/kojin-shiminzei-kenminzei/kojin-shiminzei-shosai/zeigakukoujoR8.html) の5%/7%・97500/136500、[国税庁基礎控除](https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1199.htm) に基づく対応範囲の課税所得等（基礎控除加算を含む）は1000円単位、よって住民税側控除限度額は5円単位。所得税控除残額と限度額の小さい方も5円単位で、3/5・2/5・4/5・1/5の按分は整数になる。この限定した通常の原票整合済み年間給与モデルでは按分端数方式の相違は結果に影響しない。端数方式の全国統一法令根拠を確定したという意味ではなく、所得割調整措置の按分は別問題。安全停止を解除しない。既存の端数安全検査を残し、100円単位の満額で分数按分が発生した場合の追加ガードと独立算術・実装回帰を追加。CI未確認。実原票不使用、公開HOLD。

## 2026-11-30 通常住宅控除の整数按分検証結果

PR Run [#46257194906](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46257194906) at 64598df9f4de hosted 3 SUCCESS / PC1 SKIP。job 141328405487 の web-housing-integral-share-invariant/v1 で taxableChecks 18051, capChecks 324918, engineChecks 320 PASS。通常の原票照合済み年間給与モデル限定、全国の中間丸め規定や所得割調整措置は未確定。公開HOLD。

## 2026-11-30 所得割調整措置の端数感応度（研究専用）

[早島町 税額計算](https://www.town.hayashima.lg.jp/soshiki/zeimu/gyomu/zeikin/kojinjuminzei/2096.html) の調整措置・税額控除後100円未満切捨て、[射水市](https://www.city.imizu.toyama.jp/guide/svGuideDtl.aspx?servno=54771) の措置を再確認。中間按分の円未満処理は確定できない。[所得税法73条](https://laws.e-gov.go.jp/law/340AC0000000033?occasion_date=20260306) と国税庁No.1120にも申告欄の円未満処理の明示は確認できない。所得割調整措置の研究モジュールに各按分控除を仮に円単位で切捨て・切上げした場合の最終所得割および寄附前後差の保守的上下限を追加。各按分を独立に丸めるため合計額が保存されない仮想組合せも含み、法定方式の認定ではない。独立560件の境界回帰と既知反例を追加、製品UI・配布エンジン不変更。法令・専門家確認までHOLD維持、CI未確認。

## 2026-12-01 調整措置の住宅・寄附併用時の端数感応度

PR Run [#46434554132](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/46434554132) at f4f41c5fc6a6 hosted 3 SUCCESS / physical SKIP。job 141902914834 の端数感応度560件（不変466、変動94）と既知反例12件を確認。地方税法20条の4の2第3項・板橋区の計算説明は最終確定税額の100円未満処理を示すが中間按分は明示しない。国税庁No.1120・所得税法73条にも控除欄の円未満処理は確認できない。研究専用の compareCredits と mortgageReliefResearchTrial に端数感応度を伝播し、仮想方式による自己負担の上下限・2000円判定の変動を記録。既存の独立20住宅併用ケースに仮想方式の組合せ列挙を追加し、製品への非露出、既存HOLDと通常ケースを維持する。各上下限は仮定した端数方式に限り、他の法定処理や住宅控除・寄附金控除の根拠確定ではない。最新CI未確認。公開HOLD。

## 2026-12-01 実給与所得の医療費端数反例（独立回帰）

[所得税法73条](https://laws.e-gov.go.jp/law/340AC0000000033?occasion_date=20260306)、[国税通則法118条](https://laws.e-gov.go.jp/law/337AC0000000066?occasion_date=20240326)、[合志市の個人住民税医療費控除](https://www.city.koshi.lg.jp/kiji00323023/index.html) を再確認。合志市は所得200万円以下の5%足切額の端数切捨てを明記するが、所得税申告書の控除欄を規定する資料ではない。従来の成分・任意所得金額テストに加え、2025年給与180万円台・2026年給与210万円台の実際の法定給与所得算式から全20剰余を生成し、社会保険料で課税所得千円境界を作る120件を追加。医療費控除の円未満を仮に切捨てると38件で国税・住民税課税所得が1000円増えること、現行の試算（控除切上げ）が端数を保持した課税所得と一致することを検証する。件数は新CI合格前の期待値。国税申告欄の端数根拠・所得割調整措置の中間按分は未確定。製品数式・HOLD・Excel/GAS変更なし。公開HOLD。


## 2026-12-01 法令再確認・中間端数の未確定維持

[e-Gov地方税法（2026-11-24時点）](https://laws.e-gov.go.jp/law/325AC0000000226/20261124_508AC0000000002?occasion_date=20261124&tab=compare) の検索取得条文で附則3条の3第2項の所得割調整措置は実際の道府県・市町村の所得割残額比で按分することを再確認。直接本文の再取得はキャッシュミスで未完了。[地方税法20条の4の2](https://laws.e-gov.go.jp/law/325AC0000000226/20260401_507AC0000000007) 第1・3項の課税標準千円未満／確定金額百円未満切捨ては中間按分処理の根拠ではない。[早島町](https://www.town.hayashima.lg.jp/soshiki/zeimu/gyomu/zeikin/kojinjuminzei/2096.html) の説明と整合。[国税庁No.1120](https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1120.htm)・[所得税法73条](https://laws.e-gov.go.jp/law/340AC0000000033?occasion_date=20260306) の5%足切算式は所得税申告欄そのものの円未満処理を明示しない。安城市R7税額計算要領PDFは取得テキスト中に所得割調整措置の中間丸めの明示を確認できず、画像取得も失敗したため証拠採用しない。既存の試算用表示・研究専用経路・製品HOLD維持。税額式変更なし。


## 2026-12-01 合計調整額を保存する仮想按分方式の検証

[北区 所得割調整措置（2026-07-17更新）](https://www.city.kita.lg.jp/living/tax/1001899/1001911/1026301.html)・[射水市](https://www.city.imizu.toyama.jp/guide/svGuideDtl.aspx?servno=54771) は調整控除・寄附・住宅控除等の適用後の算出所得割額を使用。[山形市](https://www.city.yamagata-yamagata.lg.jp/kurashi/zeikin/1006468/1006471/1004294.html) は市・県別の100円未満切捨てを明示するが中間按分は未確定。[豊中市](https://www.city.toyonaka.osaka.jp/kurashi/sizei/kojin/gimusyatokeisan/syotokukoujyo.html) は住民税医療費控除の円未満切上げを明示、所得税申告欄を確定する根拠ではない。上記本文を再取得。

従来の各按分独立floor/ceilの保守的範囲に加え、整数円の控除後所得割・申告特例控除を入力とし、合計調整額を保存する隣接整数按分だけを別の研究用関数で比較する。仮想例：市199円、県101円、非課税限度額からの超過150円、合計調整額150円。市99/県51の調整では最終税額合計100円、市100/県50では0円。合計調整額を保存しても最終100円未満切捨ての結果が変わる。法定端数方式・実際の課税例を示すものではない。独立Python Fractionで1008件（不変938・変動70）を確認し、既存の広い範囲内に収まることを検証するJS回帰を追加。製品UI・税額式は不変更、研究のみ。CI未確認。公開HOLD。


## 2026-12-01 合計保存方式の住宅・寄附併用研究への伝播

独立BigInt列挙で前回の1008件（不変938、変動70）を再計算し一致を確認。合計保存の隣接整数按分では市・県の控除配分が互いに逆方向に1円だけ変動するため、各時点の最終合計税額幅は最大100円、寄附前後差の幅は最大200円となる（この仮想モデル内）。既存の20住宅併用合成試験に独立した合計保存列挙と自己負担上下限を追加。控除後所得割・申告特例額に円未満があれば狭い研究範囲はnull。厳密有理数按分の税額が狭い整数範囲に含まれるとは限らない。従来の広い範囲を残し、製品の計算・HOLD・ブラウザ公開APIに研究結果を露出させない。法定の丸め方・自治体実例・専門家承認は未確定。新CI未確認。公開HOLD。


## 2026-12-02 最新受入確認

Run #46660752729（HEAD 78c4764bd977 / merge e5bab5345354cd1bb272cda1a1ef46d9a0c4f2cd）ホスト5 SUCCESS、物理Windows SKIP。job 142689309251 のログで合計保存端数1008件（不変938、変動70）、住宅統合20・製品HOLD60・無効40・通常20、医療費120・反例38を確認。法定中間丸めと所得税申告欄の端数は未確定。公開HOLD。


## 2026-12-03 物理Windows受入範囲の変更

所有者がPC②にはRunnerがないと明示し、PC①のみの物理Windows受入方針を承認。PC②はOPTIONAL_NOT_TESTED、PC①の合成headless Edge受入証拠は55ad6e0e / push #47076888277 attempt2に限定。ホストWindows Edge、旧・新WebKit、最新版物理iPhone、税務端数根拠、独立実原票6層、専門家承認、HOLDは維持。税額式変更なし。

## 2026-12-04 円未満の根拠確認と独立回帰

対象は2025年所得税・2026年度住民税と、2026年所得税・2027年度住民税。

e-Gov法令API v2から2025-12-31・2026-12-04各時点の本文XMLを取得し、所得税法第73条第1項・国税通則法第118条第1項・地方税法第20条の4の2第3項と、所得割調整措置の算式を照合した。市町村は地方税法附則第3条の3第5項、道府県は同条第2項の第2号・第3号に対応する所得割額で配分する。地方税法施行令第6条の17第2項には、通常の給与所得に係る個人住民税の所得割は確定金額の円未満切捨ての例外として列挙されていない。同令の列挙は中間按分の処理を指定するものではない。[e-Gov法令API v2](https://laws.e-gov.go.jp/api/2/swagger-ui/index.html)、[地方税法施行令](https://laws.e-gov.go.jp/law/325CO0000000245/20261124_508CO0000000083)

2026年度・2027年度の各4月1日時点の地方税法本文でも、第20条の4の2第3項と附則第3条の3第2項・第5項は同一だった。照合した版は `325AC0000000226_20260401_508AC0000000002` と `325AC0000000226_20270401_508AC0000000051`。

| 論点 | 一次資料で確認した処理と残る判断 |
|---|---|
| 所得割の調整措置 | 地方税法附則第3条の3第5項の調整措置と、第20条の4の2第3項の税額の百円未満処理を区別する。東京都北区は所得割非課税基準を上回る場合の調整措置を説明し、京都市は税額控除後の市民税・府民税の所得割額ごとの百円未満切捨てを示す。市・県の調整額を振り分ける途中の円未満処理は要確認。[地方税法](https://laws.e-gov.go.jp/law/325AC0000000226)、[東京都北区](https://www.city.kita.lg.jp/living/tax/1001899/1001911/1026301.html)、[京都市](https://www.city.kyoto.lg.jp/gyozai/cmsfiles/contents/0000001/1469/keisann2.pdf) |
| 個人住民税の標準仕様 | 2026-09-30公開の第11.0版ZIPを取得（SHA-256 `1db0145f99ff1a0710a1c172b09a2fcceaf92b8d108bb5c68daa7124034d9809`）。基本データリストの「コード一覧」050は「税額調整控除額」、028・063・064は切捨前の所得割額を区別する。変更履歴、基本データリスト、機能別連携仕様の該当シートを確認した範囲では、市・県の中間按分の1円未満の切捨て・切上げ・残額配賦方法を特定できない。自治体または所管部署への照会では、同条の所得割調整措置の具体例で、端数処理の位置・順序と根拠を確認する。[デジタル庁 標準仕様](https://www.digital.go.jp/policies/local_governments/specification) |
| 所得税の医療費控除 | 所得税法第73条は、適格な支払から対象ごとの補填額を差し引き、総所得金額等の5%と10万円のいずれか低い足切額を差し引いた超過分を200万円まで控除する。国税通則法第118条第1項は課税標準の千円未満切捨てを規定する。令和7年分の申告手引き・記入例と令和8年分の申告特集で算式を照合した。控除欄に入る円額を決める中間端数規則の明示は確認できない。合志市の住民税の例は5%足切額の円未満切捨てで、国税申告欄の扱いは別途確認が必要。[所得税法](https://laws.e-gov.go.jp/law/340AC0000000033)、[国税通則法](https://laws.e-gov.go.jp/law/337AC0000000066)、[国税庁 令和7年分手引き](https://www.nta.go.jp/taxes/shiraberu/shinkoku/tebiki/2025/pdf/008.pdf)、[国税庁 令和8年分特集](https://www.nta.go.jp/taxes/shiraberu/shinkoku/tokushu/keisubetsu/iryou-koujo.htm)、[合志市](https://www.city.koshi.lg.jp/kiji00323023/index.html) |

基準SHA `e2c294b83e07bbe7195cf2e793c08b7455b2bd45` の実ビルドで年分別の独立オラクルと法定境界試験を再実行した。医療費の法定給与所得から作った120件で、仮に控除額を先に切り捨てると38件で課税所得が1,000円増える。現行試算は有理数で最後まで保持してから課税所得を切り捨てた結果に一致。所得割の合計を保存して円単位に按分する仮想方式は1,008件中70件で結果が変動し、境界付近でどの方法を選ぶかは実額に影響する。住宅控除の独立1,800試行と住宅・高額給与等の組合せ576試行も合成回帰で照合した。法定中間端数と専門家確認が残るため、該当条件のHOLDを維持する。
