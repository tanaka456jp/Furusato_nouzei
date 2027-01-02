"""Independent synthetic D reproducer: prepared, isolated POSIX workspace only.
Requires the fixed V3.1 module and the two candidate Python patches on the pinned
baseline plus its standard test module. No taxpayer files, Windows host, API, Excel
or database. This script uses ordinary process pipes; user data are not accepted.
See the review report for exact pins and the limits of this result.
"""
import sys, csv, io, concurrent.futures
import batch_recalc_transport_proof_v31 as v
from batch_manual_edit import INPUT_COLUMNS, recalculate_stdio
from bulk_salary_only import COLUMNS,REPORT_COLUMNS,NAME_COLUMNS,FILING_COLUMNS,EDIT_COLUMNS,FILING_TRIAL_COLUMNS
from test_batch_manual_edit import data_row,source
def wire(rows):
 b=io.StringIO(newline='');w=csv.DictWriter(b,fieldnames=INPUT_COLUMNS,delimiter='\t',lineterminator='\r\n');w.writeheader();w.writerows(rows);return b.getvalue().encode('ascii')
def real(w):
 b=io.BytesIO(); r=recalculate_stdio(io.BytesIO(w),b);return b.getvalue()
def rows_n(n): return [data_row(j+1,source(mortgage=(j%2==0))) for j in range(n)]
O=COLUMNS+REPORT_COLUMNS+NAME_COLUMNS+FILING_COLUMNS+EDIT_COLUMNS+FILING_TRIAL_COLUMNS
def echo(ow,iw):
 i=list(csv.DictReader(io.StringIO(iw.decode('ascii')),delimiter='\t'));o=csv.DictReader(io.StringIO(ow.decode('ascii')),delimiter='\t'); rr=list(o);assert tuple(o.fieldnames)==O;assert len(i)==len(rr);
 for j,k in zip(i,rr): assert all(j[col]==k[col] for col in INPUT_COLUMNS)

def execute(n):
 g=v.StageGate();t=g.begin(19,wire(rows_n(n)))
 begin=time.monotonic()
 f=v._pump_for_posix_proof([sys.executable,"-B","-c","import sys,batch_recalc_transport_proof_v31 as v; v.reader_endpoint(sys.stdin.buffer,sys.stdout.buffer)"],v.request(t),budget=3)
 g.stage(t,f);stage=g.take(t,19,t.body); assert len(stage)==n and all(len(x)==21 for x in stage);out=v.verify_reply(t,f); assert out==real(t.body);echo(out,t.body);return n,len(f),round(time.monotonic()-begin,4)
import time
for n in (1,2,4,10,25,50,100):print("fixed_engine",execute(n))
with concurrent.futures.ThreadPoolExecutor(2) as ex:print("parallel_inputs",list(ex.map(execute,[11,19])))

g=v.StageGate();ri=rows_n(2);ri[1]['EDIT_SALARY_GROSS']='5000000';ri[1]['EDIT_SALARY_REFERENCE']='3560000';ib=wire(ri); t=g.begin(1,ib); got=io.BytesIO(); v.reader_endpoint(io.BytesIO(v.request(t)),got); raw=v.verify_reply(t,got.getvalue()); ls=raw.splitlines(); head=ls[0];a=ls[1].split(b'\t');b=ls[2].split(b'\t');print('doc difference',[(O[j], a[j],b[j]) for j in [1,2,3,4,5,6,7,8]])
def versioned(body,t):
 return v.frame(b'FR03',t.nonce,t.revision,v.digest(t.body),body)
def check(mut):
 gg=v.StageGate();tt=gg.begin(42,ib);x=a.copy();y=b.copy();mut(x,y)
 data=head+b'\n'+b'\t'.join(x)+b'\n'+b'\t'.join(y)+b'\n'
 try: gg.stage(tt,versioned(data,tt));gg.take(tt,42,ib);return 'ACCEPT'
 except v.Hold as e: return 'HOLD '+str(e)
def transplant(x,y):
 ids=list(range(1,18))+[19,53,54]
 for j in ids:x[j],y[j]=y[j],x[j]
for idx in [1,2,3,5,6]:
 def mismatch(x,y,j=idx):x[j]= b'2025' if j==1 else str(int(x[j])+1).encode()
 assert check(mismatch).startswith('HOLD'); print(O[idx],check(mismatch))
assert check(transplant).startswith('HOLD');print('two full summaries swapped without editor or page',check(transplant))

import copy, threading,concurrent.futures,collections
counts=collections.Counter()
def test(rows,mut,k):
 ib=wire(rows); g=v.StageGate();t=g.begin(9,ib); pre=(t.body,t.rows); ob=real(ib);ls=[q.split(b'\t') for q in ob.splitlines()]
 alt=mut(ls); out=b'\n'.join(b'\t'.join(q) for q in alt)+b'\n'
 w=v.frame(b'FR03',t.nonce,9,v.digest(ib),out)
 try:g.stage(t,w);g.take(t,9,ib);raise AssertionError(k)
 except v.Hold:counts[k]+=1
 assert (t.body,t.rows)==pre
for n in [1,2,11,100]:
 for width in (10,18,19,20,47,52):
  def old(ls,width=width):
   for r in ls[1:]:r[7]=b'';r[8]=b'HOLD';r[9]=b'EDIT_INPUT_REVIEW_REQUIRED'
   return [x[:width] for x in ls]
  test(rows_n(n),old,'legacy')
for j in range(1,4):
 for a in range(20,53):
  def body(ls,j=j,a=a):ls[j][a]=b'1' if ls[j][a]!=b'1' else b'2';return ls
  test(rows_n(3),body,'33x3')
def fewer(ls):return ls[:-1]
def more(ls):return ls+[ls[-1]]
def invert(ls):return [ls[0],ls[2],ls[1]]
for m in (fewer,more,invert):test(rows_n(2),m,'count_order')
for field in (0,18):
 def ident(ls,f=field):ls[1][f]=b'1' if ls[1][f]!=b'1' else b'2';return ls
 test(rows_n(2),ident,'page_name')
ib=wire(rows_n(2));f=lambda t:v.frame(b'FR03',t.nonce,t.revision,v.digest(ib),real(ib))
def block(fn):
 try:fn();raise AssertionError
 except v.Hold:counts['lifecycle']+=1
g=v.StageGate();t=g.begin(1,ib);block(lambda:g.begin(1,ib));block(lambda:g.take(t,1,ib));g.stage(t,f(t));block(lambda:g.stage(t,f(t)));block(lambda:g.take(t,2,ib));block(lambda:g.take(t,1,ib));u=g.begin(1,ib);h=v.StageGate();o=h.begin(1,ib);block(lambda:h.stage(o,f(u)));block(lambda:g.stage(o,f(o)));g.discard(u);block(lambda:g.stage(u,f(u)));w=g.begin(1,ib);g.stage(w,f(w));block(lambda:g.take(w,1,wire(rows_n(1))));w=g.begin(1,ib);g.close();block(lambda:g.stage(w,f(w)));block(lambda:g.begin(1,ib))
print(dict(counts))
import math,time,threading,concurrent.futures
calls=[]
def code(x):return [sys.executable,"-B","-c",x]
for j,worker,body,budget,cancel,expected in (
 ('idle_timeout','import time;time.sleep(.5)',b'q'*100000,.06,lambda:False,'CANCELLED_OR_TIMEOUT'),
 ('drain_both','import os,sys;os.write(2,b"s"*8192);os.write(1,b"x"*100000);sys.stdin.buffer.read()',b'i'*80000,.9,lambda:False,'STDERR_OR_INCOMPLETE'),
 ('over_err','import os,sys;os.write(2,b"s"*8193);sys.stdin.buffer.read()',b'p'*40000,.9,lambda:False,'STDERR_LIMIT'),
 ('over_out','import os,sys;os.write(1,b"s"*128097);sys.stdin.buffer.read()',b'p'*40000,.9,lambda:False,'STDOUT_LIMIT'),
 ('exit_nonzero','import sys;sys.stdin.buffer.read();sys.exit(2)',b'p'*40000,.9,lambda:False,'EXIT'),
 ('partial_stdin','import sys;sys.stdin.buffer.read(1)',b'p'*270000,.9,lambda:False,'SHORT_INPUT'),
 ('cancel_before','raise RuntimeError()',b'p',.5,lambda:True,'CANCELLED'),
 ('full_duplex','import os,sys;os.write(1,b"x"*100000);sys.stdout.flush();n=len(sys.stdin.buffer.read());os.write(1,str(n).encode())',b'p'*245678,.9,lambda:False,'100006'),
 ('subproc_open_fds_timeout','import subprocess,sys;sys.stdin.buffer.read();subprocess.Popen([sys.executable,"-B","-c","import time;time.sleep(.3)"])',b'i',.075,lambda:False,'CANCELLED_OR_TIMEOUT'),
):
 start=time.monotonic()
 try:
  o=v._pump_for_posix_proof(code(worker),body,budget,cancel);status=str(len(o));assert j!='full_duplex' or o[-6:]==b'245678'
 except v.Hold as x:status=str(x)
 assert expected==status,(j,status,expected)
 calls.append((j,status,round((time.monotonic()-start)*1000)))
start=time.monotonic()
try:v._pump_for_posix_proof(code('import time;time.sleep(.5)'),b'p'*180000,.4,lambda:time.monotonic()-start>.04);raise AssertionError
except v.Hold as x:assert str(x)=='CANCELLED_OR_TIMEOUT';calls.append(('cancel_mid_write',str(x),round((time.monotonic()-start)*1000)))
print(calls)

import threading,concurrent.futures,time
ib=wire(rows_n(2));old=v.checked_rows;g=v.StageGate();t=g.begin(1,ib);r=io.BytesIO();v.reader_endpoint(io.BytesIO(v.request(t)),r)
entered,release,demand,closed=(threading.Event() for _ in range(4))
def paused(rows):
 entered.set()
 assert release.wait(1)
 return old(rows)
def close_during():
 demand.set()
 g.close()
 closed.set()
def finish():
 try:
  g.stage(t,r.getvalue());s=g.take(t,1,ib);return 'STAGED',len(s)
 except v.Hold as e:return 'HOLD',str(e)
v.checked_rows=paused
with concurrent.futures.ThreadPoolExecutor(2) as ex:
 f=ex.submit(finish);assert entered.wait(1);c=ex.submit(close_during);assert demand.wait(1);assert closed.wait(.1);release.set();assert f.result(timeout=1)[0]=='HOLD';c.result(timeout=1)
