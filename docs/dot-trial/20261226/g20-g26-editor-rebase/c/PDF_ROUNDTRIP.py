"""Supplemental synthetic only; run with root of staging tree (base or stage)."""
import csv,json,subprocess,sys,tempfile,hashlib
from pathlib import Path
tools=(Path(sys.argv[1])/'tools').resolve()
sys.path.insert(0,str(tools))
from batch_manual_edit import INPUT_COLUMNS
from test_native_personal_relief import NativePersonalReliefMarks
from bulk_salary_only import REPORT_COLUMNS
import fitz
def run(inp,out,*opts):
    r=subprocess.run([sys.executable,str(tools/'withholding_reader.py'),'--input',str(inp),'--output',str(out),*opts],
                     capture_output=True,text=True,timeout=30)
    if r.returncode:
        raise ValueError(f"CLI exit={r.returncode} stderr={r.stderr}, stdout={r.stdout}")
    with out.open(encoding='ascii',newline='') as f:
        return list(csv.DictReader(f,delimiter='\t'))
def digest(d):
    return hashlib.sha256(json.dumps(d,sort_keys=True).encode()).hexdigest()
with tempfile.TemporaryDirectory() as f:
    folder=Path(f); p=folder/'synthetic.pdf'; t=NativePersonalReliefMarks()
    with fitz.open() as doc:
        for marks in [((0,'○'),),(),((1,'○'),)]:
            page=doc.new_page(width=595.28,height=841.89)
            t._single(page);t._footer(page,marks=marks,y=610)
        doc.save(p,garbage=4,deflate=True)
    rows=run(p,folder/'read.tsv','--batch-bridge','--batch-target-year','2026')
    assert len(rows)==3
    with (folder/'edit.tsv').open('w',encoding='ascii',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',lineterminator='\n')
        writer.writeheader();writer.writerows([{k:r[k] for k in INPUT_COLUMNS} for r in rows])
    result=run(folder/'edit.tsv',folder/'out.tsv','--batch-recalculate')
    print(json.dumps({'original':[(r['STATUS'],r['REASON']) for r in rows],
                      'recalculated':[(r['STATUS'],r['REASON']) for r in result],
                      'recalculated_row_digest_without_reason':[digest({k:v for k,v in r.items() if k!='REASON'}) for r in result],
                      'all_hold_limits_blank':all(r['REFERENCE_LIMIT']==r['FILING_LIMIT']=='' for r in result if r['STATUS']=='HOLD')}, indent=2))
