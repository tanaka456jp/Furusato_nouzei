import json,subprocess,shutil,tempfile,hashlib,pathlib
from pathlib import Path
D=Path(__file__).resolve().parent; R=D.parent/'root'
run=lambda a,**k:subprocess.run(a,check=True,stdout=subprocess.PIPE,**k).stdout
pins=json.loads((R/'BC_DIAGNOSTIC_V2_PINS.json').read_bytes()); official=json.loads((R/'OFFICIAL_TREE.json').read_bytes())
old=dict((p,(o,n)) for p,o,n in json.loads((R/'PATHS.json').read_bytes()))
updated=dict((p,(o,n)) for p,o,n in pins['updated_paths'])
assert len(updated)==25 and old.keys()<=updated.keys()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def tree(fs):
    t={}
    for p,m,s in fs:
        b=t
        parts=p.split('/')
        for sub in parts[:-1]:b=b.setdefault(sub,{})
        b[parts[-1]]=(m,s)
    def calc(node):
        ents=[]
        for name,v in node.items():
            m,s=('040000',calc(v)) if isinstance(v,dict) else v
            ents.append((name+('/' if m=='040000' else ''),f"{m.lstrip('0')} {name}".encode()+b'\0'+bytes.fromhex(s)))
        b=b''.join(x[1] for x in sorted(ents,key=lambda x:x[0].encode()))
        return hashlib.sha1(b'tree '+str(len(b)).encode()+b'\0'+b).hexdigest()
    return calc(t)
fs={p:(m,s) for p,m,s in official}
assert tree(official)==pins['base_tree']
cwd=Path(tempfile.mkdtemp(prefix='material-',dir=D))
shutil.copytree(R/'cold-base',cwd,dirs_exist_ok=True)
run(['git','apply','--check',str(R/'PR9_REBASED_BC_DIAGNOSTIC_V2.patch')],cwd=cwd)
run(['git','apply',str(R/'PR9_REBASED_BC_DIAGNOSTIC_V2.patch')],cwd=cwd)
for p,(o,n) in updated.items():
    assert fs.get(p,(None,None))[1]==o and blob((cwd/p).read_bytes())==n
    if p in old and p not in ('tools/verify_excel.ps1','tools/two_up_withholding.py','tools/batch_manual_edit.py','tools/bulk_salary_only.py','tools/test_batch_manual_edit.py','vba/TaxLawUpdater.bas'):assert n==old[p][1]
    fs[p]=(fs.get(p,('100644',None))[0],n)
candid=tree([(p,m,s) for p,(m,s) in fs.items()]); assert candid==pins['candidate_tree'] and len(fs)==393
vb='tools/verify_excel.ps1'; off,previous,proposed,actual=[(x/vb).read_bytes() for x in (R/'official',R/'old',R/'proposed',cwd)]
key=b'    # Only the Excel instance created above is quit;'; assert all(x.count(key)==1 for x in (off,previous,proposed,actual))
assert actual.split(key)[1]==off.split(key)[1] and actual.split(key)[0]==proposed.split(key)[0]
assert off.split(key)[0]==previous.split(key)[0] and proposed.split(key)[1]==previous.split(key)[1]
helper=hashlib.sha256((cwd/'tools/NativeSourceGuardQA.ps1').read_bytes()).hexdigest();assert actual.count(helper.encode())==2
assert fs['tools/test_shared_runner_contract.py'][1]=='ef67b4a433bfbd4ba2068b5e1fba9072411d4c61'
run(['git','apply','--reverse',str(R/'PR9_REBASED_BC_DIAGNOSTIC_V2.patch')],cwd=cwd)
for p,(o,n) in updated.items():assert (blob((cwd/p).read_bytes()) if (cwd/p).exists() else None)==o
print(json.dumps(dict(official_tree=pins['base_tree'],candidate_tree=candid,official_blobs=len(official),candidate_blobs=len(fs),files_exact_forward_reverse=len(updated),previous_outputs_exact=16,com_cleanup_bytes=len(off.split(key)[1]),native_helper_sha256=helper,shared_runner_contract=fs['tools/test_shared_runner_contract.py'][1],unchanged_workflows={p:h for p,(m,h) in fs.items() if p.startswith('.github/workflows/')}),indent=2))
