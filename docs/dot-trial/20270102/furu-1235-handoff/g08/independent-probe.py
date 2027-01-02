"""Independent actual synthetic source PDF -> edited private TSV -> replay.
Does not authenticate raw source or change legal formula.
"""
import sys,pathlib,tempfile,csv,json,hashlib
sys.path.insert(0,str(pathlib.Path(sys.argv[1]).resolve()))
from test_g08_source_replay import build_pdf
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
from bulk_salary_only import all_page_rows
with tempfile.TemporaryDirectory(prefix='g08-reimport-d-') as tmp:
 d=pathlib.Path(tmp);pdf=d/'synthetic.pdf';build_pdf(pdf)
 source=all_page_rows(pdf,2026);good=source[0];bad=source[1]
 assert good['STATUS']=='PROVISIONAL' and bad['STATUS']=='HOLD'
 prefix='INVALID_EDITOR_G08_';canon=prefix+'V2_2026_284300_1670000_MISSING'
 cases=[
 ('canonical_reimport',prefix+'REIMPORT','PDF_TEXT',{}),
 ('selected_reimport',prefix+'REIMPORT','PDF_PAGE_SELECTED',{}),
 ('legacy_v1','INVALID_EDITOR_SOURCE_G08_V1_2026_284300','PDF_TEXT',{}),
 ('leading_zero',prefix+'V2_2026_0284300_1670000_MISSING','PDF_TEXT',{}),
 ('unknown_version',prefix+'V7_2026_284300_1670000_MISSING','PDF_PAGE_SELECTED',{}),
 ('duplicate_valid',canon+'|'+canon,'PDF_TEXT',{}),
 ('reserved_nonsense',prefix+'ALIEN','PDF_TEXT',{}),
 ('old_plus_current','INVALID_EDITOR_SOURCE_G08_OLD|'+canon,'PDF_TEXT',{}),
 ('ordinary_unmarked','','PDF_TEXT',{}),
 ('valid_v2',canon,'PDF_TEXT',{}),
 ('mixed_warning',prefix+'REIMPORT|AMBIGUOUS_EARTHQUAKE_DEDUCTION_REFERENCE','PDF_TEXT',{}),
 ('invalid_source_guard',prefix+'REIMPORT|INVALID_EDITOR_SOURCE_METADATA','PDF_TEXT',{}),
 ('legacy_priority',prefix+'REIMPORT|INVALID_EDITOR_LEGACY_SOURCE_REIMPORT','PDF_TEXT',{}),
 ('missing_required',prefix+'REIMPORT','PDF_PAGE_SELECTED',{'EDIT_SALARY_GROSS':''}),
 ('known_mismatch',bad['EDIT_WARNINGS'],'PDF_TEXT',{}),
 ('known_mismatch_correction',bad['EDIT_WARNINGS'],'PDF_TEXT',{'EDIT_SALARY_GROSS':'7001112','EDIT_SALARY_REFERENCE':'5201000'}),
 ]
 rows=[]
 for page,(name,marker,mode,change) in enumerate(cases,1):
  r=dict(bad if name.startswith('known_mismatch') else good)
  r.update(PAGE=page,EDIT_WARNINGS=marker,EDIT_FORMAT=mode,**change);rows.append(r)
 out=[dict(case=c[0],stages=[]) for c in cases]
 for step in range(2):
  ip=d/f'i{step}.tsv';op=d/f'o{step}.tsv'
  with ip.open('x',encoding='ascii',newline='') as f:
   w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',lineterminator='\n',extrasaction='ignore');w.writeheader();w.writerows(rows)
  before=hashlib.sha256(ip.read_bytes()).hexdigest()
  recalculate_file(ip,op)
  assert before==hashlib.sha256(ip.read_bytes()).hexdigest()
  with op.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f,delimiter='\t'))
  for a,r in zip(out,rows):a['stages'].append([r[k] for k in ('STATUS','REASON','TOTAL_DEDUCTIONS','REFERENCE_LIMIT','SOURCE_TAX','EDIT_WARNINGS')])
 print(json.dumps(out,ensure_ascii=False,indent=2))
