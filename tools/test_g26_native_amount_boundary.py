"""Synthetic, native PDF text only; not Reader EXE or Excel acceptance."""
import tempfile
import unittest
from pathlib import Path
from withholding_reader import extract,write_bridge

class NativeG26(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import fitz
            import pypdfium2
        except ImportError as exc:
            raise unittest.SkipTest("PDF runtime or fixture writer omitted") from exc
        cls.fixture_writer=fitz

    def read(self, tail, add_neighbor=False, labels=()):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/"fixture.pdf"
            with self.fixture_writer.open() as pdf:
                page=pdf.new_page()
                page.insert_text((35,30),"G04 5,000,000")
                page.insert_text((35,55),"G08 120,000")
                page.insert_text((35,80),"G26")
                for x,token in tail:
                    page.insert_text((x,80),token)
                if add_neighbor:
                    page.insert_text((100,80),"G27")
                    page.insert_text((139,80),"OOPS-neighbor")
                page.insert_text((30,16),"令和 7 年分",fontname="japan")
                for n,label in enumerate(labels):
                    page.insert_text((35,155+n*20),"社会保険料等の金額: "+label,fontname="japan")
                page.insert_text((38,130),"ANONYMOUS SYNTHETIC FIXTURE NATIVE TEXT LAYER")
                pdf.save(source)
            r=extract(source)
            self.assertEqual(r["format"],"PDF_TEXT")
            path=Path(tmp)/"receipt.tsv"
            write_bridge(r,path)
            return r,path.read_text()

    def test_malformed_ink_is_not_a_provisional_zero(self):
        for amount in ("1,2X3","12,34","---"):
            with self.subTest(amount=amount):
                r,bridge=self.read([(94,amount)])
                self.assertNotIn("social_insurance",r["fields"])
                self.assertNotIn("social_insurance\t",bridge)
                self.assertIn("UNSUPPORTED_G26_UNPARSED_AMOUNT",r["warnings"])
                self.assertEqual(r["status"],"REQUIRES_REVIEW")

    def test_numeric_fragment_next_to_unreadable_fragment_is_not_a_digit_value(self):
        r,bridge=self.read([(94,"150"),(127,",O00")])
        self.assertNotIn("social_insurance",r["fields"])
        self.assertNotIn("social_insurance\t",bridge)
        self.assertIn("UNSUPPORTED_G26_UNPARSED_AMOUNT",r["warnings"])

    def test_blank_or_neighboring_text_never_confirms_zero(self):
        for neighbor in (False,True):
            with self.subTest(neighbor=neighbor):
                r,_=self.read([],add_neighbor=neighbor)
                self.assertEqual(r["fields"]["social_insurance"],0)
                self.assertIn("BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW",r["warnings"])

    def test_clean_zero_and_amount_preserve_extracted_value(self):
        for amount,value in (("0",0),("150,000",150000)):
            with self.subTest(amount=amount):
                r,_=self.read([(94,amount)])
                self.assertEqual(r["fields"]["social_insurance"],value)
                self.assertNotIn("UNSUPPORTED_G26_UNPARSED_AMOUNT",r["warnings"])
                self.assertNotIn("BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW",r["warnings"])

    def test_conflicting_native_label_never_reaches_bridge(self):
        r,bridge=self.read([(94,"150,000")],labels=("250,000",))
        self.assertNotIn("social_insurance",r["fields"])
        self.assertNotIn("social_insurance\t",bridge)
        self.assertIn("CONFLICT_social_insurance",r["warnings"])
        self.assertEqual(r["status"],"REQUIRES_REVIEW")

    def test_invalid_label_is_not_silently_ignored_when_g26_is_read(self):
        r,_=self.read([(94,"150,000")],labels=("150,O00",))
        self.assertNotIn("social_insurance",r["fields"])
        self.assertIn("INVALID_LABELLED_social_insurance",r["warnings"])

    def test_text_amount_cannot_turn_blank_geometry_into_provisional_zero(self):
        r,_=self.read([],labels=("250,000",))
        self.assertNotIn("social_insurance",r["fields"])
        self.assertIn("CONFLICT_social_insurance",r["warnings"])
        self.assertNotIn("BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW",r["warnings"])

    def test_agreeing_native_label_preserves_coordinate_candidate(self):
        r,_=self.read([(94,"150,000")],labels=("150,000",))
        self.assertEqual(r["fields"]["social_insurance"],150000)
        self.assertNotIn("CONFLICT_social_insurance",r["warnings"])
        self.assertEqual(r["status"],"READY_FOR_EXCEL_CROSSCHECK")

    def test_conflicting_duplicate_labels_cannot_reinstate_first_value(self):
        r,bridge=self.read([(94,"150,000")],labels=("150,000","250,000"))
        self.assertNotIn("social_insurance",r["fields"])
        self.assertNotIn("social_insurance\t",bridge)
        self.assertIn("CONFLICT_social_insurance",r["warnings"])

if __name__=="__main__":
    unittest.main()
