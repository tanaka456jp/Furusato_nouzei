"""Independent source-population and selected-person gate model. Not Excel/VBA execution."""
from pathlib import Path
import json,re,copy,itertools,hashlib
P=Path(__file__).resolve().parent
src=json.loads((P/'actual.json').read_text())['imported']

def xvalue(r):return f"SRC2|{r['PAGE']}|{r['EDIT_FORMAT']}|{r['EDIT_WARNINGS']}"
N=len(src)

def rows():
 return [dict(page=int(r['PAGE']),epage=int(r['PAGE']),pformula=False,eformula=False,name='架空入力'+('甲','乙','丙','丁')[i],nformula=False,x=xvalue(r),xformula=False,format=r['EDIT_FORMAT'],warning=r['EDIT_WARNINGS'],gformula=False,ffmula=False,status=r['STATUS'],reason=r['REASON']) for i,r in enumerate(src)]+[dict(page='',epage='',pformula=False,eformula=False,name='',nformula=False,x='',xformula=False,format='',warning='',gformula=False,ffmula=False,status='',reason='') for _ in range(100-N)]

def marker_count(marker):
 if marker in ('',None): return 0
 if not re.fullmatch(r'SRC2_BATCH\|(?:[1-9]|[1-9][0-9]|100)',marker): raise ValueError('marker')
 return int(marker.split('|')[1])

def vb_name_allowed(name):
 if name=='氏名未判読':return True
 if not isinstance(name,str) or not 1<=len(name)<=40 or not name.strip(' ') or name[0]=='-':return False
 return all(13312<=ord(c)<=40959 or 0x3040<=ord(c)<=0x30ff or 0x41<=ord(c)<=0x5a or 0x61<=ord(c)<=0x7a or 0xc0<=ord(c)<=0x24f or ord(c) in (0x3005,0x3006,0x30fb,0xb7,0x20,0x2d) for c in name)

def name_ok(r):return not r['nformula'] and vb_name_allowed(r['name'])
def page_ok(r,p):return not r['pformula'] and not r['eformula'] and r['page']==p and r['epage']==p

def population(rs,marker,mode,expected_count=0,marker_formula=False):
 if marker_formula:return False
 try:n=marker_count(marker)
 except ValueError:return False
 if not n:return True
 if expected_count and expected_count!=n:return False
 for i,r in enumerate(rs,1):
  if r['xformula']:return False
  if i<=n:
   if not page_ok(r,i) or not r['x'] or (mode=='old' and not name_ok(r)) or (mode=='v4' and r['nformula']):return False
  else:
   if r['x'] or r['page']!='' or r['epage']!='':return False
 return True

def snapshot(r,page,marker):
 if r['xformula'] or r['gformula'] or r['ffmula']:return False
 try:n=marker_count(marker)
 except ValueError:return False
 if not isinstance(r['warning'],str) or not re.fullmatch(r'[A-Z0-9_|]{0,250}',r['warning']):return False
 if r['format'] not in ('PDF_TEXT','PDF_PAGE_SELECTED','STRUCTURED_JSON','STRUCTURED_TEXT','TEXT_LABELS',''):return False
 if n:
  if not 1<=page<=n:return False
  if r['x']!=f'SRC2|{page}|{r["format"]}|{r["warning"]}':return False
 elif r['x']:
  if r['x']!='SRC1|'+r['warning']:return False
 elif '|EDITOR_ORIG_' in '|'+r['warning']:
  return False
 # Explicit preserved G46 re-import gate. A source-specific legacy HOLD
 # auto-adds reimport warning where appropriate rather than clear it; this
 # model reports admitted handoff, not an accepted limit or formula result.
 if r['status']=='HOLD' and r['reason']=='MORTGAGE_BASIC_DEDUCTION_REVIEW' and 'INVALID_EDITOR_LEGACY_SOURCE_REIMPORT' not in r['warning'].split('|'):return False
 return True

def single(rs,page,marker='SRC2_BATCH|4',mode='old',marker_formula=False):
 # BatchPersonRow lookup only allows exactly one existing logical number,
 # followed by strict row-specific page + name validation.
 found=[i for i,r in enumerate(rs,1) if r['epage']==page]
 if found!=[page] or not page_ok(rs[page-1],page) or not name_ok(rs[page-1]):return False
 return population(rs,marker,mode,marker_formula=marker_formula) and snapshot(rs[page-1],page,marker)

def full(rs,marker='SRC2_BATCH|4',mode='old',count=4):
 if not population(rs,marker,mode,count):return False
 return all(page_ok(r,i) and name_ok(r) and snapshot(r,i,marker) for i,r in enumerate(rs[:count],1))

records=[]
def record(kind,label,rs,target,expected_old,expected_new,marker='SRC2_BATCH|4',marker_formula=False):
 old=single(rs,target,marker,'old',marker_formula);v3=single(rs,target,marker,'new',marker_formula);new=single(rs,target,marker,'v4',marker_formula)
 assert (old,v3)==(expected_old,expected_new),(kind,label,target,old,new,expected_old,expected_new)
 assert new == (v3 and (marker == '' or not any(r['nformula'] for r in rs[:N]))), (kind,label,target,v3,new)
 records.append(dict(group=kind,case=label,target=target,old=old,v3=v3,new=new,full_before=full(rs,marker,'old') if not marker_formula else False,full_after=full(rs,marker,'v4') if not marker_formula else False))
 assert records[-1]['full_before']==records[-1]['full_after']

# Four mixed-state configurations, for every target and every independently
# selected sibling. Include exact old-valid unread placeholder and real edits.
invalid=[('blank','',False),('digit','123',False),('formula','架空',True),('forbidden','架空@',False),('overlong','架'*41,False),('hyphen','-架空',False),('newline','架\n空',False)]
for target,other in itertools.permutations(range(1,5),2):
 # G46 marked legacy reimport in these actual rows, so metadata-only handoff
 # can be admitted but must not derive a verified amount (model uses source gate).
 assert single(rows(),target,'SRC2_BATCH|4','old')
 for label,bad,formula in invalid:
  for target_bad,other_bad in itertools.product([False,True],repeat=2):
   rs=rows()
   if target_bad:rs[target-1].update(name=bad,nformula=formula)
   if other_bad:rs[other-1].update(name=bad,nformula=formula)
   record('mixed_names',f'{label}-sibling{other}-target{target_bad}-other{other_bad}',rs,target,not(target_bad or other_bad),not target_bad)
 for value in ('氏名未判読','架空 修正','ALPHA'):
  rs=rows();rs[target-1]['name']=value;rs[other-1]['name']=value
  record('valid_name_edits',value,rs,target,True,True)
 # Other person identity/structure damage must still block selected handoff.
 for key,value in [('epage',target),('epage',''),('page',''),('page',other+1),('pformula',True),('eformula',True),('x',''),('xformula',True)]:
  rs=rows();rs[other-1][key]=value
  record('global_structure',f'{key}:{value}-other{other}',rs,target,False,False)
 # Nonempty locally malformed X of another row is not globally authenticated
 # by old or new designs; target still has its own check. Do not expand scope.
 rs=rows();rs[other-1]['x']='CORRUPT_NONEMPTY';record('other_local_residual',f'other{other}',rs,target,True,True)

for target in range(1,5):
 for key,value in [('x',''),('x','INVALID'),('xformula',True),('gformula',True),('ffmula',True),('warning',''),('warning','MUTATED'),('format','PDF_TEXT'),('epage',''),('pformula',True),('eformula',True)]:
  rs=rows();rs[target-1][key]=value
  record('target_binding',f'{key}:{value}',rs,target,False,False)
 for marker in ('SRC2_BATCH|0','SRC2_BATCH|01','SRC2_BATCH|101','SRC2_BATCH|5','SRC2_BATCH|3','INVALID'):
  record('marker_damage',marker,rows(),target,False,False,marker)
 record('marker_damage','formula',rows(),target,False,False,marker_formula=True)
 # Marker erased alone: per-target SRC2 is not mistaken for legacy SRC1.
 record('marker_damage','erased',rows(),target,False,False,'')
 for key,value in [('x','extra'),('xformula',True),('epage',5),('page',5)]:
  rs=rows();rs[4][key]=value;record('tail_damage',key,rs,target,False,False)
 # Old saved rows retain preexisting treatment; no automatic backfill.
 rs=rows()
 for r in rs[:4]:r['x']='SRC1|'+r['warning']
 record('legacy','SRC1_intact',rs,target,True,True,'')
 rs[target-1]['warning']='';record('legacy','SRC1_warning_erased',rs,target,False,False,'')
 rs=rows()
 for r in rs[:4]:r['x']=''
 expected=target!=2
 record('legacy','empty_snapshot',rs,target,expected,expected,'')
 # Removing marker and X but also all source warning is a known source
 # authenticity limit; no assertion of resistance to coordinated modification.

print(json.dumps({'cases':len(records),'old_false_stops_restored':sum(not r['old'] and r['new'] for r in records),'v3_formula_false_admits_to_hold':sum(r['v3'] and not r['new'] for r in records),'old_pass_retained':sum(r['old'] and r['new'] for r in records),'both_blocked':sum(not r['old'] and not r['new'] for r in records),'full_batch_decisions_unchanged':all(r['full_before']==r['full_after'] for r in records),'groups':{g:sum(r['group']==g for r in records) for g in sorted({r['group'] for r in records})},'records':records},ensure_ascii=False,indent=2))
