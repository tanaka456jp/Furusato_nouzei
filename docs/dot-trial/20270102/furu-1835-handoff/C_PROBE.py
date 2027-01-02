"""Actual physical old/new package verification; artificially generated data only."""
import importlib.util, json,sys,tempfile
from pathlib import Path
from unittest.mock import patch
root=Path(__file__).resolve().parent;lane=sys.argv[1];sys.path.insert(0,str(root/lane/'tools'))
import package_ready_to_use_review as new
import test_distribution_archive_capture_20270102 as fixture
spec=importlib.util.spec_from_file_location('old_package',root/'old'/lane/'package_ready_to_use_review.py');old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
rows=[]
with tempfile.TemporaryDirectory() as td:
 p=Path(td);a,argsa,ra=fixture.build(p,'A',12);b,argsb,rb=fixture.build(p,'B',13);original=(fixture.sha(a),fixture.sha(b));
 for version,mod in [('old',old),('new',new)]:
  for case,path,args in [('valid-A',a,argsa),('valid-B',b,argsb),('wrong-without-race',a,argsb),('ABA-crossed',a,argsb)]:
   op,calls=fixture.replacement_hook(a,b)
   try:
    if case=='ABA-crossed':
     with patch.object(mod,'ZipFile',side_effect=op):r=mod.verify_distribution_archive(path,**args)
    else:r=mod.verify_distribution_archive(path,**args)
    result={'result':'ACCEPT','archive_sha256':r['archive_sha256'],'workbook_sha256':r['workbook_sha256'],'reader_sha256':r['reader_sha256']}
   except ValueError as exc:result={'result':'HOLD','reason':str(exc)}
   if case=='ABA-crossed' and version=='old':assert result['result']=='ACCEPT' and result['archive_sha256']==ra['archive_sha256'] and result['workbook_sha256']==rb['workbook_sha256'] and result['reader_sha256']==rb['reader_sha256'],result
   elif case in ('ABA-crossed','wrong-without-race'):assert result['result']=='HOLD',result
   else:assert result['result']=='ACCEPT',result
   assert (fixture.sha(a),fixture.sha(b))==original
   rows.append(dict(version=version,case=case,**result))
print(json.dumps({'scope':'Actual physical synthetic ZIP and dummy non-executed XLSM/PE; no native signing or authority','lane':lane,'cases':rows},indent=2))
