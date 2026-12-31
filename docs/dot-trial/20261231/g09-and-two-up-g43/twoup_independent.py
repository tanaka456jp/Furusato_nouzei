from pathlib import Path
import sys,csv,json,hashlib,io,tempfile
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'furu-31-1235-relief-d'))
from slots import ink,grid,fitz
S='配偶者の合計所得'
cases=[('clean',[(None,None),(None,None)]),('left',[(None,S+'：237500'),(None,None)]),('right',[(None,None),(None,S+'：678900')]),('both',[(None,S+'：237500'),(None,S+'：678900')]),('malformed',[(None,S+'：37,55'),(None,S+'：0')]),('matched-v-conflict',[('237500',S+'：237500'),('678900',S+'：237500')]),('both-caption',[(None,S),(None,S+'：')]),('page-break-cross',[(None,None),(None,None)]),('unknown-label',[(None,'対象外の'+S+'：237500'),(None,None)]),('last-left',[(None,S+'：237500')])]
def make():
 with fitz.open() as doc:
  for ix,(name,panels) in enumerate(cases):
   p=doc.new_page(width=841.89,height=595.28)
   for i,(credit,label) in enumerate(panels):
    sh=[0,418.1][i];grid(p,sh,['架空試験甲','架空試験乙'][i])
    if credit:ink(p,sh+236,328,credit,8)
    if label:ink(p,sh+35,510,label,8)
   if name=='page-break-cross':ink(p,365,510,S+'：237500',8)
  doc.save(D/'synthetic.pdf',deflate=True,garbage=4)
def main():
 p=D/'synthetic.pdf';tool=Path(sys.argv[2]).resolve();sys.path.insert(0,str(tool))
 from bulk_salary_only import all_page_rows
 from batch_manual_edit import INPUT_COLUMNS,recalculate_file
 from withholding_reader import extract
 hs=lambda:hashlib.sha256(p.read_bytes()).hexdigest()
 before=hs();rows=all_page_rows(p,2026);out=[]
 with tempfile.TemporaryDirectory(dir=D) as tmp:
  src=Path(tmp)/'input.tsv';dst=Path(tmp)/'out.tsv'
  with src.open('w',encoding='ascii',newline='') as f:
   w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,extrasaction='ignore',delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(rows)
  recalculate_file(src,dst);edited=list(csv.DictReader(dst.open(encoding='utf-8-sig'),delimiter='\t'))
  for ix,(row,ed) in enumerate(zip(rows,edited)):
   ex=extract(p,ix+1,True);out.append(dict(case=cases[ix//2][0] if ix//2<len(cases) else '?',slot=ix%2+1,fields=ex['fields'],warnings=ex['warnings'],name=row['RECIPIENT_NAME_HEX'],status=row['STATUS'],limit=row['REFERENCE_LIMIT'],edit=ed['STATUS'],edit_limit=ed['REFERENCE_LIMIT']))
 assert before==hs();(D/(sys.argv[1]+'.json')).write_text(json.dumps({'pdf':before,'result':out},ensure_ascii=False,indent=1))
 print([(r['case'],r['slot'],r['limit'],r['edit_limit'],[w for w in r['warnings'] if 'spouse' in w.lower()]) for r in out])
if __name__=='__main__':
 if sys.argv[1]=='make':make()
 else:main()
