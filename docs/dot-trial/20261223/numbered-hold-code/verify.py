from pathlib import Path
import sys, tempfile, re, hashlib, json, csv, platform
sys.path.insert(0,str(Path('../furu-next-20261223-1157/base/tools').resolve()))
import bulk_salary_only as bs, fitz
from test_native_personal_relief import NativePersonalReliefMarks as FX
f=FX();f.setUpClass()
root=Path('../furu-next-20261223-1157'); fixed=json.loads((root/'manifest.json').read_text())
def blob(data): return hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()
for path,h in fixed.items():
 b=(root/'base'/path).read_bytes(); assert blob(b)==h,path
 if path!='vba/TaxLawUpdater.bas': assert b==(root/'candidate'/path).read_bytes(),path
vpath='vba/TaxLawUpdater.bas';old=(root/'base'/vpath).read_text(encoding='utf-8-sig');new=(root/'candidate'/vpath).read_text(encoding='utf-8-sig')
expected={'PDF_G26_INCLUDED_REVIEW','PDF_G46_AMOUNT_REVIEW','PDF_G47_AMOUNT_REVIEW','UNDER16_REVIEW_REQUIRED'}
def norm(v):return ' '.join(v.replace(' _\n',' ').split())
assert not re.search(r'(?im)^Option Compare (Text|Database)',new)
helper=re.search(r'(?ms)^Private Function BatchWireReasonAllowed\(.*?^End Function$',new).group()
body=norm(helper)
cases=body.split('Select Case code Case ')[1].split(' BatchWireReasonAllowed = True End Select')[0]
declared=set(re.findall('"([A-Z0-9_]+)"',cases))
assert declared==expected and len(re.findall('"[A-Z0-9_]+"',cases))==4
assert body==('Private Function BatchWireReasonAllowed(ByVal status As String, ByVal code As String) As Boolean '
 'If Len(code) = 0 Or Len(code) > 64 Then Exit Function If Not (code Like "*[!A-Z_]*") Then '
 'BatchWireReasonAllowed = True Exit Function End If If StrComp(status, "HOLD", vbBinaryCompare) <> 0 Then '
 'Exit Function Select Case code Case '+cases+' BatchWireReasonAllowed = True End Select End Function')
orig=re.search(r'(?ms)^        If Len\(CStr\(pieces\(9\)\)\) = 0 Or _.*?Like "\*\[!A-Z_\]\*" Then$',old).group()
assert norm(orig)=='If Len(CStr(pieces(9))) = 0 Or Len(CStr(pieces(9))) > 64 Or CStr(pieces(9)) Like "*[!A-Z_]*" Then'
inserted=new[new.index("' Existing ASCII reason grammar;"):new.index('Private Function BatchReasonLabel')]
assert inserted.strip().endswith(helper)
assert new.replace(inserted,'',1).replace('        If Not BatchWireReasonAllowed(status, CStr(pieces(9))) Then',orig,1)==old
loader=old[old.index('Public Function LoadBatchFromTsv('):];assert loader.index(orig)<loader.index('rows.Add record')<loader.index('Set target = ThisWorkbook.')<loader.index('target.Range("A6:V105").ClearContents')
assert 'On Error GoTo Failed' in loader and 'Err.Raise vbObjectError + 357' in loader
legacy=lambda status,reason: 1<=len(reason)<=64 and re.fullmatch('[A-Z_]+',reason) is not None
revised=lambda status,reason: legacy(status,reason) or (status=='HOLD' and reason in declared)
def parsed(rows,temp):
 path=Path(temp)/'fiction.tsv';bs.write_batch_bridge(rows,path)
 with path.open(encoding='ascii',newline='') as t:return list(csv.DictReader(t,delimiter='\t'))
def allowall(rows,gate):return all(gate(r['STATUS'],r['REASON']) for r in rows)
with_ok=[]; bsamples=[]; clean_shapes=[]
code={'G26':'PDF_G26_INCLUDED_REVIEW','G46':'PDF_G46_AMOUNT_REVIEW','G47':'PDF_G47_AMOUNT_REVIEW'}
for kind in ('G26','G46','G47','clean'):
 for side in (0,1):
  with fitz.open() as d, tempfile.TemporaryDirectory(dir='.') as temp:
   for i in (0,1):
    pg=d.new_page(width=595.28,height=841.89)
    f._put(pg,50,25,'令和８年分 給与所得の源泉徴収票',11)
    fields=[('G04',3200000),('G05',2160000),('G06',1350000),('G08',41300),('G26',310000),('G46','1?4' if i==side and kind=='G46' else 1040000)]
    if i==side and kind=='G47': fields.append(('G47','10?'))
    for j,(tag,v) in enumerate(fields):
     f._put(pg,50,50+j*25,tag,11,'helv');f._put(pg,110,50+j*25,str(v),11,'helv')
    if i==side and kind=='G26':
     f._put(pg,75,136,'内',7);f._put(pg,110,136,'100000',9,'helv')
   path=Path(temp)/'fiction.pdf';d.save(path,garbage=4,deflate=True)
   rows=parsed(bs.all_page_rows(path,2026),temp); assert len(rows)==2
   if kind!='clean':
    bad=rows[side];good=rows[1-side]; assert (bad['REASON'],bad['STATUS'],bad['REFERENCE_LIMIT'],bad['FILING_LIMIT'])==(code[kind],'HOLD','','')
    assert all(not bad[k] for k in bs.REPORT_COLUMNS);assert good['STATUS']=='PROVISIONAL' and good['REFERENCE_LIMIT'] 
    assert not allowall(rows,legacy) and allowall(rows,revised)
    with_ok.append((kind,side,good))
   else:
    assert allowall(rows,legacy) and allowall(rows,revised);clean_shapes=rows
for k,i,row in with_ok:assert row==clean_shapes[1-i] # all wire cells unchanged in unaffected row
base={'year':2026,'format':'STRUCTURED_JSON','warnings':[],'fields':{'salary_gross':3200000,'salary_reference':2160000,'deductions_reference':1350000,'income_tax_withheld':41300,'social_insurance':310000,'basic_reference':1040000,'under16_count':31}}
for idx in (0,1):
 normal={**base,'fields':{**base['fields'],'under16_count':0}}
 rows=[bs.evaluate_page(i+1,(base if i==idx else normal)) for i in range(2)]
 with tempfile.TemporaryDirectory(dir='.') as td: r=parsed(rows,td)
 assert r[idx]['REASON']=='UNDER16_REVIEW_REQUIRED' and r[idx]['STATUS']=='HOLD' and not r[idx]['REFERENCE_LIMIT']
 assert r[1-idx]['STATUS']=='PROVISIONAL' and r[1-idx]['REFERENCE_LIMIT'] and not allowall(r,legacy) and allowall(r,revised)
normals=['A','UNKNOWN_LEGACY','_','Z'*64,'SOURCE_TAX_NOT_RECONCILED','SALARY_ONLY_HYPOTHESIS']
mut=set(['','Z'*65,'_0','９','a0','A0','A9','PDF_G00','IA___1','X１Y','1','A|B','A+B'])
for k in expected:
 for i,c in enumerate(k):
  for char in '0123456789Ａ_-Z an#':
   t=k[:i]+char+k[i+1:]
   if t!=k:mut.add(t)
 mut.update([k+'X',k+'0',k.lower(),k[1:],k+' '])
m=0
for status in ('HOLD','PROVISIONAL'):
 for reason in normals:assert legacy(status,reason) and revised(status,reason)
 for reason in sorted(mut|expected):
  a=legacy(status,reason);b=revised(status,reason)
  assert (b!=a)==(status=='HOLD' and reason in expected);m+=1
results={'review':'REVIEWED: candidate source + Linux synthetic producer + scoped old/new VBA reason-gate model only','fixed':'f32208359c7a326815767c6475f82386a5156049','base_blob':fixed[vpath],'candidate_blob':blob((root/'candidate'/vpath).read_bytes()),'fixed_manifest_checked':len(fixed),'two_person_real_synthetic_detector_pdfium_and_tsv_writer':{'old_blocked_new_reason_gate_accepts':6,'clean_controls':2,'unaffected_normal_entire_wire_row_exact_matches':6},'evaluator_and_native_v1_writer_under16_mixed_both_orders':2,'numeric_HOLD_only_exception_codes':sorted(expected),'adversarial_code_status_comparisons':m,'legacy_controls':2*len(normals),'no_other_vba_changes':True,'qt_or_excel_vba_windows_ui': 'NOT_RUN','real_customer_records':'NOT_USED','actual_tax_compliance':'NOT_REVIEWED','full_VBA_batch_acceptance':'NOT_RUN; model evaluates reason gate and verifies unchanged surrounding source only'}
Path('REVIEW_RESULT.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n');print(json.dumps(results,ensure_ascii=False))
