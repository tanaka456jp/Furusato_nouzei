from review import *
import importlib.util
from make_native_source_guard_fixture import make_pdf as prior_guard_fixture
def filehash(p): 
 b=p.read_bytes();return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\x00'+b).hexdigest()
file_dir=P.parent/'furu-27-1235-b'/'tools'
old_p=P.parent/'furu-27-1235-root'/'candidate'/'tools'/'bulk_salary_only.py'
sp=importlib.util.spec_from_file_location('old_bulk_salary',old_p);old=importlib.util.module_from_spec(sp);sp.loader.exec_module(old)
def exps(path,expecteds,scope):
 observed=(r['STATUS'],r['REFERENCE_LIMIT']) if False else ''
 return
def main():
 print('oldImportBlob',filehash(old_p),'newImportBlob',filehash(file_dir/'bulk_salary_only.py'),'newEditorBlob',filehash(file_dir/'batch_manual_edit.py'))
 with tempfile.TemporaryDirectory(dir=P) as s:
  w=Path(s); p=w/'sources.pdf';pdf(p)
  for ver,importer in [('new',all_page_rows),('old',old.all_page_rows)]:
   rows=importer(p,2026);old_wires={};print('source',ver,[(c[0],r['STATUS'],r['REASON']) for c,r in zip(cases,rows)])
   for cycle in range(3):
    rows=round_(w,rows,f'{ver}{cycle}',lambda i: {'EDIT_SALARY_REFERENCE':5020000,'EDIT_SOCIAL_INSURANCE':680000+cycle})
    print('edited',ver,cycle,[(c[0],r['STATUS'],r['REFERENCE_LIMIT']) for c,r in zip(cases,rows)])
    if ver=='new':
     for c,r in zip(cases,rows):
      if c[0] in ('healthy','mask_good','mask_good_nog05'):assert r['STATUS']=='PROVISIONAL' and r['REFERENCE_LIMIT']=='113000'
      else:assert r['STATUS']=='HOLD' and all(not r.get(field) for field in ('REFERENCE_LIMIT','FILING_LIMIT','FILING_TRIAL_DONATION','FILING_TRIAL_BURDEN',*REPORT_COLUMNS))
   if ver=='old':assert rows[1]['STATUS']=='PROVISIONAL' and rows[1]['REFERENCE_LIMIT']=='113000'
  p=w/'guard.pdf';prior_guard_fixture(p)
  for ver,importer in [('new',all_page_rows),('old',old.all_page_rows)]:
   rows=importer(p,2026)
   print('before',ver, [(r['REASON'],r['EDIT_WARNINGS']) for r in rows]);rr=round_(w,rows,ver+'guard',lambda i:{'EDIT_LIFE_NEW':5000} if i==3 else {})
   print('after',ver,[(r['REASON'],r['REFERENCE_LIMIT']) for r in rr]);rr=round_(w,rr,ver+'revert',lambda i:{'EDIT_LIFE_NEW':''} if i==3 else {})
   print('revert',ver,[(r['REASON'],r['REFERENCE_LIMIT']) for r in rr])
   if ver=='old':assert all(r['REASON']=='EDIT_SOURCE_REIMPORT_REQUIRED' for r in rr[1:])
   else:assert rr[3]['REASON']=='MORTGAGE_LIFE_PREMIUM_REVIEW'
if __name__=='__main__':main()
