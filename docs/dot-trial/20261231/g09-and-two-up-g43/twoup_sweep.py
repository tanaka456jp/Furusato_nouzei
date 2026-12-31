from pathlib import Path
import sys,json
from probe import grid,ink,fitz,S,D
positions=list(range(323,420,6))
def make():
 with fitz.open() as doc:
  for x in positions:
   page=doc.new_page(width=841.89,height=595.28)
   grid(page,0,'架空検証甲');grid(page,418.1,'架空検証乙');ink(page,x,514,S+'：237500',8)
  doc.save(D/'sweep.pdf',garbage=4,deflate=True)
def run():
 sys.path.insert(0,str(Path(sys.argv[2]).resolve()))
 from withholding_reader import extract
 from automatic_slip_reference import make_automatic_reference
 p=D/'sweep.pdf'
 rs=[]
 for ix,x in enumerate(positions):
  pair=[]
  for slot in (1,2):
   ex=extract(p,2*ix+slot,True)
   a=make_automatic_reference(ex,2026)
   pair.append([a.get('limit'),ex['warnings']])
  rs.append([x,pair])
 (D/(sys.argv[1]+'-sweep.json')).write_text(json.dumps(rs,ensure_ascii=False));print([(x,p[0][0],p[1][0]) for x,p in rs])
if __name__=='__main__':
 if sys.argv[1]=='make':make()
 else:run()
