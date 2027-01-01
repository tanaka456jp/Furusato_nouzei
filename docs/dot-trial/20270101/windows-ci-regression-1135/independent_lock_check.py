"""Independent synthetic checks for post-publication cleanup faults (Linux only)."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json, os, sys
sys.path.insert(0, str(Path(sys.argv[1]).resolve() / "tools"))
import collect_local_release_evidence as c
from release_readiness import REQUIRED, REVIEWER_ROLES
HEAD = "1" * 40
gate = next(iter(REQUIRED))
role = next(iter(REVIEWER_ROLES[gate]))
count = 0
for alias in (False,True):
    for fail_after in (False,True):
        with TemporaryDirectory(prefix="furu_independent_lock_") as d:
            base = Path(d); real=base/"real"; real.mkdir()
            if alias:
                spelling=base/"alias"; spelling.symlink_to(real,target_is_directory=True)
            else: spelling=real
            manifest=spelling/"manifest.json"; evidence=spelling/"sample.txt"
            evidence.write_bytes(b"completely synthetic receipt")
            c.create_local_manifest(manifest,HEAD)
            target=real/".manifest.json.record.lock"; seen=[]
            rmdir=Path.rmdir
            def rmdir_fault(p):
                if p.exists() and target.exists() and os.path.samefile(p,target):
                    seen.append(str(p))
                    if fail_after: raise OSError("synthetic release failure")
                return rmdir(p)
            with patch.object(Path,"rmdir",rmdir_fault):
                try:
                    c.record_local_evidence(manifest,gate,evidence,role, explicitly_reviewed=True)
                except ValueError as exc:
                    assert fail_after and str(exc)=="MANIFEST_LOCK_RELEASE_HOLD_CHECK_RECORD_BEFORE_RETRY",exc
                else:
                    assert not fail_after
            payload=json.loads(manifest.read_text())
            assert gate in payload["checks"] and len(payload["checks"])==1
            assert len(seen)==1 and target.exists()==fail_after
            if fail_after:
                snapshot=manifest.read_bytes()
                try: c.record_local_evidence(manifest,gate,evidence,role,explicitly_reviewed=True)
                except ValueError as exc: assert str(exc)=="MANIFEST_WRITE_BUSY_OR_ABANDONED"
                else: raise AssertionError("retry not refused")
                assert manifest.read_bytes()==snapshot
                target.rmdir()
            count+=1
print(f"Independent actual Linux files and lock fault injection: {count}/4 PASS; no Windows/Excel or release authorization.")
