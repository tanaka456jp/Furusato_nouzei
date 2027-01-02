"""Reproduce on Linux/Python 3.11+ with fixed objects already present (no network).
Usage: python3 -I -B reproduce.py --repo /path/to/Furusato_nouzei
The process reads only named source/proof files; the immutable loader supplies
the same pinned modules to parent and isolated child. Writes no customer files.
The optional --snapshot DIRECTORY reads exactly the listed pinned .py sources
instead of git; it checks blobs but cannot establish independent git ancestry.
"""
import argparse
import base64
import hashlib
import importlib.abc
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import sys
import types
import unittest
import zlib

BASE="7e39145468e824541e38176653487baa6351e279"
SOURCES={"audit_insurance_deductions":"94476824c3541f1488af18a1438e86ed0d90a785","audit_salary_filing":"5141159d46f88390a306d14d7babd10087c4b2b5","audit_withholding_reconciliation":"a0ed345a01e7b7a9808244cfb8e6b1093356296a","automatic_slip_reference":"970d7bdd3078655c95c1d24711d6f71e5905059e","batch_mortgage_one_stop":"df9476a6eaab93b989a77053aa30144821b24c3a","recipient_name":"e54756a53755b64aed43f14551c6e283e951bd0c","batch_source_deductions":"af825648f676663753d373e6800bd0b030805f0e","audit_mortgage_filing":"26474b7c359c6c1a424c13edc5f20f637b206bc4","audit_salary_donation_limit":"75a48d0ffaabbf31c2834df05cc6fa821e0ef135","bulk_salary_only":"f991e61c4d562ac0e65c750facac0f5a22a3dc45","batch_manual_edit":"14b00a3e5315e316c6d881aef96557f9262cbf97","test_batch_manual_edit":"0d99c7424eae63de67bbf15796667c6ac92b3e9d"}
ASSETS={"batch_recalc_transport_proof.py":"0cbf4421bd9a8ba50e1ce6ad193bc9007d6b2f36a86e9c0b637aecdd1c2da96c","test_batch_recalc_transport_proof.py":"207c56d9b2ec25243fe0593c4f2e838a114ca0ceb44838ee926f6cd01b4052e0","bulk_salary_only.py.patch":"21a805fa8d6643d34779921836525096d6705f3f60f018eea7cf5a9ccf0189c0","batch_manual_edit.py.patch":"e172302980dd7e424be12822dc7a67b2f7878284e0abe4b5c6a8716d45eab316"}
PATCHED={"batch_manual_edit":"6c43a03b87eca87b5e86cf3256fa1680756c6f3d","bulk_salary_only":"cb03d1799253fd49447cc2b9070b0009eb58e6a5"}
def blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
def check(value, expected):
    if value!=expected:raise RuntimeError("PROOF_PIN_MISMATCH")
def apply(base, patch):
    old=base.decode().split("\n")
    out=[]; pos=0
    for h in re.split(r"^@@ ",patch.decode(),flags=re.MULTILINE)[1:]:
        m=re.match(r"-(\d+),(\d+) \+(\d+),(\d+) @@",h)
        if not m:raise RuntimeError("BAD_HUNK")
        start,count,newstart,newcount=map(int,m.groups())
        if start-1<pos:raise RuntimeError("ORDER")
        out+=old[pos:start-1];pos=start-1
        if len(out)!=newstart-1:raise RuntimeError("TARGET_OFFSET")
        seen=written=0
        for line in h.split("\n")[1:]:
            if not line:continue
            if line[0] not in " -+":raise RuntimeError("BAD_HUNK_LINE")
            if line[0] in " -":
                check(old[pos],line[1:]);pos+=1;seen+=1
            if line[0] in " +":out.append(line[1:]);written+=1
        check(seen,count);check(written,newcount)
    return "\n".join(out+old[pos:]).encode()
LOADER='''
import sys, importlib.abc, importlib.util, base64, zlib
class _Fixed(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, name, path=None, target=None):
        if name in _m:return importlib.util.spec_from_loader(name,self)
    def create_module(self,spec):return None
    def exec_module(self,m):
        exec(compile(zlib.decompress(base64.b64decode(_m[m.__name__])),m.__name__+".py","exec"),m.__dict__)
sys.meta_path.insert(0,_Fixed())
'''
def reproduce(get_asset,get_base):
    assets={n:get_asset(n) for n in ASSETS}
    for n,pin in ASSETS.items():check(hashlib.sha256(assets[n]).hexdigest(),pin)
    modules={n:get_base(n) for n in SOURCES}
    for n,pin in SOURCES.items():check(blob(modules[n]),pin)
    for n,pin in PATCHED.items():
        modules[n]=apply(modules[n],assets[n+".py.patch"])
        check(blob(modules[n]),pin)
    modules["batch_recalc_transport_proof"]=assets["batch_recalc_transport_proof.py"]
    z={n:base64.b64encode(zlib.compress(s,9)).decode() for n,s in modules.items()}
    boot="_m="+repr(z)+"\n"+LOADER
    ctx={}
    exec(boot,ctx)
    test=types.ModuleType("isolated_furu_proof_tests")
    test.FIXED_TEST_BOOTSTRAP=boot
    exec(compile(assets["test_batch_recalc_transport_proof.py"],"test_batch_recalc_transport_proof.py","exec"),test.__dict__)
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(test))
    if not result.wasSuccessful():return 1
    print("PASS: Linux synthetic transport/staging only; Windows, Excel, live button and private slips NOT_RUN.")
    return 0
def cli():
    if sys.platform!="linux" or sys.version_info<(3,11):raise SystemExit("HOLD: proof needs Linux/Python 3.11+")
    ap=argparse.ArgumentParser();ex=ap.add_mutually_exclusive_group(required=True)
    ex.add_argument("--repo",type=Path);ex.add_argument("--snapshot",type=Path)
    a=ap.parse_args();root=Path(__file__).resolve().parent
    def get(n):
        if a.snapshot is not None:return (a.snapshot/(n+".py")).read_bytes()
        return subprocess.run(("git","--no-replace-objects","--no-lazy-fetch","-C",str(a.repo),"cat-file","blob",BASE+":tools/"+n+".py"),
             stdin=subprocess.DEVNULL,stderr=subprocess.DEVNULL,stdout=subprocess.PIPE,check=True,timeout=5).stdout
    return reproduce(lambda n:(root/n).read_bytes(),get)
if __name__=="__main__":
    sys.exit(cli())
