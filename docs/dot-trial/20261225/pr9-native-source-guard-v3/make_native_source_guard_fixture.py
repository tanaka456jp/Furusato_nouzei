"""Synthetic-only G06/G27 native handoff fixture; no customer data or Windows launch."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

if not __debug__:
    raise RuntimeError('Synthetic fixture checks require assertions (no -O)')

CASES = (
    ("FixtureAlpha", 1820000, 631400, None),
    ("FixtureBeta", 1820000, 631400, 5000),
    ("FixtureGamma", 1825000, 630400, None),
    ("FixtureDelta", 1825000, 630400, 5000),
)
FILENAMES = ("guard-source.pdf", "guard-source.tsv", "guard-unedited-input.tsv",
    "guard-unedited.tsv", "guard-repaired-input.tsv", "guard-repaired.tsv",
    "guard-reverted-input.tsv", "guard-reverted.tsv")
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def make_pdf(dest):
    import fitz
    font = fitz.Font("cjk").buffer  # installed fixture writer; no new font download
    with fitz.open() as doc:
        for name, deductions, source_tax, life in CASES:
            page = doc.new_page(width=595.28, height=841.89)
            page.insert_font(fontname="FixtureCJK", fontbuffer=font)
            page.insert_text((50,25), "令和８年分 給与所得の源泉徴収票",
                             fontname="FixtureCJK", fontsize=11)
            page.insert_text((50,85), "支払を受ける者", fontname="FixtureCJK", fontsize=10)
            page.insert_text((50,140), "氏名", fontname="FixtureCJK", fontsize=10)
            page.insert_text((95,140), "E03", fontsize=10)
            page.insert_text((135,140), name, fontsize=10)
            fields = [("G04",9000000),("G05",7050000),("G06",deductions),
                      ("G08",source_tax),("G26",1200000),("G46",620000),("G47",0)]
            if life is not None:
                fields.append(("G27",life))
            for j,(key,val) in enumerate(fields):
                y=230+j*28
                page.insert_text((50,y),key,fontsize=11)
                page.insert_text((110,y),str(val),fontsize=11)
        payload=doc.tobytes()
    with dest.open("xb") as f:
        f.write(payload)
def read_rows(path):
    with path.open(encoding="ascii", newline="") as f:
        reader=csv.DictReader(f,delimiter="\t")
        columns=reader.fieldnames
        rows=list(reader)
    assert columns and len(columns)==55 and len(set(columns))==55 and len(rows)==4
    assert all(set(row)==set(columns) and None not in row.values() for row in rows)
    return columns,rows
def verify_rows(rows,phase,tags=None):
    repaired=phase=="repaired"
    reasons=["AUTO_SOURCE_ASSUMPTION" if phase=="source" else "EDIT_SCENARIO",
             "MORTGAGE_LIFE_PREMIUM_REVIEW","MORTGAGE_DEDUCTION_DETAIL_REVIEW",
             "EDIT_SCENARIO" if repaired else "MORTGAGE_LIFE_PREMIUM_REVIEW"]
    statuses=["PROVISIONAL","HOLD","HOLD","PROVISIONAL" if repaired else "HOLD"]
    for i,(row,(name,_,tax,_)) in enumerate(zip(rows,CASES)):
        assert row["PAGE"]==str(i+1) and row["RECIPIENT_NAME_HEX"]==name.encode("utf-16-be").hex().upper()
        assert row["SOURCE_TAX"]==str(tax) and row["EDIT_INCOME_TAX_WITHHELD"]==str(tax)
        assert (row["STATUS"],row["REASON"])==(statuses[i],reasons[i])
        assert row["FILING_LIMIT"]==""
        if statuses[i]=="HOLD":
            assert row["REFERENCE_LIMIT"]=="" and all(v=="" for k,v in row.items() if k.startswith("R_"))
        else:
            assert row["REFERENCE_LIMIT"]==("156000" if i==3 else "157000")
        if tags is not None:
            assert row["EDIT_WARNINGS"]==tags[i]
    assert "INVALID_EDITOR_ORIG_GUARD_V1" not in rows[0]["EDIT_WARNINGS"].split("|")
    for i,amount,life in ((1,1820000,5000),(2,1825000,"MISSING"),(3,1825000,5000)):
        tokens=rows[i]["EDIT_WARNINGS"].split("|")
        assert len(tokens)==len(set(tokens))
        assert {"INVALID_EDITOR_ORIG_GUARD_V1","EDITOR_ORIG_V1","EDITOR_ORIG_YEAR_2026",
                f"EDITOR_ORIG_G06_{amount}",f"EDITOR_ORIG_G27_{life}"}.issubset(tokens)
    return [r["EDIT_WARNINGS"] for r in rows]
def verify_source(root, reader):
    """Actual Python CLI, no mocks. All input/output stays in new synthetic directory."""
    def cli(input_name,output_name,*flags):
        subprocess.run([sys.executable,str(reader),"--input",str(root/input_name),
                        "--output",str(root/output_name),*flags],check=True,
                       stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=30)
    cli("guard-source.pdf","guard-source.tsv","--batch-bridge","--batch-target-year","2026")
    cols,rows=read_rows(root/"guard-source.tsv")
    tags=verify_rows(rows,"source")
    # Exact 2+33 columns for production editor wire, no synthetic bypass.
    keys=["PAGE","RECIPIENT_NAME_HEX"]+[k for k in cols if k.startswith("EDIT_")]
    assert len(keys)==35
    for phase,life in (("unedited",None),("repaired","5000"),("reverted","")):
        if life is not None:
            rows[3]["EDIT_LIFE_NEW"]=life
        name=f"guard-{phase}"
        with (root/(name+"-input.tsv")).open("x",encoding="ascii",newline="") as f:
            w=csv.DictWriter(f,keys,delimiter="\t",extrasaction="ignore")
            w.writeheader();w.writerows(rows)
        cli(name+"-input.tsv",name+".tsv","--batch-recalculate")
        _,rows=read_rows(root/(name+".tsv"))
        verify_rows(rows,phase,tags)
        if phase=="repaired":
            assert rows[3]["TOTAL_DEDUCTIONS"]=="1825000"
    return {"pdfPages":4,"cliCalls":4,"rowsChecked":16,"phaseSequence":["source","unedited","repaired","reverted"],
            "readerSha256":sha(reader),"pdfSha256":sha(root/"guard-source.pdf"),
            "allWarningsExactRoundtrip":True,"actualExcel":False,"authority":"NONE"}
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--new-dir",type=Path,required=True)
    p.add_argument("--verify-source",type=Path,help="fixed candidate withholding_reader.py; optional Linux verify")
    a=p.parse_args()
    # Caller must supply a new isolated path; never write into an existing folder.
    a.new_dir.mkdir(exist_ok=False)
    make_pdf(a.new_dir/"guard-source.pdf")
    if a.verify_source is not None:
        print(json.dumps(verify_source(a.new_dir,a.verify_source.resolve()),sort_keys=True))
    else:
        print(json.dumps({"pdfPages":4,"sourceVerify":"NOT_RUN","authority":"NONE"}))
if __name__=="__main__":
    main()
