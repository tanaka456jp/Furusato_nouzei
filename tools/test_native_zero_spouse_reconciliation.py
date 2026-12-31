"""An observed G43 zero and an absent G43 have different source provenance."""
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from automatic_slip_reference import make_automatic_reference
from test_native_special_relative_diagnostic import run
from withholding_reader import extract

ROOT = Path(__file__).resolve().parent
CASES = tuple(product((None, 0), repeat=3))  # G43, G09, G13
SALARY = (("G04", 3200000), ("G05", 2160000), ("G06", 1350000),
          ("G08", 41300), ("G26", 310000), ("G46", 1040000))


def generate(path):
    import fitz
    with fitz.open() as doc:
        font = fitz.Font("cjk").buffer
        for g43, g09, g13 in CASES:
            page = doc.new_page(width=595, height=842)
            page.insert_font(fontname="CJK", fontbuffer=font)
            page.insert_text((50, 25), "令和８年分 給与所得の源泉徴収票", fontname="CJK")
            for i, (tag, value) in enumerate((*SALARY, ("G43", g43), ("G09", g09), ("G13", g13))):
                if value is not None:
                    page.insert_text((50, 50 + 25*i), tag)
                    page.insert_text((110, 50 + 25*i), str(value))
        doc.save(path, garbage=4, deflate=True)


class NativePrintedZero(unittest.TestCase):
    def test_automatic_batch_and_no_edit_use_consistent_spouse_evidence(self):
        with TemporaryDirectory() as temporary:
            folder = Path(temporary)
            pdf = folder / "synthetic.pdf"
            generate(pdf)
            before = pdf.read_bytes()
            first, replay = run(ROOT, folder, pdf)
            self.assertEqual((len(first), len(replay)), (len(CASES), len(CASES)))
            for page, (fields, imported, edited) in enumerate(zip(CASES, first, replay), 1):
                with self.subTest(fields=fields):
                    g43, _, g13 = fields
                    hold = g43 == 0 and g13 is None
                    direct = make_automatic_reference(extract(pdf, page_number=page), 2026)
                    self.assertEqual(direct["status"], "HOLD" if hold else "AUTO_REFERENCE")
                    self.assertEqual(direct.get("limit"), None if hold else 34000)
                    for r in (imported, edited):
                        self.assertEqual(r["STATUS"], "HOLD" if hold else "PROVISIONAL")
                        self.assertEqual(r["REFERENCE_LIMIT"], "" if hold else "34000")
            self.assertEqual(pdf.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
