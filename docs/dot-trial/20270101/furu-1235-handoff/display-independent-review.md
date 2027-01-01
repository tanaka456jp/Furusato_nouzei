# 独立PNG証跡gate審査（Furusato_nouzei 2027-01-01 12:35 JST枠）

判定：**LIMITED_REVIEWED**（画素デコード・同一raw hash・生産側サンプリングの限定安全強化。Windows/Excel/GDI+実画像/一般PNG妥当性・真正性未確認）。

## 固定照合
- 専用基準 aba31870、verify c7f8cae207e2befa4bbb48b46738ad3fefe3421d / test32a23f54ab93d036198230c19dc5d1754516d36c / producer4e3f7473c9a0e32b7aa70c97fe7c479de28aa0bb。候補 verify91ffad6e60a6aed96b9f7bca7e9e91902756eb11 / test263cf61076eb71c836809e62da6746ddec9b33d4。
- 正式累積 df395d636dcdac2adacdaa5c11fa6da0283f8899、verify310f2e5ab59a77534e77da2ed0e2d2382b3416f0 / test2f78b7f693d899dc907a2ed61f5633f878a6da24 / producer7a3a042c38fd20230c78e49f2bf0b2378b85db44。候補 verifyc93eb09b21d16939f19cb995e182649a685e3ae1 / testc07cb8a42ff8dd950a5790cd003aa05d0b7d4a63。
- 両基準の3固定ソースをGitHub直接確認しローカル実物blobと照合、候補4blobも照合。producer双方のcrop.GetPixel.ToArgb() (x=5+31k,y=5+23k)、区別色数>=8、PNG保存後SHAと整合。新gateは同じ capture raw を読取・CRC・画素decode・サンプル・SHAに用いる。
- PNGチェック以外のモード、画面構造、測定項目、コマンド、receipt、既存ゲートは差分逆戻しでそれぞれの元ソースと完全一致。候補の8bit RGB/RGBA non-interlace 限定・最大6000x4000x4+行filter=96,004,000展開バイト、圧縮捕捉25MB未満を確認。strict zlib eof / unused_data / unconsumed_tail。filter 0–4、連続IDAT、正しいCRC/critical chunk、unknown形式はfail-closed。実際の最大寸法処理時間・メモリは未測定。

## 実行
- 既存固定fixtureを4ソースで独立再実行：旧専用6/6、旧正式6/6、新専用9/9、新正式9/9。計30/30 Linux PASS。log blob: aba31870 eb70a5fe5c7f4c97abf3d4b27ff94d2aaa541807 / df395d636 48dd0693fbd3f9bac31c10ea996434b022026c06 / dedicated 2ae5fe7f05d04ac4fa566721e1d00716869ceb33 / formal 9a86a60d55f8aa4b8b9c53591edc5ab824042d26。
- 自作固定合成画像28個を独立Pillow実読込と比較。非同一行/隣接画素/Paeth tieを含むRGB/RGBA全filter5種類とmixed、IDAT分割、Pillow encoder出力を両候補で検査し28/28正確な寸法/SHA/ARGB count一致、実元画素一致。
- 新異常27件（zlib不足/余分/expand bound/concat/filter不正/CRC/critical unknown/予約bit/APNG/PLTE/IDAT不連続/余分IEND/format不明/透明又は均一）全拒否、旧gate25件誤受理→0。同一のケースを2候補に適用、差なし。
- review_png.py 10932f6d698222028aed18b2c07a7bd84f0e854a / RESULT.json f81a8dc96b1d2dfac37a8dbc6a0ab3716a490aab。
- 追加の反例：CRCが正しい2byte pHYs ancillaryを持つ非均一画像は旧新ともgate PASSだがPillow実読込ValueError。他の壊れたiCCP/zTXt/tEXtも旧新とも許容。この候補で新たに発生した退行ではないが、任意PNGの完全な可読性/補助metadata妥当性を保証しない。実producerの想定出力におけるpixelデータgateと限定すること。白地のごく一部のサンプル座標8点だけを彩色した画像も9色でPASSするため、画像の実Excel由来、内容に必要な全UI・字の読みやすさ、画像署名の真正性、実モニター/144dpiは未保証。
- 直接pathnameのsymlink/stat/open間の同一性・読み取り中変更について完全なsnapshot台帳/ACLの独立検証はない（新候補は少なくともdecodeしてhashするbytesを同一にする）。GDI pre-save色値とPNG raw色値の実Windows一致は未実施。追加費用・外部委任・顧客/実画面・PC・Runner・Actions・リモート書込みなし。
