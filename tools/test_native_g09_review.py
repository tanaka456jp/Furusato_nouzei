"""Unknown printed spouse-eligibility ink must not silently become absent."""
from pathlib import Path
import tempfile
import unittest

from withholding_reader import extract
from automatic_slip_reference import make_automatic_reference

FIELD = "spouse_eligibility_flag"
WARNING = "INVALID_" + FIELD

class NativeG09Review(unittest.TestCase):
    def test_native_flag_review_only(self):
        import fitz
        cases=[(None,None),(None,"G10"),("0",None),("1",None),("０",None),("１",None),
               ("A",None),("?",None),("○",None),("2",None),("0 A",None),("A 0",None),
               ("0 1",None),(None,"G10-same"),("0","G10-same")]
        with tempfile.TemporaryDirectory() as td, fitz.open() as doc:
            path=Path(td)/"g09.pdf"
            for value, neighbor in cases:
                page=doc.new_page(width=595,height=842)
                page.insert_font(fontname="CJK",fontbuffer=fitz.Font("cjk").buffer)
                def put(x,y,s,f="helv"): page.insert_text((x,y),s,fontname=f,fontsize=11)
                put(50,25,"令和８年分 給与所得の源泉徴収票","CJK")
                for i,(c,v) in enumerate((("G04",3600000),("G05",2440000),("G06",1390000),
                                         ("G08",53600),("G26",350000),("G46",1040000))):
                    put(50,50+25*i,c);put(115,50+25*i,str(v))
                put(50,225,"G09")
                if value: put(115,225,value,"CJK" if value in ("０","１","○") else "helv")
                if neighbor == "G10-same":
                    put(185,225,"G10");put(240,225,"0")
                elif neighbor:
                    put(110,250,neighbor);put(170,250,"0")
            doc.save(path,garbage=4,deflate=True)
            for i,(value,neighbor) in enumerate(cases,1):
                with self.subTest(value=value,neighbor=neighbor):
                    ex=extract(path,page_number=i)
                    if 6 < i <= 13:
                        self.assertIn(WARNING,ex["warnings"])
                        self.assertNotIn(FIELD,ex["fields"])
                        self.assertEqual(make_automatic_reference(ex,2026)["status"],"HOLD")
                    else:
                        self.assertNotIn(WARNING,ex["warnings"])
                        self.assertEqual(ex["fields"].get(FIELD), int(value) if value else None)
if __name__=="__main__":
    unittest.main()
