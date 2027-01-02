"""Synthetic only. Run with unchanged v2 reader and fixed v3 module, no tax slips."""
import io
import os
import sys
import csv
import time
import pathlib
import unittest
from batch_recalc_transport_proof import (StageGate, Hold, Ticket, table, frame, request, unpack,
    HEADER, MAX_IN, MAX_OUT, REQUEST_HEADER, RESPONSE_HEADER, digest,
    reader_endpoint, _pump_for_posix_proof as pump)
from test_batch_manual_edit import source, data_row
from batch_manual_edit import recalculate_stdio, INPUT_COLUMNS

def edit(n):
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=INPUT_COLUMNS, delimiter="\t", lineterminator="\r\n")
    w.writeheader()
    for i in range(1, n+1):
        rec = source(mortgage=i%2==0)
        # Include first-year filing only and a legitimate insufficient-field HOLD.
        if i % 4 == 0:
            rec["fields"]["mortgage_occupancy_year"] = 2026
        if i % 7 == 0:
            rec["fields"].pop("salary_reference")
        w.writerow(data_row(i, rec))
    return buf.getvalue().encode("ascii")

def worker(script):
    return (sys.executable,"-I","-B","-c",script)
def native_worker():
    # The memory-only harness may inject a loader containing hash-verified
    # source. An ordinary checked-out tree can simply import adjacent modules.
    prefix = globals().get("FIXED_TEST_BOOTSTRAP")
    if prefix is None:
        prefix = "import sys;sys.path.insert(0," + repr(str(pathlib.Path(__file__).resolve().parent)) + ")\n"
    return worker(prefix+"\nimport sys;from batch_recalc_transport_proof import reader_endpoint\nreader_endpoint(sys.stdin.buffer,sys.stdout.buffer)")
def genuine(gate,n=2):
    body=edit(n); tk=gate.begin(396,body)
    sink=io.BytesIO();reader_endpoint(io.BytesIO(request(tk)),sink)
    return tk,sink.getvalue(),body

def finish(g,t,wire,rev,data):
    g.stage(t,wire)
    return g.take(t,rev,data)

class Framing(unittest.TestCase):
    def test_existing_reader_native_offline_staging(self):
        for n in (1,2,4,7,10,25,50,100):
            with self.subTest(n=n):
                g=StageGate(); body=edit(n); t=g.begin(7,body)
                base=io.BytesIO();recalculate_stdio(io.BytesIO(body),base)
                result=pump(native_worker(),request(t),budget=5.0)
                self.assertEqual(unpack(result,b"FR03",MAX_OUT)[3],base.getvalue())
                rows=finish(g,t,result,7,body)
                self.assertEqual(len(rows),n); self.assertTrue(all(len(r)==21 for r in rows))
                self.assertEqual(rows[0][8],b"PROVISIONAL")
                if n>=7:self.assertEqual(rows[6][8],b"HOLD")
                if n>=4:self.assertEqual(rows[3][9],b"EDIT_FIRST_YEAR_FILING_ONLY")
                with self.assertRaises(Hold):finish(g,t,result,7,body)

    def test_identity_and_non_echo_using_real_output(self):
        g=StageGate();t,wire,inp=genuine(g,2)
        nonce,rev,rd,body=unpack(wire,b"FR03",MAX_OUT)
        lines=body.splitlines(); fields=lines[1].split(b"\t")
        def reject(bdy, magic=b"FR03", nn=nonce, rr=rev, dd=rd):
            with self.assertRaises(Hold):
                from batch_recalc_transport_proof import verify_reply
                verify_reply(t,frame(magic,nn,rr,dd,bdy))
        for n in (10,18,19,20,47,52,54,56):
            broken=b"\n".join(b"\t".join(s.split(b"\t")[:n]) for s in lines)+b"\n"
            if n>55: broken=broken.replace(b"\n",b"\tEXTRA\n")
            reject(broken)
        for i in (0,18,*range(20,53)):
            f=fields[:];f[i]=b"9" if f[i]!=b"9" else b"8"
            reject(b"\n".join([lines[0],b"\t".join(f),lines[2]])+b"\n")
        for bdy in (body[:-1],body+b"\n",body.replace(b"\n",b"\r\n"),lines[0]+b"\n",
                    b"\n".join([lines[0],lines[2],lines[1]])+b"\n"):
            reject(bdy)
        reject(body,nn=b"\0"*16);reject(body,rr=rev+1);reject(body,dd=b"\0"*32);reject(body,magic=b"FQ03")
        for cut in (0,1,HEADER.size-1,HEADER.size,len(wire)-2,len(wire)-1):
            with self.assertRaises(Hold):unpack(wire[:cut],b"FR03",MAX_OUT)
        for off in (0,HEADER.size-32,HEADER.size+3,len(wire)-1):
            corrupt=bytearray(wire);corrupt[off]^=1
            with self.assertRaises(Hold):unpack(bytes(corrupt),b"FR03",MAX_OUT)

    def test_semantic_failure_is_single_use(self):
        # Even well-framed, identity-preserving answers cannot weaken old domain gates.
        for idx,bad in ((8,b"PASS"),(9,b"x"),(1,b"2024"),(7,b""),(10,b"2023"),
                        (15,b"900001"),(16,b"0"),(17,b"HACK"),(19,b"123"),(53,b"2222"),(54,b"10001")):
            g=StageGate();t,wire,inp=genuine(g)
            nn,rev,rd,body=unpack(wire,b"FR03",MAX_OUT)
            lines=body.splitlines(); fields=lines[1].split(b"\t");fields[idx]=bad;lines[1]=b"\t".join(fields)
            mutant=frame(b"FR03",nn,rev,rd,b"\n".join(lines)+b"\n")
            with self.assertRaises(Hold):finish(g,t,mutant,t.revision,inp)
            with self.assertRaises(Hold):finish(g,t,wire,t.revision,inp)

    def test_cross_recipient_summary_and_single_scalar_forgery(self):
        # Different genuine records carry distinct computed values. Swap
        # only summary columns, leaving page/name and all edit fields intact.
        variants=("all","year","gross","income","tax","social","limit","reason","body","stale_after_stage")
        for mode in variants:
            g=StageGate();t,wire,inp=genuine(g,2)
            nn,rev,rd,payload=unpack(wire,b"FR03",MAX_OUT)
            ls=payload.splitlines();a,b=[s.split(b"\t") for s in ls[1:]]
            if mode=="all":
                for i in (*range(1,18),19,53,54):
                    a[i],b[i]=b[i],a[i]
            elif mode=="year": a[1]=b"2025"
            elif mode=="reason": a[9]=b"OTHER_REASON"
            elif mode=="body":
                g.stage(t,wire)
                with self.assertRaises(Hold):g.take(t,t.revision,inp+b"\n")
                continue
            elif mode=="stale_after_stage":
                g.stage(t,wire);g.close()
                with self.assertRaises(Hold):g.take(t,t.revision,inp)
                continue
            else:
                i={"gross":2,"income":3,"tax":5,"social":6,"limit":7}[mode]
                a[i]=str(int(a[i])+1).encode()
            fake=b"\n".join((ls[0],b"\t".join(a),b"\t".join(b)))+b"\n"
            with self.assertRaises(Hold):g.stage(t,frame(b"FR03",nn,rev,rd,fake))
            with self.assertRaises(Hold):g.take(t,t.revision,inp)

    def test_late_replies_revisions_close_two_windows(self):
        g=StageGate();tk,wire,inp=genuine(g)
        with self.assertRaises(Hold):g.begin(1,inp)
        unrelated=StageGate();other,other_wire,other_body=genuine(unrelated)
        with self.assertRaises(Hold):finish(g,other,other_wire,other.revision,other_body)
        self.assertEqual(len(finish(unrelated,other,other_wire,other.revision,other_body)),2)
        with self.assertRaises(Hold):finish(g,tk,wire,tk.revision+1,inp)
        for mode in ("same_revision_modified","closed","discard_old","cross_nonce"):
            t,new,newbody=genuine(g)
            if mode=="same_revision_modified":
                with self.assertRaises(Hold):finish(g,t,new,t.revision,newbody+b"\n")
            elif mode=="closed":
                g.close()
                with self.assertRaises(Hold):finish(g,t,new,t.revision,newbody)
                with self.assertRaises(Hold):g.begin(1,inp)
                g=StageGate()
            elif mode=="discard_old":
                g.discard(t);t2,_,_=genuine(g)
                with self.assertRaises(Hold):finish(g,t,new,t.revision,newbody)
                g.discard(t2)
            else:
                with self.assertRaises(Hold):finish(g,t,wire,t.revision,newbody)

class NativePosixPump(unittest.TestCase):
    def test_large_input_output_write_before_read(self):
        result=pump(worker("import os,sys;sys.stdout.buffer.write(b'x'*100000);sys.stdout.buffer.flush();data=sys.stdin.buffer.read();assert len(data)==290000"),b"a"*290000)
        self.assertEqual(len(result),100000)
    def test_split_writes_before_full_input(self):
        result=pump(worker("import os,sys\nfor i in range(32): os.write(1,b'y'*257)\nb=sys.stdin.buffer.read();assert b==b'0'*200000"),b"0"*200000)
        self.assertEqual(result,b"y"*8224)
    def test_limits_exit_eof_timeout_cancel(self):
        trials=[
            ("import os;os.write(2,b'Z'*20000)", "STDERR_LIMIT"),
            ("import sys;sys.stderr.write('FAKE_PRIVATE_SENTINEL');sys.stdin.buffer.read()", "STDERR_OR_INCOMPLETE"),
            ("import sys;sys.stdout.buffer.write(b'x'*140000);sys.stdin.buffer.read()", "STDOUT_LIMIT"),
            ("import sys;sys.stdin.buffer.read();sys.exit(2)", "EXIT"),
            ("import os,time;os.close(0);time.sleep(.6)","SHORT_INPUT"),
            ("import time;time.sleep(5)","CANCELLED_OR_TIMEOUT"),
            ("import os,time;os.close(0);os.close(1);os.close(2);time.sleep(5)","CANCELLED_OR_TIMEOUT"),
            # Descendant retaining pipes: aggregate deadline, not endless wait.
            ("import os,time,sys\nsys.stdin.buffer.read();p=os.fork()\nif not p:time.sleep(5)\nos._exit(0)", "CANCELLED_OR_TIMEOUT")]
        for script,code in trials:
            with self.subTest(code=code,script=script[:15]):
                payload=b"x"*280000 if code=="SHORT_INPUT" else b"x"
                start=time.monotonic()
                with self.assertRaisesRegex(Hold,code) as err:pump(worker(script),payload,budget=.35)
                self.assertNotIn("SENTINEL",str(err.exception))
                self.assertLess(time.monotonic()-start,1.4)
        start=time.monotonic()
        with self.assertRaises(Hold):pump(worker("import time;time.sleep(5)"),b"x",budget=2,cancelled=lambda:time.monotonic()-start>.10)
        self.assertLess(time.monotonic()-start,1.1)
    def test_short_oversized_request_old_unframed(self):
        for bad in (b"x",b"x"*300001,edit(1).replace(b"\r\n",b"\n"),edit(1).replace(b"PAGE",b"Page")):
            with self.assertRaises(Hold):Ticket.from_edit(1,bad)
        t=Ticket.from_edit(1,edit(1));out=io.BytesIO()
        with self.assertRaises(Hold):reader_endpoint(io.BytesIO(t.body),out)
        self.assertEqual(out.getvalue(),b"")
        bad=request(t)[:-1]
        with self.assertRaises(Hold):reader_endpoint(io.BytesIO(bad),out)
        self.assertEqual(out.getvalue(),b"")

if __name__ == "__main__":
    unittest.main()
