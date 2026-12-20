"""PDFium geometry fixture: only synthetic amount boxes, no real slips."""
import unittest

import pypdfium2
import fitz

from two_up_withholding import extract_regions, glyphs


def read_cells(left, right):
    width, height = 841.89, 595.28
    shift = width / 2 - 2.8
    fonts = {"Helvetica": "helv", "Courier": "cour", "Times-Roman": "tiro"}
    with fitz.open() as source:
        page = source.new_page(width=width, height=height)
        for dx, layer in ((0, left), (shift, right)):
            for x, y, text, font in layer:
                page.insert_text((x + dx, y), text, fontname=fonts[font], fontsize=6)
        source_bytes = source.tobytes()
    with pypdfium2.PdfDocument(source_bytes) as doc:
        page = doc[0]
        try:
            tp = page.get_textpage()
            try:
                items = glyphs(tp, height)
                return [extract_regions(items, origin)[1::2] for origin in (0, shift)]
            finally:
                tp.close()
        finally:
            page.close()


class AmountOverlay(unittest.TestCase):
    def test_conflict_does_not_fill_other_half(self):
        for bad_right in (False, True):
            with self.subTest(right=bad_right):
                bad = [(122, 200, "150", "Helvetica"), (122, 200, "250", "Helvetica")]
                good = [(122, 200, "3,120", "Helvetica")]
                results = read_cells(*(good, bad) if bad_right else (bad, good))
                fields, flags = results[int(bad_right)]
                self.assertNotIn("social_insurance", fields)
                self.assertIn("INVALID_MULTIFORM_social_insurance", flags)
                other, _ = results[1 - int(bad_right)]
                self.assertEqual(other.get("social_insurance"), 3120)

    def test_distinct_overprint_not_only_first_digit(self):
        bad = [(122, 200, "159", "Helvetica"), (122, 200, "157", "Helvetica")]
        (fields, flags), _ = read_cells(bad, [])
        self.assertNotIn("social_insurance", fields)
        self.assertIn("INVALID_MULTIFORM_social_insurance", flags)

    def test_small_offset_still_holds(self):
        for offset in (1.0, 1.45, 1.67, 1.9):
            with self.subTest(offset=offset):
                bad = [(122, 200, "150", "Helvetica"), (122 + offset, 200, "250", "Helvetica")]
                (fields, flags), _ = read_cells(bad, [])
                self.assertNotIn("social_insurance", fields)
                self.assertIn("INVALID_MULTIFORM_social_insurance", flags)

    def test_separated_vertical_amounts_are_not_concatenated(self):
        bad = [(122, 197, "12", "Helvetica"), (155, 203, "340", "Helvetica")]
        good = [(122,200,"12,340","Helvetica")]
        (fields, flags), (other, _) = read_cells(bad,good)
        self.assertNotIn("social_insurance",fields)
        self.assertIn("INVALID_MULTIFORM_social_insurance",flags)
        self.assertEqual(other["social_insurance"],12340)

    def test_clean_number_and_visible_blank_unchanged(self):
        for font in ("Helvetica", "Courier", "Times-Roman"):
            with self.subTest(font=font):
                (fields, flags), (blank, blank_flags) = read_cells(
                    [(122, 200, "3,120", font)], [])
                self.assertEqual(fields.get("social_insurance"), 3120)
                self.assertNotIn("INVALID_MULTIFORM_social_insurance", flags)
                self.assertEqual(blank.get("social_insurance"), 0)
                self.assertIn("BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW", blank_flags)


if __name__ == "__main__":
    unittest.main(verbosity=2)
