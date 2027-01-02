"""Independently generated native PDFs, actual reader/import + two TSV replays."""
import pathlib,tempfile,csv,sys,json,hashlib
import fitz
sys.path.insert(0,str(pathlib.Path(sys.argv[1]).resolve()))
from withholding_reader import extract
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
from bulk_salary_only import all_page_rows,write_batch_bridge
cases=[]
for tag in ('G28','G45'):
 for kind in ('absent','plain_zero','blank','unit_only','zero_yen','zero_question','zero_minus','zero_plus','zero_other_digit',
              'duplicate_exact','short_letters','numeric_continuation','punctuation_suffix','long_aligned','long_far','remarks_long','neighbor_code','neighbor_e03'):
  cases.append((tag,kind))
with tempfile.TemporaryDirectory(prefix='furu-d-1235-quake-') as tmp:
 d=pathlib.Path(tmp);p=d/'synthetic.pdf';font=fitz.Font('cjk').buffer
 with fitz.open() as doc:
  for tag,kind in cases:
   pg=doc.new_page(width=595.28,height=841.89);pg.insert_font(fontname='FixtureCJK',fontbuffer=font)
   def put(x,y,s,sz=10):
    pg.insert_text((x,y),s,fontname='FixtureCJK',fontsize=sz)
   put(50,25,'令和８年分 給与所得の源泉徴収票')
   for i,(code,num) in enumerate((('G04','7000000'),('G05','5200000'),('G06','1670000'),('G08','284300'),('G26','1000000'),('G46','670000'))):
    y=60+i*26;put(50,y,code);put(115,y,num)
   y=220
   if kind!='absent':
    label={'short_letters':tag+'AB','numeric_continuation':tag+'0','punctuation_suffix':tag+'-','long_aligned':tag+'REPORT','long_far':tag+'REPORT','remarks_long':tag+'REPORT'}.get(kind,tag)
    x=360 if kind in ('long_far','remarks_long') else 50
    if kind=='remarks_long':put(300,y,'摘要：')
    put(x,y,label)
    if kind=='unit_only':put(x+66,y,'円')
    elif kind!='blank':put(x+66,y,'0')
    suffix={'zero_yen':'円','zero_question':'?','zero_minus':'−','zero_plus':'+','zero_other_digit':'2'}.get(kind)
    if suffix:put(x+95,y,suffix)
    if kind=='duplicate_exact':put(50,y+32,tag);put(115,y+32,'0')
    if kind=='neighbor_code':put(198,y,'G29' if tag=='G28' else 'G43');put(260,y,'0')
    if kind=='neighbor_e03':put(198,y,'E03');put(260,y,'合成匿名')
   put(40,600,'SYNTHETIC ONLY')
  doc.save(p)
 digest=hashlib.sha256(p.read_bytes()).hexdigest()
 rows=all_page_rows(p,2026);assert len(rows)==len(cases)
 def compact(r):return [r['STATUS'],r['REASON'],r['REFERENCE_LIMIT'],r['EDIT_WARNINGS']]
 out=[]
 for i,(tag,kind) in enumerate(cases,1):
  e=extract(p,page_number=i)
  out.append(dict(tag=tag,kind=kind,fields=[e.get('fields',{}).get('earthquake_deduction_reference'),e.get('fields',{}).get('old_long_premium_reference')],warnings=e['warnings'],stages=[compact(rows[i-1])]))
 for step in range(2):
  ip=d/(f'e{step}.tsv');op=d/(f'o{step}.tsv')
  with ip.open('x',encoding='ascii',newline='') as stream:
   w=csv.DictWriter(stream,fieldnames=INPUT_COLUMNS,delimiter='\t',lineterminator='\n',extrasaction='ignore');w.writeheader();w.writerows(rows)
  recalculate_file(ip,op)
  with op.open(encoding='utf-8-sig',newline='') as stream:rows=list(csv.DictReader(stream,delimiter='\t'))
  for a,row in zip(out,rows):a['stages'].append(compact(row))
 assert hashlib.sha256(p.read_bytes()).hexdigest()==digest
 print(json.dumps(out,ensure_ascii=False,indent=2))
