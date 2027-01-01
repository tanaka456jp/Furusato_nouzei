"""Real Linux filesystem lock-directory failure; synthetic data only.

Inject a foreign child during the staging replace boundary, but do NOT mock
rmdir or its errno. This tests loss of the lock removal acknowledgement at
the native filesystem level. Not Windows, not a live release.
"""
import pathlib, sys, tempfile
from unittest.mock import patch
import os, json
from collections import Counter

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent/'candidate'/'tools'))
import collect_local_release_evidence as c
from release_readiness import REQUIRED, REVIEWER_ROLES
HEAD='a'*40

def expect(expected, fn):
    try:fn()
    except ValueError as ex:
        assert str(ex)==expected,(str(ex),expected)
    else:raise AssertionError(expected)

counts=Counter()
for spelling in ('normal','dotdot','symlink'):
  for gate in REQUIRED:
    for case in ('success','post_replace_not_empty','pre_replace_not_empty','abandoned'):
      with tempfile.TemporaryDirectory(prefix='furusato_synthetic_lock_') as td:
        root=pathlib.Path(td);canonical=root/'canonical';canonical.mkdir()
        if spelling=='normal':folder=canonical
        elif spelling=='dotdot':
            child=canonical/'child';child.mkdir();folder=child/'..'
        else:
            folder=root/'alias';folder.symlink_to(canonical,target_is_directory=True)
        target=folder/'manifest.json'; proof=folder/'proof.bin'; proof.write_bytes(b'synthetic fixture')
        c.create_local_manifest(target, HEAD)
        lock=canonical/('.'+target.name+'.record.lock')
        original=target.read_bytes()
        def record():return c.record_local_evidence(target,gate,proof,REVIEWER_ROLES[gate][0],explicitly_reviewed=True)
        peer=lock/'peer'
        if case=='success':
            assert record()['release_decision']=='HOLD'
            assert not lock.exists()
            assert gate in json.loads(target.read_bytes())['checks']
        elif case=='abandoned':
            lock.mkdir();peer.write_bytes(b'synthetic lock witness')
            expect('MANIFEST_WRITE_BUSY_OR_ABANDONED',record)
            assert target.read_bytes()==original
            assert peer.read_bytes()==b'synthetic lock witness'
        else:
            replace=os.replace
            def interfere(src,dst):
                # Real native rmdir now fails ENOTEMPTY; peer witness stays.
                peer.write_bytes(b'synthetic lock witness')
                if case=='pre_replace_not_empty':raise PermissionError('synthetic early write failure')
                return replace(src,dst)
            with patch.object(c.os,'replace',side_effect=interfere):
                expect('MANIFEST_LOCK_RELEASE_HOLD_CHECK_RECORD_BEFORE_RETRY',record)
            assert lock.is_dir()
            assert peer.read_bytes()==b'synthetic lock witness'
            assert c.check_local_manifest(target,HEAD)['release_decision']=='HOLD'
            changed=target.read_bytes()
            if case=='pre_replace_not_empty':
                assert changed==original
                assert gate not in json.loads(changed)['checks']
            else:
                assert changed!=original
                assert gate in json.loads(changed)['checks']
            expect('MANIFEST_WRITE_BUSY_OR_ABANDONED',record)
            assert target.read_bytes()==changed
        counts[case]+=1
print(json.dumps({'native_linux_conditions':sum(counts.values()),'passed':dict(counts),
 'rmdir_mocked':False,'release_authorized':False,'windows_native':False}))
