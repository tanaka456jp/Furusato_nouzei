"""Synthetic PDF transfer-only test. No external service, private slip or OS runner."""
import csv,hashlib,json,subprocess,sys,tempfile
from pathlib import Path
import fitz
D=Path(__file__).resolve().parent
A=D.parent/'furu-31-1435-two-up-a'
C=D.parent/'furu-31-1435-review-c'
lanes=('dedicated','formal','minimal')
blob=lambda p:hashlib.sha1(b'blob '+str(p.stat().st_size).encode()+b'\0'+p.read_bytes()).hexdigest()
sha=lambda b:hashlib.sha256(b).hexdigest()
cases=('plain','textX','vectorX','invisibleX','mixedBoundary','validOne')
def make(path):
    base=C/'physical.pdf'
    assert sha(base.read_bytes())=='76e7c1ce70aca2e7300424993d1afa7d2f4e28c07f1ac0907ef5923aa56507a3'
    hashes={}
    with fitz.open(base) as src,fitz.open() as doc:
        for mode in cases:
            doc.insert_pdf(src,from_page=0,to_page=0)
            pg=doc[-1]
            if mode=='vectorX':
                pg.draw_line((41,162),(47,168),color=(0,0,0),width=1)
                pg.draw_line((41,168),(47,162),color=(0,0,0),width=1)
            elif mode=='invisibleX':
                pg.insert_text((41,169),'X',fontsize=8,render_mode=3)
            elif mode in ('textX','validOne','mixedBoundary'):
                pg.insert_text((26.3 if mode=='mixedBoundary' else 41,169),{'textX':'X','validOne':'1','mixedBoundary':'?1'}[mode],fontsize=8)
            hashes[mode]=sha(pg.get_pixmap().samples)
        doc.save(path,garbage=4,deflate=True)
    assert hashes['invisibleX']==hashes['plain']!=hashes['vectorX']
    return hashes
def read(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))
def test(lane,p,t):
    tools=A/lane/'tools'; sys.path.insert(0,str(tools))
    import batch_manual_edit as ed
    def cli(*args):subprocess.run([sys.executable,'-B',str(tools/'withholding_reader.py'),*map(str,args)],check=True,capture_output=True,timeout=90)
    rows_path=t/(lane+'.tsv'); inp=t/(lane+'.in.tsv'); rec=t/(lane+'.out.tsv')
    cli('--input',p,'--output',rows_path,'--batch-bridge','--batch-target-year','2026')
    rows=read(rows_path)
    with inp.open('w',encoding='ascii',newline='') as f:
        w=csv.DictWriter(f,fieldnames=ed.INPUT_COLUMNS,extrasaction='ignore',delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(rows)
    cli('--input',inp,'--output',rec,'--batch-recalculate')
    edited=read(rec)
    assert len(rows)==len(edited)==12
    rows_out=[]
    for j,(a,b) in enumerate(zip(rows,edited)):
        mode=cases[j//2]; side=j%2
        value=lambda r:[r['STATUS'],r['REFERENCE_LIMIT']]
        assert value(a)==value(b)
        expect=['HOLD',''] if side==0 and mode in ('textX','invisibleX') else ['PROVISIONAL','26000']
        assert value(a)==expect, (lane,mode,side,value(a),expect)
        rows_out.append(dict(mode=mode,side=side,imported=value(a),replayed=value(b),warnings=a['EDIT_WARNINGS']))
    return dict(blob=blob(tools/'two_up_withholding.py'),fixture=blob(tools/'test_two_up_spouse_flag.py'),rows=rows_out)
def main():
    with tempfile.TemporaryDirectory(dir=D) as n:
        t=Path(n);p=t/'synth.pdf';hashes=make(p);result=dict(render_hashes=hashes,pdf=sha(p.read_bytes()),lanes={})
        for lane in lanes:
            result['lanes'][lane]=test(lane,p,t)
        (D/'visual-results.json').write_text(json.dumps(result,indent=1)+'\n')
        print('PASS: 3/3 lane witnesses; 36 rows through import and replay. Product visual-completeness claim HOLD.')
if __name__=='__main__':main()
