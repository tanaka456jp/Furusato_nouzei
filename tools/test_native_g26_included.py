"""Native PDF regressions for two-tier source insurance, with invented PDFs."""
import csv
import io
from unittest import TestCase, mock

from bulk_salary_only import all_page_rows
import test_native_personal_relief as fixture
from withholding_reader import _write_bridge_rows, extract, pdf_page_count


class NativeG26Included(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = fixture.NativePersonalReliefMarks()
        cls.base.setUpClass()
        cls.fitz = cls.base.fitz

    def _grid(self, page, *, shift, lower, spread):
        # Keep the ordinary passing salary/tax figures from the independent
        # fixture. Replace only the printed G26 number (not the deduction sum).
        put = self.base._put
        def optional_value(pg, x, y, text, size=7, font="japan"):
            if text == "310000" and y in (150, 200):
                if lower is None:
                    return
                text = str(lower)
            put(pg, x, y, text, size, font)
        with mock.patch.object(self.base, "_put", side_effect=optional_value):
            if spread:
                self.base._grid(page, shift, "架空乙" if shift else "架空甲")
            else:
                self.base._single(page)

    def _upper(self, page, *, shift=0, spread=False, included="100000",
               marker=True, unit=None, modified=None):
        put = self.base._put
        y = 189 if spread else 136
        label = shift + (118 if spread else 75)
        value = shift + (151 if spread else 110)
        if marker:
            put(page, label, y, "内", 7)
        if included is not None:
            put(page, value, y, str(included), 9, "helv")
        if unit is not None:
            put(page, value + 34, y, unit, 7, "japan")
        if modified == "fused":
            put(page, value + 5, y, "7777", 9, "helv")
        if modified == "split":
            put(page, value + 32, y, "000", 9, "helv")
        if modified == "graphic":
            page.draw_circle(self.fitz.Point(value + 2, y - 2), 2.5)
        if modified == "ruling":
            page.draw_line((value - 15, y - 2), (value + 38, y - 2))

    def _case(self, *, spread=False, lower="310000", extra=None, **upper):
        with self.fitz.open() as source:
            p = source.new_page(width=841.89 if spread else 595.28,
                                height=595.28 if spread else 841.89)
            self._grid(p, shift=0, lower=lower, spread=spread)
            if spread:
                self._grid(p, shift=418.1, lower="310000", spread=True)
            self._upper(p, spread=spread, **upper)
            if extra:
                extra(p)
            with self.base._contents(source) as path:
                result = extract(path, page_number=1 if spread else None)
                return result, all_page_rows(path, target_year=2026)

    def _hold_without_auto_transfer(self, result, rows):
        self.assertEqual(result["status"], "REQUIRES_REVIEW")
        self.assertNotIn("social_insurance", result["fields"])
        self.assertEqual(rows[0]["STATUS"], "HOLD")
        self.assertEqual(rows[0]["REFERENCE_LIMIT"], "")
        self.assertEqual(rows[0]["SOCIAL_INSURANCE"], "")
        self.assertEqual(rows[0]["EDIT_SOCIAL_INSURANCE"], "")
        out = io.StringIO()
        _write_bridge_rows(result, csv.writer(out, delimiter="\t"))
        self.assertNotIn("social_insurance\t", out.getvalue())
        self.assertNotIn("g26_review", out.getvalue())
        self.assertNotIn("printed_small_business_included", out.getvalue())

    def test_total_inner_and_difference_retained_only_as_review_metadata(self):
        for spread in (False, True):
            with self.subTest(spread=spread):
                result, rows = self._case(spread=spread)
                self._hold_without_auto_transfer(result, rows)
                self.assertIn("UNSUPPORTED_G26_INCLUDED_AMOUNT_REVIEW", result["warnings"])
                self.assertEqual(result["g26_review"], {
                    "printed_total_including_small_business": 310000,
                    "printed_small_business_included": 100000,
                    "social_insurance_difference_candidate": 210000,
                })
                if spread:
                    self.assertEqual(rows[1]["STATUS"], "PROVISIONAL")
                    self.assertEqual(rows[1]["SOCIAL_INSURANCE"], 310000)
                    self.assertNotIn("G26_INCLUDED", rows[1]["EDIT_WARNINGS"])

    def test_blank_legend_and_unrelated_amounts_do_not_change_existing_result(self):
        for spread in (False, True):
            for marker, kind in ((True, None), (False, None), (True, "ruling")):
                with self.subTest(spread=spread, marker=marker, kind=kind):
                    def extra(page):
                        self.base._put(page, 240, 210, "999999", 9, "helv")
                        if spread:
                            self.base._put(page, 214, 187, "内", 7)
                    result, rows = self._case(
                        spread=spread, included=None, marker=marker,
                        extra=extra, modified=kind)
                    self.assertNotIn("g26_review", result)
                    self.assertEqual(result["fields"]["social_insurance"], 310000)
                    self.assertEqual(rows[0]["STATUS"], "PROVISIONAL")

    def test_reverse_amounts_missing_total_no_zero_and_no_candidate(self):
        for spread in (False, True):
            for lower, included in ((None, "100000"), ("100000", "310000"), ("0", "1")):
                with self.subTest(spread=spread, lower=lower, included=included):
                    result, rows = self._case(spread=spread, lower=lower, included=included)
                    self._hold_without_auto_transfer(result, rows)
                    self.assertNotIn("g26_review", result)
                    self.assertIn("UNSUPPORTED_G26_INCLUDED_AMOUNT_UNVERIFIED", result["warnings"])
                    self.assertNotIn("BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW", result["warnings"])

    def test_equal_or_explicit_zero_values_do_not_bypass_review(self):
        for spread in (False, True):
            for lower, included in (("310000", "310000"), ("0", "0"), ("310000", "0")):
                with self.subTest(spread=spread, lower=lower, included=included):
                    result, rows = self._case(spread=spread, lower=lower, included=included)
                    self._hold_without_auto_transfer(result, rows)
                    self.assertEqual(result["g26_review"]["social_insurance_difference_candidate"],
                                     int(lower) - int(included))

    def test_multi_token_unreadable_unit_and_graphic_are_not_transcribed(self):
        for spread in (False, True):
            for kwargs in ({"included": "12?000"}, {"included": "100", "modified": "split"},
                           {"included": "123", "unit": "千"}, {"modified": "fused"},
                           {"included": None, "modified": "graphic"}):
                with self.subTest(spread=spread, case=kwargs):
                    result, rows = self._case(spread=spread, **kwargs)
                    self._hold_without_auto_transfer(result, rows)
                    self.assertNotIn("g26_review", result)
                    self.assertIn("UNSUPPORTED_G26_INCLUDED_AMOUNT_UNVERIFIED", result["warnings"])

    def test_unmarked_upper_ink_on_the_detected_spread_is_not_assumed_blank(self):
        for kwargs in ({"included": "100000"}, {"included": None, "modified": "graphic"}):
            with self.subTest(case=kwargs):
                result, rows = self._case(spread=True, marker=False, **kwargs)
                self._hold_without_auto_transfer(result, rows)
                self.assertNotIn("g26_review", result)

    def test_unmarked_single_upper_amount_has_no_category_or_fallback(self):
        for lower, upper in (("310000", "100000"), (None, "100000"), ("310000", "---")):
            with self.subTest(lower=lower, upper=upper):
                result, rows = self._case(lower=lower, included=upper, marker=False)
                self._hold_without_auto_transfer(result, rows)
                self.assertIn("UNSUPPORTED_G26_INCLUDED_AMOUNT_UNVERIFIED", result["warnings"])
                self.assertNotIn("g26_review", result)
                self.assertNotIn("BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW", result["warnings"])

    def test_adjacent_explicit_code_owns_its_amount_row(self):
        def other_code(p):
            self.base._put(p, 50, 136, "G27", 9, "helv")
        for marker in (False, True):
            with self.subTest(marker=marker):
                result, _ = self._case(extra=other_code, marker=marker)
                self.assertEqual(result["fields"]["social_insurance"], 310000)
                self.assertFalse(any("G26_INCLUDED" in alert for alert in result["warnings"]))
                self.assertNotIn("g26_review", result)

    def test_inverted_marker_and_amount_is_only_a_veto(self):
        def inverted(page, entered=True, neighboring=False):
            self.base._put(page, 111, 163, "内", 7)
            if entered:
                self.base._put(page, 138, 163, "100000", 9, "helv")
            if neighboring:
                self.base._put(page, 50, 163, "G27", 9, "helv")
        result, rows = self._case(included=None, marker=False, extra=inverted)
        self._hold_without_auto_transfer(result, rows)
        self.assertIn("UNSUPPORTED_G26_INCLUDED_AMOUNT_UNVERIFIED", result["warnings"])
        self.assertNotIn("g26_review", result)
        for entered, neighboring in ((False, False), (True, True)):
            with self.subTest(entered=entered, neighboring=neighboring):
                clean, rows = self._case(included=None, marker=False,
                    extra=lambda page: inverted(page, entered=entered, neighboring=neighboring))
                self.assertEqual(clean["fields"]["social_insurance"], 310000)
                self.assertFalse(any("G26_INCLUDED" in warning for warning in clean["warnings"]))

    def test_unmarked_upper_graphics_and_fused_inner_are_only_vetoes(self):
        for kind in ("vector", "filled", "annotation", "image", "fused"):
            def add(page):
                box = self.fitz.Rect(120, 130, 126, 137)
                if kind == "vector":
                    page.draw_rect(box)
                elif kind == "filled":
                    page.draw_rect(box, fill=(0, 0, 0))
                elif kind == "annotation":
                    page.add_rect_annot(box)
                elif kind == "image":
                    image = self.fitz.Pixmap(self.fitz.csRGB, self.fitz.IRect(0, 0, 2, 2), 0)
                    image.clear_with(15)
                    page.insert_image(box, pixmap=image)
                else:
                    self.base._put(page, 111, 136, "内100000", 9, "japan")
            with self.subTest(kind=kind):
                result, rows = self._case(included=None, marker=False, extra=add)
                self._hold_without_auto_transfer(result, rows)
                self.assertIn("UNSUPPORTED_G26_INCLUDED_AMOUNT_UNVERIFIED", result["warnings"])
                self.assertNotIn("g26_review", result)
        def other_row(page):
            self.base._put(page, 50, 136, "G27", 9, "helv")
            page.draw_rect(self.fitz.Rect(120, 130, 126, 137))
        result, _ = self._case(included=None, marker=False, extra=other_row)
        self.assertEqual(result["fields"]["social_insurance"], 310000)
        self.assertNotIn("g26_review", result)

    def test_existing_native_label_fallback_is_veto_only_with_inner_ink(self):
        for delimiter in (": ", "：", ":"):
            for case in ("blank", "upper", "lower", "unmarked", "fused", "other-tax-row"):
                with self.subTest(delimiter=delimiter, case=case), self.fitz.open() as doc:
                    p = doc.new_page()
                    self.base._put(p, 50, 25, "令和８年分 給与所得の源泉徴収票", 11)
                    for y, label, value in (
                            (53, "支払金額", 3200000), (77, "給与所得控除後の金額", 2160000),
                            (101, "所得控除の額の合計額", 1350000), (125, "源泉徴収税額", 41300),
                            (151, "社会保険料等の金額", 310000),
                            # A normal provisional case must independently
                            # establish G46 too; don't relax the G26 verdict.
                            (205, "基礎控除の額", 1040000)):
                        self.base._put(p, 50, y, f"{label}{delimiter}{value}", 11)
                    if case == "fused":
                        self.base._put(p, 150, 137, "内100000", 9, "japan")
                    elif case == "other-tax-row":
                        self.base._put(p, 150, 111, "内1000", 9, "japan")
                    else:
                        y = 164 if case == "lower" else 137
                        if case != "unmarked":
                            self.base._put(p, 115, y, "内", 7)
                        if case != "blank":
                            self.base._put(p, 150, y, "100000", 9, "helv")
                    with self.base._contents(doc) as path:
                        result = extract(path)
                        rows = all_page_rows(path, target_year=2026)
                        self.assertNotIn("g26_review", result)
                        if case not in ("blank", "other-tax-row"):
                            self._hold_without_auto_transfer(result, rows)
                            self.assertIn("UNSUPPORTED_G26_INCLUDED_AMOUNT_UNVERIFIED",
                                          result["warnings"])
                        else:
                            self.assertEqual(result["fields"]["social_insurance"], 310000)
                            self.assertEqual(rows[0]["STATUS"], "PROVISIONAL")

    def test_nearby_code_only_owns_the_right_side_of_its_own_row(self):
        for left_marker in (False, True):
            def neighbor(page):
                self.base._put(page, 132, 136, "G27", 9, "helv")
                self.base._put(page, 157, 136, "10000", 9, "helv")
                x = 119 if left_marker else 152
                page.draw_circle(self.fitz.Point(x, 134), 2)
            with self.subTest(left_marker=left_marker):
                result, rows = self._case(included=None, marker=False, extra=neighbor)
                self.assertNotIn("g26_review", result)
                if left_marker:
                    self._hold_without_auto_transfer(result, rows)
                    self.assertIn("UNSUPPORTED_G26_INCLUDED_AMOUNT_UNVERIFIED",
                                  result["warnings"])
                else:
                    self.assertEqual(result["fields"]["social_insurance"], 310000)
                    self.assertFalse(any("G26_INCLUDED" in w for w in result["warnings"]))

    def test_prior_reader_disagreement_and_noisy_print_still_block_single(self):
        def contradict(page):
            self.base._put(page, 50, 230, "社会保険料等の金額: 310001", 11)
            self.base._put(page, 50, 255, "源泉徴収税額: 41301", 11)
        result, rows = self._case(extra=contradict)
        self._hold_without_auto_transfer(result, rows)
        self.assertIn("CONFLICT_social_insurance", result["warnings"])
        self.assertIn("CONFLICT_income_tax_withheld", result["warnings"])
        self.assertNotIn("g26_review", result)
        def noise(page):
            self.base._put(page, 145, 150, "oops", 9, "helv")
        result, rows = self._case(extra=noise)
        self._hold_without_auto_transfer(result, rows)
        self.assertIn("UNSUPPORTED_G26_UNPARSED_AMOUNT", result["warnings"])
        self.assertNotIn("g26_review", result)

    def test_two_up_right_and_last_single_do_not_reuse_other_person_amount(self):
        with self.fitz.open() as pdf:
            spread = pdf.new_page(width=841.89, height=595.28)
            self._grid(spread, shift=0, lower="310000", spread=True)
            self._grid(spread, shift=418.1, lower="310000", spread=True)
            self._upper(spread, shift=418.1, spread=True, included="120000")
            terminal = pdf.new_page(width=595.28, height=841.89)
            self._grid(terminal, shift=0, lower="310000", spread=False)
            self._upper(terminal, included="130000")
            with self.base._contents(pdf) as path:
                self.assertEqual(pdf_page_count(path), 3)
                reports = [extract(path, page_number=n) for n in (1, 2, 3)]
                self.assertEqual([r["STATUS"] for r in all_page_rows(path, 2026)],
                                 ["PROVISIONAL", "HOLD", "HOLD"])
                self.assertNotIn("g26_review", reports[0])
                self.assertEqual([r["g26_review"]["printed_small_business_included"]
                                  for r in reports[1:]], [120000, 130000])
