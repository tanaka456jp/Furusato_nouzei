"""Independent real on-disk metadata RECORD/notice checks, synthetic only."""
from pathlib import Path
from importlib.metadata import PathDistribution
from importlib.util import spec_from_file_location,module_from_spec
from tempfile import TemporaryDirectory
from csv import writer
from unittest.mock import patch
import hashlib,json
import os

P=Path(__file__).resolve().parent
R=P/'fixed'

def module(path, name):
    spec=spec_from_file_location(name,path)
    m=module_from_spec(spec);spec.loader.exec_module(m)
    return m

def fixture(root,runtime_wheels):
    py=root/'python';py.mkdir()
    python_lic=py/'LICENSE.txt';python_lic.write_bytes(b'CPython synthetic\n')
    site=root/'site';site.mkdir()
    wheel_files={};all_licenses=[python_lic];records=[]
    for i,name in enumerate(runtime_wheels):
        name_dist=name+'-0.0.dist-info'
        d=site/name_dist;d.mkdir()
        (d/'METADATA').write_text('Metadata-Version: 2.1\nName: '+name+'\nVersion: 0.0\n')
        lic_paths=[name_dist+'/licenses/LICENSE',name_dist+'/NOTICE.txt']
        if name=='pypdfium2':lic_paths.insert(1,name_dist+'/licenses/BUILD_LICENSES/NOTICE')
        for j,p in enumerate(lic_paths):
            lic=site/p;lic.parent.mkdir(parents=True,exist_ok=True)
            lic.write_bytes(f'Synthetic {name} {j}\n'.encode())
            all_licenses.append(lic)
        with (d/'RECORD').open('w',newline='',encoding='utf-8') as f:
            w=writer(f);w.writerows([(p,'','') for p in lic_paths]+[(name_dist+'/METADATA','',''),(name_dist+'/RECORD','','')])
        wheel_files[name]=d
        records.append(d/'RECORD')
    return py, wheel_files, all_licenses, records

def run(mod, path, py, wheels):
    try:
        # Actual importlib metadata PathDistribution and PackagePath from
        # synthetic wheel RECORDs, without enumerating installed user packages.
        with patch.object(mod.sys,'base_prefix',str(py)),patch.object(mod,'distribution',side_effect=lambda n:PathDistribution(wheels[n])):
            mod.build_notice('x'*40,path)
    except Exception as exc:
        return False,type(exc).__name__,str(exc).split(':')[0]
    return True,'',''

modes={
    'missing':None,'directory':None,'empty':b'','one_bom':b'\xef\xbb\xbf',
    'unicode_space':b'\xe3\x80\x80 \t\r\n','oversize':None,
    'dangling_link':None,'bom_twice':b'\xef\xbb\xbf\xef\xbb\xbf',
    'bom_space_bom':b'\xef\xbb\xbf \n\xef\xbb\xbf',
    'cp1252':b'Synthetic legitimate cp1252 \x96',
    'utf8_bom':b'\xef\xbb\xbfSynthetic legitimate BOM',
    'explicit_whitespace_in_license':b'\n\tSynthetic\n\r\n'
}
results={}
for lane in ('ded','formal'):
    old=module(R/lane/'collect_reader_notices.orig.py',lane+'old')
    new=module(R/lane/'collect_reader_notices.py',lane+'new')
    rows=[]
    for idx in range(10):
        for mode,raw in modes.items():
            with TemporaryDirectory(prefix='furu_notice_independent_') as tmp:
                base=Path(tmp);py,wheels,licenses,records=fixture(base,new.RUNTIME_WHEELS)
                assert len(licenses)==10
                for i,p in enumerate(licenses): assert p.is_file()
                # Guard that actual RECORD declarations and locate_file are used,
                # not pre-made mock file lists.
                assert all(isinstance(PathDistribution(d).files,list) for d in wheels.values())
                target=licenses[idx]
                if mode=='missing':target.unlink()
                elif mode=='directory':target.unlink();target.mkdir()
                elif mode=='dangling_link':target.unlink();target.symlink_to(base/'missing')
                elif mode=='oversize':target.write_bytes(b'x'*(new.NOTICE_LIMIT+1))
                else:target.write_bytes(raw)
                original=base/'old_output.txt';output=base/'new_output.txt'
                # For large old declared text, it also rejects on overall size.
                s1=run(old,original,py,wheels);s2=run(new,output,py,wheels)
                assert original.exists()==s1[0] and output.exists()==s2[0]
                legit=mode in ('cp1252','utf8_bom','explicit_whitespace_in_license')
                residual=mode in ('bom_twice','bom_space_bom')
                if legit:
                    assert s1[0] and s2[0] and original.read_bytes()==output.read_bytes()
                    # Existing-output safety with all valid underlying sources.
                    data=output.read_bytes()
                    s3=run(new,output,py,wheels)
                    assert s3[:2]==(False,'FileExistsError') and output.read_bytes()==data
                else:
                    if residual:
                        assert s1[0] and not s2[0]
                    assert not s2[0],(lane,idx,mode,s1,s2)
                    # No existing output may be modified even on failure.
                    output.write_bytes(b'prior notice')
                    s3=run(new,output,py,wheels)
                    assert not s3[0] and output.read_bytes()==b'prior notice'
                rows.append({'index':idx,'mode':mode,'old':s1,'new':s2})
    results[lane]={'conditions':len(rows),'old_false_admits_fixed':sum(x['old'][0] and not x['new'][0] for x in rows),
        'both_blocked':sum(not x['old'][0] and not x['new'][0] for x in rows),
        'normal_retained_exact':sum(x['new'][0] and x['mode'] in ('cp1252','utf8_bom','explicit_whitespace_in_license') for x in rows),
        'multi_bom_rejected':sum(not x['new'][0] and x['mode'] in ('bom_twice','bom_space_bom') for x in rows),'cases':rows}
print(json.dumps(results,ensure_ascii=False,indent=2))

# Additional actual inventory controls use the same physical RECORD files.
# Output is reported separately below; no claim of intended legal authenticity.
metadata_results={}
for lane in ('ded','formal'):
    old=module(R/lane/'collect_reader_notices.orig.py',lane+'old_meta')
    new=module(R/lane/'collect_reader_notices.py',lane+'new_meta')
    rows=[]
    for wheel_index in range(4):
        for case in ('record_missing','record_empty','short_row','overlong_row',
                     'malformed_quote','duplicate_selected','duplicate_nonselected',
                     'valid_relative_script','valid_quoted_comma_license','selected_drive','selected_control','selected_backslash','selected_duplicate_alias','selected_parent'):
            with TemporaryDirectory(prefix='furu_notice_meta_') as tmp:
                base=Path(tmp);py,wheels,licenses,records=fixture(base,new.RUNTIME_WHEELS)
                record=records[wheel_index];wheel_name=new.RUNTIME_WHEELS[wheel_index]
                info=record.parent.name;site=record.parent.parent
                selected=info+'/licenses/LICENSE'
                if case=='record_missing':record.unlink()
                elif case=='record_empty':record.write_bytes(b'')
                elif case=='short_row':
                    with record.open('a',encoding='utf-8',newline='') as f:f.write('new-path,\n')
                elif case=='overlong_row':
                    with record.open('a',encoding='utf-8',newline='') as f:f.write('new-path,,,unexpected\n')
                elif case=='malformed_quote':
                    with record.open('a',encoding='utf-8',newline='') as f:f.write('"unterminated-record')
                elif case=='duplicate_selected':
                    with record.open('a',encoding='utf-8',newline='') as f:writer(f).writerow([selected,'',''])
                elif case=='duplicate_nonselected':
                    with record.open('a',encoding='utf-8',newline='') as f:writer(f).writerow([info+'/METADATA','',''])
                elif case=='valid_relative_script':
                    # Record of a normal installer-generated script outside
                    # site-packages, still inside the synthetic fixture.
                    script=base/'Scripts'/'ordinary.exe';script.parent.mkdir();script.write_bytes(b'Synthetic script')
                    with record.open('a',encoding='utf-8',newline='') as f:writer(f).writerow(['../Scripts/ordinary.exe','',''])
                elif case=='valid_quoted_comma_license':
                    relative=info+'/licenses/NOTICE,other.txt'
                    (site/relative).write_bytes(b'Synthetic comma-named legal notice')
                    with record.open('a',encoding='utf-8',newline='') as f:writer(f).writerow([relative,'',''])
                elif case in ('selected_drive','selected_control','selected_backslash','selected_duplicate_alias','selected_parent'):
                    # All paths are synthetic and stay inside temporary
                    # fixture on POSIX. No actual outside/Windows path read.
                    relative={'selected_drive':'C:/'+info+'/licenses/extra',
                              'selected_control':info+'/licenses/NO\x01TICE',
                              'selected_backslash':info+'/licenses/extra\\LICENSE',
                              'selected_duplicate_alias':info+'//licenses/LICENSE',
                              'selected_parent':info+'/../'+info+'/licenses/LICENSE'}[case]
                    target=site/relative
                    target.parent.mkdir(parents=True,exist_ok=True)
                    if not target.exists():target.write_bytes(b'synthetic selected path')
                    with record.open('a',encoding='utf-8',newline='') as f:writer(f).writerow([relative,'',''])
                original=base/'old_output.txt';output=base/'new_output.txt'
                s1=run(old,original,py,wheels);s2=run(new,output,py,wheels)
                assert original.exists()==s1[0] and output.exists()==s2[0]
                legit=case in ('duplicate_nonselected','valid_relative_script','valid_quoted_comma_license')
                assert s2[0]==legit,(lane,wheel_name,case,s1,s2)
                if legit: assert s1[0] and original.read_bytes()==output.read_bytes()
                rows.append({'wheel':wheel_name,'case':case,'old':s1,'new':s2})
    metadata_results[lane]={'conditions':len(rows),'old_false_admits_fixed':sum(x['old'][0] and not x['new'][0] for x in rows),
        'both_blocked':sum(not x['old'][0] and not x['new'][0] for x in rows),
        'normal_retained_exact':sum(x['new'][0] for x in rows),'cases':rows}
# Separate machine-readable record from the first physical file check JSON.
(P/'metadata_result.json').write_text(json.dumps(metadata_results,ensure_ascii=False,indent=2))
