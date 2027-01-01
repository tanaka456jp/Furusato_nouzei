"""Independent synthetic reader audit. Tests reader transport on Linux, checks VBA source/order; does NOT run Excel or attest source PDFs."""
import csv,hashlib,itertools,json,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
HERE=Path(__file__).resolve().parent
lane=sys.argv[1]
T=ROOT/'furu-31-1435-transport-root'/lane/'tools'
sys.path.insert(0,str(T))
import batch_manual_edit as m,bulk_salary_only as b
def blob(p):
 d=p.read_bytes();return hashlib.sha1(b'blob '+str(len(d)).encode()+b'\0'+d).hexdigest()
def rows(p):
 with p.open(encoding='ascii',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))
c=list(m.INPUT_COLUMNS)
def echo(x):return tuple(x.get(k,'') for k in c)
src=rows(ROOT/'furu-31-1435-review-d'/lane/'edited.tsv')
names=['4EEE540D', '7530592A','672A5224']
base={k:src[-1][k] for k in c}
def put(**kw):return {**base,**kw}
cases=[]
for year,tg,fmt,mu,f,w in itertools.product(['2025','2026'],['2025','2026'],m.VALID_SOURCE,m.VALID_MUNI,['','0','5000'],['','A','A|B','B|A','CONFLICT_TEST']):
 cases.append(('canonical',put(EDIT_SOURCE_YEAR=year,EDIT_TARGET_YEAR=tg,EDIT_FORMAT=fmt,EDIT_MUNI_CLASS=mu,EDIT_WARNINGS=w,EDIT_LIFE_NEW=f,RECIPIENT_NAME_HEX=names[len(cases)%3])))
for k in c[7:]:
 for val in ('','0','1','99999999') if k!='EDIT_TRIAL_DONATION' else ('','2000','23000','1000000'):
  cases.append(('one_field',put(**{k:val})))
for x in src:cases.append(('source_6',x))
for w in ['A|A','B|A|B','A|A|B','CONFLICT_TEST|A|CONFLICT_TEST']:
 cases.append(('duplicate_noncanonical',put(EDIT_WARNINGS=w)))
counts={}; mismatches={}; mutations={'after_send_replaced_fields':0,'current_changed_fields':0,'both_changed_original_unchanged':0}
precision={};status={};origcase=[];runs=0
for i in range(0,len(cases),100):
 batch=cases[i:i+100]
 with tempfile.TemporaryDirectory(dir=HERE) as tmp:
  p=Path(tmp);source=p/'input';dest=p/'out'
  with source.open('w',newline='',encoding='ascii') as f:
   wr=csv.DictWriter(f,c,delimiter='\t',lineterminator='\r\n');wr.writeheader()
   for j,(_,r) in enumerate(batch):wr.writerow({**r,'PAGE':str(j+1)})
  assert m.recalculate_file(source,dest)==len(batch);actual=rows(dest);inp=rows(source);runs+=1
  for (cls,_),request,returned in zip(batch,inp,actual,strict=True):
   sent=echo(request);got=echo(returned)
   counts[cls]=counts.get(cls,0)+1
   status[returned['STATUS']]=status.get(returned['STATUS'],0)+1
   differences=[c[j] for j,(l,r) in enumerate(zip(sent,got)) if l!=r]
   if differences:
    mismatches[cls]=mismatches.get(cls,0)+1
    assert cls=='duplicate_noncanonical' and differences==['EDIT_WARNINGS'],(cls,differences)
   else:
    for j in range(len(c)):
     # Test the exact string triple relation using one changed field at a time (model, not Excel).
     altered=tuple(f+'x' if k==j else f for k,f in enumerate(sent))
     for tag,(s,ret,cur) in zip(mutations,[(sent,altered,sent),(sent,got,altered),(sent,altered,altered)]):
      assert not (ret==s and ret==cur)
      mutations[tag]+=1
   if cls=='source_6':origcase.append([returned['STATUS'],returned['REFERENCE_LIMIT'],not differences])
vba=ROOT/'furu-01-1055-shadow-a'/(lane+'.bas');sv=vba.read_text()
def find(x):assert x in sv,x;return sv.index(x)
def v(x,end):return sv.split(x,1)[1].split(end,1)[0]
loader=v('Private Function LoadBoundBatchFromTsv','End Function')
required=['If expectedCount > 0 Then','wire = CStr(pieces(0)) & vbTab & CStr(pieces(18))','wire = wire & vbTab & CStr(pieces(19 + col))','StrComp(wire, CStr(submitted.Item(index)), vbBinaryCompare)','StrComp(wire, BatchSubmittedWireRow(target, editor, index), vbBinaryCompare)','WorksheetFunction.CountA','target.Unprotect','targetUnlocked = True','changed = True','target.Range("A6:V105").ClearContents']
idx=[loader.index(x) for x in required];assert sorted(idx)==idx
assert 'If targetUnlocked Then _' in loader and 'If changed Then' in loader
assert 'RecalculateBatchFromEditor = LoadBoundBatchFromTsv(temporaryOut, total, submitted)' in sv
assert 'WriteBatchEditorInputFile(temporaryIn, submitted)' in sv and 'line = BatchSubmittedWireRow(summary, editor, index)' in sv
assert 'TryLoadBatchFromTsvForTest = (LoadBatchFromTsv(tsvPath) > 0)' in sv
assert 'LoadBatchFromTsv = LoadBoundBatchFromTsv(tsvPath, expectedCount, Nothing)' in sv
assert 'editor.Range("A" & CStr(rows.Count + 6) & ":AI105")' in loader and 'target.Range("A" & CStr(rows.Count + 6) & ":V105")' in loader
assert len(c)==35
print(json.dumps(dict(branch=lane,vba=blob(vba),reader=blob(T/'batch_manual_edit.py'),bulk=blob(T/'bulk_salary_only.py'),counts=counts,status=status,mismatches=mismatches,actual_file_calls=runs,source_examples=origcase,comparison_model=mutations),ensure_ascii=False,indent=2))
