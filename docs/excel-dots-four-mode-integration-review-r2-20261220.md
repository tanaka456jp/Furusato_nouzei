# 第2統合候補（正式配布HOLD）

- 旧候補: 5c86c716c6667ae95f4a8ae576ee9e489054b5d0
- 最新ドッツ固定親: b86d60d8d498a76c8dfdd3884ae46e82923d5223（旧共通祖先 9f6897001db887fa485a77dd11b4db641c55b3be 以降12コミット）
- 第2候補ソース: ceb78d8e9f4688f73022377454e8b8c2b79c2097
- PR #9: 4c1c45cb0fe0a4ad3c044c736528b02a88dcb74f のまま。正式配布HOLD。

両枝の共通祖先からの変更パスの重複0。ドッツ固定親から新規隔離枝を作成し、旧候補の4ファイルを復元、ドッツの FOUR_MODE_NAVIGATION_CANDIDATE.patch の2ハンクを固定builder blob 06f2450476285dabe0f5a4659e12512f626a25bb へ一意の完全一致文脈で適用し、70行の追加試験を採用。旧候補、ドッツ枝、PR #9、main、ワークフロー、税額式、法令マスタには書込みなし。給与年収・課税所得の入口は未提供のまま。所得金額は条件限定。新規枝では旧証跡の対象SHAを読み替えない。

## 今回の独立限定検証

GitHub差分は固定親から5ファイルのみ、5コミット。builder blob bddb1d0bd1a671d02bf161dbe2ff0f78973a1da1、回帰 test_workbook.py blob 44e54fbafedf7a7ff10eeba1253f07358b87086b、UIテスト blob c7856fba8ae3bd09403d20ba36f15edd70f9a71c。既存workbook.yml blob 7c78fb49501e9324ef183c1c1e3f91cf8b6 は同一。

Linuxの隔離一時領域で、GitHubから取得した新builderのbar/note・A2・A95:A105の抜粋（文字数とFNV-1a照合: 593/83b418a7、273/027d925d、1664/1ba399e7）と、Git blob SHAが一致する試験コードを使い、openpyxl 3.1.5 / python -B -m unittest -v test_four_mode_navigation_ui を実行。4/4 PASS。合成白紙のナビゲーション構造、対象リンクと未提供の無効リンク、手動選択の説明、保存再読込時の値・数式・印刷範囲を確認。全builderによる実製品生成・全回帰・実Excel・VBA・PDF読取・PC①・署名は今回未実施。旧候補の34/34・5/5およびドッツの各試験結果はそれぞれ別SHAの記録であり、第2候補の実行合格に転用しない。

## 次の接続条件

ドッツ担当の事前票収集と厳格照合器は継承したが既存workflowへの接続は未実施。PR #9には既に実機起動マーカーがあり、枝変更は試験を起動し得るため、同一SHAの事前票・実機経路・Apex One承認・Runner競合の確認後にのみ正式開発枝へ反映。今回は新しいActions起動なし。実原票・業務データ・正式配布物の使用なし。