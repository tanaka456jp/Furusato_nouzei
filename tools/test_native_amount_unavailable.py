"""G46/G47 object loss in native synthetic PDFs; never infer the missing sign."""
import unittest

import test_native_personal_relief
from bulk_salary_only import all_page_rows
from withholding_reader import extract


class NativeMissingAmountGlyph(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = test_native_personal_relief.NativePersonalReliefMarks
        base.setUpClass()
        cls.fx = base()

    def single(self, at, char="−", font="japan", *, same_row_next=False, amount_y=175):
        with self.fx.fitz.open() as doc:
            p = doc.new_page(width=595.28, height=841.89)
            self.fx._single(p)
            self.fx._put(p, 35, 214, "（摘要）")  # Do not depend on the generic body veto.
            self.fx._put(p, 195, 175, "G47", 11, "helv")
            self.fx._put(p, 245, amount_y, "0", 11, "helv")
            if same_row_next:
                self.fx._put(p, 277, 175, "G48", 11, "helv")
            if at:
                p.insert_text(at, char, fontsize=9, fontname=font)
            with self.fx._contents(doc) as path:
                return extract(path), all_page_rows(path, target_year=2026)[0]

    def spread(self, side, at, char="−", font="japan", *, amount_y=328, size=8, form_scale=None):
        with self.fx.fitz.open() as doc:
            p = doc.new_page(width=841.89, height=595.28)
            for shift in (0, 418.1):
                self.fx._grid(p, shift, "合成")
                self.fx._footer(p, shift)  # No generic lower-slot text-loss guard.
                self.fx._put(p, shift + 32, 213, "（摘要）")
                self.fx._put(p, shift + 372, amount_y, "0", 9, "helv")
            if at:
                x, y = at[0] + side * 418.1, at[1]
                if form_scale is None:
                    p.insert_text((x, y), char, fontsize=size, fontname=font)
                else:
                    with self.fx.fitz.open() as layer:
                        source = layer.new_page(width=40, height=20)
                        source.insert_text((5, 12), char, fontsize=size, fontname=font)
                        k = form_scale
                        p.show_pdf_page(self.fx.fitz.Rect(x-5*k, y-12*k, x+35*k, y+8*k), layer, 0)
            with self.fx._contents(doc) as path:
                return [(extract(path, page_number=j), row)
                        for j, row in enumerate(all_page_rows(path, target_year=2026), 1)]

    def held(self, res, field, expected):
        report, row = res
        self.assertIn(expected, report["warnings"])
        self.assertNotIn(field, report["fields"])
        self.assertEqual(row["STATUS"], "HOLD")
        self.assertEqual(row["REFERENCE_LIMIT"], "")
        other, value = (("income_adjustment", 0) if field == "basic_reference"
                        else ("basic_reference", 1_040_000))
        self.assertEqual(report["fields"].get(other), value)

    def normal(self, res):
        report, row = res
        self.assertEqual(report["fields"].get("basic_reference"), 1_040_000)
        self.assertEqual(report["fields"].get("income_adjustment"), 0)
        self.assertEqual(row["STATUS"], "PROVISIONAL")
        self.assertEqual(row["REFERENCE_LIMIT"], 34_000)

    def test_single_owned_missing_sign_cannot_become_an_unsigned_number(self):
        for tag, field, x in (("G46", "basic_reference", 93), ("G47", "income_adjustment", 225)):
            for at in (x, x+2):
                for c in ("−", "＋"):
                    with self.subTest(tag=tag, at=at, c=c):
                        self.held(self.single((at, 175), c), field, f"UNSUPPORTED_{tag}_UNPARSED_AMOUNT")
            self.held(self.single((x, 175), "-", "helv"), field, f"UNSUPPORTED_{tag}_UNPARSED_AMOUNT")
        self.normal(self.single(None))

    def test_single_other_owned_row_or_next_code_cannot_veto_the_target(self):
        for at in ((312, 175), (93, 191), (225, 191)):
            with self.subTest(at=at):
                self.normal(self.single(at, same_row_next=True))

    def test_spread_only_affected_slip_and_amount_are_unavailable(self):
        for side in (0, 1):
            for field, x in (("basic_reference", 294), ("income_adjustment", 365)):
                for c in ("−", "＋"):
                    with self.subTest(side=side, field=field, c=c):
                        pairs = self.spread(side, (x, 328), c)
                        self.held(pairs[side], field, "INVALID_MULTIFORM_" + field)
                        self.normal(pairs[1-side])
        for side in (0, 1):
            for x in (347, 412):
                pairs = self.spread(side, (x, 328))
                for result in pairs:
                    self.normal(result)

    def test_spread_leading_edge_in_missing_font_profile(self):
        # The glyph's baseline can lie immediately left of the value
        # region although its visible run originally reached the region.
        # This method also runs in the explicitly empty-font process.
        for side in (0, 1):
            for field, x in (("basic_reference", 291), ("income_adjustment", 359.2)):
                with self.subTest(side=side, field=field):
                    results = self.spread(side, (x, 328))
                    self.held(results[side], field, "INVALID_MULTIFORM_" + field)
                    self.normal(results[1-side])

    def test_owned_digit_baseline_can_differ_from_the_label_or_center_region(self):
        self.held(self.single((225, 181), amount_y=181),
                  "income_adjustment", "UNSUPPORTED_G47_UNPARSED_AMOUNT")
        self.normal(self.single(None, amount_y=181))
        for side in (0, 1):
            pairs = self.spread(side, (365, 332), amount_y=332)
            self.held(pairs[side], "income_adjustment", "INVALID_MULTIFORM_income_adjustment")
            self.normal(pairs[1 - side])

    def test_sign_origin_below_cell_is_not_proof_that_its_ink_is_outside(self):
        for tag, field, x in (("G46", "basic_reference", 97), ("G47", "income_adjustment", 233)):
            self.held(self.single((x, 178)), field, f"UNSUPPORTED_{tag}_UNPARSED_AMOUNT")
        for side in (0, 1):
            for field, x, y in (("basic_reference", 294, 330.5),
                                ("basic_reference", 294, 331),
                                ("income_adjustment", 357.5, 328),
                                ("income_adjustment", 358.5, 328)):
                with self.subTest(side=side, field=field, x=x, y=y):
                    pairs = self.spread(side, (x, y))
                    self.held(pairs[side], field, "INVALID_MULTIFORM_" + field)
                    self.normal(pairs[1-side])
            for x, y in ((346, 328), (410, 328), (300, 343), (368, 343)):
                for result in self.spread(side, (x, y)):
                    self.normal(result)

    def test_form_scale_changes_possible_ink_not_the_other_slip(self):
        for side in (0, 1):
            pairs = self.spread(side, (299, 334), size=8, form_scale=2)
            self.held(pairs[side], "basic_reference", "INVALID_MULTIFORM_basic_reference")
            self.normal(pairs[1-side])
            for result in self.spread(side, (299, 340), size=8, form_scale=0.5):
                self.normal(result)


if __name__ == "__main__":
    import unittest
    from test_batch_cli_create_only import MixedBatchCliPublish

    unittest.main()
