"""Supplement: two independent CPython processes, actual production recalculation CLI."""
import csv,io,os,sys,tempfile,multiprocessing as mp
from contextlib import redirect_stdout,redirect_stderr
from pathlib import Path
import runpy,json
ROOT=Path(__file__).resolve().parent

def worker(variant, src, destination, both, pipe):
    sys.path.insert(0,str(ROOT/variant/"tools"))
    fsync=os.fsync
    def sync_before_publish(fd):
        fsync(fd)
        both.wait(timeout=15)
    os.fsync=sync_before_publish
    out,err=io.StringIO(),io.StringIO()
    program=ROOT/variant/"tools"/"withholding_reader.py"
    sys.argv=[str(program),"--input",str(src),"--output",str(destination),"--batch-recalculate"]
    with redirect_stdout(out),redirect_stderr(err):
        try:runpy.run_path(str(program),run_name="__main__")
        except SystemExit as exc:code=exc.code
        else:code=0
    pipe.send((code,out.getvalue().strip(),err.getvalue().strip()))
    pipe.close()

def run(variant):
    sys.path.insert(0,str(ROOT/variant/"tools"))
    import batch_manual_edit as editor
    from bulk_salary_only import pack_editor_source
    ctx=mp.get_context("spawn"); both=ctx.Barrier(2)
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp); destination=p/"out.tsv"; children=[]; peers=[]; expected=[]
        for i in (0,1):
            inp=p/("edit"+str(i)); fields={"salary_gross":7000000,"salary_reference":5200000,
                           "social_insurance":1000000+i*100000,"income_tax_withheld":284300}
            record={"year":2026,"format":"PDF_TEXT","warnings":[],"fields":fields,
                    "municipality_hint":{"class":"STANDARD"}}
            with inp.open("x",encoding="ascii",newline="") as h:
                w=csv.DictWriter(h,fieldnames=editor.INPUT_COLUMNS,delimiter="\t",lineterminator="\n")
                w.writeheader();w.writerow({"PAGE":1,"RECIPIENT_NAME_HEX":"",**pack_editor_source(record,2026)})
            control=p/("control"+str(i)); editor.recalculate_file(inp,control); expected.append(control.read_bytes())
            rx,tx=ctx.Pipe(duplex=False); child=ctx.Process(target=worker,args=(variant,inp,destination,both,tx))
            child.start();tx.close();children.append(child);peers.append(rx)
        outputs=[]
        for child,rx in zip(children,peers,strict=True):
            child.join(20)
            if child.exitcode!=0:raise RuntimeError("probe timeout or error")
            outputs.append(rx.recv());rx.close()
        sole=expected.index(destination.read_bytes())
        assert expected[0]!=expected[1]
        assert not list(p.glob(".furusato_batch_*"))
        if variant=="candidate":
            assert outputs[sole][0]==0 and outputs[1-sole][0]==2,(variant,outputs,sole)
        else:
            assert outputs[0][0]==outputs[1][0]==0
        return {"variant":variant,"processes":2,"returns":outputs,
                "stored_payload_identical_to_serial_winner":True,
                "number_of_successes":sum(code==0 for code,*_ in outputs),"staging_files":0}
if __name__=="__main__":
    print(json.dumps(run(sys.argv[1]),ensure_ascii=True))
