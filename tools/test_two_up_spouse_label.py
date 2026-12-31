"""G43 printed spouse income is a per-person veto, never a source of data."""
from pathlib import Path
import tempfile
import unittest

from withholding_reader import extract

FIELD = "spouse_income_reference"
LABEL = "配偶者の合計所得："
C, I = "CONFLICT_" + FIELD, "INVALID_LABELLED_" + FIELD


def make(path, people):
    import fitz
    font = fitz.Font("cjk").buffer
    with fitz.open() as doc:
        for i in range(0, len(people), 2):
            pg = doc.new_page(width=841.89, height=595.28)
            pg.insert_font(fontname="FixtureCJK", fontbuffer=font)
            for j, (coded, note) in enumerate(people[i:i+2]):
                off = 418.1*j
                def put(x,y,s,size=7,font="FixtureCJK"):
                    pg.insert_text((x+off,y),s,fontsize=size,fontname=font)
                put(103.5,23,"令和８年分",13);put(192.2,23,"給与所得の源泉徴収票",13)
                put(106,98,"支払金額");put(180,96,"給与所得控除後の金額",5)
                put(257,98,"所得控除の額の合計額",6);put(338.7,100,"源泉徴収税額")
                put(118.4,178.7,"社会保険料等の金額");put(268,322,"基礎控除の額",3.8)
                put(63,259.5,"新生命保険料",4);put(135,259.5,"旧生命保険料",4)
                put(71,53,"東京都千代田区",9)
                put(260,89,"架空"+("甲乙丙丁戊己庚辛壬癸"[i+j]),11)
                for x,v in zip((125,198,270,355),("3200000","2160000","1350000","41300")):
                    put(x,121,v,11,"helv")
                put(151,200,"310000",9,"helv");put(299,328,"1040000",9,"helv")
                put(372,328,"0",9,"helv")
                if coded is not None: put(225,328,str(coded),8,"helv")
                if note is not None: put(365 if note=="cross" else 50,240,LABEL+("237500" if note=="cross" else note),8)
        doc.save(path,garbage=4,deflate=True)


class TwoUpG43(unittest.TestCase):
    def test_person_specific_veto_two_up_plus_last(self):
        # Entries without a warning must retain exactly their original
        # fields and warnings, regardless of what is printed next door.
        cases=[(123450,"123451",C),(234500,"234500",None),
               (None,None,None),(None,"456700",C),
               (123450,"12,3",I),(None,"0",None),
               (None,"cross",I),(None,"",None),
               (67000,"68000",C)]
        with tempfile.TemporaryDirectory() as tmp:
            base, candidate = [Path(tmp)/x for x in ("control.pdf","observed.pdf")]
            make(base,[(code,None) for code,_,_ in cases])
            make(candidate,[(code,note) for code,note,_ in cases])
            for idx,(code,_,warning) in enumerate(cases,1):
                with self.subTest(slot=idx):
                    control=extract(base,page_number=idx)
                    actual=extract(candidate,page_number=idx)
                    self.assertEqual(control["fields"].get(FIELD),code)
                    expected=dict(control["fields"])
                    if warning:
                        expected.pop(FIELD,None);self.assertIn(warning,actual["warnings"])
                    self.assertEqual(actual["fields"],expected)
                    self.assertEqual([w for w in actual["warnings"] if w != warning], control["warnings"])
if __name__=="__main__":
    unittest.main()
