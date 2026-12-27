"""Instrument the approved CLI's file I/O; file changes here are ordinary replaced synthetic revisions."""
import sys, json, hashlib, io, tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,sys.argv[1])
import prepare_official_excel_release as m
import test_prepare_official_excel_release as t
# Only synthetic interchangeable serializations; content and authority gates stay identical.
report=t.make_paper()
base=json.dumps(report).encode('utf-8')
later=json.dumps(report,indent=4).encode('utf-8-sig')
real=Path.open
rows=[]
with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as d:
    p=Path(d)/'paper'; others=Path(d)/'others'; others.write_bytes(b'{}')
    vals={"candidate_archive_sha256":"a"*64,"candidate_workbook_sha256":"b"*64,"candidate_reader_sha256":"c"*64,"private_review_records":5}
    for n in [len(base),511999,512000,512001,1048576]:
      with real(p,'wb') as f:f.write(base.ljust(n,b' '))
      firsthash=hashlib.sha256(base.ljust(n,b' ')).hexdigest()
      sizes=[];opened=[]
      class Stream:
        def __init__(self,f): self.io=f
        def __enter__(self):self.io.__enter__();return self
        def read(self,*a): 
            data=self.io.read(*a);sizes.append((next(iter(a),-1),len(data)));return data
        def __exit__(self,*a):
            self.io.__exit__(*a)
            if len(opened)==1:
                new=p.with_suffix('.private-revision')
                with real(new,'wb') as w:w.write(later)
                new.replace(p)
      def opened_file(path,*a,**kw):
        if path!=p:return real(path,*a,**kw)
        opened.append(a[0] if a else kw.get('mode','r'))
        return Stream(real(path,*a,**kw))
      argv=['probe','--head','1'*40,'--run-id','3','--version','v4.18.36','--candidate','unused','--expected-sha256','a'*64,'--output-folder','unused','--ci-receipt',str(others),'--private-manifest',str(others),'--physical-paper-review',str(p)]
      with patch.object(Path,'open',opened_file),patch.object(sys,'argv',argv),patch.object(m,'verify',return_value=vals),patch.object(m,'stage') as stage,redirect_stdout(io.StringIO()):
        rc=m.main()
        actual=stage.call_args.args[-1]['print_report_sha256'] if stage.called else None
      rows.append(dict(input=n,rc=rc,opens=opened,reads=sizes,binds_first=actual==firsthash if actual else None))
      if hasattr(m,'read_private_bytes'):
        assert len(opened)==1 and sizes==[(512001,min(n,512001))]
        assert (rc==0 and actual==firsthash) if n<=512000 else (rc==2 and actual is None)
      else:
        assert (len(opened)==2 and rc==0 and actual==hashlib.sha256(later).hexdigest()) if n<=512000 else (rc==2 and actual is None)
print(json.dumps(rows))
