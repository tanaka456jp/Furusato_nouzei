"""Synthetic source PDF -> batch -> real no-edit TSV recalculation. No original slips."""
import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import test_native_unassigned_count as single
import test_two_up_g20_unassigned as two
from batch_manual_edit import INPUT_COLUMNS, recalculate_file
from bulk_salary_only import REPORT_COLUMNS, all_page_rows, native_hold_reason, write_batch_bridge

UNASSIGNED = "PDF_COUNT_BOX_REVIEW"
G20 = "PDF_G20_COUNT_REVIEW"


def roundtrip(folder, rows):
    wire, edits, output = (folder / n for n in ("import.tsv", "edit.tsv", "result.tsv"))
    write_batch_bridge(rows, wire)
    with wire.open(encoding="ascii", newline="") as f:
        imported = list(csv.DictReader(f, delimiter="\t"))
    with edits.open("w", encoding="ascii", newline="") as f:
        dst = csv.DictWriter(f, fieldnames=INPUT_COLUMNS, delimiter="\t", lineterminator="\n")
        dst.writeheader()
        for row in imported:
            dst.writerow({k: row[k] for k in INPUT_COLUMNS})
    recalculate_file(edits, output)
    with output.open(encoding="ascii", newline="") as f:
        return imported, list(csv.DictReader(f, delimiter="\t"))


class CountHoldGuidance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        single.setup()
        two.UnassignedPanelCount.setUpClass()

    def check_pdf(self, folder, records, expected):
        imported, edited = roundtrip(folder, records)
        for i, (before, after, value) in enumerate(zip(imported, edited, expected), 1):
            self.assertEqual((before["PAGE"], before["RECIPIENT_NAME_HEX"], before["EDIT_WARNINGS"]),
                             (after["PAGE"], after["RECIPIENT_NAME_HEX"], after["EDIT_WARNINGS"]))
            self.assertEqual(before["PAGE"], str(i))
            if value in (G20, UNASSIGNED):
                for row in before, after:
                    self.assertEqual((row["STATUS"], row["REASON"]), ("HOLD", value))
                    self.assertTrue(all(row[k] == "" for k in ("REFERENCE_LIMIT", "FILING_LIMIT",
                                      "FILING_TRIAL_DONATION", "FILING_TRIAL_BURDEN", *REPORT_COLUMNS)))
                    self.assertEqual(row["EDIT_UNDER16_COUNT"], "")
            else:
                for row in before, after:
                    self.assertEqual((row["STATUS"],row["REFERENCE_LIMIT"]), ("PROVISIONAL", str(value)))
        self.assertEqual((len(records),len(imported),len(edited)),(len(expected),)*3)

    def test_single_unassigned_is_not_attributed_to_child_and_zero_is_not_assumed(self):
        with TemporaryDirectory() as td, single.new_doc() as doc:
            folder = Path(td)
            for tokens in ([(50,225,"G20"),(110,225,"0")],[(110,225,"0")],
                           [(110,225,"1")], [(50,225,"G20"),(110,225,"0"),(420,790,"G20")],
                           [(50,225,"G20"),(110,225,"1")]):
                single.add_page(doc, tokens)
            pdf=folder / "synthetic.pdf"; doc.save(pdf)
            self.check_pdf(folder,all_page_rows(pdf,2026),[7000,UNASSIGNED,UNASSIGNED,G20,0])

    def test_landscape_multiple_people_and_missing_print(self):
        with TemporaryDirectory() as td:
            folder=Path(td); pdf=folder/"synthetic.pdf"
            two.UnassignedPanelCount().make(pdf,[((None,"1"),("16","1")), (("16","0"),(None,"0")),
                                                ((None,None),("16","01")), (("12",None),("16","1"))])
            rows=all_page_rows(pdf,2026)
            self.assertEqual(len({r["RECIPIENT_NAME_HEX"] for r in rows}),8)
            self.check_pdf(folder,rows,[G20,34000,34000,G20,34000,34000,G20,34000])

    def test_distinct_uncertainties_not_suppressed_or_exposed(self):
        for fmt in ("PDF_TEXT","PDF_PAGE_SELECTED"):
            for enum,code in (("INVALID_MULTIFORM_under16_count",G20),("UNSUPPORTED_G20_UNPARSED_COUNT",G20),
                               ("UNSUPPORTED_NATIVE_UNASSIGNED_COUNT",UNASSIGNED)):
                for flags,result in (([enum],code),([enum,enum],code),([enum,"UNKNOWN_X"],"PDF_MULTIPLE_SOURCE_REVIEW"),
                                     ([enum,"UNSUPPORTED_MULTIFORM_DEDUCTION_REVIEW"],"PDF_MULTIPLE_SOURCE_REVIEW")):
                    with self.subTest(fmt=fmt,enum=enum,flags=flags):
                        self.assertEqual(native_hold_reason({"format":fmt,"warnings":flags}),result)
                self.assertEqual(native_hold_reason({"format":"STRUCTURED_JSON","warnings":[enum]}),"AUTO_SOURCE_HOLD")
            self.assertEqual(native_hold_reason({"format":fmt,"warnings":["UNSUPPORTED_NATIVE_UNASSIGNED_COUNT",
                              "UNSUPPORTED_G20_UNPARSED_COUNT"]}),"PDF_MULTIPLE_SOURCE_REVIEW")

    def test_mismarked_reason_cannot_publish_reference_or_overwrite_previous_output(self):
        with TemporaryDirectory() as td:
            out=Path(td)/"result.tsv"; out.write_bytes(b"preexisting")
            for code in (G20,UNASSIGNED):
                with self.subTest(reason=code), self.assertRaisesRegex(ValueError,"COUNT_DIAGNOSTIC_REQUIRES_HOLD"):
                    write_batch_bridge([{"PAGE":1,"STATUS":"PROVISIONAL","REASON":code,"REFERENCE_LIMIT":7000}],out)
                self.assertEqual(out.read_bytes(),b"preexisting")

    def test_vba_display_and_hold_gate_static_not_excel(self):
        src=(Path(__file__).resolve().parents[1]/"vba"/"TaxLawUpdater.bas").read_text(encoding="utf-8-sig")
        wire=src.split("Private Function BatchWireReasonAllowed(",1)[1].split("End Function",1)[0]
        self.assertLess(wire.index('code = "PDF_COUNT_BOX_REVIEW" And status <> "HOLD"'),wire.index('If Not (code Like'))
        self.assertLess(wire.index('StrComp(status, "HOLD"'), wire.index('"PDF_G20_COUNT_REVIEW"'))
        labels=src.split("Private Function BatchReasonLabel(",1)[1].split("End Function",1)[0]
        for reason,words in ((G20,("16歳未満","空欄を0人と決めず","個別確認")),
                             (UNASSIGNED,("所属欄が不明","見出しと数字の位置","個別確認"))):
            label=labels.split('Case "'+reason+'"',1)[1].split("Case ",1)[0]
            for word in words: self.assertIn(word,label)
            if reason==UNASSIGNED: self.assertNotIn("16歳",label)

if __name__=="__main__": unittest.main()
