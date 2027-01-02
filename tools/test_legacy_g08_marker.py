"""Synthetic actual PDFium reading and physical TSV recalc, no real source."""
from pathlib import Path
from tempfile import TemporaryDirectory
import csv,json,hashlib,unittest,sys
from test_g08_source_replay import build_pdf, fitz
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
from bulk_salary_only import REPORT_COLUMNS,all_page_rows,write_batch_bridge
MARK="INVALID_EDITOR_G08_REIMPORT"
REASON="EDIT_G08_SOURCE_REIMPORT_REQUIRED"
V2="INVALID_EDITOR_G08_V2_2026_284500_1670000_MISSING"
OLD="INVALID_EDITOR_SOURCE_G08_V1_2026_284500"
FINANCIAL=("REFERENCE_LIMIT","FILING_LIMIT","FILING_TRIAL_DONATION","FILING_TRIAL_BURDEN",*REPORT_COLUMNS)
def read(p):
    with p.open(encoding="ascii",newline="") as f:return list(csv.DictReader(f,delimiter="\t"))
def write(p,rows):
    with p.open("x",encoding="ascii",newline="") as f:
        w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter="\t",lineterminator="\n")
        w.writeheader();w.writerows([{k:r[k] for k in INPUT_COLUMNS} for r in rows])
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(baseline=False):
    with TemporaryDirectory() as dr:
        d=Path(dr);pdf=d/"synthetic.pdf";build_pdf(pdf);ph=digest(pdf)
        initial=all_page_rows(pdf,2026);bridge=d/"import.tsv";write_batch_bridge(initial,bridge);bh=digest(bridge)
        actual=read(bridge);held=actual[1];normal=actual[0];zero=actual[7]
        assert held["STATUS"]=="HOLD" and V2 in held["EDIT_WARNINGS"]
        assert normal["STATUS"]==zero["STATUS"]=="PROVISIONAL"
        variants=[]
        def add(key,template,**kw):
            row=dict(template);row.update(kw);row["PAGE"]=str(len(variants)+1);variants.append((key,row))
        # Actual source amounts untouched; only wire's prior provenance state varies.
        fixed=[MARK,OLD,"INVALID_EDITOR_G08_V2_2026_0284500_1670000_MISSING",
               V2+"|"+V2,"INVALID_EDITOR_G08_V1_2026_284500","INVALID_EDITOR_G08_BAD"]
        for fmt in ("PDF_TEXT","PDF_PAGE_SELECTED"):
            for i,tag in enumerate(fixed):
                add(f"legacy/{fmt}/{i}",held,EDIT_WARNINGS=tag,EDIT_FORMAT=fmt)
        add("coherent-v2",held,EDIT_SALARY_GROSS="7001112",EDIT_SALARY_REFERENCE="5201000")
        add("unresolved-v2",held)
        add("unmarked-old",held,EDIT_WARNINGS="")
        add("other-source",held,EDIT_WARNINGS=MARK,EDIT_FORMAT="STRUCTURED_JSON")
        add("mixed-warning",held,EDIT_WARNINGS=MARK+"|UNSUPPORTED_G26_UNPARSED_AMOUNT")
        add("missing-other-required",held,EDIT_WARNINGS=MARK+"|UNSUPPORTED_G26_UNPARSED_AMOUNT",EDIT_SOCIAL_INSURANCE="")
        add("healthy-normal",normal)
        add("healthy-zero",zero)
        rows=[r.copy() for _,r in variants];keys=[k for k,_ in variants]
        def replay(tag,items):
            inp=d/(tag+".tsv");out=d/(tag+".out.tsv");write(inp,items);h=digest(inp)
            assert recalculate_file(inp,out)==len(items) and digest(inp)==h
            return read(out)
        def summarize(rs):return {key: r for key,r in zip(keys,rs)}
        outputs=[]
        for stage in ("original","no-edit-again"):
            rows=replay(stage,rows);outputs.append(summarize(rows))
            for k,r in zip(keys,rows):
                if k.startswith("legacy/"):
                    assert r["STATUS"]=="HOLD" and r["EDIT_WARNINGS"]==MARK
                    assert all(r[x]=="" for x in FINANCIAL)
                    assert r["TOTAL_DEDUCTIONS"]==("1670000" if baseline else ""), (k,r)
                    assert r["REASON"]==("EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW" if baseline else REASON),(k,r)
                    assert r["SOURCE_TAX"]=="284500"
        # Explicit coherent G04/G05 correction cannot reconstruct absent original guard.
        edit=[r.copy() for r in rows]
        for k,r in zip(keys,edit):
            if k.startswith("legacy/"):
                r["EDIT_SALARY_GROSS"]="7001112"
                r["EDIT_SALARY_REFERENCE"]="5201000"
        revised=replay("explicit-correction",edit);outputs.append(summarize(revised))
        for k,r in zip(keys,revised):
            if k.startswith("legacy/"):
                assert r["STATUS"]=="HOLD" and r["EDIT_WARNINGS"]==MARK
                assert all(r[x]=="" for x in FINANCIAL)
                assert r["REASON"]==("EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW" if baseline else REASON)
                assert r["TOTAL_DEDUCTIONS"]==("1670000" if baseline else "")
        for rs in outputs:
            assert rs["coherent-v2"]["STATUS"]=="PROVISIONAL"
            assert rs["unresolved-v2"]["STATUS"]=="HOLD"
            assert rs["unmarked-old"]["STATUS"]=="PROVISIONAL" # known, out-of-scope missing provenance
            assert rs["other-source"]["STATUS"]=="HOLD"
            assert rs["mixed-warning"]["STATUS"]=="HOLD"
            assert rs["missing-other-required"]["STATUS"]=="HOLD"
            assert rs["healthy-normal"]["REFERENCE_LIMIT"]=="109000"
            assert rs["healthy-zero"]["REFERENCE_LIMIT"]=="0"
        if not baseline:
            invalid=dict(initial[0],REASON=REASON)
            with __import__("contextlib").suppress(FileNotFoundError):
                try:write_batch_bridge([invalid],d/"bad_reason.tsv")
                except ValueError:pass
                else:raise AssertionError("HOLD-only reimport reason accepted with PROVISIONAL")
        assert digest(pdf)==ph and digest(bridge)==bh
        return {"actual_pdf_pages":len(actual),"wire_variants":len(variants),
                "sole_old_marker_rows":12,"normal_or_outside_scope":len(variants)-12,
                "stages":["no-edit","no-edit-again","coherent-explicit-correction"],"outputs":outputs,"mutation":0}
@unittest.skipIf(fitz is None, "PDF runtime or independent fixture writer omitted")
class LegacyG08MarkerTests(unittest.TestCase):
    def test_original_g08_reimport_marker_no_model_total(self):run()
if __name__=="__main__":
    print(json.dumps(run("--baseline" in sys.argv),ensure_ascii=False,sort_keys=True,indent=2))
