"""Actual product Python function and physical private TSV, local synthetic only."""
import json,sys,pathlib,csv,copy,tempfile,hashlib,ast
from collections import Counter
from automatic_slip_reference import make_automatic_reference
from bulk_salary_only import evaluate_page,pack_editor_source
import bulk_salary_only as bulk
import withholding_reader as reader
import two_up_withholding as twoup
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
from recipient_name import encode

def tax(income,ded):
    taxable=max(0,income-ded)//1000*1000
    for ceiling, pct, offset in ((1950000,5,0),(3300000,10,97500),(6950000,20,427500),(9000000,23,636000)):
        if taxable<=ceiling:return (taxable*pct//100-offset)*1021//100000*100
    raise ValueError
seeds=[
    (2026,2026,7000000,5200000,670000,1000000),
    (2026,2026,2000000,1260000,1040000,220000),
    (2026,2026,840000,100000,1040000,0),
    (2025,2026,6500000,4760000,680000,900000),
]
def ev(seed,fmt,warning):
    year,target,gross,income,basic,social=seed
    x={'year':year,'format':fmt,'municipality_hint':{'class':'STANDARD'},
       'fields':{'salary_gross':gross,'salary_reference':income,'deductions_reference':social+basic,
                 'social_insurance':social,'basic_reference':basic,'income_tax_withheld':tax(income,basic+social),'under16_count':0}}
    if warning!='__MISSING_WARNING__':x['warnings']=copy.deepcopy(warning)
    return x

if sys.argv[1]=='inventory':
    code,flags=reader.extract_codes([(20,50,42,60,'G73'),(50,50,56,60,'1'),(70,50,76,60,'2')])
    assert flags==['AMBIGUOUS_special_relative_subordinate_count']
    actual=set(reader.CODE_MAP.values())|set(reader.TEXT_MAP.values())|set(twoup.REGIONS)
    for prefix in ('AMBIGUOUS_','CONFLICT_','INVALID_LABELLED_','INVALID_MULTIFORM_','INVALID_MULTIFORM_MISSING_'):
        assert all(bulk.source_warning_codes([prefix+k])==[(prefix+k).upper()] for k in actual)
    prefixes=('INVALID_','CONFLICT_','AMBIGUOUS_','UNSUPPORTED_','UNVERIFIED_','YEAR_NOT_','OCR_REQUIRES','BLANK_','INCOMPLETE_OR')
    inventory=[]
    for module in (reader,twoup):
        for n in ast.walk(ast.parse(pathlib.Path(module.__file__).read_text())):
            if isinstance(n,ast.Constant) and type(n.value)is str and n.value.startswith(prefixes) and n.value==n.value.strip() and all(c.isascii() and (c.isalnum() or c=='_') for c in n.value):
                if bulk.source_warning_codes([n.value]) is None:inventory.append(n.value)
    assert bulk.source_warning_codes(flags)==[flags[0].upper()]
    assert bulk.source_editor_warning_codes(flags)==flags[0].upper()
    print(json.dumps({'enum':sorted(bulk._SOURCE_WARNING_CODES),'producer_dynamic_fields':len(actual),'literal_prefix_or_exceptions':sorted(set(inventory)), 'actual_G73_flags':flags,'actual_G73_wire':bulk.source_editor_warning_codes(flags)},ensure_ascii=False))
    raise SystemExit

matrix=json.load(open(sys.argv[2]))
observations=[]
for label,warning in matrix:
    for si,seed in enumerate(seeds):
        for fmt in ('PDF_TEXT','PDF_PAGE_SELECTED','STRUCTURED_TEXT','TEXT_LABELS'):
            x=ev(seed,fmt,warning); before=copy.deepcopy(x)
            auto=make_automatic_reference(x,seed[1]);assert x==before
            packed=pack_editor_source(x,seed[1])
            assert x==before
            # Direct path only for valid warning containers: baseline exceptions
            # on structured nested values are recorded rather than normalized.
            try: direct=evaluate_page(1,x)
            except Exception as e:direct={'raised':type(e).__name__}
            observations.append({'case':label,'seed':si,'fmt':fmt,'auto':auto,'wire':packed['EDIT_WARNINGS'],
                                 'edit_nonwarning':{k:v for k,v in packed.items() if k!='EDIT_WARNINGS'},'direct':direct})
# Actual manual input wire: keep unknowns syntactically valid, not erased by pack.
manual=[(label,w) for label,w in matrix if isinstance(w,list) and all(type(v)is str and v and len(v)<=64 and v.isascii() and all(c.isupper() or c.isdigit() or c=='_' for c in v) for v in w) and len('|'.join(w))<=250]
if hasattr(bulk,'G06_PREFIX'):
    t=bulk.G06_PREFIX+'2026_1670000'
    manual += [('g06_single',[t]),('g06_duplicate',[t,t]),('g06_conflict',[t,bulk.G06_PREFIX+'2026_1670001']),
               ('g06_year_mismatch',[bulk.G06_PREFIX+'2025_1670000']),('g06_malformed',[bulk.G06_PREFIX+'2026_01670000']),
               ('g06_plus_unknown',[t,'FAKE_PROVENANCE'])]
else:
    manual += [('g06_input_not_supported',['INVALID_EDITOR_ORIG_G06_2026_1670000'])]
physical=[]
with tempfile.TemporaryDirectory() as td:
  d=pathlib.Path(td)
  for offset in range(0,len(manual),75):
    part=manual[offset:offset+75]; path=d/'in.tsv';out=d/'out.tsv';second=d/'second.tsv'
    for q in (path,out,second):q.unlink(missing_ok=True)
    rows=[]
    for n,(label,warning) in enumerate(part,1):
        seed=seeds[0];x=ev(seed,'PDF_TEXT',[])
        packed=pack_editor_source(x,seed[1])
        packed['EDIT_WARNINGS']='|'.join(warning)
        rows.append({'PAGE':n,'RECIPIENT_NAME_HEX':encode('仮名 検証'),**packed})
    def write(path,rs):
        with path.open('x',newline='',encoding='ascii') as f:
            w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',lineterminator='\n');w.writeheader()
            for r in rs:w.writerow({k:r[k] for k in INPUT_COLUMNS})
    def load(path):
        with path.open(newline='',encoding='ascii') as f:return list(csv.DictReader(f,delimiter='\t'))
    write(path,rows);original=hashlib.sha256(path.read_bytes()).hexdigest()
    assert recalculate_file(path,out)==len(rows)
    assert hashlib.sha256(path.read_bytes()).hexdigest()==original
    actual=load(out);assert len(actual)==len(rows)
    write(second,actual);second_original=hashlib.sha256(second.read_bytes()).hexdigest()
    secondout=d/'secondout.tsv';secondout.unlink(missing_ok=True)
    assert recalculate_file(second,secondout)==len(rows)
    assert hashlib.sha256(second.read_bytes()).hexdigest()==second_original
    again=load(secondout)
    for (label,warning),r,s in zip(part,actual,again):
        assert r['RECIPIENT_NAME_HEX']==s['RECIPIENT_NAME_HEX']
        physical.append({'case':label,'first':{k:v for k,v in r.items() if k!='PAGE'},'again':{k:v for k,v in s.items() if k!='PAGE'}})
# The producer may generate a G06 source-specific tag for a PDF only;
# a syntactically exact injected tag from the source warning list is not accepted.
g=[]
if hasattr(bulk,'G06_PREFIX'):
    token=bulk.G06_PREFIX+'2026_1670000';x=ev(seeds[0],'PDF_TEXT',[])
    for label,w,reason,fmt in [
        ('generated',[],'SOURCE_DEDUCTIONS_INCONSISTENT','PDF_TEXT'),
        ('injected',[token],None,'PDF_TEXT'),
        ('injected_plus_known',[token,'UNVERIFIED_SOURCE_ONLY'],None,'PDF_TEXT'),
        ('no_tag_structured',[],'SOURCE_DEDUCTIONS_INCONSISTENT','STRUCTURED_JSON')]:
        x=ev(seeds[0],fmt,w);g.append([label,pack_editor_source(x,2026,source_reason=reason)['EDIT_WARNINGS']])
print(json.dumps({'direct':observations,'physical':physical,'g06_source':g},ensure_ascii=False))
