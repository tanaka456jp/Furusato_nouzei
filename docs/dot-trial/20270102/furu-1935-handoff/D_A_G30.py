from pathlib import Path
import sys,importlib.util,json,csv,hashlib,itertools,tempfile
import fitz
ROOT=Path(__file__).resolve().parent
lane,mode=sys.argv[1:3]
project=ROOT.parent/'furu-jan2-1935-a'
sys.path.insert(0,str(project/lane/'tools'))
path=project/(lane if mode=='old' else lane+'-candidate')/'tools/withholding_reader.py'
spec=importlib.util.spec_from_file_location('withholding_reader',path);m=importlib.util.module_from_spec(spec);sys.modules['withholding_reader']=m;spec.loader.exec_module(m)
from audit_withholding_reconciliation import progressive_income_tax
from automatic_slip_reference import make_automatic_reference
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
from bulk_salary_only import REPORT_COLUMNS,all_page_rows,write_batch_bridge
CASES=[
 ('zero_equal',0,['新生命保険料　：　０円'],'code'),
 ('zero_caption',0,['新生命保険料の金額　：　円'],'code'),
 ('zero_conflict',0,['新生命保険料の金額：7,800円'],'code'),
 ('zero_decimal',0,['新生命保険料：0.00円'],'code'),
 ('zero_plus',0,['新生命保険料：+0円'],'code'),
 ('zero_illgroup',0,['新生命保険料：7，80円'],'code'),
 ('zero_dup_conflict',0,['新生命保険料：0円','新生命保険料の金額：7,800円'],'code'),
 ('missing_positive',None,['新生命保険料の金額：７，８００円'],'code'),
 ('missing_zero',None,['新生命保険料の金額：０円'],'code'),
 ('missing_dash',None,['新生命保険料：—円'],'code'),
 ('missing_caption',None,['新生命保険料：'],'code'),
 ('known_match',7800,['新生命保険料の金額：７，８００円'],'code'),
 ('known_match_twice',7800,['新生命保険料：7800','新生命保険料の金額：７８００円'],'code'),
 ('known_badgroup',7800,['新生命保険料：7,80円'],'code'),
 ('known_wrong_zero',7800,['新生命保険料の金額：0円'],'code'),
 ('known_wrong_amount',7800,['新生命保険料：7,801円'],'code'),
 ('known_unknown_tail',7800,['新生命保険料：7800円（暫定）'],'code'),
 ('known_blank',7800,['新生命保険料の金額：'],'code'),
 ('old_life_outside',0,['旧生命保険料の金額：7800円'],'code'),
 ('other_note_outside',0,['新生命保険料控除額：7800円'],'code'),
 ('remark_outside',0,['摘要　新生命保険料：7800円'],'code'),
 ('label_only_positive',None,['新生命保険料の金額：7800円'],'label'),
 ('label_only_unknown',None,['新生命保険料：不明'],'label'),
 ('no_label',None,[],'code')]
def build(file,year):
 with fitz.open() as d:
  font=fitz.Font('cjk').buffer
  for name,premium,labels,route in CASES:
   page=d.new_page(width=595,height=842);page.insert_font(fontname='SynthCJK',fontbuffer=font)
   def put(x,y,value):
    s=str(value);page.insert_text((x,y),s,fontname='SynthCJK' if not s.isascii() else 'helv',fontsize=10)
   put(44,26,f'令和{year-2018}年分 給与所得の源泉徴収票')
   # Use existing audited calculation for a coherent synthetic baseline, not independent tax-law proof.
   basic=630000 if year==2025 else 670000
   life=premium or 0;total=880000+basic+life
   income=5380000;tax=progressive_income_tax((income-total)//1000*1000)*1021//100000*100
   fields=('G04','G05','G06','G08','G26','G46','G27') if route=='code' else ('支払金額','給与所得控除後の金額','所得控除の額の合計額','源泉徴収税額','社会保険料等の金額','基礎控除の額','生命保険料の控除額')
   for ix,(key,val) in enumerate(zip(fields,(7200000,income,total,tax,880000,basic,life))):
    if route=='code':put(50,54+ix*24,key);put(115,54+ix*24,val)
    else:put(50,54+ix*24,key+'：'+str(val))
   if premium is not None:
    put(50,236,'G30');put(115,236,premium)
   for j,x in enumerate(labels):put(50,342+j*26,x)
  d.save(file,garbage=4,deflate=True)
def load(p):
 with p.open(encoding='ascii',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))
out={}
with tempfile.TemporaryDirectory(dir=ROOT) as td:
 d=Path(td)
 for yr in (2025,2026):
  pdf=d/f'{yr}.pdf';build(pdf,yr);sha=hashlib.sha256(pdf.read_bytes()).hexdigest()
  wire=d/'import.tsv';wire.unlink(missing_ok=True);rows=all_page_rows(pdf,yr);write_batch_bridge(rows,wire);rows=load(wire);stages=[]
  for stage in range(3):
   stages.append([[r['STATUS'],r['REFERENCE_LIMIT'],r['REASON'],r['EDIT_WARNINGS'],r['EDIT_LIFE_NEW'],r['FILING_LIMIT'],any(r[k] for k in REPORT_COLUMNS)] for r in rows])
   if stage==2:break
   prior=d/f'{stage}-edit.tsv';target=d/f'{stage}-out.tsv';target.unlink(missing_ok=True)
   with prior.open('w',encoding='ascii',newline='') as f:
    wr=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',extrasaction='ignore');wr.writeheader();wr.writerows(rows)
   recalculate_file(prior,target);rows=load(target)
  for i,(name,premium,labels,route) in enumerate(CASES):
   e=m.extract(pdf,page_number=i+1)
   out[f'{yr}-{name}']=dict(fields=e['fields'],warnings=e['warnings'],stages=[s[i] for s in stages],automatic=make_automatic_reference(e,yr)['status'],route=route)
  assert sha==hashlib.sha256(pdf.read_bytes()).hexdigest()
(ROOT/f'a-{lane}-{mode}.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
print(lane,mode,len(out))
