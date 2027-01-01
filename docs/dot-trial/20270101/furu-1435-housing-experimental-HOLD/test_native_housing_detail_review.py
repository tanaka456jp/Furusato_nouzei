"""Real synthetic PDF/TSV, not customer data or Windows/Excel proof."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from batch_manual_edit import INPUT_COLUMNS, recalculate_file
from bulk_salary_only import REPORT_COLUMNS, all_page_rows, write_batch_bridge
from withholding_reader import extract

try:
    import fitz
    import pypdfium2  # noqa: F401
except ImportError:
    fitz = None


def write_edit(path, rows):
    with path.open("x", encoding="ascii", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=INPUT_COLUMNS,
                                delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows([{k: row[k] for k in INPUT_COLUMNS} for row in rows])


def read_bridge(path):
    with path.open(encoding="ascii", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


# Rows use a fictional R8 salary and mortgage; these are existing model
# reference inputs, not newly asserted tax rules.
def build_pdf(path, cases):
    font = fitz.Font("cjk").buffer
    with fitz.open() as doc:
        for tag, label, tokens, omitted_possible in cases:
            p = doc.new_page(width=595.28, height=841.89)
            p.insert_font(fontname="FixtureCJK", fontbuffer=font)
            p.insert_text((50, 25), "令和８年分 給与所得の源泉徴収票",
                          fontname="FixtureCJK", fontsize=11)
            rows = (
                ("G04", "7000000"), ("G05", "5200000"), ("G06", "1670000"),
                ("G08", "182200" if omitted_possible else "0"),
                ("G26", "1000000"), ("G46", "670000"),
                ("G29", "100000" if omitted_possible else "278500"),
                ("G35", "1"), ("G36", "300000"),
            )
            for i, (code, value) in enumerate(rows):
                y = 50 + i * 25
                if code == tag:
                    if label:
                        p.insert_text((50, y), label, fontsize=11)
                    for x, token in tokens:
                        p.insert_text((x, y), token, fontsize=11,
                                      fontname="helv" if token.isascii() else "FixtureCJK")
                else:
                    p.insert_text((50, y), code, fontsize=11)
                    p.insert_text((110, y), value, fontsize=11)
            p.insert_text((50, 280), "1回目 N01 令和6年1月1日",
                          fontname="FixtureCJK", fontsize=11)
        doc.save(path)


def cases_for_test():
    good = [(None, None, [], False)]
    invalid = []
    prior_hold = []
    for tag, value, unit in (("G35", "1", "回"), ("G36", "300000", "円")):
        good.extend((tag, tag, t, False) for t in (
            [(110, value)], [(110, value), (180, unit)],
            [(110, "".join(chr(ord(c) + 0xFEE0) for c in value))]))
        invalid.extend((tag, tag, t, False) for t in (
            [(110, "-"), (125, value)], [(110, "+"), (125, value)],
            [(110, "?"), (125, value)], [(110, value), (180, "?")],
            [(110, value), (180, "-")], [(110, value), (180, value)]))
        invalid.append((tag, tag + "AB", [(110, value)], False))
        if tag == "G35":
            invalid.extend(((tag, tag, [(110, "0,001")], False),
                            (tag, tag, [(110, value), (180, "人")], False)))
            prior_hold.extend(((tag, tag, [], False), (tag, None, [], False)))
        else:
            good.extend(((tag, tag, [(110, "300,000")], False),
                         (tag, tag, [], True), (tag, tag, [(110, "円")], True),
                         (tag, None, [], True)))
            prior_hold.extend(((tag, tag, [], False), (tag, None, [], False)))
    # Interleave healthy sibling at each boundary, rather than testing
    # malformed rows only.
    return good[:1] + invalid + good[1:] + prior_hold, len(invalid), len(good), len(prior_hold)


@unittest.skipIf(fitz is None, "PDF test dependencies unavailable")
class NativeHousingDetailReviewTests(unittest.TestCase):
    def test_multiple_pdf_rows_preserve_only_coherent_housing_values(self):
        cases, bad_count, good_count, _ = cases_for_test()
        with TemporaryDirectory(prefix="synthetic_housing_detail_") as folder:
            folder = Path(folder)
            path = folder / "doc.pdf"
            build_pdf(path, cases)
            imported = all_page_rows(path, 2026)
            source_wire = folder / "import.tsv"
            write_batch_bridge(imported, source_wire)
            first = read_bridge(source_wire)
            self.assertEqual(len(first), len(cases))
            for i, (case, row) in enumerate(zip(cases, first), 1):
                tag = case[0]
                self.assertEqual(row["PAGE"], str(i))
                bad = 2 <= i <= bad_count + 1
                prior = i > bad_count + good_count
                if bad:
                    field = "mortgage_claim_count" if tag == "G35" else "mortgage_possible_credit"
                    observed = extract(path, page_number=i)
                    self.assertNotIn(field, observed["fields"], (case, observed))
                    self.assertIn("AMBIGUOUS_" + field, observed["warnings"], (case, observed))
                    self.assertIn(("AMBIGUOUS_" + field).upper(), row["EDIT_WARNINGS"])
                if bad or prior:
                    self.assertEqual((row["STATUS"], row["REFERENCE_LIMIT"]), ("HOLD", ""), case)
                    self.assertTrue(all(row[k] == "" for k in
                                        ("FILING_LIMIT", "FILING_TRIAL_DONATION",
                                         "FILING_TRIAL_BURDEN", *REPORT_COLUMNS)), case)
                else:
                    self.assertEqual(row["STATUS"], "PROVISIONAL", case)
                    self.assertGreater(int(row["REFERENCE_LIMIT"]), 0)
                    if not case[3]:
                        self.assertEqual(row["REFERENCE_LIMIT"], "109000")
            for round_index in range(2):
                wire = folder / f"edit-{round_index}.tsv"
                result = folder / f"result-{round_index}.tsv"
                write_edit(wire, first)
                before = wire.read_bytes()
                self.assertEqual(recalculate_file(wire, result), len(first))
                self.assertEqual(wire.read_bytes(), before)
                first = read_bridge(result)
                for i, row in enumerate(first, 1):
                    bad = 2 <= i <= bad_count + 1
                    prior = i > bad_count + good_count
                    if bad or prior:
                        self.assertEqual((row["STATUS"], row["REFERENCE_LIMIT"]), ("HOLD", ""), cases[i-1])
                        self.assertTrue(all(row[k] == "" for k in
                                            ("FILING_LIMIT", "FILING_TRIAL_DONATION",
                                             "FILING_TRIAL_BURDEN", *REPORT_COLUMNS)))
                    else:
                        self.assertEqual(row["STATUS"], "PROVISIONAL", cases[i-1])
                        self.assertGreater(int(row["REFERENCE_LIMIT"]), 0)
                        if not cases[i-1][3]:
                            self.assertEqual(row["REFERENCE_LIMIT"], "109000")


if __name__ == "__main__":
    unittest.main()
