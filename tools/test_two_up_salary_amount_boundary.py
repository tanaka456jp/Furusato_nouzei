"""No prefix/suffix borrowing or truncation across two-up salary field boundaries."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

import pypdfium2.raw as raw

from bulk_salary_only import all_page_rows
from withholding_reader import extract
import test_native_personal_relief as fixture

# Independent synthetic fixture coordinates. Never obtain expected values
# from the product's region/candidate calculation.
AMOUNTS = (
    ("salary_gross", 125, 102, 178, "3200000"),
    ("salary_reference", 198, 178, 255, "2160000"),
    ("deductions_reference", 270, 255, 328, "1350000"),
    ("income_tax_withheld", 355, 328, 409, "41300"),
)


class SalaryBoundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = fixture.NativePersonalReliefMarks()
        cls.fx.setUpClass()

    def probe(self, side, field, style):
        fx = self.fx
        key, center, left, right, token = AMOUNTS[field]
        _, next_center, _, _, next_token = AMOUNTS[field+1]
        with TemporaryDirectory() as d, fx.fitz.open() as doc:
            pg = doc.new_page(width=841.89, height=595.28)
            for pos, off in enumerate((0., 418.1)):
                original = fx._put

                def paint(page, x, y, text, size, font):
                    if pos != side or y != 121:
                        return original(page, x, y, text, size, font)
                    if x == off+next_center:
                        if style == "separate-fields-one-TJ":
                            return
                        if style == "nearby-fields-distinct":
                            x = off+right+2
                        return original(page, x, y, text, size, font)
                    if x != off+center:
                        return original(page, x, y, text, size, font)
                    self.assertEqual(text, token)
                    length = fx.fitz.get_text_length(token, fontname=font, fontsize=size)
                    if style in ("left-narrow-sidebearing", "right-narrow-sidebearing"):
                        size = 9
                        one = fx.fitz.get_text_length("1", fontname=font, fontsize=size)
                        length = fx.fitz.get_text_length(token, fontname=font, fontsize=size)
                        if style.startswith("left"):
                            x0 = off+left-4.5
                            original(page, x0, y, "1", size, font)
                            return original(page, x0+one+2.0, y, token, size, font)
                        x0 = off+right+.2-length
                        original(page, x0, y, token, size, font)
                        return original(page, x0+length+2.0, y, "1", size, font)
                    if style in ("left-separate", "right-separate"):
                        if style == "left-separate":
                            start = off+left-5.2
                            one_width = fx.fitz.get_text_length("1",fontname=font,fontsize=size)
                            original(page, start, y, "1", size, font)
                            return original(page, start+one_width, y, token, size, font)
                        start = off+right+.2-length
                        original(page, start, y, token, size, font)
                        return original(page, start+length, y, "1", size, font)
                    if style.startswith(("left-tj:", "right-tj:")):
                        direction, spacing = style.split(":")
                        if direction == "left-tj":
                            run, xbegin, splice = "1"+token, off+left-5.2, 1
                        else:
                            run, xbegin, splice = token+"1", off+right+.2-length, len(token)
                        original(page, xbegin, y, run, size, font)
                        ref = page.get_contents()[-1]
                        stream = doc.xref_stream(ref)
                        text_hex = run.encode().hex().encode()
                        old = b"[<"+text_hex+b">]TJ"
                        self.assertEqual(stream.count(old), 1)
                        new = (b"[<"+text_hex[:2*splice]+b"> -"+spacing.encode()+
                               b" <"+text_hex[2*splice:]+b">]TJ")
                        doc.update_stream(ref, stream.replace(old, new))
                        return
                    if style in ("left-cut-wide", "left-cut-near", "right-cut"):
                        if style == "right-cut":
                            return original(page, off+right+.2-length, y, token+"1", size, font)
                        return original(page, off+left-(5.2 if style == "left-cut-wide" else 3.0), y,
                                        "1"+token, size, font)
                    if style == "complete-left":
                        return original(page, off+left+1, y, token, size, font)
                    if style in ("complete-right", "nearby-fields-distinct"):
                        return original(page, off+right-1-length, y, token, size, font)
                    original(page, x, y, token, size, font)
                    if style == "separate-fields-one-TJ":
                        ref = page.get_contents()[-1]
                        stream = doc.xref_stream(ref)
                        first = token.encode().hex().encode()
                        second = next_token.encode().hex().encode()
                        old = b"[<"+first+b">]TJ"
                        self.assertEqual(stream.count(old), 1)
                        # A valid PDF may lay out multiple independent columns
                        # using one text operator and no literal U+0020.
                        spacing = round(-1000*((next_center-center)-length)/size)
                        new = b"[<"+first+b"> "+str(spacing).encode()+b" <"+second+b">]TJ"
                        doc.update_stream(ref, stream.replace(old, new))
                    else:
                        self.assertEqual(style, "ordinary")

                with mock.patch.object(fx, "_put", side_effect=paint):
                    fx._grid(pg, off, ("架空甲", "架空乙")[pos])
                    fx._put(pg, off+372, 328, "0", 9, "helv")
            path = Path(d)/"two-up-generated.pdf"
            doc.save(path, garbage=4, deflate=True)
            before = path.read_bytes()
            try:
                return extract(path, page_number=side+1), all_page_rows(path, target_year=2026)
            finally:
                self.assertEqual(before, path.read_bytes())

    def test_never_promote_cropped_printed_figures(self):
        for field, (key, *_) in enumerate(AMOUNTS[:3]):
            for side in (0, 1):
                base, normal = self.probe(side, field, "ordinary")
                for style in ("left-cut-wide", "left-cut-near", "right-cut",
                              "left-tj:200", "left-tj:700", "right-tj:200", "right-tj:700",
                              "left-separate", "right-separate", "left-narrow-sidebearing", "right-narrow-sidebearing"):
                    with self.subTest(key=key, side=side, style=style):
                        report, rows = self.probe(side, field, style)
                        self.assertNotIn(key, report["fields"])
                        self.assertIn("INVALID_MULTIFORM_"+key, report["warnings"])
                        self.assertEqual((rows[side]["STATUS"], rows[side]["REFERENCE_LIMIT"]),
                                         ("HOLD", ""))
                        self.assertEqual(rows[1-side], normal[1-side])
                        if style.startswith("left") and field > 0:
                            self.assertNotIn(AMOUNTS[field-1][0], report["fields"])
                        if style.startswith("right"):
                            self.assertNotIn(AMOUNTS[field+1][0], report["fields"])
                        # Where neighboring fields are not physically touched,
                        # the source record must remain intact.
                        if key == "salary_gross" and style.startswith("left"):
                            self.assertEqual(report["fields"], {k:v for k,v in base["fields"].items() if k != key})

    def test_complete_printed_figures_and_separate_columns_survive(self):
        for field, (key, *_) in enumerate(AMOUNTS[:3]):
            for side in (0, 1):
                base, normal = self.probe(side, field, "ordinary")
                self.assertEqual([(r["STATUS"], r["REFERENCE_LIMIT"]) for r in normal],
                                 [("PROVISIONAL", 34000)]*2)
                for style in ("complete-left", "complete-right", "nearby-fields-distinct", "separate-fields-one-TJ"):
                    with self.subTest(key=key, side=side, style=style):
                        report, rows = self.probe(side, field, style)
                        self.assertEqual(base["fields"], report["fields"])
                        self.assertEqual(rows, normal)

    def test_legacy_whole_object_compatibility_near_touching_fields(self):
        with mock.patch.object(raw, "FPDFText_GetTextObject", None, create=True):
            for field, (key, *_) in enumerate(AMOUNTS[:3]):
                for side in (0, 1):
                    base, normal = self.probe(side, field, "ordinary")
                    self.assertEqual([(r["STATUS"],r["REFERENCE_LIMIT"]) for r in normal],
                                     [("PROVISIONAL",34000)]*2)
                    for style in ("complete-left", "complete-right", "nearby-fields-distinct",
                                  "left-tj:200", "right-tj:700", "separate-fields-one-TJ",
                                  "left-separate", "right-separate", "left-narrow-sidebearing", "right-narrow-sidebearing"):
                        with self.subTest(key=key, side=side, style=style):
                            report, rows = self.probe(side, field, style)
                            self.assertEqual(rows[1-side], normal[1-side])
                            if style in ("complete-left", "complete-right", "nearby-fields-distinct"):
                                self.assertEqual(report["fields"], base["fields"])
                                self.assertEqual(rows, normal)
                            else:
                                # On the legacy path only the complete matched
                                # text object can authenticate an amount.
                                self.assertNotIn(key, report["fields"])
                                self.assertEqual((rows[side]["STATUS"],rows[side]["REFERENCE_LIMIT"]),
                                                 ("HOLD",""))


if __name__ == "__main__":
    unittest.main()
