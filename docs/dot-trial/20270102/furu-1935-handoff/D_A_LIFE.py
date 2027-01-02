from pathlib import Path
import sys,importlib.util,json,csv,hashlib,itertools,tempfile
import fitz
ROOT=Path(__file__).resolve().parent
lane,mode=sys.argv[1:3]
previous=ROOT.parent/'furu-jan2-1935-a'
project=ROOT.parent/'furu-jan2-1935-a-life'
sys.path.insert(0,str(project/lane/'tools'))
path=(previous if mode=='old' else project)/(lane+'-candidate')/'tools/withholding_reader.py'
spec=importlib.util.spec_from_file_location('withholding_reader',path);m=importlib.util.module_from_spec(spec);sys.modules['withholding_reader']=m;spec.loader.exec_module(m)
from audit_withholding_reconciliation import progressive_income_tax
from automatic_slip_reference import make_automatic_reference
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
from bulk_salary_only import REPORT_COLUMNS,all_page_rows,write_batch_bridge
labels={'G31':'旧生命保険料','G32':'介護医療保険料','G33':'新個人年金保険料','G34':'旧個人年金保険料'}
CASES=[]
for tag,label in labels.items():
 cases=[
 ('zero_equal',0,[label+'の金額：０円'],'code'),
 ('zero_conflict',0,[label+'：6,800円'],'code'),
 ('missing_positive',None,[label+'の金額：６８００円'],'code'),
 ('missing_invalid',None,[label+'の金額：?円'],'code'),
 ('missing_zero',None,[label+'：0円'],'code'),
 ('known_match',6800,[label+'　：　６，８００円'],'code'),
 ('known_conflict',6800,[label+'：6,801円'],'code'),
 ('known_conflicted_twice',6800,[label+'：6800',label+'：0円'],'code'),
 ('known_caption',6800,[label+'の金額：　円'],'code'),
 ('known_nonmatching',6800,[label+'控除額：6801円'],'code'),
 ('known_other_label',6800,['摘要　'+label+'：6801円'],'code'),
 ('no_code_positive',None,[label+'：6800円'],'label')]
 for name,amt,printed,route in cases:CASES.append((tag,name,amt,printed,route))
def build(pdf,year):
 with fitz.open() as d:
  font=fitz.Font('cjk').buffer
  for tag,name,premium,lines,route in CASES:
   page=d.new_page(width=595,height=842);page.insert_font(fontname='SynthCJK',fontbuffer=font)
   def put(x,y,value):
    s=str(value);page.insert_text((x,y),s,fontname='SynthCJK' if not s.isascii() else 'helv',fontsize=10)
   put(44,26,f'令和{year-2018}年分 給与所得の源泉徴収票')
   basic=630000 if year==2025 else 670000
   life=premium or 0;total=910000+basic+life
   income=5380000;tax=progressive_income_tax((income-total)//1000*1000)*1021//100000*100
   codes=('G04','G05','G06','G08','G26','G46','G27') if route=='code' else ('支払金額','給与所得控除後の金額','所得控除の額の合計額','源泉徴収税額','社会保険料等の金額','基礎控除の額','生命保険料の控除額')
   for i,(key,amount) in enumerate(zip(codes,(7200000,income,total,tax,910000,basic,life))):
    if route=='code':put(50,54+i*24,key);put(115,54+i*24,amount)
    else:put(50,54+i*24,key+'：'+str(amount))
   if premium is not None:put(50,236,tag);put(115,236,premium)
   # Independently include a separate G30 zero control; should never gain/lose value.
   if route=='code':put(50,258,'G30');put(115,258,'0')
   for i,label in enumerate(lines):put(50,342+i*26,label)
  d.save(pdf,garbage=4,deflate=True)
def load(p):
 with p.open(encoding='ascii',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))
results={}
with tempfile.TemporaryDirectory(dir=ROOT) as td:
 d=Path(td)
 for yr in (2025,2026):
  pdf=d/f'{yr}.pdf';build(pdf,yr);sha=hashlib.sha256(pdf.read_bytes()).hexdigest()
  wire=d/'import.tsv';wire.unlink(missing_ok=True);rows=all_page_rows(pdf,yr);write_batch_bridge(rows,wire);rows=load(wire);stages=[]
  for i in range(3):
   stages.append([dict(status=r['STATUS'],limit=r['REFERENCE_LIMIT'],reason=r['REASON'],warnings=r['EDIT_WARNINGS'],filing=r['FILING_LIMIT'],report=any(r[k] for k in REPORT_COLUMNS),premium={k:r[k] for k in r if k.startswith('EDIT_LIFE_') or k in ('EDIT_MEDICAL_CARE','EDIT_ANNUITY_NEW','EDIT_ANNUITY_OLD')}) for r in rows])
   if i==2:break
   prior=d/f'{i}-edit.tsv';target=d/f'{i}-out.tsv';target.unlink(missing_ok=True)
   with prior.open('w',encoding='ascii',newline='') as f:
    wr=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',extrasaction='ignore');wr.writeheader();wr.writerows(rows)
   recalculate_file(prior,target);rows=load(target)
  for i,(tag,name,premium,lines,route) in enumerate(CASES):
   e=m.extract(pdf,page_number=i+1)
   results[f'{yr}-{tag}-{name}']=dict(fields=e['fields'],warnings=e['warnings'],stages=[x[i] for x in stages],automatic=make_automatic_reference(e,yr)['status'],route=route)
  assert sha==hashlib.sha256(pdf.read_bytes()).hexdigest()
(ROOT/f'life-{lane}-{mode}.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
print(lane,mode,len(results))
