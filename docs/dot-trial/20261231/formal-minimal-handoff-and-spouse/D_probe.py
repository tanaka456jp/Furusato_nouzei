"""Independent native-slip reproductive tests: PDFium actual source -> batch, edit replay and single automatic."""
import csv, hashlib, json, os, subprocess, sys, tempfile
from pathlib import Path
import fitz
wd=Path(__file__).resolve().parent
name='配偶者の合計所得'
base=(('G04','3200000'),('G05','2160000'),('G06','1350000'),('G08','41300'),('G26','310000'),('G46','1040000'))
# Each scenario independent; objects are synthetic. Adjacent lead/trail controls are distinct slips.
cases=[('before_clean',None,[]),('noG_positive',None,['500000']),('noG_zero',None,['0']),('noG_full_positive',None,['５００，０００']),('noG_blank',None,['']),('noG_malformed',None,['確認中']),('noG_negative',None,['-250']),('noG_nonintegral',None,['3.5']),('noG_unit',None,['200,000円']),('noG_conflict',None,['1','2']),('noG_repeat',None,['4','4']),('noG_mixed',None,['?','0']),('unreadableG_positive','?', ['1']),('blankG_positive','', ['1']),('noG_ascii_colon',None,['ascii']),('noG_split',None,['split']),('noG_unrelated',None,['other']),('noG_no_colon',None,['plain']),('code_only_positive','500000',[]),('code_only_zero','0',[]),('same_code','500000',['500,000']),('different_code','500000',['600,000']),('different_zero','0',['500,000']),('matching_zero','0',['0']),('tax_independent_hold',None,['priorhold']),('noG_no_colon_spouse_larger',None,['longlabel']),('hidden_obj',None,['hidden500']),('white_obj',None,['white500']),('posterior_cover',None,['covered500']),('after_clean',None,[])]
def write_pdf(p):
 font=fitz.Font('cjk').buffer
 with fitz.open() as doc:
  for scenario,g,vals in cases:
   pg=doc.new_page(width=595,height=842); pg.insert_font(fontname='CJKF',fontbuffer=font)
   def put(x,y,t,j=False,style=0,color=(0,0,0)):
    pg.insert_text((x,y),t,fontname='CJKF' if j else 'helv',fontsize=9,render_mode=style,color=color)
   put(30,40,'令和８年分 給与所得の源泉徴収票',True)
   for i,(k,v) in enumerate(base):put(40,75+22*i,k);put(100,75+22*i,v)
   if g is not None:put(40,222,'G43');put(99,222,g)
   for i,s in enumerate(vals):
    y=260+i*23
    if s=='ascii':put(45,y,name+': 520,000',True)
    elif s=='split':put(45,y,name+'：',True);put(179,y,'400000')
    elif s=='other':put(45,y,'給与の合計所得： 500000',True)
    elif s=='plain':put(45,y,name+'  500,000',True)
    elif s=='longlabel':put(45,y,name+'金額：500000',True)
    elif s=='priorhold':put(45,y,'源泉徴収税額：51000',True);put(45,y+15,name+'：500000',True)
    elif s=='hidden500':put(45,y,name+'：500000',True,3)
    elif s=='white500':put(45,y,name+'：500000',True,color=(1,1,1))
    elif s=='covered500':
     put(45,y,name+'：500000',True);pg.draw_rect(fitz.Rect(40,y-13,240,y+3),color=None,fill=(1,1,1))
    else:put(45,y,name+'：'+s,True)
  doc.save(p,garbage=4,deflate=True)
def proc(exe,args):return subprocess.run([sys.executable,'-B',str(exe),*map(str,args)],capture_output=True,text=True,check=True)
def rd(p):return list(csv.DictReader(p.open(encoding='utf-8-sig'),delimiter='\t'))
def hashbyte(p):
 s=p.read_bytes();return hashlib.sha1(b'blob '+str(len(s)).encode()+b'\0'+s).hexdigest()
def run(tools,version):
 p=wd/'source.pdf'
 with tempfile.TemporaryDirectory() as td:
  tmp=Path(td);dest=tmp/'batch.tsv';reader=tools/'withholding_reader.py'
  proc(reader,['--input',p,'--output',dest,'--batch-bridge','--batch-target-year','2026']);batch=rd(dest);assert len(batch)==len(cases)
  cols=json.loads(subprocess.check_output([sys.executable,'-B','-c','import json,batch_manual_edit as b;print(json.dumps(b.INPUT_COLUMNS))'],cwd=tools,text=True))
  edit=tmp/'edit.tsv'
  with edit.open('w',encoding='ascii',newline='') as f:
   w=csv.DictWriter(f,fieldnames=cols,extrasaction='ignore',delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(batch)
  dest=tmp/'after.tsv';proc(reader,['--input',edit,'--output',dest,'--batch-recalculate']);rebatch=rd(dest)
  # In-process import is candidate-specific because each invocation of this file is dedicated to one checkout.
  sys.path.insert(0,str(tools)); import withholding_reader as wr, automatic_slip_reference as auto
  rows={}
  with fitz.open(p) as doc:
   for i,(scenario,g,vs) in enumerate(cases):
    with fitz.open() as one:
     one.insert_pdf(doc,from_page=i,to_page=i);sx=tmp/(str(i)+'.pdf');one.save(sx)
    x=wr.extract(sx)
    if i==0:
     assert x['status']=='READY_FOR_EXCEL_CROSSCHECK'
    auto_out=auto.make_automatic_reference(x,2026)
    rows[scenario]=dict(single=x['status'],flags=x['warnings'],fields=x['fields'],auto=auto_out,batch=batch[i],edit=rebatch[i])
  result=dict(input_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),blobs={f.name:hashbyte(f) for f in tools.glob('*.py') if not f.name.startswith('test')},results=rows)
  (wd/(version+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=1))
  for k,v in rows.items(): print(k,v['single'],v['auto'],v['batch']['STATUS'],v['edit']['STATUS'],v['batch']['REFERENCE_LIMIT'],v['flags'])
if __name__=='__main__':
 if sys.argv[1]=='make':write_pdf(wd/'source.pdf')
 else:run(Path(sys.argv[2]).resolve(),sys.argv[1])
