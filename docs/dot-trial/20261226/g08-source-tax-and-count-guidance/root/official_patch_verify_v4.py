import json,pathlib,hashlib,subprocess,tempfile,shutil
root=pathlib.Path(__file__).resolve().parent
previous=root.parent.parent/'furu-20261226-1135/root'
meta=json.loads((root/'OFFICIAL_DIRECT_PINS_V4.json').read_text())
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def find(path,pin,dirs):
    for base in dirs:
        p=base/path
        if p.exists() and blob(p.read_bytes())==pin:return p.read_bytes()
    raise ValueError((path,pin))
def run(d,*args):return subprocess.run(['git',*args],cwd=d,check=True,capture_output=True).stdout
with tempfile.TemporaryDirectory() as td:
    d=pathlib.Path(td)
    run(d,'init','-q');run(d,'config','core.autocrlf','false')
    rows=meta['paths']
    for row in rows:
        if row['old']:
            p=d/row['path'];p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(find(row['path'],row['old'],[previous/'cold-base',previous/'official',previous/'old',root/'base',previous/'actual-final']))
    run(d,'add','.')
    # capture index as source boundary; do not need a local commit
    for row in rows:
        p=d/row['path'];p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(find(row['path'],row['sha'],[root/'combined-v4',previous/'cold-final',previous/'integrated-final']))
    run(d,'add','-N','.')
    diff=run(d,'diff','--binary','--no-ext-diff','--no-color')
    (root/'PR9_DIRECT_FINAL_V4.patch').write_bytes(diff)
    # Fresh temp original only, no changes or worktree config to existing GitHub repo.
    with tempfile.TemporaryDirectory() as tmp2:
        cold=pathlib.Path(tmp2);run(cold,'init','-q');run(cold,'config','core.autocrlf','false')
        for row in rows:
            if row['old']:
                p=cold/row['path'];p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(find(row['path'],row['old'],[previous/'cold-base',previous/'official',previous/'old',root/'base',previous/'actual-final']))
        run(cold,'apply','--check',str(root/'PR9_DIRECT_FINAL_V4.patch'))
        run(cold,'apply',str(root/'PR9_DIRECT_FINAL_V4.patch'))
        for row in rows:
            assert blob((cold/row['path']).read_bytes())==row['sha'],row['path']
        print(json.dumps({'paths':len(rows),'verified':len(rows),'official_base':meta['official_base'],'patch_blob':blob(diff),'non_force':True,'windows':'NOT_RUN'},indent=2))
