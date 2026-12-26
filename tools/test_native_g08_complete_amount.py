"""Synthetic native R8 slips: a numeric fragment is not evidence of withholding tax."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from automatic_slip_reference import make_automatic_reference
from bulk_salary_only import all_page_rows
from withholding_reader import extract

try:
    import fitz
    import pypdfium2
except ImportError:
    fitz = None


CASES = (
    # case, literal expected source tax, batch provisional limit, G08 warning
    ("zero", 0, 7000, False),
    ("suffix-question", None, None, True),
    ("comma", 41300, 34000, False),
    ("prefix-minus", None, None, True),
    ("unit", 0, 7000, False),
    ("duplicate-equal", None, None, True),
    ("next-field", 0, 7000, False),
    ("borrowed-E", None, None, True),
    ("unit-plus-garbage", None, None, True),
    ("missing", None, None, False),
    ("fused-damage", None, None, True),
    ("duplicate-fused", None, None, True),
    ("duplicate-letter-O", None, None, True),
    ("duplicate-letter-X", None, None, True),
    ("duplicate-letter-I", None, None, True),
    ("unrelated-long-name", 0, 7000, False),
    ("final-zero", 0, 7000, False),
)
FLAG = "UNSUPPORTED_G08_UNPARSED_AMOUNT"


def write_slips(path):
    from test_native_personal_relief import NativePersonalReliefMarks
    put = NativePersonalReliefMarks._put
    with fitz.open() as doc:
        for kind, *_ in CASES:
            page = doc.new_page(width=595.28, height=841.89)
            put(page, 50, 25, "令和８年分 給与所得の源泉徴収票", 11)
            fields = (("G04", "1440000"), ("G05", "700000"), ("G06", "1040000"),
                      ("G08", "0"), ("G26", "0"), ("G46", "1040000"))
            if kind == "comma":
                fields = tuple(zip((k for k, _ in fields),
                               ("3200000","2160000","1350000","41,300","310000","1040000")))
            for i, (key, value) in enumerate(fields):
                y = 50 + i * 25
                put(page, 50, y, key, 11, "helv")
                if key != "G08":
                    put(page, 110, y, value, 11, "helv")
                    continue
                if kind == "missing":
                    continue
                if kind == "borrowed-E":
                    put(page, 91, y, "E02", 11, "helv")
                    put(page, 134, y, "0", 11, "helv")
                    continue
                put(page, 110, y, "0?" if kind == "fused-damage" else value, 11, "helv")
                if kind == "suffix-question":
                    put(page, 134, y, "?", 11, "helv")
                if kind == "prefix-minus":
                    put(page, 91, y, "-", 11, "helv")
                if kind in ("unit", "unit-plus-garbage"):
                    put(page, 134, y, "円", 11)
                if kind == "unit-plus-garbage":
                    put(page, 158, y, "?", 11, "helv")
                if kind == "duplicate-equal":
                    put(page, 230, y, "G08", 11, "helv")
                    put(page, 285, y, "0", 11, "helv")
                if kind == "duplicate-fused":
                    put(page, 230, y, "G08?", 11, "helv")
                if kind.startswith("duplicate-letter-"):
                    put(page, 230, y, "G08" + kind[-1], 11, "helv")
                    put(page, 285, y, "9900", 11, "helv")
                if kind == "unrelated-long-name":
                    put(page, 230, y, "G08NAME", 11, "helv")
                    put(page, 285, y, "9900", 11, "helv")
                if kind == "next-field":
                    put(page, 134, y, "G35", 11, "helv")
                    put(page, 180, y, "0", 11, "helv")
        doc.save(str(path), garbage=4, deflate=True)


@unittest.skipIf(fitz is None, "requires actual PDFium and independent PyMuPDF fixture writer")
class G08NativeCompleteAmount(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.path = Path(cls.tmp.name) / "fabricated.pdf"
        write_slips(cls.path)

    def test_page_scoped_source_amount_and_reference(self):
        for idx, (case, tax, limit, warned) in enumerate(CASES, 1):
            with self.subTest(case=case):
                report = extract(self.path, page_number=idx)
                self.assertEqual(report["format"], "PDF_PAGE_SELECTED")
                self.assertEqual(report["fields"].get("income_tax_withheld"), tax)
                self.assertEqual(FLAG in report["warnings"], warned)
                ref = make_automatic_reference(report, 2026)
                self.assertEqual(ref["status"], "HOLD" if limit is None else "AUTO_REFERENCE")
                self.assertEqual(ref.get("limit"), limit)

    def test_batch_preserves_other_taxpayers_and_order(self):
        rows = all_page_rows(self.path, target_year=2026)
        self.assertEqual(len(rows), len(CASES))
        for idx, ((case, _, limit, _), row) in enumerate(zip(CASES, rows), 1):
            with self.subTest(case=case):
                self.assertEqual(row["PAGE"], idx)
                self.assertEqual(row["STATUS"], "HOLD" if limit is None else "PROVISIONAL")
                self.assertEqual(row["REFERENCE_LIMIT"], "" if limit is None else limit)
                self.assertNotEqual(row["REASON"], "PAGE_READ_ERROR")


if __name__ == "__main__":
    unittest.main()
