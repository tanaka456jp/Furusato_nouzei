"""Physical OOXML cached formula vs inert string; no Excel/VBA evaluation or tax calculation."""
from pathlib import Path
from tempfile import TemporaryDirectory
from collections import Counter
from itertools import product
from hashlib import sha1
import json,re
import xlsxwriter
from openpyxl import load_workbook

here=Path(__file__).parent
def blob(p):
    b=p.read_bytes();return sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
assert blob(here/'v2.bas')=='1c495084c367cd4a8cc82c739e65d6a960ed45ab'
assert blob(here/'v3.bas')=='d4e719d5f87a7f5c429e4294d9b5494538934335'
assert blob(here/'v3test.py')=='124a9e2c22711660d959830d89b257e970650150'
PAGES=4
TOTAL_SLOTS=100
VALID='検証 仮名'
PLACEHOLDER='氏名未判読'

# These are only literals with known encoder outcomes; not an Excel or Unicode
# emulation. In particular, "=" text and a real formula differ in OOXML.
def valid_name(value):
    return value in (VALID,PLACEHOLDER,'ALPHA','架空 修正')
patterns={'blank':None,'long':'架'*41,'digits':'123','bad-symbol':'架@空','inert-equals':'=1+1',
          'name-formula':'=1+1','name-formula-text':'="検証 仮名"','name-formula-empty':'=""',
          'placeholder':PLACEHOLDER,'ordinary-correction':'架空 修正'}

def make(path,style,field=None,affected=0,variant=None):
    book=xlsxwriter.Workbook(path)
    overview=book.add_worksheet('一括計算一覧');editor=book.add_worksheet('一括入力修正')
    blank_format=book.add_format({'num_format':'General'})
    if style=='SRC2':overview.write_string(3,23,f'SRC2_BATCH|{PAGES}')
    for page in range(1,PAGES+1):
        row=page+4
        overview.write_number(row,1,page);editor.write_number(row,1,page);editor.write_string(row,0,VALID)
        editor.write_string(row,5,'PDF_PAGE_SELECTED')
        warning=f'WARNING_{page}' # no source warning invented or removed
        editor.write_string(row,6,warning)
        if style=='SRC2':overview.write_string(row,23,f'SRC2|{page}|PDF_PAGE_SELECTED|{warning}')
        elif style=='SRC1':overview.write_string(row,23,'SRC1|'+warning)
        # A selected-row old reference result is not promoted by any gate.
        overview.write_string(row,9,'HOLD／要確認' if page%2 else '参考額（仮）')
        if page%2==0:overview.write_number(row,8,41000)
    row=affected+4
    if field=='name':
        literal=patterns[variant]
        if variant=='name-formula':editor.write_formula(row,0,literal,None,2)
        elif variant=='name-formula-text':editor.write_formula(row,0,literal,None,VALID)
        elif variant=='name-formula-empty':editor.write_formula(row,0,literal,None,'')
        elif literal is None:editor.write_blank(row,0,None,blank_format)
        else:editor.write_string(row,0,literal)
    elif field=='overview-page':
        if variant=='formula':overview.write_formula(row,1,'=1+1',None,affected)
        elif variant=='wrong':overview.write_number(row,1,affected+1)
        elif variant=='missing':overview.write_blank(row,1,None,blank_format)
    elif field=='editor-page':
        if variant=='formula':editor.write_formula(row,1,'=1+1',None,affected)
        elif variant=='wrong':editor.write_number(row,1,affected+1)
        elif variant=='missing':editor.write_blank(row,1,None,blank_format)
    elif field=='snapshot':
        if variant=='formula':overview.write_formula(row,23,'=""',None,f'SRC2|{affected}|PDF_PAGE_SELECTED|WARNING_{affected}')
        elif variant=='wrong':
            if style=='SRC2':overview.write_string(row,23,f'SRC2|{affected+1}|PDF_PAGE_SELECTED|WARNING_{affected}')
            else:overview.write_string(row,23,'SRC1|OTHER')
        elif variant=='missing':overview.write_blank(row,23,None,blank_format)
    elif field=='warning':
        if variant=='formula':editor.write_formula(row,6,'="WARNING"',None,f'WARNING_{affected}')
        else:editor.write_string(row,6,'MUTATED_WARNING')
    elif field=='format':
        if variant=='formula':editor.write_formula(row,5,'="PDF_PAGE_SELECTED"',None,'PDF_PAGE_SELECTED')
        else:editor.write_string(row,5,'PDF_TEXT')
    elif field=='marker':
        if variant=='formula':overview.write_formula(3,23,'="SRC2_BATCH|4"',None,'SRC2_BATCH|4')
        elif variant=='count':overview.write_string(3,23,'SRC2_BATCH|3')
    book.close()

def get(path):
    raw=load_workbook(path,data_only=False);cache=load_workbook(path,data_only=True)
    def cell(ws,row,col):
        x=raw[ws].cell(row,col);y=cache[ws].cell(row,col)
        return (y.value,x.data_type=='f')
    result=[]
    for page in range(1,TOTAL_SLOTS+1):
        row=page+5
        result.append({name:cell(sheet,row,col) for name,sheet,col in (
            ('name','一括入力修正',1),('overview-page','一括計算一覧',2),
            ('editor-page','一括入力修正',2),('snapshot','一括計算一覧',24),
            ('format','一括入力修正',6),('warning','一括入力修正',7),
            ('status','一括計算一覧',10),('limit','一括計算一覧',9))})
    mark=cell('一括計算一覧',4,24)
    raw.close();cache.close()
    return mark,result

def val(r,x):return r[x][0]
def formula(r,x):return r[x][1]
def identity(r,page,need_name=True):
    if formula(r,'overview-page') or formula(r,'editor-page') or val(r,'overview-page')!=page or val(r,'editor-page')!=page:return False
    return not need_name or (not formula(r,'name') and valid_name(val(r,'name')))

def mapper(marker):
    v,f=marker
    if f:return None
    if not v:return 0
    if not re.fullmatch(r'SRC2_BATCH\|(?:[1-9][0-9]?|100)',str(v)):return None
    return int(v.rsplit('|',1)[1])

def population(mark,rows,mode):
    n=mapper(mark)
    if n is None:return False
    if n==0:return True # V2 and V3 legacy early exit.
    for i,r in enumerate(rows,1):
        if formula(r,'snapshot'):return False
        if i<=n:
            if not identity(r,i,need_name=mode=='v2') or not val(r,'snapshot'):return False
            if mode=='v4' and formula(r,'name'):return False
        else:
            if val(r,'snapshot') or val(r,'overview-page') or val(r,'editor-page'):return False
    return True

def meta(mark,r,page):
    n=mapper(mark)
    if n is None or any(formula(r,k) for k in ('snapshot','format','warning')):return False
    fmt=val(r,'format');warning=val(r,'warning');snapshot=val(r,'snapshot')
    if fmt not in ('PDF_PAGE_SELECTED','PDF_TEXT') or not re.fullmatch(r'[A-Z0-9_|]{0,250}',warning or ''):return False
    if n:
        return page<=n and snapshot==f'SRC2|{page}|{fmt}|{warning}'
    if snapshot:return snapshot=='SRC1|'+warning
    return 'EDITOR_ORIG_' not in warning

def one(mark,rows,page,mode):
    found=[i for i,r in enumerate(rows,1) if val(r,'editor-page')==page]
    r=rows[page-1]
    return found==[page] and identity(r,page) and population(mark,rows,mode) and meta(mark,r,page)

def all_rows(mark,rows,mode):
    return population(mark,rows,mode) and all(identity(r,i) and meta(mark,r,i) for i,r in enumerate(rows[:PAGES],1))

stats=Counter()
with TemporaryDirectory() as t:
    path=Path(t)/'fixture.xlsx'
    for style in ('SRC2','SRC1','unmarked'):
      fixtures=[(None,0,None)]
      for page in range(1,PAGES+1):
       fixtures += [('name',page,k) for k in patterns]
       fixtures += [(field,page,k) for field in ('overview-page','editor-page','snapshot') for k in ('formula','wrong','missing')]
       fixtures += [(field,page,k) for field in ('warning','format') for k in ('formula','wrong')]
      # Unused tail formula has no active-name guard in V2 and is an explicit residual.
      fixtures += [('name',PAGES+1,'name-formula-text'),('name',TOTAL_SLOTS,'name-formula-empty'),
                   ('snapshot',PAGES+1,'formula'),('editor-page',PAGES+1,'wrong')]
      if style=='SRC2':fixtures += [('marker',0,'formula'),('marker',0,'count')]
      for field,affected,variant in fixtures:
        make(path,style,field,affected,variant);mark,rows=get(path)
        stats['actual_xlsx']+=1
        allstate=[all_rows(mark,rows,mode) for mode in ('v2','v3','v4')]
        assert allstate[0]==allstate[1]==allstate[2]
        stats['bulk_invariant']+=1
        if variant in ('blank','missing'):
            assert val(rows[affected-1],field) is None
            stats['physical_blank_erasure']+=1
        if field=='name' and variant in ('inert-equals','name-formula','name-formula-text','name-formula-empty'):
            r=rows[affected-1]
            assert formula(r,'name')==(variant!='inert-equals')
            if variant=='name-formula-text':assert val(r,'name')==VALID
            stats['actual_formula_vs_text']+=1
        for page in range(1,PAGES+1):
            a,b,c=[one(mark,rows,page,mode) for mode in ('v2','v3','v4')]
            stats['single_cases']+=1
            if style!='SRC2':
                assert a==b==c;stats['legacy_route_unchanged']+=1
            elif b and not a:
                assert field=='name' and affected!=page and affected<=PAGES
                if formula(rows[affected-1],'name'):
                    assert not c;stats['v3_formula_regression_removed']+=1
                else:
                    assert c;stats['only_plain_invalid_sibling_restored']+=1
            else:
                assert a==b==c
                stats['other_SRC2_invariant']+=1
            if c and field=='name' and affected>PAGES and style=='SRC2':
                stats['unused_tail_formula_residual']+=1
            # Never assign a numerical limit; this scope merely determines if
            # the existing reference handoff can proceed.
            field_state=(val(rows[page-1],'status'),val(rows[page-1],'limit'))
            assert field_state==('HOLD／要確認',None) if page%2 else field_state==('参考額（仮）',41000)
print(json.dumps(dict(stats),indent=2))
