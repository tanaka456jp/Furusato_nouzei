"""Actual separate CLI processes per synthetic fixture; no private values in result."""
import hashlib, json, subprocess, sys, tempfile, zipfile, os
from pathlib import Path
root=Path(__file__).parent
names=['Furusato_nouzei.xlsm','FurusatoDocumentReader.exe','README.txt','THIRD_PARTY_NOTICES.txt','setup.ps1','install.cmd']
# Use exact required current names, no execute or import of ZIP members.
sys.path.insert(0,str(root/'candidate/tools'))
import verify_distribution_integrity as v
results={}
for version in ('base','candidate'):
 for mode in ('fresh','same','prior','hardlink','symlink','dangling'):
  with tempfile.TemporaryDirectory() as td:
   d=Path(td);p=d/'source.zip';out=d/'receipt.json';target=d/'target-missing'
   with zipfile.ZipFile(p,'w') as z:
    for name in v.REQUIRED:z.writestr(name,b'synthetic')
   data=p.read_bytes();h=hashlib.sha256(data).hexdigest()
   if mode=='same':out=p
   elif mode=='prior':out.write_bytes(b'prior')
   elif mode=='hardlink':os.link(p,out)
   elif mode=='symlink':out.symlink_to(p)
   elif mode=='dangling':out.symlink_to(target)
   proc=subprocess.run([sys.executable,str(root/version/'tools/verify_distribution_integrity.py'),str(p),'--expected-sha256',h,'--output',str(out)],capture_output=True,text=True)
   intact=p.read_bytes()==data
   prior_intact=out.read_bytes()==b'prior' if mode=='prior' else None
   results[version+':'+mode]={"exit":proc.returncode,"zip_preserved":intact,"prior_preserved":prior_intact,"target_created":target.exists(),"hold_receipt":proc.returncode==0 and 'HOLD' in proc.stdout}
print(json.dumps(results,indent=2))
