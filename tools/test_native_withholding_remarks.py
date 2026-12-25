"""Native PDF remark guards: invented records only; no Excel or OCR."""
import csv
import io
import unittest

from automatic_slip_reference import make_automatic_reference
from bulk_salary_only import all_page_rows
import test_native_personal_relief
from withholding_reader import extract, pdf_page_count, _write_bridge_rows


class NativeWithholdingRemarks(unittest.TestCase):
    code = "UNSUPPORTED_WITHHOLDING_REMARKS_REVIEW"

    @classmethod
    def setUpClass(cls):
        fixture_class = test_native_personal_relief.NativePersonalReliefMarks
        fixture_class.setUpClass()
        cls.fixture = fixture_class()

    def text(self, page, x, y, text):
        self.fixture._put(page, x, y, text, size=7)

    def single(self, pdf, lines=(), *, title=True):
        page = pdf.new_page(width=595.28, height=841.89)
        self.fixture._single(page)
        if title:
            self.text(page, 35, 214, "（摘要）")
        for x, y, text in lines:
            self.text(page, x, y, text)
        return page

    def check(self, pdf, page=None):
        with self.fixture._contents(pdf) as path:
            read = extract(path, page_number=page)
            row = all_page_rows(path, target_year=2026)[(page or 1) - 1]
            read["automatic_reference"] = make_automatic_reference(read, 2026)
            rendered = io.StringIO()
            _write_bridge_rows(read, csv.writer(rendered, delimiter="\t"))
            return read, row, dict(csv.reader(io.StringIO(rendered.getvalue()), delimiter="\t")), rendered.getvalue()

    def assert_held(self, payload):
        result, row, bridge, raw = payload
        self.assertIn(self.code, result["warnings"])
        self.assertEqual(result["status"], "REQUIRES_REVIEW")
        self.assertEqual(row["STATUS"], "HOLD")
        self.assertEqual(row["REFERENCE_LIMIT"], "")
        self.assertEqual(bridge["AUTO_STATUS"], "HOLD")
        self.assertNotIn("AUTO_LIMIT", bridge)
        self.assertFalse(any(k in raw for k in ("乙欄適用者", "措置法", "架空摘要メモ", "所得税免除")))
        self.assertEqual(result["fields"].get("salary_gross"), 3200000)
        return result

    def assert_normal(self, payload):
        result, row, bridge, _ = payload
        self.assertNotIn(self.code, result["warnings"])
        self.assertEqual(row["STATUS"], "PROVISIONAL")
        self.assertEqual(row["REFERENCE_LIMIT"], 34000)
        self.assertEqual(bridge["AUTO_STATUS"], "AUTO_REFERENCE")
        return result

    def test_specific_remarks_are_review_only_even_when_amounts_reconcile(self):
        for remark in ("租税特別措置法第４１条の３の１２適用 架空摘要メモ",
                       "措法４１の３の１２",
                       "所得金額調整控除額：１０００円",
                       "乙欄適用者",
                       "租税条約の規定により所得税免除",
                       "日米租税条約第２０条該当 免税額１２，０００円",
                       "日米条約２０条第２項該当",
                       "日米条約第２０条に該当",
                       "租税条約により免税",
                       "乙欄",
                       "乙欄適用",
                       "租税特別措置法第４１条の１５の５第１項適用",
                       "所得金額調整控除１０００円"):
            with self.subTest(remark=remark), self.fixture.fitz.open() as pdf:
                self.single(pdf, ((65, 227, remark),))
                result = self.assert_held(self.check(pdf))
                self.assertEqual(result["fields"]["social_insurance"], 310000)
                self.assertNotIn("income_adjustment", result["fields"])

    def test_same_row_and_aligned_wrapped_remarks_hold(self):
        for lines in (((70, 214, "乙欄適用者"),),
                      ((66, 226, "租税特別措置法第41条の"), (66, 237, "3の12適用"))):
            with self.subTest(lines=lines), self.fixture.fitz.open() as pdf:
                self.single(pdf, lines)
                self.assert_held(self.check(pdf))

    def test_unanchored_ordinary_or_unaligned_text_never_synthesizes_a_flag(self):
        controls = (
            (True, ((65, 227, "備考室 合成確認済"),)),
            (True, ((65, 227, "租税条約の名称は空欄"),)),
            (True, ((65, 227, "条約第２０条の資料"),)),
            (True, ((65, 227, "乙欄適用なし"),)),
            (True, ((65, 227, "合成年調済"), (326, 232, "所得金額調整控除額"))),
            (True, ((65, 227, "租税特別措置法第41条の3の120"),)),
            (True, ((66, 226, "租税特別措置法第41条の"), (66, 237, "3の12620147"))),
            (True, ((65, 226, "租税特別措置法第41条の"), (232, 237, "3の12"))),
            (True, ((65, 227, "新生命保険料の情報"), (65, 239, "乙欄適用者"))),
            (True, ((65, 297, "乙欄適用者"),)),
            (False, ((65, 227, "架空の一般注記"),)),
            (False, ((65, 227, "乙欄"),)),
            (False, ((65, 227, "所得金額調整控除額"),)),
            (False, ((65, 719, "乙欄適用者"),)),
        )
        for label, lines in controls:
            with self.subTest(label=label, lines=lines), self.fixture.fitz.open() as pdf:
                self.single(pdf, lines, title=label)
                self.assert_normal(self.check(pdf))

    def test_missing_or_repeated_label_is_review_only_for_explicit_body_evidence(self):
        flag = "UNSUPPORTED_WITHHOLDING_REMARKS_LAYOUT_REVIEW"
        for labels in (False, True):
            with self.subTest(labels=labels), self.fixture.fitz.open() as pdf:
                page = self.single(pdf, ((105, 203, "租税条約により所得税免除"),), title=labels)
                if labels:
                    self.text(page, 50, 365, "（摘要）")
                result, row, bridge, raw = self.check(pdf)
                self.assertIn(flag, result["warnings"])
                self.assertNotIn(self.code, result["warnings"])
                self.assertEqual(row["STATUS"], "HOLD")
                self.assertEqual(row["REFERENCE_LIMIT"], "")
                self.assertEqual(bridge["AUTO_STATUS"], "HOLD")
                self.assertNotIn("AUTO_LIMIT", bridge)
                self.assertNotIn("所得税免除", raw)
                self.assertNotIn("income_adjustment", result["fields"])
        with self.fixture.fitz.open() as pdf:
            page = self.single(pdf, ((65, 228, "架空の一般注記"),))
            self.text(page, 50, 365, "（摘要）")
            self.assert_normal(self.check(pdf))

    def test_number_and_amount_separation_and_unanchored_aligned_wrap(self):
        with self.fixture.fitz.open() as pdf:
            spread = pdf.new_page(width=841.89, height=595.28)
            self.fixture._grid(spread, 0, "合成甲")
            self.fixture._grid(spread, 418.1, "合成乙")
            self.text(spread, 55, 223, "租税特別措置法第41条の")
            self.text(spread, 55, 233, "3の12 620147")
            self.assert_held(self.check(pdf, 1))
            self.assert_normal(self.check(pdf, 2))
        with self.fixture.fitz.open() as pdf:
            self.single(pdf, ((105, 203, "乙欄"), (105, 215, "適用者")), title=False)
            result, row, bridge, raw = self.check(pdf)
            self.assertIn("UNSUPPORTED_WITHHOLDING_REMARKS_LAYOUT_REVIEW", result["warnings"])
            self.assertNotIn(self.code, result["warnings"])
            self.assertEqual(row["STATUS"], "HOLD")
            self.assertEqual(bridge["AUTO_STATUS"], "HOLD")
            self.assertNotIn("AUTO_LIMIT", bridge)
            self.assertNotIn("適用者", raw)

    def test_both_spread_sides_and_terminal_single_are_isolated(self):
        for special_side in (0, 1):
            with self.subTest(special_side=special_side), self.fixture.fitz.open() as pdf:
                page = pdf.new_page(width=841.89, height=595.28)
                self.fixture._grid(page, 0, "合成甲")
                self.fixture._grid(page, 418.1, "合成乙")
                self.text(page, 32, 213, "（摘要）")
                self.text(page, 450, 213, "（摘要）")
                self.text(page, 45 + special_side * 418.1, 232, "乙欄適用者")
                self.single(pdf, ((65, 228, "措法41の3の12"),))
                with self.fixture._contents(pdf) as path:
                    self.assertEqual(pdf_page_count(path), 3)
                self.assert_held(self.check(pdf, special_side + 1))
                self.assert_normal(self.check(pdf, 2 - special_side))
                self.assert_held(self.check(pdf, 3))

    def test_official_short_adjustment_mark_is_review_only(self):
        for remark in ("（調整）", "合成氏名（調整）", "架空扶養親族(調整)(年少)",
                       "合成氏名（ 調 整 ）", "合成氏名（調整） 628147"):
            with self.subTest(remark=remark), self.fixture.fitz.open() as pdf:
                self.single(pdf, ((65, 227, remark),))
                result, row, bridge, raw = self.check(pdf)
                self.assert_held((result, row, bridge, raw))
                self.assertNotIn("income_adjustment", result["fields"])
                self.assertEqual(result["fields"]["salary_reference"], 2160000)
                self.assertEqual(result["fields"]["social_insurance"], 310000)
                self.assertEqual(row["EDIT_INCOME_ADJUSTMENT"], "")
                for private in ("合成氏名", "架空扶養親族", "628147", "（調整）", "(調整)"):
                    self.assertNotIn(private, str(result))
                    self.assertNotIn(private, str(row))
                    self.assertNotIn(private, raw)

    def test_short_mark_respects_parentheses_atomic_line_and_known_location(self):
        controls = (
            (True, ((65, 227, "調整"),)),
            (True, ((65, 227, "通常の調整"),)),
            (True, ((65, 227, "記録（調整中）"),)),
            (True, ((65, 227, "給与所得控除後（調整控除後）"),)),
            (True, ((65, 227, "合成氏名［調整］"),)),
            (True, ((65, 227, "合成氏名（調整"),)),
            (True, ((65, 226, "（調"), (65, 237, "整）"))),
            (True, ((65, 227, "新生命保険料"), (65, 239, "合成氏名（調整）"))),
            (True, ((65, 301, "合成氏名（調整）"),)),
            (False, ((65, 227, "合成氏名（調整）"),)),
            (True, ((65, 227, "合成氏名（調整）"), (50, 365, "（摘要）"))),
        )
        for label, lines in controls:
            with self.subTest(label=label, lines=lines), self.fixture.fitz.open() as pdf:
                self.single(pdf, lines, title=label)
                self.assert_normal(self.check(pdf))

    def test_short_mark_uses_only_its_spread_side_or_terminal_single(self):
        for side in (0, 1):
            with self.subTest(side=side), self.fixture.fitz.open() as pdf:
                page = pdf.new_page(width=841.89, height=595.28)
                self.fixture._grid(page, 0, "合成甲")
                self.fixture._grid(page, 418.1, "合成乙")
                self.text(page, 55 + side * 418.1, 231, "合成氏名（調整）")
                self.text(page, 70 + (1 - side) * 418.1, 231, "通常処理（調整中）")
                self.single(pdf, ((65, 228, "（調整）"),))
                with self.fixture._contents(pdf) as path:
                    self.assertEqual(pdf_page_count(path), 3)
                self.assert_held(self.check(pdf, side + 1))
                self.assert_normal(self.check(pdf, 2 - side))
                self.assert_held(self.check(pdf, 3))

    def test_short_mark_does_not_join_across_spread_boundary(self):
        with self.fixture.fitz.open() as pdf:
            page = pdf.new_page(width=841.89, height=595.28)
            self.fixture._grid(page, 0, "合成甲")
            self.fixture._grid(page, 418.1, "合成乙")
            self.text(page, 371, 231, "（調")
            self.text(page, 465, 231, "整）")
            self.text(page, 65, 292, "（調整）")
            self.assert_normal(self.check(pdf, 1))
            self.assert_normal(self.check(pdf, 2))

    def test_short_mark_keeps_g08_g26_and_personal_review_evidence(self):
        with self.fixture.fitz.open() as pdf:
            page = self.single(pdf, ((65, 227, "合成氏名（調整）"),))
            self.fixture._footer(page, marks=((0, "○"),), y=610)
            self.fixture._put(page, 50, 285, "源泉徴収税額: 41301", 11)
            self.fixture._put(page, 78, 136, "内", 7)
            self.fixture._put(page, 110, 136, "100000", 9, "helv")
            result = self.assert_held(self.check(pdf))
            self.assertIn("CONFLICT_income_tax_withheld", result["warnings"])
            self.assertIn("UNSUPPORTED_WIDOW_MARK_REVIEW", result["warnings"])
            self.assertIn("UNSUPPORTED_G26_INCLUDED_AMOUNT_REVIEW", result["warnings"])
            self.assertNotIn("income_tax_withheld", result["fields"])
            self.assertNotIn("social_insurance", result["fields"])
            self.assertNotIn("income_adjustment", result["fields"])

    def test_unembedded_separate_character_objects_do_not_clear_an_exception(self):
        def print_separate(page, x, y, s):
            for i, char in enumerate(s):
                page.insert_text((x + 7*i, y), char, fontsize=7, fontname="japan")
        def held_or_unreadable(payload):
            result, row, bridge, raw = payload
            self.assertTrue(set(result["warnings"]).intersection({
                self.code, "UNSUPPORTED_WITHHOLDING_REMARKS_LAYOUT_REVIEW",
                "UNSUPPORTED_WITHHOLDING_REMARKS_TEXT_UNREADABLE", "UNSUPPORTED_NATIVE_BODY_TEXT_UNREADABLE"}))
            self.assertEqual(result["status"], "REQUIRES_REVIEW")
            self.assertEqual(row["STATUS"], "HOLD")
            self.assertEqual(row["REFERENCE_LIMIT"], "")
            self.assertEqual(bridge["AUTO_STATUS"], "HOLD")
            self.assertNotIn("AUTO_LIMIT", bridge)
            self.assertNotIn("乙欄適用者", raw)
        for split_label in (False, True):
            with self.subTest(split_label=split_label), self.fixture.fitz.open() as pdf:
                page = self.single(pdf, title=False)
                if split_label:
                    print_separate(page, 35, 214, "（摘要）")
                else:
                    self.text(page, 35, 214, "（摘要）")
                print_separate(page, 65, 227, "乙欄適用者")
                held_or_unreadable(self.check(pdf))
        for side in (0, 1):
            with self.subTest(side=side), self.fixture.fitz.open() as pdf:
                p = pdf.new_page(width=841.89, height=595.28)
                self.fixture._grid(p, 0, "合成甲")
                self.fixture._grid(p, 418.1, "合成乙")
                print_separate(p, 55 + side*418.1, 229, "乙欄適用者")
                held_or_unreadable(self.check(pdf, 1 + side))
                self.assert_normal(self.check(pdf, 2 - side))
        with self.fixture.fitz.open() as pdf:
            p = self.single(pdf)
            print_separate(p, 65, 315, "乙欄適用者")  # below the located remark band
            self.assert_normal(self.check(pdf))

    def test_existing_ambiguous_source_and_personal_relief_are_not_erased(self):
        with self.fixture.fitz.open() as pdf:
            page = self.single(pdf, ((65, 227, "租税条約により所得税免除"),))
            self.fixture._footer(page, marks=((1, "○"),), y=610)
            self.fixture._put(page, 50, 285, "源泉徴収税額: 41301", 11)
            self.fixture._put(page, 145, 150, "oops", 9, "helv")
            result = self.assert_held(self.check(pdf))
            self.assertIn("UNSUPPORTED_SINGLE_PARENT_MARK_REVIEW", result["warnings"])
            self.assertIn("CONFLICT_income_tax_withheld", result["warnings"])
            self.assertIn("UNSUPPORTED_G26_UNPARSED_AMOUNT", result["warnings"])
            self.assertNotIn("social_insurance", result["fields"])
            self.assertNotIn("income_tax_withheld", result["fields"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
