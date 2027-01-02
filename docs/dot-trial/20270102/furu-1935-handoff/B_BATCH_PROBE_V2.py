"""Physical multipage batch bridge and two re-edit cycles, no real data."""
from pathlib import Path
import ast,fitz,tempfile,json,csv,subprocess,sys
root=Path(__file__).parent
source=ast.parse((root/'probe.py').read_text())
exec(compile(ast.Module([n for n in source.body if isinstance(n,ast.FunctionDef) and n.name=='make'],type_ignores=[]),'fixture-extract','exec'))
cases=('overlap_reverse','overlap_same_start','overlap_one_glyph','normal_split','normal_latin_tight','known_role','adjacent_ambiguous')
def read(path):
 raw=path.read_bytes()
 assert all(token.encode('utf-8') not in raw for token in ('合成甲乙','合成丙丁','合成太郎','架空子丁','代表取締役'))
 return list(csv.DictReader(raw.decode('utf-8-sig').splitlines(),delimiter='\t'))
def run(tools,src,out,mode):
 args=[sys.executable,str(tools/'withholding_reader.py'),'--input',str(src),'--output',str(out)]
 args+=['--batch-bridge','--batch-target-year','2026'] if mode=='import' else ['--batch-recalculate']
 proc=subprocess.run(args,capture_output=True,text=True)
 if proc.returncode:raise RuntimeError(str(tools)+proc.stderr[-3000:]+proc.stdout[-1000:])
 return read(out)
rows=[]
with tempfile.TemporaryDirectory(prefix='furu-name-batch-') as d:
 tmp=Path(d);merged=tmp/'all.pdf'
 with fitz.open() as output:
    for kind in cases:
        path=tmp/(kind+'.pdf');make(path,10,kind)
        with fitz.open(path) as page:output.insert_pdf(page)
    output.save(merged)
 for lane in ('formal','pr9'):
    values={}
    for version in ('base','v2'):
        tools=root/lane/version/'tools';tab=tmp/f'{lane}-{version}.tsv'
        result=run(tools,merged,tab,'import')
        assert len(result)==len(cases)
        values[version]=result
        # Recalculation input has explicit editor schema columns (not report-only fields).
        sys.path.insert(0,str(tools))
        import importlib.util
        spec=importlib.util.spec_from_file_location(f'edit_{lane}_{version}',tools/'batch_manual_edit.py')
        m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
        sys.path.pop(0)
        for attempt in (1,2):
            edit=tmp/f'{lane}-{version}-edit{attempt}.tsv';dest=tmp/f'{lane}-{version}-replay{attempt}.tsv'
            with edit.open('w',encoding='ascii',newline='') as f:
                writer=csv.DictWriter(f,fieldnames=m.INPUT_COLUMNS,extrasaction='ignore',delimiter='\t',lineterminator='\n');writer.writeheader();writer.writerows(result)
            before=edit.read_bytes();result2=run(tools,edit,dest,'replay')
            assert edit.read_bytes()==before and len(result2)==len(cases)
            assert [r['RECIPIENT_NAME_HEX'] for r in result2]==[r['RECIPIENT_NAME_HEX'] for r in result]
            result=result2
        values[version+'-replayed']=result
    for idx,kind in enumerate(cases):
        a=dict(values['base'][idx]);b=dict(values['v2'][idx]);an=a.pop('RECIPIENT_NAME_HEX');bn=b.pop('RECIPIENT_NAME_HEX')
        assert a==b,(lane,kind,'batch nonname difference')
        a2=dict(values['base-replayed'][idx]);b2=dict(values['v2-replayed'][idx]);a2.pop('RECIPIENT_NAME_HEX');b2.pop('RECIPIENT_NAME_HEX')
        assert a2==b2,(lane,kind,'replay nonname difference')
        assert an and not bn if kind.startswith('overlap') else an==bn,(lane,kind)
        rows.append({'lane':lane,'case':kind,'old_hex_present':bool(an),'new_hex_present':bool(bn),'two_replays_same':True,'batch_nonname_equal':True,'replay_nonname_equal':True})
(root/'BATCH_RESULT_V2.json').write_text(json.dumps({'rows':rows,'pairs':len(rows),'new_blank':sum(x['old_hex_present'] and not x['new_hex_present'] for x in rows)},indent=2)+'\n')
print({'pairs':len(rows),'new_blank':sum(x['old_hex_present'] and not x['new_hex_present'] for x in rows)})
