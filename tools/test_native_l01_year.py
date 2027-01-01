"""Synthetic native one-person withholding PDF source-year scope checks."""
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import fitz
from withholding_reader import extract, pdf_content, write_bridge
from bulk_salary_only import all_page_rows

# Every amount is invented. No source data.
AMOUNTS = (
    ("G04", 3200000), ("G05",2160000), ("G06",1350000),
    ("G08",41300), ("G26",310000), ("G46",1040000),
)
def make_pdf(path,case,year="8",note=True,labelled=False):
    with fitz.open() as doc:
        page=doc.new_page(width=595,height=842)
        def put(x,y,s,size=12):
            page.insert_text((x,y),s,fontsize=size,
                             fontname="japan" if any(ord(c)>127 for c in s) else "helv")
        if case=="no_l01":
            put(55,60,"令和"+year+"年分")
        else:
            put(77,58,"L01",7)
            if case in {"fused","fused_title","padded"}:
                put(93,60,"令和"+("0"+year if case=="padded" else year)+"年分"+("給与所得の源泉徴収票" if case=="fused_title" else ""))
            else:
                put(93,60,"令和")
                if case in {"normal","scrambled","fullwidth","junk","double","double_same","conflicting","overlap"}:
                    val="7" if case=="conflicting" else year.translate(str.maketrans("78","７８")) if case=="fullwidth" else year
                    put(141,50 if case=="scrambled" else 60,val)
                if case=="junk":
                    put(124,60,"X",8)
                if case in {"double","double_same"}:
                    put(157,60,"7" if case=="double" else year,7)
                if case=="overlap":
                    put(144,60,"X",7)
                if case=="garbled":
                    put(141,60,"X")
                put(169,60,"年分")
        if case!="fused_title":
            put(245,62,"給与所得の源泉徴収票",11)
        put(50,90,"支払を受ける者",8)
        put(50,120,"氏名",8)
        put(77,120,"E03",7)
        put(110,120,"合成名",10)
        labels=("支払金額","給与所得控除後の金額","所得控除の額の合計額","源泉徴収税額","社会保険料等の金額","基礎控除の額")
        for i,(key,value) in enumerate(AMOUNTS):
            if labelled:
                put(50,150+i*25,labels[i]+":"+str(value),10)
            else:
                put(50,150+i*25,key,8)
                put(110,150+i*25,str(value),12)
        if note:
            put(50,520,"参考資料：令和"+year+"年分")
        put(50,550,"SYNTHETIC WITHHOLDING FIXTURE - NO PERSONAL DATA",10)
        doc.save(path)
def result(case,year="8",note=True,labelled=False):
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/"anonymous.pdf"
        make_pdf(path,case,year,note,labelled)
        report=extract(path)
        text,words,mode,*_=pdf_content(path,None)
        bridge=Path(tmp)/"bridge.tsv"
        write_bridge(report,bridge)
        row=all_page_rows(path,target_year=2026)[0]
        return dict(year=report["year"],status=report["status"],
                    bulk_status=row["STATUS"],bulk_reason=row.get("REASON"),bulk_limit=row.get("REFERENCE_LIMIT"),
                    original_year=row.get("EDIT_SOURCE_YEAR"), bridge_year=next(l for l in bridge.read_text("ascii").splitlines() if l.startswith("YEAR	")),
                    warnings=report["warnings"],mode=mode,fields=report["fields"],
                    header=[w for w in words if w[1]<100], source_text=text[:50])
def show():
    for case in ("no_l01","fused","fused_title","padded","normal","scrambled","fullwidth","blank","garbled","junk","double","double_same","overlap","conflicting"):
        print(case,json.dumps(result(case),ensure_ascii=False))
    print("labelled_blank",json.dumps(result("blank",labelled=True),ensure_ascii=False))
    print("labelled_valid",json.dumps(result("normal",labelled=True),ensure_ascii=False))
    print("no_note",json.dumps(result("scrambled",note=False),ensure_ascii=False))
class NativeL01SourceYear(unittest.TestCase):
    def test_original_header_not_reference_note(self):
        for case in ("blank","garbled","junk","double","double_same","overlap","conflicting"):
            with self.subTest(case=case):
                item=result(case)
                self.assertEqual(item["mode"],"PDF_TEXT")
                self.assertIsNone(item["year"])
                self.assertEqual(item["status"],"REQUIRES_REVIEW")
                self.assertIn("YEAR_NOT_APPROVED",item["warnings"])
                self.assertEqual(item["bridge_year"],"YEAR\t")
                self.assertEqual(item["bulk_status"],"HOLD")
                self.assertEqual(item["bulk_limit"],"")
                self.assertIn(item["original_year"],("",None))
                self.assertEqual(item["fields"]["salary_gross"],3200000)
                self.assertEqual(item["fields"]["income_tax_withheld"],41300)
                self.assertEqual(item["fields"]["social_insurance"],310000)
    def test_normal_headers_and_no_l01_controls(self):
        for case in ("no_l01","fused","fused_title","padded","normal","scrambled","fullwidth"):
            with self.subTest(case=case):
                item=result(case)
                self.assertEqual(item["year"],2026)
                self.assertEqual(item["status"],"READY_FOR_EXCEL_CROSSCHECK")
                self.assertEqual(item["bulk_status"],"PROVISIONAL")
                self.assertEqual(str(item["bulk_limit"]),"34000")
        for case in ("normal","fused","scrambled","fullwidth"):
            for year in ("7","8"):
                with self.subTest(case=case,year=year):
                    item=result(case,year,note=False)
                    self.assertEqual(item["year"],2018+int(year))
                    self.assertEqual(item["status"],"READY_FOR_EXCEL_CROSSCHECK")
    def test_labelled_fallback_has_same_boundary(self):
        invalid=result("blank",labelled=True)
        self.assertIsNone(invalid["year"])
        self.assertEqual(invalid["status"],"REQUIRES_REVIEW")
        self.assertEqual(invalid["bulk_status"],"HOLD")
        self.assertEqual(invalid["bulk_limit"],"")
        valid=result("normal",labelled=True)
        self.assertEqual(valid["year"],2026)
        self.assertEqual(valid["bulk_status"],"PROVISIONAL")
        self.assertEqual(str(valid["bulk_limit"]),"34000")
        self.assertEqual(invalid["fields"],valid["fields"])


if __name__=="__main__":
    if "--diagnostic" in sys.argv:show()
    else:unittest.main()
