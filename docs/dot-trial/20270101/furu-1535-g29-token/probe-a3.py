import sys,os,json,pathlib,csv,itertools,io,re
from collections import Counter
import pymupdf as fitz
root=pathlib.Path(__file__).parent
files=root/("files-"+pathlib.Path(sys.argv[2]).stem)
files.mkdir(exist_ok=True)
basepath=pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0,str(basepath))
if len(sys.argv)>3:sys.path.insert(1,str(pathlib.Path(sys.argv[3]).resolve()))
from withholding_reader import extract
from bulk_salary_only import all_page_rows
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
normal={'G29':'278500','G35':'1','G36':'300000'}
def page(doc,c):
 p=doc.new_page(width=595,height=842)
 def put(x,y,s,fs=8):
  p.insert_text((x,y),s,fontsize=fs,fontname="japan" if any(ord(a)>127 for a in s) else "helv")
 put(55,60,"令和8年分",12);put(245,62,"給与所得の源泉徴収票",11)
 put(50,90,"支払を受ける者",8);put(50,120,"氏名");put(77,120,"E03",7);put(110,120,"合成匿名",10)
 series=[("G04",7000000),("G05",5200000),("G06",1670000),("G08",0),("G26",1000000),("G46",670000)]
 if c.startswith("ordinary"):
  series=[("G04",3200000),("G05",2160000),("G06",1350000),("G08",41300),("G26",310000),("G46",1040000)]
 for i,(key,amount) in enumerate(series):put(50,150+i*25,key);put(110,150+i*25,str(amount),12)
 def field(code, y):
  v=normal[code];kind=c if c.startswith(code) else "normal"
  if c.startswith("ordinary"): 
   if code=="G29" and c=="ordinary_blank":put(50,y,code)
   if code=="G29" and c in ("ordinary_solecaption","ordinary_solecaption_colon","ordinary_solecaption_far","ordinary_sole_unlabelled"):
    if c!="ordinary_sole_unlabelled":put(28 if c!="ordinary_solecaption_far" else 4,y,"摘要：" if c=="ordinary_solecaption_colon" else "摘要",6)
    put(50,y,"G29ABCD",8);put(110,y,"0",12)
   return
  if kind.endswith("_absent"):return
  if "_solelong" in kind:put(50,y,code+"ABCDEF");put(180,y,v,12);return
  if "_leftlong" in kind:put(50,y,code+"ABCD");put(105,y,code);put(180,y,v,12);return
  if "_rightlong" in kind:put(50,y,code);put(100,y,code+"ABCD");put(180,y,v,12);return
  if "_crossrowlong" in kind:put(250,550,code+"ABCD");put(300,550,"123",9)
  if "_remarklong" in kind:put(250,550,code+"ABCD");put(325,550,"メモ")
  if "_summary_same_row" in kind:put(195,y,"摘要");put(240,y,code+"ABCD")
  if "_remote_same_row" in kind:put(400,y,code+"ABCD")
  if "_nativecol_crossrow" in kind:put(50,y+13,code+"ABCD");put(180,y+13,v,12)
  put(50,y,code)
  if "_blank" in kind:return
  if "_unitonly" in kind:put(110,y,"回" if code=="G35" else "円");return
  if "_wrongunit" in kind:put(110,y,v,12);put(180,y,"人" if code=="G35" else "回");return
  if "_sign" in kind:put(94,y,"-")
  if "_unknown" in kind:put(94,y,"?")
  if "_explicitunit" in kind:put(185,y,"回" if code=="G35" else "円")
  if "_zero" in kind:v="0"
  put(180 if "_left" in kind or "_right" in kind else 110,y,v,12)
  # exact second normal label as valid separate field
  if "_duplicate" in kind:put(50,y+10,code);put(180,y+10,v,12)
 for i,k in enumerate(normal):field(k,340+i*40)
 if not c.startswith("ordinary"):
  for x,t in zip([50,83,119,147,175],["N01","令和","6","1","1"]):put(x,470,t,10)
 put(50,600,"SYNTHETIC ONLY",10)
cases=["high_normal","ordinary_normal","ordinary_blank","ordinary_solecaption","ordinary_solecaption_colon","ordinary_solecaption_far","ordinary_sole_unlabelled"]
for code in normal:
 for suf in ["absent","blank","unitonly","zero","explicitunit","wrongunit","sign","unknown","solelong","leftlong","rightlong","crossrowlong","remarklong","summary_same_row","remote_same_row","nativecol_crossrow","duplicate"]:
  cases.append(code+"_"+suf)
with fitz.open() as doc:
 for c in cases:page(doc,c)
 doc.save(files/"matrix.pdf")
result=[]
for c in cases:
 path=files/(c+".pdf")
 with fitz.open() as d:page(d,c);d.save(path)
 ex=extract(path)
 result.append({"case":c,"ex_status":ex["status"],"fields":{k:v for k,v in ex["fields"].items() if k.startswith("mortgage_")},"warnings":ex["warnings"]})
def read(file):
 with file.open(encoding="utf-8-sig",newline="") as fh:return list(csv.DictReader(fh,delimiter="\t"))
rows=all_page_rows(files/"matrix.pdf",target_year=2026)
assert len(rows)==len(cases),(len(rows),len(cases))
name=pathlib.Path(sys.argv[2]);name.parent.mkdir(exist_ok=True,parents=True)
fdir=name.parent
for stage in range(3):
 for row,x in zip(rows,result):
  x["stage"+str(stage)]={k:row.get(k) for k in ["STATUS","REFERENCE_LIMIT","REASON","EDIT_WARNINGS","EDIT_MORTGAGE_CREDIT","EDIT_MORTGAGE_CLAIM_COUNT","EDIT_MORTGAGE_POSSIBLE_CREDIT"]}
 if stage<2:
  src=fdir/f'{name.stem}-input{stage}.tsv';dst=fdir/f'{name.stem}-output{stage}.tsv'
  if dst.exists():dst.unlink()
  with src.open("w",encoding="ascii",newline="") as fh:
   w=csv.DictWriter(fh,fieldnames=INPUT_COLUMNS,delimiter="\t",lineterminator="\n",extrasaction="ignore");w.writeheader();w.writerows(rows)
  recalculate_file(src,dst);rows=read(dst)
name.write_text(json.dumps(result,ensure_ascii=False,indent=2))
for x in result:
 print(x["case"],x["ex_status"],x["fields"]," | ".join(str(x["stage"+str(s)]["STATUS"])+":"+str(x["stage"+str(s)]["REFERENCE_LIMIT"]) for s in range(3)),x["warnings"])
