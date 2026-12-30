"""Native single-person PDF: never infer an optional family box from fragments."""
import csv
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from batch_manual_edit import INPUT_COLUMNS
FIELDS = (("G04", 3200000), ("G05", 2160000), ("G06", 1350000),
          ("G08", 41300), ("G26", 310000), ("G46", 1040000))
from withholding_reader import extract

# No client documents or figures. These are generated, independent people.
BOXES = {"G72": ("special_relative_count", "人"), "G74": ("special_relative_deduction_reference", "円")}
CASES = ("missing", "empty", "unit-only", "zero", "zero-unit", "positive", "invalid",
         "zero-trailing", "minus-zero", "duplicate", "fused", "neighbour", "unrelated", "joined-half", "joined-full",
         "joined-hidden", "joined-white", "joined-covered", "joined-junk",
         "joined-wrong-unit", "joined-positive", "joined-negative", "joined-duplicate",
         "joined-repeat0", "joined-neighbour", "joined-near-column", "joined-bleed", "joined-with-sign")
GOOD = {"missing","empty","unit-only","zero","zero-unit","neighbour","unrelated","joined-half","joined-full","joined-neighbour","joined-near-column"}
AMBIGUOUS = set(CASES)-GOOD-{"positive"}


def make_document(path, tag):
    import fitz
    unit = BOXES[tag][1]
    font = fitz.Font("cjk").buffer
    with fitz.open() as doc:
        for case in CASES:
            page = doc.new_page(width=595, height=842)
            page.insert_font(fontname="FixtureCJK", fontbuffer=font)
            def put(x,y,text,face="helv"):
                page.insert_text((x,y),text,fontsize=11,fontname=face)
            put(50,25,"令和８年分 給与所得の源泉徴収票","FixtureCJK")
            for i,(code,n) in enumerate(FIELDS):
                put(50,50+25*i,code); put(110,50+25*i,str(n))
            if case == "missing": continue
            put(50,230,tag if case not in ("fused","unrelated") else tag+("?" if case=="fused" else "NAME"))
            if case in ("zero","zero-unit","zero-trailing","minus-zero","duplicate","fused"):
                put(110,230,"0")
            if case=="zero-unit": put(132,230,unit,"FixtureCJK")
            if case=="unit-only": put(130,230,unit,"FixtureCJK")
            if case=="positive": put(110,230,"1" if tag=="G72" else "630000")
            if case=="invalid": put(110,230,"?")
            if case=="zero-trailing": put(135,230,"?")
            if case=="minus-zero": put(96,230,"-")
            if case=="duplicate": put(225,230,tag); put(282,230,"0")
            if case=="neighbour": put(85,230,"G61"); put(130,230,"777")
            if case.startswith("joined-"):
                t={"joined-half":"0"+unit,
                   "joined-junk":"０"+unit+"?",
                   "joined-wrong-unit":"０"+("円" if tag=="G72" else "人"),
                   "joined-positive":"１"+unit, "joined-negative":"－０"+unit,
                   "joined-repeat0":"００"+unit}.get(case,"０"+unit)
                x=184 if case=="joined-bleed" else 169 if case=="joined-neighbour" else 110
                page.insert_text((x,230),t,fontsize=11,fontname="FixtureCJK",
                                 render_mode=3 if case=="joined-hidden" else 0,
                                 color=(1,1,1) if case=="joined-white" else (0,0,0))
                if case=="joined-covered":
                    page.draw_rect((x-1,213,x+32,234),color=(1,1,1),fill=(1,1,1))
                if case=="joined-duplicate": put(245,230,tag)
                if case in ("joined-neighbour","joined-near-column"): put(84,230,"G61")
                if case=="joined-with-sign":put(90,230,"-")

        doc.save(str(path),garbage=4,deflate=True)


class NativeFamilyBoxes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import fitz, pypdfium2
        except ImportError:
            raise unittest.SkipTest("Synthetic writer and PDFium runtime required")
        cls.tmp=tempfile.TemporaryDirectory(); cls.addClassCleanup(cls.tmp.cleanup)
        cls.root=Path(cls.tmp.name); cls.sources={}
        for tag in BOXES:
            p=cls.root/(tag+".pdf"); make_document(p,tag); cls.sources[tag]=p

    def test_exact_native_page_warning_does_not_supply_amount(self):
        for tag,(field,_) in BOXES.items():
            for i,case in enumerate(CASES,1):
                with self.subTest(tag=tag,case=case):
                    row=extract(self.sources[tag],page_number=i)
                    self.assertEqual("AMBIGUOUS_"+field in row["warnings"],case in AMBIGUOUS)
                    expected=0 if case in ("zero","zero-unit","joined-half","joined-full") else (
                        (1 if tag=="G72" else 630000) if case=="positive" else None)
                    self.assertEqual(row["fields"].get(field),expected)
                    self.assertEqual(row["fields"]["salary_gross"],3200000)

    def test_batch_cli_and_no_edit_recalculation(self):
        cli=Path(__file__).with_name("withholding_reader.py")
        for tag,(field,_) in BOXES.items():
            p=self.sources[tag]; original=hashlib.sha256(p.read_bytes()).digest(); first=self.root/(tag+"-import.tsv"); second=self.root/(tag+"-recalc.tsv")
            edit=self.root/(tag+"-edit.tsv")
            for inp,out,flags in [(p,first,["--batch-bridge","--batch-target-year","2026"]),
                                 (edit,second,["--batch-recalculate"])]:
                if inp==edit:
                    with first.open(encoding="ascii",newline="") as source, edit.open("x",encoding="ascii",newline="") as dest:
                        writer=csv.DictWriter(dest,fieldnames=INPUT_COLUMNS,delimiter="\t",lineterminator="\n",
                                              extrasaction="ignore")
                        writer.writeheader()
                        writer.writerows(csv.DictReader(source,delimiter="\t"))
                subprocess.run([sys.executable,str(cli),"--input",str(inp),"--output",str(out),*flags],
                               check=True,capture_output=True)
                with out.open(encoding="utf-8-sig",newline="") as f:
                    rows=list(csv.DictReader(f,delimiter="\t"))
                self.assertEqual(len(rows),len(CASES))
                for i,(row,case) in enumerate(zip(rows,CASES),1):
                    with self.subTest(tag=tag,case=case,phase=out.stem):
                        self.assertEqual(int(row["PAGE"]),i)
                        # If the separately enforced orphan-count guard recognizes
                        # a nearby unassigned count, never turn its HOLD into READY.
                        orphan = (case == "joined-near-column" and tag == "G72" and
                                  "UNSUPPORTED_NATIVE_UNASSIGNED_COUNT" in row["EDIT_WARNINGS"].split("|"))
                        good = case in GOOD and not orphan
                        self.assertEqual(row["STATUS"], "PROVISIONAL" if good else "HOLD")
                        self.assertEqual(row["REFERENCE_LIMIT"],"34000" if good else "")
                        if case in AMBIGUOUS:
                            self.assertIn("AMBIGUOUS_"+field.upper(),row["EDIT_WARNINGS"].split("|"))

            self.assertEqual(hashlib.sha256(p.read_bytes()).digest(),original)

if __name__=="__main__": unittest.main()
