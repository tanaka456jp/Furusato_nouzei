"""Synthetic PDF -> batch -> no edit recalc, reason-only source-tax guidance."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from test_native_g08_complete_amount import write_slips
import test_two_up_source_tax_paint as two_fixture
from test_pdf_count_hold_guidance import roundtrip
from bulk_salary_only import all_page_rows, native_hold_reason, write_batch_bridge, REPORT_COLUMNS

CODE="PDF_SOURCE_TAX_REVIEW"

class SourceTaxGuidance(unittest.TestCase):
    def test_pdf_entry_and_editor(self):
        import fitz
        with TemporaryDirectory() as d:
            root=Path(d)
            allpages=root/"portrait_source.pdf"; write_slips(allpages)
            single=root/"portrait.pdf"
            with fitz.open(allpages) as src,fitz.open() as dest:
                dest.insert_pdf(src,from_page=0,to_page=1); dest.save(single)
            two=two_fixture.NativeG08Paint();two.setUpClass(); pair=root/"pair.pdf"
            two.write(pair,1,"invisible",zero=True)
            for n, pdf in enumerate((single,pair)):
                folder=root/str(n);folder.mkdir()
                rows=all_page_rows(pdf,2026)
                self.assertEqual(len(rows),2)
                self.assertEqual(rows[0]["STATUS"],"PROVISIONAL")
                self.assertEqual(rows[1]["REASON"],CODE)
                before,after=roundtrip(folder,rows)
                for records in before,after:
                    self.assertEqual(records[0]["STATUS"],"PROVISIONAL")
                    self.assertEqual(records[0]["REFERENCE_LIMIT"],str(rows[0]["REFERENCE_LIMIT"]))
                    hold=records[1]
                    self.assertEqual((hold["STATUS"],hold["REASON"]),("HOLD",CODE))
                    self.assertTrue(all(hold[k]=="" for k in ("SOURCE_TAX","REFERENCE_LIMIT","FILING_LIMIT",*REPORT_COLUMNS)))
    def test_precise_enum_and_hold_only(self):
        for enum in ("UNSUPPORTED_G08_UNPARSED_AMOUNT","INVALID_MULTIFORM_income_tax_withheld"):
            self.assertEqual(native_hold_reason({"format":"PDF_TEXT","warnings":[enum]}),CODE)
            self.assertEqual(native_hold_reason({"format":"PDF_TEXT","warnings":[enum,"UNKNOWN_X"]}),"PDF_MULTIPLE_SOURCE_REVIEW")
            self.assertEqual(native_hold_reason({"format":"STRUCTURED_JSON","warnings":[enum]}),"AUTO_SOURCE_HOLD")
        companion="UNSUPPORTED_MULTIFORM_SOURCE_TAX_REVIEW"
        self.assertEqual(native_hold_reason({"format":"PDF_TEXT","warnings":[companion]}),"AUTO_SOURCE_HOLD")
        self.assertEqual(native_hold_reason({"format":"PDF_TEXT","warnings":[companion,"INVALID_MULTIFORM_income_tax_withheld"]}),CODE)
        self.assertEqual(native_hold_reason({"format":"PDF_TEXT","warnings":[companion,"INVALID_MULTIFORM_income_tax_withheld","UNKNOWN_X"]}),"PDF_MULTIPLE_SOURCE_REVIEW")
        with TemporaryDirectory() as d:
            old=Path(d)/"result.tsv";old.write_bytes(b"existing")
            with self.assertRaisesRegex(ValueError,"SOURCE_TAX_DIAGNOSTIC_REQUIRES_HOLD"):
                write_batch_bridge([{"PAGE":1,"STATUS":"PROVISIONAL","REASON":CODE,"REFERENCE_LIMIT":7000}],old)
            self.assertEqual(old.read_bytes(),b"existing")
    def test_vba_gate_static(self):
        p=Path(__file__).resolve().parents[1]/"vba/TaxLawUpdater.bas"
        src=p.read_text(encoding="utf-8-sig")
        gate=src.split("Private Function BatchWireReasonAllowed(",1)[1].split("End Function",1)[0]
        self.assertLess(gate.index('code = "PDF_SOURCE_TAX_REVIEW" And status <> "HOLD"'),gate.index("If Not (code Like"))
        label=src.split('Case "PDF_SOURCE_TAX_REVIEW"',1)[1].split("Case ",1)[0]
        for text in ("源泉徴収税額欄","0円","個別確認"):self.assertIn(text,label)

if __name__=="__main__":unittest.main()
