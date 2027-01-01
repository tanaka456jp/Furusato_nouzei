import sys,os,tempfile,csv,io,threading,concurrent.futures,hashlib,json
from pathlib import Path
from unittest.mock import patch
branch,dirname=sys.argv[1:]
sys.path.insert(0,str(Path(dirname,branch,'tools').resolve()))
import batch_manual_edit as e, bulk_salary_only as b
def mk(insurance):
    rows={'year':2026,'format':'PDF_TEXT','warnings':[],'municipality_hint':{'class':'STANDARD'},'fields':{'salary_gross':7000000,'salary_reference':5200000,'social_insurance':insurance,'income_tax_withheld':284300}}
    stream=io.StringIO(newline=''); w=csv.DictWriter(stream,fieldnames=e.INPUT_COLUMNS,delimiter='\t',lineterminator='\r\n')
    w.writeheader();w.writerow({'PAGE':1,'RECIPIENT_NAME_HEX':'',**b.pack_editor_source(rows,2026)})
    return stream.getvalue().encode('ascii')
def res(fn):
    try:return ['ok',fn()]
    except Exception as x:return ['error',type(x).__name__,str(x).split(':')[0][:90]]
def hx(p):return hashlib.sha256(p.read_bytes()).hexdigest()[:12] if p.is_file() else None
report={}
with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as a:
    d=Path(a);src=d/'src.tsv';peer=d/'peer.tsv';x=mk(1000000);y=mk(1111111);assert len(x)==len(y) and x!=y
    src.write_bytes(x);peer.write_bytes(y)
    out=d/'fresh'; out2=d/'other'
    report['fresh']=[e.recalculate_file(src,out),e.recalculate_file(peer,out2),hx(out),hx(out2)];assert out.read_bytes()!=out2.read_bytes()
    out3=d/'late'
    oldfs=os.fsync
    def late(fd):oldfs(fd);out3.write_bytes(b'unrelated competing writer')
    with patch.object(os,'fsync',late):report['late']=res(lambda:e.recalculate_file(src,out3))+[out3.read_bytes()==b'unrelated competing writer']
    out4=d/'simultaneous'; gate=threading.Barrier(2)
    def competing(fd):oldfs(fd);gate.wait(timeout=10)
    with patch.object(os,'fsync',competing),concurrent.futures.ThreadPoolExecutor(2) as ex:
        fs=[ex.submit(lambda s:res(lambda:e.recalculate_file(s,out4)),s) for s in (src,peer)]
        report['two']=[f.result() for f in fs]+[hx(out4) in (hx(out),hx(out2))]
    out5=d/'replaced-src'; seen=False; alt=d/'alt';alt.write_bytes(y)
    oo=os.open; po=Path.open
    def change(path):
        global seen
        if not seen and Path(path)==src:
            seen=True;os.replace(alt,src)
    def openos(path,*args,**kw):change(path);return oo(path,*args,**kw)
    def openpath(path,*args,**kw):change(path);return po(path,*args,**kw)
    with patch.object(os,'open',openos),patch.object(Path,'open',openpath):
        report['same_size']=res(lambda:e.recalculate_file(src,out5))+[seen]
    report['same_size'] +=[hx(out5)]
    # After the stream has read its bytes (but before the final metadata re-check),
    # another thread makes a real atomic rename of an equal-size regular file.
    if hasattr(e,'_capture_edit_source'):
        src.write_bytes(x); alt.write_bytes(y)
        gate1=threading.Event(); gate2=threading.Event()
        real=os.fdopen
        class Gate:
            def __init__(self,delegate):self.file=delegate
            def __enter__(self):self.file.__enter__();return self
            def __exit__(self,*args):return self.file.__exit__(*args)
            def read(self,n):
                val=self.file.read(n);gate1.set();assert gate2.wait(5);return val
        def replace_peer():
            assert gate1.wait(5);os.replace(alt,src);gate2.set()
        thread=threading.Thread(target=replace_peer);thread.start()
        with patch.object(os,'fdopen',lambda *a,**k:Gate(real(*a,**k))):
            report['swap_after_read']=res(lambda:e.recalculate_file(src,d/'changed'))
        thread.join();report['swap_after_read'] += [(d/'changed').exists(),src.read_bytes()==y]
    loop=d/'loop';loop.symlink_to(loop.name); report['loop']=res(lambda:e.recalculate_file(loop,d/'loopout'))+[(d/'loopout').exists()]
    report['parent_loop_input']=res(lambda:e.recalculate_file(loop/'in',d/'no-parent-out'))+[(d/'no-parent-out').exists()]
    report['parent_loop_destination']=res(lambda:e.recalculate_file(src,loop/'out'))+[loop.is_symlink()]
    report['missing']=res(lambda:e.recalculate_file(d/'missing',d/'noout'))
    prior=d/'ordinary';prior.write_text('old')
    report['ordinary']=res(lambda:b.write_batch_bridge([{'PAGE':1,'STATUS':'HOLD','REASON':'SOURCE_REVIEW_REQUIRED','REFERENCE_LIMIT':''}],prior))+[prior.read_text()!='old']
    report['tmp']=len(list(d.glob('.furusato_batch_*')))
print(json.dumps([branch,dirname,report],ensure_ascii=False))
