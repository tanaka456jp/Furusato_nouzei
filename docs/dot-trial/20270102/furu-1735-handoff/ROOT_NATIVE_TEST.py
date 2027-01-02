"""Synthetic single-slip recipient geometry; never real taxpayer names or values."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import unittest
from recipient_name import from_e03, validate_name, decode
from withholding_reader import extract
from bulk_salary_only import all_page_rows

class RecipientSingleGeometry(unittest.TestCase):
    def test_exact_raw_geometry_and_whitespace(self):
        heading=(50,82,106,91.6,"支払を受ける者")
        label=(50,112,66,121.6,"氏名")
        mark=(77,113,90,122,"E03")
        name=(110,110,140,122,"合成甲")
        normal=[heading,label,mark,name]
        self.assertEqual(from_e03(normal),"合成甲")
        self.assertEqual(from_e03([heading,label,mark,(110,110,130,122,"合成"),
                                  (150,110,165,122,"甲")]),"合成 甲")
        for extra in ((350,82,406,91.6,"支払を受ける者"),
                      (18,112,34,121.6,"氏名"),
                      (310,110,341,122,"架空乙"),
                      (88,112,101,122,"別人"),
                      (125,110,155,122,"架空乙"),
                      (113,117,137,131.4,"別人")):
            with self.subTest(extra=extra[4]):
                self.assertIsNone(from_e03([*normal,extra]))
        self.assertEqual(from_e03([*normal,(330,110,360,122,"支払者")]),"合成甲")
        for ch in ("\t","\r","\n","\u00a0","\u2003","\u202f"):
            for value in (ch+"合成甲","合成甲"+ch,"合成"+ch+"甲"):
                self.assertIsNone(validate_name(value))
        for value in (" 合成甲 ","\u3000合成甲\u3000","合成　甲"):
            self.assertIn(validate_name(value),("合成甲","合成 甲"))

    def test_physical_single_slips_and_batch_read(self):
        try:
            import fitz
            import pypdfium2
        except ImportError as exc:
            self.skipTest("Independent PDF writer or PDFium unavailable")
        cases=("normal","split","right_neighbor","other_row_label","duplicate_heading",
               "duplicate_label","cross_right","cross_left","off_row","no_label","no_heading","far_other")
        normal={"normal":"合成甲","split":"合成 甲","right_neighbor":"合成甲",
                "other_row_label":"合成甲","far_other":"合成甲"}
        with TemporaryDirectory(prefix="synthetic-recipient-") as folder:
            path=Path(folder)/"fiction.pdf";doc=fitz.open()
            for case in cases:
                page=doc.new_page(width=595,height=842)
                def put(x,y,val,size=10,font="japan"):
                    page.insert_text((x,y),val,fontsize=size,fontname=font)
                put(55,60,"令和8年分",12);put(245,62,"給与所得の源泉徴収票",11)
                if case!="no_heading":put(50,90,"支払を受ける者",8)
                if case=="duplicate_heading":put(350,90,"支払を受ける者",8)
                if case!="no_label":put(50,120,"氏名",8)
                if case=="duplicate_label":put(18,120,"氏名",8)
                put(77,120,"E03",7,"helv")
                if case=="split":put(110,120,"合成",10);put(152,120,"甲",10)
                else:put(155 if case=="cross_left" else 110,120,"合成甲",10)
                if case=="cross_right":put(310,120,"架空乙",12)
                if case=="cross_left":put(89,120,"別人",12)
                if case=="off_row":put(113,129,"別人",12)
                if case=="right_neighbor":put(330,120,"支払者",8)
                if case=="other_row_label":put(50,235,"氏名",8)
                if case=="far_other":put(110,280,"別人",10)
                for i,(tag,amount) in enumerate((("G04",3200000),("G05",2160000),("G06",1350000),
                                                 ("G08",41300),("G26",310000),("G46",1040000))):
                    put(50,150+i*25,tag,8,"helv");put(110,150+i*25,str(amount),12,"helv")
            doc.save(path);doc.close()
            before=hashlib.sha256(path.read_bytes()).digest()
            for i,case in enumerate(cases,1):
                with self.subTest(case=case):
                    opt=extract(path,page_number=i,include_recipient_name=True)
                    plain=extract(path,page_number=i)
                    self.assertEqual(decode(opt.get("recipient_name_hex","")),normal.get(case))
                    self.assertNotIn("recipient_name_hex",plain)
                    self.assertEqual(opt["fields"],plain["fields"])
                    self.assertEqual(opt["fields"]["salary_gross"],3200000)
                    self.assertEqual(opt["status"],plain["status"])
            rows=all_page_rows(path,target_year=2026)
            self.assertEqual(len(rows),len(cases))
            self.assertEqual([decode(row["RECIPIENT_NAME_HEX"]) for row in rows],
                             [normal.get(case) for case in cases])
            self.assertEqual([row["SALARY_GROSS"] for row in rows],[3200000]*len(cases))
            self.assertEqual(hashlib.sha256(path.read_bytes()).digest(),before)

if __name__=="__main__":unittest.main()
