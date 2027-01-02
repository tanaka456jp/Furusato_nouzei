"""Independent physical OOXML + formula value test on synthetic rows only."""
import sys,pathlib,json
from openpyxl import Workbook,load_workbook
ROOT=pathlib.Path(__file__).resolve().parents[1]
# Root exact AST extractor only; cases and workbook authored independently.
sys.path.insert(0,str(ROOT/'furu-jan2-1235-root'))
from prove_year_summary import formula
CASES={
'blank':[],
'normal': [('X',1,2026,2026),('Y',2,2026,2026)],
'blank_source':[('X',1,2026,2026),('Y',2,None,2026)],
'blank_target':[('X',1,2026,2026),('Y',2,2026,None)],
'error_source':[('X',1,2026,2026),('Y',2,'#N/A',2026)],
'error_target':[('X',1,2026,2026),('Y',2,2026,'#VALUE!')],
'error_id':[('X',1,2026,2026),('Y','#N/A',2026,2026)],
'error_name_no_id':[('X',1,2026,2026),('#N/A',None,2026,2026)],
'text_id':[('X',1,2026,2026),('Y','2',2026,2026)],
'bool_id':[('X',1,2026,2026),('Y',True,2026,2026)],
'missing_named_id':[('X',1,2026,2026),('Y',None,2026,2026)],
'orphan_different_year':[('X',1,2026,2026),(None,None,2025,2025)],
'claimed_orphan_only':[(None,None,2026,2026)],
'sparse_num_id':[(None,2,2026,2026)],
'unknown_2027':[('X',1,2026,2026),('Y',2,2027,2027)],
'text_year':[('X',1,2026,2026),('Y',2,'2026','2026')],
'known_both':[('X',1,2025,2026),('Y',2,2026,2025)],
'zero_id':[('X',0,2026,2026)],
'negative_id':[('X',-1,2026,2026)],
'nonintegral_id':[('X',1.5,2026,2026)],
'duplicate_b':[('X',1,2026,2026),('Y',1,2026,2026)],
}
def make(src,path):
 f=formula(src);wb=Workbook();wb.remove(wb.active)
 for case,data in CASES.items():
  s=wb.create_sheet(case);s['A3']=f;s['D4']='=COUNT(B6:B105)'
  for r,item in enumerate(data,6):
   for col,value in zip((1,2,12,3),item):
    if value is not None:s.cell(r,col,value)
 wb.save(path);wb.close()
def audit(path):
 wb=load_workbook(path,data_only=True)
 return {s.title:[s['A3'].value,s['D4'].value] for s in wb}
if __name__=='__main__':
 if sys.argv[1]=='make': make(sys.argv[2],sys.argv[3])
 else: print(json.dumps(audit(sys.argv[2]),ensure_ascii=False,indent=2))
