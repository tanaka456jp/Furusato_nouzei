from pathlib import Path
import sys,subprocess,json,csv
B=Path(__file__).resolve().parent
def rd(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))
def run(T,S,D):
 subprocess.run([sys.executable,'-B',str(T/'withholding_reader.py'),'--input',str(S),'--output',str(D),'--batch-recalculate'],check=True,capture_output=True)
lane,sv=sys.argv[1:3]; T=(B/lane/'tools').resolve(); e=B/sv
cols=json.loads(subprocess.check_output([sys.executable,'-B','-c','import batch_manual_edit as b,json;print(json.dumps(b.INPUT_COLUMNS))'],cwd=T,text=True))
def edit(src,dst,fix):
 with dst.open('w',encoding='ascii',newline='') as o:
  w=csv.DictWriter(o,cols,delimiter='\t',lineterminator='\n',extrasaction='ignore');w.writeheader()
  for i,row in enumerate(src,1):w.writerow({**row,**fix,'PAGE':i})
first=rd(e/'result.tsv')
for p in [2,3]:
 inp=e/f'round{p}.tsv';out=e/f'round{p}o.tsv'; edit(first,inp,{});run(T,inp,out); nex=rd(out)
 keys=('STATUS','REFERENCE_LIMIT','EDIT_WARNINGS','REASON')
 assert [tuple(r[k] for k in keys) for r in first]==[tuple(r[k] for k in keys) for r in nex];first=nex
tag='INVALID_EDITOR_ORIG_G06_';r=first[4]
assert r['REFERENCE_LIMIT']=='33000' and tag in r['EDIT_WARNINGS']; inp=e/'flip.tsv';out=e/'flipr.tsv';edit([r],inp,{'EDIT_SPOUSE_DEDUCTION_REFERENCE':'0'});run(T,inp,out);assert rd(out)[0]['STATUS']=='HOLD' and not rd(out)[0]['REFERENCE_LIMIT']
old=B/('oldcum' if 'formal' in lane else 'oldmin');inp=e/'legacy.tsv';out=e/'legacyr.tsv';edit([rd(old/'import.tsv')[0]],inp,{'EDIT_SPOUSE_DEDUCTION_REFERENCE':'0'});run(T,inp,out);legacy=rd(out)[0];print(lane,len(first), 'rows stable for 2 additional cycles + valid→bad blocked; historic untagged:',legacy['STATUS'],legacy['REFERENCE_LIMIT'])
