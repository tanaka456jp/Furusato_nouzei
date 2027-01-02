"""Actual physical single-slip synthetic PDF/full source reader differential."""
from pathlib import Path
import fitz,json,subprocess,sys,tempfile
root=Path(__file__).parent
CASES=('overlap_reverse','overlap_same_start','overlap_one_glyph','strong_overlay','adjacent_ambiguous',
       'small_gap_ambiguous','baseline_shift_ambiguous','normal_single','normal_split','normal_wide_gap',
       'normal_latin','normal_latin_split','normal_latin_tight','normal_partial_role','known_role',
       'missing_anchor','offrow_overlap')
def make(path,size,kind):
    with fitz.open() as d:
        p=d.new_page(width=595,height=842)
        def put(x,y,t,fs=size,font=None):
            t=str(t);p.insert_text((x,y),t,fontsize=fs,
                fontname=font or ('japan' if any(ord(c)>127 for c in t) else 'helv'))
        put(55,62,'令和8年分',12);put(243,63,'給与所得の源泉徴収票',12)
        put(282,114,'支払を受ける者',9);put(47,160,'氏名')
        if kind!='missing_anchor':put(77,160,'E03')
        x=77+size*1.8+9
        a,b='合成甲乙','合成丙丁'
        if kind=='overlap_reverse':put(x+size*2,160,a);put(x,160,b)
        elif kind=='overlap_same_start':put(x,160,a);put(x,160,b)
        elif kind=='overlap_one_glyph':put(x,160,a);put(x+size*3,160,b)
        elif kind=='strong_overlay':put(x,160,a);put(x+size*.7,160,b)
        elif kind=='adjacent_ambiguous':put(x,160,a);put(x+size*4,160,b)
        elif kind=='small_gap_ambiguous':put(x,160,a);put(x+size*4+3,160,b)
        elif kind=='baseline_shift_ambiguous':put(x,160,a);put(x+size*4,160+size*.35,b)
        elif kind=='normal_single':put(x,160,'合成太郎')
        elif kind=='normal_split':put(x,160,'合成');put(x+size*2,160,'太郎')
        elif kind=='normal_wide_gap':put(x,160,'合成');put(x+size*2+9,160,'太郎')
        elif kind=='normal_latin':put(x,160,'AV Watanabe')
        elif kind=='normal_latin_split':put(x,160,'AV');put(x+size*1.38,160,'Tanaka')
        elif kind=='normal_latin_tight':put(x,160,'AV');put(x+size*1.22,160,'Tanaka')
        elif kind=='normal_partial_role':put(x,160,'合成代表')
        elif kind=='known_role':put(x,160,a);put(x+size*4,160,'代表取締役')
        elif kind=='offrow_overlap':put(x,160,a);put(x+size*2,160+size*.9,b)
        else:put(x,160,a)
        put(334,160,'代表取締役')
        put(47,548,'氏名');put(100,548,'架空子丁')
        for i,(code,value) in enumerate(zip(('G04','G05','G06','G08','G26','G46'),(7000000,5200000,1670000,0,1000000,670000),strict=True)):
            put(50,208+i*22,code,9);put(115,208+i*22,value,12)
        for y,c,v in ((365,'G29',278500),(390,'G35',1),(415,'G36',300000)):
            put(50,y,c,9);put(115,y,v,12)
        for xx,token in zip((50,83,119,147,175),('N01','令和','6','1','1'),strict=True):
            put(xx,465,token,10)
        put(50,605,'SYNTHETIC ONLY - NO PERSONAL DATA',9)
        d.save(path)
worker=r'''
import json,sys,pathlib
sys.path.insert(0,sys.argv[1])
from withholding_reader import extract,pdf_content
from recipient_name import decode
rows=[]
for path in sorted(pathlib.Path(sys.argv[2]).glob('*.pdf')):
    opt=extract(path,include_recipient_name=True)
    plain=extract(path)
    name=decode(opt.pop("recipient_name_hex",""))
    assert 'recipient_name_hex' not in plain
    assert opt==plain,(path.name,opt,plain)
    # Exact actual full reader outputs w/o names unchanged by opt-in.
    rows.append([path.name,name,plain])
print(json.dumps(rows,ensure_ascii=False))
'''
def run(tools,dir):
 p=subprocess.run([sys.executable,'-c',worker,str(tools),str(dir)],capture_output=True,text=True)
 if p.returncode:raise RuntimeError(str(tools)+' '+p.stderr[-4000:])
 return dict((name,(recipient,report)) for name,recipient,report in json.loads(p.stdout))
rows=[]
with tempfile.TemporaryDirectory(prefix='furu-name-geometry-') as tmp:
    td=Path(tmp)
    for size in (7,10,12):
        for case in CASES:make(td/(f'{size}-{case}.pdf'),size,case)
    for lane in ('formal','pr9'):
        old=run(root/lane/'base/tools',td)
        new=run(root/lane/'v2/tools',td)
        assert old.keys()==new.keys()
        for name in old:
            size,kind=name[:-4].split('-',1)
            a,oldrep=old[name];b,newrep=new[name]
            assert oldrep==newrep,(lane,name,'tax/nonname report changed')
            result='unchanged'
            if kind in ('overlap_reverse','overlap_same_start','overlap_one_glyph'):
                if a is not None:
                    assert b is None,(lane,name,a,b)
                    result='new_overlap_hold'
                else:assert b is None;result='prior_hold'
            elif kind in ('strong_overlay','known_role','missing_anchor','offrow_overlap'):
                assert b==a,(lane,name,a,b)
                result='prior_hold' if a is None else 'residual_unresolved'
            elif 'ambiguous' in kind:
                assert a==b and a is not None,(lane,name,a,b)
                result='residual_unresolved'
            else:
                assert a==b and a is not None,(lane,name,a,b)
                result='normal_preserved'
            rows.append({'lane':lane,'case':kind,'size':int(size),'old_name_present':a is not None,'new_name_present':b is not None,'result':result})
summary={
 'paired_full_pdf_readers':len(rows),'overprinted_name_false_assignment_removed':sum(x['result']=='new_overlap_hold' for x in rows),
 'normal_names_preserved':sum(x['result']=='normal_preserved' for x in rows),
 'prior_hold_preserved':sum(x['result']=='prior_hold' for x in rows),
 'indistinguishable_or_unresolved':sum(x['result']=='residual_unresolved' for x in rows),
 'nonname_reports_identical':len(rows),
}
(root/'RESULT_V2.json').write_text(json.dumps({'summary':summary,'rows':rows},indent=2)+'\n')
print(summary)
