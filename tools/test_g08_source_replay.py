"""Real synthetic native PDF/TSV, no customer data/Windows/Excel certification."""
import csv
import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
try:
    import fitz
    import pypdfium2
except ImportError:
    fitz = None
from batch_manual_edit import INPUT_COLUMNS, recalculate_file
from bulk_salary_only import REPORT_COLUMNS, all_page_rows, write_batch_bridge

TAXES=[284300,284500,0,284200,1,284300,284400,0]
HELD={1,2,3,4,6}
PREFIX="INVALID_EDITOR_G08_V2_"
REPORT=("REFERENCE_LIMIT","FILING_LIMIT","FILING_TRIAL_DONATION","FILING_TRIAL_BURDEN",*REPORT_COLUMNS)

def build_pdf(path):
    font=fitz.Font("cjk").buffer
    with fitz.open() as doc:
        for i,tax in enumerate(TAXES):
            p=doc.new_page(width=595.28,height=841.89)
            p.insert_font(fontname="FixtureCJK",fontbuffer=font)
            p.insert_text((50,25),"令和８年分 給与所得の源泉徴収票",fontname="FixtureCJK",fontsize=11)
            gross,salary,deduct,social,basic=("1000000","260000","1040000","0","1040000") if i==7 else ("7000000","5200000","1670000","1000000","670000")
            for j,(code,value) in enumerate((("G04",gross),("G05",salary),("G06",deduct),("G08",str(tax)),("G26",social),("G46",basic))):
                y=50+j*25
                p.insert_text((50,y),code,fontsize=11)
                p.insert_text((110,y),value,fontsize=11)
        doc.save(path)
def read(p):
    with p.open(encoding="ascii",newline="") as f:return list(csv.DictReader(f,delimiter="\t"))
def write(p,rows):
    with p.open("x",encoding="ascii",newline="") as f:
        w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter="\t",lineterminator="\n")
        w.writeheader();w.writerows([{k:r[k] for k in INPUT_COLUMNS} for r in rows])
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def exercise(baseline=False):
    with TemporaryDirectory(prefix="g08-source-") as d:
        d=Path(d);p=d/"fixture.pdf";build_pdf(p);before=digest(p)
        imported=all_page_rows(p,2026);bridge=d/"bridge.tsv";write_batch_bridge(imported,bridge);rows=read(bridge)
        original=[r.copy() for r in rows]; original_hash=digest(bridge)
        assert len(rows)==len(TAXES)
        for i,r in enumerate(rows):
            assert r["SOURCE_TAX"]==str(TAXES[i]),(i,r)
            if i in HELD:
                assert (r["STATUS"],r["REASON"])==("HOLD","SOURCE_TAX_NOT_RECONCILED"),r
            else:
                assert r["STATUS"]=="PROVISIONAL",r
                assert r["REFERENCE_LIMIT"]==("0" if i==7 else "109000"),r
        def replay(tag, items):
            inp=d/(tag+".tsv");out=d/(tag+".out.tsv");write(inp,items);h=digest(inp)
            assert recalculate_file(inp,out)==len(items)
            assert digest(inp)==h
            return read(out)
        statuses=[]
        for j in range(2):
            rows=replay("round"+str(j),rows)
            statuses.append([[r["STATUS"],r["REFERENCE_LIMIT"],r["EDIT_WARNINGS"]] for r in rows])
            for i,r in enumerate(rows):
                if i in HELD and not baseline:
                    assert r["STATUS"]=="HOLD" and all(r[k]=="" for k in REPORT),(i,r)
                    assert r["EDIT_WARNINGS"]==original[i]["EDIT_WARNINGS"] and PREFIX+f"2026_{TAXES[i]}_1670000_MISSING" in r["EDIT_WARNINGS"].split("|"),r
                else:
                    assert r["STATUS"]=="PROVISIONAL" and r["REFERENCE_LIMIT"]==("0" if i==7 else "109000"),r
                assert r["SOURCE_TAX"]==str(TAXES[i]),r
        if not baseline:
            items=[r.copy() for r in rows]
            # A coherent correction to gross/salary reconciles the immutable
            # original G08 and G06. An unrelated deduction cannot hide G06.
            items[1]["EDIT_SALARY_GROSS"]="7001112"
            items[1]["EDIT_SALARY_REFERENCE"]="5201000"
            revised=replay("correction",items)
            assert revised[1]["STATUS"]=="PROVISIONAL" and revised[1]["SOURCE_TAX"]=="284500",revised[1]
            assert revised[1]["EDIT_WARNINGS"]==original[1]["EDIT_WARNINGS"]
            revised[1]["EDIT_SALARY_GROSS"]="7000000"
            revised[1]["EDIT_SALARY_REFERENCE"]="5200000"
            back=replay("undo",revised)
            assert back[1]["STATUS"]=="HOLD" and all(back[1][k]=="" for k in REPORT),back[1]
            # A numerical correction to carried G08 itself cannot replace
            # the original protected source withholding. Wrong-year and
            # malformed/duplicate reserved tags fail closed over replay.
            for n,edit in enumerate((
                {"EDIT_INCOME_TAX_WITHHELD":"284300"},
                {"EDIT_SOURCE_YEAR":"2025"},
                {"EDIT_SALARY_GROSS":"7001112","EDIT_SALARY_REFERENCE":"5201000","EDIT_TARGET_YEAR":"2025"},
                {"EDIT_WARNINGS":rows[1]["EDIT_WARNINGS"]+"|"+PREFIX+"2026_284500_1670000_MISSING"},
                {"EDIT_WARNINGS":rows[1]["EDIT_WARNINGS"].replace(PREFIX+"2026_284500_1670000_MISSING",PREFIX+"2026_0284500_1670000_MISSING")},
                {"EDIT_SOCIAL_INSURANCE":"999000"},
                {"EDIT_SOCIAL_INSURANCE":"999000","EDIT_WARNINGS":rows[1]["EDIT_WARNINGS"]+"|"+PREFIX+"2026_284500_1670000_MISSING"},
            )):
                items=[r.copy() for r in rows];items[1].update(edit)
                tampered=replay("tampered"+str(n),items)
                assert tampered[1]["STATUS"]=="HOLD" and all(tampered[1][k]=="" for k in REPORT),tampered[1]
                assert tampered[0]==rows[0] and tampered[7]==rows[7]
            assert revised[0]==rows[0] and back[7]==rows[7]
        assert digest(p)==before and digest(bridge)==original_hash
        return {"synthetic_PDF_people":len(TAXES),"original_hold":len(HELD),"valid_controls":len(TAXES)-len(HELD),
                "two_replays":statuses,"extra_correct_undo":0 if baseline else 2,
                "tamper_replays":0 if baseline else 7,"input_bytes_unchanged":True}
@unittest.skipIf(fitz is None, "PDF runtime or independent fixture writer omitted")
class OriginalG08ReplayTests(unittest.TestCase):
    def test_fixed_original_source_tax_conflict_replay(self):
        exercise()

if __name__=="__main__":
    if fitz is None:
        raise SystemExit("PDF dependencies required for direct evidence mode")
    print(json.dumps(exercise("--baseline" in sys.argv),ensure_ascii=False,indent=2))
