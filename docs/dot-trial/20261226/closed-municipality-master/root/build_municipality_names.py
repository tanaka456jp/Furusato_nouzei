"""Offline generator of closed candidate namespace from pinned public government exports.
Source: e-Stat, 市区町村を探す, date 2026-01-01 and 2026-12-26; MIC R6.1.1.
No user address or tax data; no network; the downloaded CSV is not a residence proof.
"""
import csv, collections, hashlib, json, re, zipfile, io
from pathlib import Path
from openpyxl import load_workbook
ROOT=Path(__file__).resolve().parent
H={"2026-01-01":"04a8276417ffba077065e75a9e3aae5b79327734adf0f7b4bec206468f3a73b2","2026-12-26":"815a12c3b6b713a3637355193c62b86001b9f394e06442d616d54008a575186a"}
HEADER=['標準地域コード','都道府県','政令市･郡･支庁･振興局等','政令市･郡･支庁･振興局等（ふりがな）','市区町村','市区町村（ふりがな）','廃置分合等施行年月日','廃置分合等情報有無','都市種別']
def read(d):
    b=(ROOT/f'estat_{d}.csv').read_bytes(); assert hashlib.sha256(b).hexdigest()==H[d]
    rows=list(csv.reader(b.decode('utf-8').splitlines()));assert rows[0]==HEADER
    rr=rows[1:];assert len(rr)==1919 and all(len(r)==9 and re.fullmatch('[0-9]{5}',r[0]) for r in rr)
    assert len({r[0] for r in rr})==1919 and len({r[1] for r in rr})==47
    return rr
before,after=(read(d) for d in H)
assert all((a[:6]+a[8:])==(b[:6]+b[8:]) for a,b in zip(before,after))
assert sum(a!=b for a,b in zip(before,after))==4
mic=ROOT/'MIC_R6_1_1.xlsx'; assert hashlib.sha256(mic.read_bytes()).hexdigest()=='7d04c8a7f6a6e76a7823a0414a8422bf2b26bb6070766971df76eab58ea6ff78'
w=load_workbook(mic,read_only=True,data_only=True); source_mic={}
for sheet in w:
    for r in sheet.iter_rows(min_row=2,values_only=True):
        if not r[0] or not r[2]:continue
        c=str(r[0]).zfill(6); assert re.fullmatch('[0-9]{6}',c)
        k=c[:5]; v=(r[1],r[2]);assert k not in source_mic or source_mic[k]==v;source_mic[k]=v
assert len(source_mic)==1918
abr_zip=(ROOT/'ABR_20261217.zip').read_bytes(); assert hashlib.sha256(abr_zip).hexdigest()=='a0f7612cc1f220abc260a9b43842e9e0c9c6e4e8b283a9d1a8dfd9cd58abacba'
with zipfile.ZipFile(io.BytesIO(abr_zip)) as z:
    assert z.namelist()==['mt_city_all.csv'];abr_raw=z.read('mt_city_all.csv')
assert hashlib.sha256(abr_raw).hexdigest()=='fb009809271caf73af458fa2b34d220baba0fdd62e046d4e2c3d3250913046c9'
abr_rows=list(csv.DictReader(abr_raw.decode('utf-8').splitlines()));assert len(abr_rows)==1918 and all(re.fullmatch('[0-9]{6}',r['lg_code']) and not r['ablt_date'] for r in abr_rows)
abr={r['lg_code'][:5]:r for r in abr_rows};assert len(abr)==1918
source_estat={}; designated={(r[1],r[2]) for r in after if r[8]=='政令指定都市'};assert len(designated)==20
entries=set(); bare=collections.defaultdict(list); codes=set(); long=[]; skip=[]
for c,p,parent,_,name,_,*rest in after:
    if c=='13100':assert name=='特別区部';skip.append((c,'aggregate'));continue
    fullname=parent+name if name.endswith('区') and (p,parent) in designated else name or parent
    source_estat[c]=(p,fullname);codes.add(c)
    rr=abr[c];assert rr['pref']==p and rr['city']+rr['ward']==fullname
    if parent.endswith('郡'):assert rr['county']==parent
    county=rr['county'];assert not county or county.endswith('郡')
    if not name:assert (p,parent) in designated;entries.add((p,parent,parent));continue
    if name.endswith('区') and (p,parent) in designated:
        entries.add((p,parent+name,parent));continue
    assert name.endswith(('市','区','町','村'))
    canonical=county+name if county else name
    if len(canonical)>16:long.append((c,canonical));continue
    if county:entries.add((p,canonical,canonical))
    # A bare alias is allowed only when its prefecture+name identifies one code.
    bare[(p,name)].append((c,canonical))
assert set(source_mic)==set(source_estat)==set(abr)==codes
assert sum(r['pref']=='北海道' and bool(r['county']) for r in abr_rows)==150
assert [(c,source_mic[c],source_estat[c]) for c in sorted(codes) if source_mic[c]!=source_estat[c]]==[('39405',('高知県','梼原町'),('高知県','檮原町'))]
for (p,name), variants in bare.items():
    if len(variants)==1:entries.add((p,name,variants[0][1]))
    else:skip.extend((c,'ambiguous bare name '+p+name) for c,_ in variants)
# Two official editions give the same code and differing glyph spelling.
# Preserve canonical county+town output from dated e-Stat for this exact alternate.
assert ('高知県','檮原町','高岡郡檮原町') in entries
entries.add(('高知県','梼原町','高岡郡檮原町'));entries.add(('高知県','高岡郡梼原町','高岡郡檮原町'))
# Hokkaido county names use separately corroborated official ABR codes; not inferred from e-Stat subprefecture.
entries=sorted(entries); keymap=collections.defaultdict(set)
for p,a,n in entries:keymap[(p,a)].add(n)
assert all(len(v)==1 for v in keymap.values())
assert not any(len(n)>16 or not a for _,a,n in entries)
body='''"""Closed public municipality names for conservative source-address hints only.\nSource: 政府統計の総合窓口(e-Stat) 市区町村を探す 2026-12-26; compared 2026-01-01 and MIC R6.1.1.\nhttps://www.e-stat.go.jp/municipalities/cities/areacode\nNames are transformed to an explicit prefix/canonical mapping. This is NOT residence/tax eligibility evidence.\nHokkaido counties confirmed by デジタル庁 アドレス・ベース・レジストリ 市区町村マスター (2026-12-17 download edition), https://dataset.address-br.digital.go.jp/ . Ambiguous bare 泊村 omitted.\nSource data transformed by this project, not an official master distribution. See https://www.e-stat.go.jp/terms-of-use and https://www.digital.go.jp/policies/base_registry_address_tos .\n"""\nMUNICIPAL_ENTRIES = (\n'''+''.join('    '+repr(t)+',\n' for t in entries)+')\n'
(ROOT/'municipality_names.py').write_text(body,encoding='utf-8')
report=dict(rows=1919,prefectures=47,distinct_estat_codes=len(source_estat),mic_codes=len(source_mic),abr_codes=len(abr),hkd_county_rows=150,abr_sha256=hashlib.sha256(abr_raw).hexdigest(),dates_only_changes=4,entries=len(entries),canonical_names=len({n for _,_,n in entries}),alias_prefix_collisions=[(p,a,b) for p,a,n in entries for p2,b,n2 in entries if p==p2 and b!=a and b.startswith(a) and n!=n2],skipped=skip,long=long,known_spelling_difference=['39405','梼原町','檮原町'],source_sha256=H,master_sha256=hashlib.sha256(body.encode()).hexdigest())
(ROOT/'MASTER_REPORT.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps(report,ensure_ascii=False,indent=2))
