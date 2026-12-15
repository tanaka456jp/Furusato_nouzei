# 課税所得直接入力・高額所得研究（製品未接続）
- 2026年、総合課税と一般長期土地建物譲渡のみ、合計所得2,500万円超～2億円、特例・他の所得・他の寄附・税額控除なしという限定モデル。
- 税目別の課税所得、控除前の総所得金額等、人的控除差を独立入力。税目同額は明示し矛盾を拒否。
- 調整控除ゼロ、国税長期15%・住民税5%、復興2.1%、特例控除の20%上限の基礎検証。一般的な上限式と寄附後の累進税率低下を区別する。
- 端数処理前の有理数による研究結果のみ。実際の最大額、税額控除の適格性、人的控除差の法定判定、税制改正、他所得・他の税額控除、住民税市県別端数、課税標準丸め前の所得は別途検証必須。現行ブック・Webには反映しない。入力例は合成試験用。
- 2027年寄附から特例控除額193万円上限との比較が必要になるため、2027年は拒否する。
 
## 公的資料（2026-12-15確認）
https://www.nta.go.jp/taxes/shiraberu/taxanswer/joto/3208.htm
https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/2260.htm
https://www.city.kobe.lg.jp/a83576/kurashi/tax/shikenminze/syotoku/cyouseikoujyo.html
https://www.city.ikoma.lg.jp/0000038868.html
https://www.city.suzuka.lg.jp/kurashi/zei/1002013/1002022.html

## 端数研究・第2工程
課税所得の千円未満切捨て前の総合課税の残余（0～999円）を任意入力とし、不明なら国税軽減額の最小・最大を算出する。復興特別所得税の1円未満切捨てもモデル化。源泉徴収精算後の納付額100円未満処理、住民税端数および実際の寄附上限は未実装。1000通りの残余を総当たりして両端による区間が一致するかを検証する。製品への接続はしない。
国税庁 https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/2260.htm および https://www.nta.go.jp/taxes/shiraberu/shinkoku/syotoku/r07.htm 、生駒市 https://www.city.ikoma.lg.jp/0000038868.html 。

## 第3工程：住民税端数研究
標準市町村3/5・2/5と標準指定都市4/5・1/5を分け、各所得割の20%特例上限、基本分・特例分、各最終所得割100円未満切捨てを仮定した研究モデル。国税端数不明時の自己負担区間を計算する。控除額合算の1円未満切上げと最終100円単位の等価性を検証。自治体差・他の控除・所得制限・納付額・最大額探索の独立検証は未完。正式限度額は常にnull。公的説明: https://www.city.matsudo.chiba.jp/kurashi/zeikin_top/kojiin/shikenminzei/kihu.html 、https://www.city.yokohama.lg.jp/kurashi/koseki-zei-hoken/zeikin/y-shizei/kojin-shiminzei-kenminzei/kojin-shiminzei-shosai/zeigakukoujoR8.html 、https://www.city.hadano.kanagawa.jp/kurashi-kosodate/zeikin/1/7411.html （実装では取得しない）。
