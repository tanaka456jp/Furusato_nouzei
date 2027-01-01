"""Actual synthetic PDFs, native single and mixed batch/re-edit public entry points."""
from pathlib import Path
from tempfile import TemporaryDirectory
import csv,json,sys
import fitz
from withholding_reader import extract
from bulk_salary_only import all_page_rows
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
CASES=("long_sole","long_before","long_after","long_after_far","long_remarks",
       "long_samecol_remarks","long_only_remarks","explicit_zero","zero_unit","blank",
       "unit","low_blank","low_long_sole","low_long_duplicate","positive","neighbor",
       "long_caption_same_row","long_caption_colon","long_caption_parenthesized","sole_caption")
TARGET={"long_sole","long_before","long_after","long_after_far","low_long_sole","low_long_duplicate"}
FLAG="UNSUPPORTED_G29_UNPARSED_AMOUNT"
def add(doc,case):
    page=doc.new_page(width=595,height=842)
    def put(x,y,text,size=10):
        page.insert_text((x,y),str(text),fontsize=size,fontname="japan" if any(ord(c)>127 for c in str(text)) else "helv")
    put(55,60,"令和8年分",12);put(245,62,"給与所得の源泉徴収票",11)
    put(50,90,"支払を受ける者",8);put(50,120,"氏名",8);put(77,120,"E03",7);put(110,120,"合成名",10)
    ordinary=(("G04",3200000),("G05",2160000),("G06",1350000),("G08",41300),("G26",310000),("G46",1040000))
    low=(("G04",5000000),("G05",3560000),("G06",3956000),("G08",0),("G26",1600000),("G46",680000))
    for i,(key,n) in enumerate(low if case.startswith("low_") else ordinary):
        put(50,150+25*i,key,8);put(110,150+25*i,n,12)
    if case not in {"long_sole","long_before","long_only_remarks","low_long_sole","sole_caption"}:
        put(50,340,"G29",8)
    if case in {"long_sole","low_long_sole"}:
        put(50,340,"G29ABC",8);put(110,340,"0",12)
    if case=="long_before":
        put(50,340,"G29ABC",8);put(105,340,"G29",8);put(180,340,"0",12)
    if case in {"long_after","low_long_duplicate"}:
        put(90,340,"G29ABC",8);put(180,340,"0",12)
    if case=="long_after_far":
        put(110,340,"0",12);put(230,340,"G29ABC",8)
    if case.startswith("long_caption"):
        put(110,340,"0",12)
        put(195,340,{"long_caption_same_row":"摘要","long_caption_colon":"摘要欄：",
                    "long_caption_parenthesized":"（摘要）"}[case],8)
        put(240,340,"G29ABC",8)
    if case=="sole_caption":
        put(28,340,"摘要",8);put(50,340,"G29ABC",8);put(110,340,"0",12)
    if "remarks" in case:
        if case!="long_only_remarks":put(110,340,"0",12)
        put(250 if case=="long_remarks" else 50,500,"G29ABC",8)
        put(305 if case=="long_remarks" else 110,500,"0",12)
    if case in {"explicit_zero","zero_unit"}:put(110,340,"0",12)
    if case in {"zero_unit","unit"}:put(143,340,"円")
    if case=="positive":put(110,340,"10000",12)
    if case=="neighbor":put(90,340,"G28",8);put(130,340,"0",12)
    if case.startswith("low_"):
        put(50,365,"G36",8);put(110,365,"300000",12);put(50,390,"G35",8);put(110,390,"1",12)
    put(50,550,"SYNTHETIC ONLY - NO PERSONAL DATA")
def snapshot(rows):
    assert len(rows)==len(CASES)
    return [{ "case":name,"status":row["STATUS"],"limit":str(row["REFERENCE_LIMIT"]),
              "warning":FLAG in row["EDIT_WARNINGS"],"credit":str(row["EDIT_MORTGAGE_CREDIT"]) }
            for name,row in zip(CASES,rows,strict=True)]
with TemporaryDirectory() as tmp:
    root=Path(tmp);mixed=root/"mixed.pdf"
    with fitz.open() as doc:
        for name in CASES:add(doc,name)
        doc.save(mixed)
    single=[]
    for name in CASES:
        path=root/(name+".pdf")
        with fitz.open() as doc:add(doc,name);doc.save(path)
        r=extract(path)
        single.append({"case":name,"status":r["status"],"warning":FLAG in r["warnings"],
                       "credit":r["fields"].get("mortgage_credit")})
    rows=all_page_rows(mixed,target_year=2026);stages=[snapshot(rows)]
    for i in range(2):
        source=root/f"edit{i}.tsv";target=root/f"recalc{i}.tsv"
        with source.open("w",encoding="ascii",newline="") as stream:
            writer=csv.DictWriter(stream,fieldnames=INPUT_COLUMNS,extrasaction="ignore",delimiter="\t",lineterminator="\n")
            writer.writeheader();writer.writerows(rows)
        recalculate_file(source,target)
        with target.open(encoding="utf-8-sig",newline="") as stream:
            rows=list(csv.DictReader(stream,delimiter="\t"))
        stages.append(snapshot(rows))
print(json.dumps({"single":single,"stages":stages},ensure_ascii=False,indent=2))
