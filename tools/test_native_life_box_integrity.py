"""Single native, synthetic money boxes only: compare parsed fields and batch status."""
from unittest import TestCase
import test_native_personal_relief as fixture
from withholding_reader import extract
from bulk_salary_only import all_page_rows

FIELDS = {"G27":"life_deduction_reference", "G30":"life_new", "G31":"life_old",
          "G32":"medical_care", "G33":"annuity_new", "G34":"annuity_old"}


class NativeLifeBoxIntegrity(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = fixture.NativePersonalReliefMarks()
        cls.f.setUpClass()

    def read(self, tag, pieces, extra=()):
        with self.f.fitz.open() as doc:
            page = doc.new_page(width=595, height=842)
            self.f._single(page)
            for x, y, text in [(50, 210, tag)] + [(x, 210, t) for x, t in pieces] + list(extra):
                self.f._put(page, x, y, text, 10, "helv" if text.isascii() else "japan")
            with self.f._contents(doc) as path:
                return extract(path), all_page_rows(path, target_year=2026)[0]

    def test_unreadable_and_fragmented_not_promoted(self):
        for tag, field in FIELDS.items():
            for pieces in (((110,"BAD"),), ((110,"-"),(131,"12345")), ((105,"12345"),(147,"?")),
                           ((105,"12345"),(148,"7")), ((105,"12,34"),), ((110,"?"),)):
                with self.subTest(tag=tag,pieces=pieces):
                    report,row = self.read(tag,pieces)
                    self.assertNotIn(field,report["fields"])
                    self.assertIn("UNSUPPORTED_"+tag+"_UNPARSED_AMOUNT",report["warnings"])
                    self.assertEqual(report["status"],"REQUIRES_REVIEW")
                    self.assertEqual((row["STATUS"],row["REFERENCE_LIMIT"]),("HOLD",""))

    def test_preserves_valid_and_blank(self):
        for tag,field in FIELDS.items():
            for pieces,expected in (((),None),(((110,"円"),),None),(((110,"12,345"),),12345),
                                    (((110,"0"),),0),(((105,"12345"),(151,"円")),12345)):
                with self.subTest(tag=tag,pieces=pieces):
                    report,row=self.read(tag,pieces)
                    self.assertEqual(report["fields"].get(field),expected)
                    self.assertFalse(any("UNPARSED_AMOUNT" in w for w in report["warnings"]))
                    self.assertEqual(report["status"],"READY_FOR_EXCEL_CROSSCHECK")
                    if expected is None:
                        self.assertEqual((row["STATUS"],row["REFERENCE_LIMIT"]),("PROVISIONAL",34000))

    def test_cells_do_not_borrow(self):
        for tag,field in FIELDS.items():
            for adjacent in ("E03","N01","L03"):
                with self.subTest(tag=tag,adjacent=adjacent):
                    report,row=self.read(tag,[(100,adjacent),(150,"15000")])
                    self.assertNotIn(field,report["fields"])
                    self.assertIn("UNSUPPORTED_"+tag+"_UNPARSED_AMOUNT",report["warnings"])
                    self.assertEqual((row["STATUS"],row["REFERENCE_LIMIT"]),("HOLD",""))

    def test_identity_ambiguity_and_siblings(self):
        for tag,field in FIELDS.items():
            for malformed in (tag+"?",tag+"-0"):
                with self.subTest(malformed=malformed):
                    r,_=self.read(malformed,[(110,"0")])
                    self.assertNotIn(field,r["fields"])
                    self.assertIn("UNSUPPORTED_"+tag+"_UNPARSED_AMOUNT",r["warnings"])
            with self.subTest(tag=tag):
                r,_=self.read(tag,[(110,"121")],[(50,250,tag),(110,250,"121")])
                self.assertNotIn(field,r["fields"])
                self.assertIn("UNSUPPORTED_"+tag+"_UNPARSED_AMOUNT",r["warnings"])
        r,_=self.read("G30",[(110,"0"),(159,"G31"),(198,"10000")])
        self.assertEqual((r["fields"].get("life_new"),r["fields"].get("life_old")),(0,10000))
        r,_=self.read("G30",[(110,"BAD"),(159,"G31"),(198,"10000")])
        self.assertNotIn("life_new",r["fields"]); self.assertEqual(r["fields"].get("life_old"),10000)

    def test_damaged_alpha_suffix_is_not_blank_or_a_new_field(self):
        for tag,field in FIELDS.items():
            for suffix in ("AB", "ab", "Ax", "09"):
                with self.subTest(tag=tag,suffix=suffix):
                    r,row=self.read(tag+suffix,[(110,"99")])
                    self.assertNotIn(field,r["fields"])
                    self.assertIn("UNSUPPORTED_"+tag+"_UNPARSED_AMOUNT",r["warnings"])
                    self.assertEqual((row["STATUS"],row["REFERENCE_LIMIT"]),("HOLD",""))
            with self.subTest(tag=tag,unrelated=True):
                r,_=self.read(tag,[(110,"0")],[(50,250,tag+"Alphabet"),(110,250,"99")])
                self.assertEqual(r["fields"].get(field),0)
                self.assertNotIn("UNSUPPORTED_"+tag+"_UNPARSED_AMOUNT",r["warnings"])
