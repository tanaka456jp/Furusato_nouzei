from pathlib import Path
import sys,csv,json,collections,hashlib,shutil,tempfile,io
top=Path(__file__).resolve().parent.parent;tools=top/'b/candidate/tools';sys.path.insert(0,str(tools))
import municipality_hint as m,municipality_names as n
from test_municipality_mixed_tokens import frame
from test_municipality_hint import words_for
r=top/'root';ab=list(csv.DictReader((r/'ABR_20261217.csv').open(encoding='utf8')));estatrows=list(csv.reader((r/'estat_2026-12-26.csv').open(encoding='utf-8')));est={x[0]:x for x in estatrows[1:]}; codes={x['lg_code'][:5]:x for x in ab}
assert len(codes)==len(ab)==1918 and set(est)-set(codes)=={'13100'}
pairs=collections.defaultdict(lambda:collections.defaultdict(set))
for code, a in codes.items():
    s=est[code]; p=a['pref'];nm=a['city'];wd=a['ward'];county=a['county'];assert a['ablt_date']=='' and p==s[1]
    assert nm+wd== ((s[2]+s[4]) if s[4].endswith('区') and s[2].endswith('市') else (s[4] or s[2]))
    if wd:
        pairs[(p,nm+wd)][nm].add(code)
    elif county:
        pairs[(p,nm)][county+nm].add(code);pairs[(p,county+nm)][county+nm].add(code)
    else:
        pairs[(p,nm)][nm].add(code)
expect={(p,a,can) for (p,a),v in pairs.items() if len(v)==1 for can in v}
expect |= {('高知県','梼原町','高岡郡檮原町'),('高知県','高岡郡梼原町','高岡郡檮原町')}
assert set(n.MUNICIPAL_ENTRIES)==expect and len(expect)==2841
c=collections.Counter();examples=collections.defaultdict(list)
for p,alias,canon in sorted(expect):
    cat=m._class(canon);expected={'name':canon,'class':cat}
    if m.canonical_municipality_hint(expected)!=expected:raise AssertionError(canon)
    for sfx in ('','架空１番','架空市場通り'):
        h=m.municipality_from_address(p+alias+sfx)
        assert h is None or h==expected,(p,alias,sfx,canon,h)
        c[(sfx,bool(h))]+=1
        if not h and len(examples[sfx])<6: examples[sfx].append(p+alias)
conflicts=0
for known in ('京都府宇治市','東京都町田市','長崎県長崎市','岡山県早島町'):
    for unknown in ('京都府架空市','北海道架空郡未知町','福島県空白区','京都府','大阪府'):
        for order in (0,1):
            words=[known,unknown] if order==0 else [unknown,known]
            h=m.recipient_municipality_hint(frame([(92,55,words[0]),(210,55,words[1])]))
            if unknown not in ('京都府','大阪府'): assert h is None
            conflicts+=1
for x in (None,{},[],True, {'name':'非公開架空市','class':'STANDARD'},{'name':'京都市','class':'STANDARD'},{'name':'宇治市','class':[]},{'name':'京都市','class':None}):assert m.canonical_municipality_hint(x) is None
print(json.dumps({'master_lookup':len(expect),'code_count':len(codes),'suffixes':[(a,b,count) for (a,b),count in c.items()],'safe_false_neg_examples':examples,'conflict_samples':conflicts},ensure_ascii=False,indent=2))
