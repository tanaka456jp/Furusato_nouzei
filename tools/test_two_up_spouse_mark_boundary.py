"""Physical synthetic two-up G09 flag boundary, never a tax/eligibility source."""
from __future__ import annotations

import io
from pathlib import Path
import tempfile
import unittest

from withholding_reader import extract
from test_two_up_spouse_flag import synth, import_replay, require_pdf_runtime

WARNING = "INVALID_spouse_eligibility_flag"
# Each page has two independent slips with verified synthetic spouse amounts.
# The nominated side changes; the other person's known calculation stays.
CASES = (
    ("diagonal_inner", 0, True),
    ("diagonal_inner", 1, True),
    ("diagonal_edge", 0, True),
    ("diagonal_edge", 1, True),
    ("adjacent_graphic", 0, False),
    ("adjacent_graphic", 1, False),
    ("frame", 0, False),
    ("frame", 1, False),
    ("divider", 0, False),
    ("partial_divider", 1, True),
    ("interior_rule", 1, True),
    ("filled_rule", 0, True),
    ("top_rule", 1, False),
    ("mixed_text_edge", 0, True),
    ("mixed_text_edge", 1, True),
    ("detached_text", 0, False),
    ("detached_text", 1, False),
    ("crossing_text", 0, True),
    ("crossing_text", 1, True),
    ("image", 0, True),
    ("image", 1, True),
    ("plain", 0, False),
    ("plain", 1, False),
    ("known_one", 0, False),
    ("known_one", 1, False),
)


def make_pdf(directory):
    import fitz
    # The base is generated here with invented text and amounts; no outside
    # files, customer slips, actual tax records, or network are needed.
    base = directory / "base.pdf"
    target = directory / "flags.pdf"
    synth(base, ((None, True, False), (None, True, False)))
    with fitz.open(base) as src, fitz.open() as out:
        for mode, side, _ in CASES:
            out.insert_pdf(src, from_page=0, to_page=0)
            p = out[-1]
            shift = side * 418.1
            def line(x, y, X, Y):
                p.draw_line((shift+x, y), (shift+X, Y), color=(0,0,0), width=.7)
            def text(x, y, value):
                p.insert_text((shift+x,y), value, fontsize=8)
            if mode == "diagonal_inner":
                line(47,163,55,168); line(47,168,55,163)
            elif mode == "diagonal_edge":
                line(27,162,37,168)
            elif mode == "adjacent_graphic":
                line(20,162,27,168)
            elif mode == "frame":
                p.draw_rect(fitz.Rect(shift+31,161,shift+85,171), color=(0,0,0), width=.7)
            elif mode == "divider":
                line(58,161,58,171)
            elif mode == "partial_divider":
                line(58,162.6,58,169.5)
            elif mode == "interior_rule":
                line(31,166,85,166)
            elif mode == "filled_rule":
                p.draw_rect(fitz.Rect(shift+32,165.5,shift+84,166.5), color=None, fill=(0,0,0))
            elif mode == "top_rule":
                line(31,161,85,161)
            elif mode == "mixed_text_edge":
                text(26.3,169,"?1")
            elif mode == "detached_text":
                text(21,169,"?"); text(46,169,"1")
            elif mode == "crossing_text":
                text(29,169,"X")
            elif mode == "image":
                from PIL import Image
                with io.BytesIO() as pix:
                    Image.new("RGB",(10,10),"black").save(pix,format="PNG")
                    p.insert_image(fitz.Rect(shift+47,163,shift+52,168),stream=pix.getvalue())
            elif mode == "known_one":
                text(45,169,"1")
        out.save(target,garbage=4,deflate=True)
    return target


class SpouseMarkPhysicalBoundary(unittest.TestCase):
    def test_local_flag_only_and_persisted_hold(self):
        require_pdf_runtime()
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            pdf = make_pdf(d)
            rows, replay = import_replay(pdf,d)
            self.assertEqual((len(rows),len(replay)),(2*len(CASES),)*2)
            for page,(mode,marked_side,expected_hold) in enumerate(CASES):
                for side in (0,1):
                    with self.subTest(mode=mode,marked_side=marked_side,side=side):
                        i=page*2+side
                        actual=extract(pdf,page_number=i+1)
                        bad=expected_hold and side==marked_side
                        self.assertEqual(WARNING in actual["warnings"],bad)
                        self.assertNotIn("spouse_eligibility_flag",actual["fields"])
                        self.assertEqual(actual["fields"].get("spouse_deduction_reference"),380000)
                        self.assertEqual(actual["fields"].get("spouse_income_reference"),500000)
                        for r in (rows[i],replay[i]):
                            self.assertEqual((r["STATUS"],r["REFERENCE_LIMIT"]),("HOLD","") if bad else ("PROVISIONAL","26000"))


if __name__ == "__main__":
    unittest.main()
