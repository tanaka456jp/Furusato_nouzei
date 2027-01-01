import sys,csv,pathlib,json
from collections import Counter
p=pathlib.Path(__file__).parent
sys.path.insert(0,str(pathlib.Path(sys.argv[1]).resolve()))
from bulk_salary_only import all_page_rows
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
lane=sys.argv[2]
a=json.loads((p.parent/f"{lane}-A3.json").read_text()); b=json.loads((p.parent/f"{lane}-B.json").read_text())
by_b={x['case']:x for x in b}
# Actual existing full synthetic PDF, selected G29-focused rows only for two replay calls.
import pymupdf
indices=[i for i,x in enumerate(a) if x["case"].startswith(("G29","ordinary")) or x["case"] in ["high_normal","G35_sign","G36_leftlong"]]
cases=[a[i] for i in indices];subset=p/f"{lane}-subset.pdf"
with pymupdf.open(p.parent/f"files-{lane}-A3"/"matrix.pdf") as src,pymupdf.open() as doc:
 for i in indices:doc.insert_pdf(src,from_page=i,to_page=i)
 if subset.exists():subset.unlink()
 doc.save(subset)
rows=all_page_rows(subset,target_year=2026);assert len(rows)==len(cases)
res=[]
for stage in range(3):
 for x,r in zip(cases,rows,strict=True):
  case=x['case'];expect=x[f'stage{stage}']
  if case in ['G29_absent','G29_blank','G29_unitonly']:expect=by_b[case][f'stage{stage}']
  # Same result bytes on status/limit; warning text may be enriched by A.
  observed=(r['STATUS'],str(r['REFERENCE_LIMIT'])); expected=(expect['STATUS'],str(expect['REFERENCE_LIMIT']))
  assert observed==expected,(lane,case,stage,observed,expected)
  res.append(dict(case=case,stage=stage,status=observed[0],limit=observed[1]))
 if stage<2:
  inp=p/f'{lane}-{stage}-in.tsv';out=p/f'{lane}-{stage}-out.tsv'
  if out.exists():out.unlink()
  with inp.open('w',encoding='ascii',newline='') as f:
   w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,extrasaction='ignore',delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(rows)
  recalculate_file(inp,out)
  with out.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f,delimiter='\t'))
print(lane,len(cases),len(res),Counter(x['status'] for x in res))
(p/f'{lane}.json').write_text(json.dumps(res,indent=2))
