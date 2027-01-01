# Local candidate assembly — exact source capture and no-clobber output

Scope: all three fixed trees share product blob 7765f27841a31e409bd34ec48403a82384bcd574 and fixture blob 8e8651280f2495371c370507c85576623c3bfdbf:
- dedicated 5f86f29c3f66a2d1001ab05880753c913fc658d2
- formal cumulative a43061d5a54ab46b1eadbc5c8a4a61b4abfc68dd
- current PR9 minimal 57b06f3d8dad794203675ce13f37a72ed38c91b6

Direct GitHub tree and exact source hashes matched. Distinct problem in tools/assemble_excel_candidate_local.py: branding checked earlier workbook/README bytes but ZIP construction and final comparison reopened current source paths. A replacement can pass the old candidate archive creation despite not being the bytes that were reviewed. Also exclusive output collision after initial existence check enters unconditional destination deletion, which removes the peer file. No actual user files were affected; demonstrations are synthetic actual OOXML/binary/text files. Existing signed-release and public release gates unchanged.

## Candidate

Only two paths, same candidate applicable to these exact three parents:
- tools/assemble_excel_candidate_local.py 9a198889aed05c9cd8be776ae8f732ec830d9e24
- tools/test_release_candidate_branding.py c18d82f6a36c53875662d55c62adccb410daf4b5

Capture three bounded regular inputs from one handle each, compare lstat/fstat identity/size/time before/after; reject direct symlink, observed substitution, same physical input collision and oversized inputs. Review captured workbook/README bytes; archive exactly captured bytes, not a second live source path. Validate staged member names/size, CRC and exact digest with a single archive handle and hash that same bounded archive. Recheck source bytes and identity before publication so observed changes fail closed. Build in owned private stage under destination parent; create-only publish using Linux/POSIX hardlink or Windows rename that refuses existing destination. No unconditional destination deletion. Verify published identity and digest; if changed/uncertain, leave destination untouched and report failure. This is only local pre-publication candidate assembly; no signature/authenticity verification or distribution approval.

## Actual Linux evidence

Existing test_release_candidate_branding 7/7 at base, 15/15 at candidate (old 7 + 8 new methods, one 3-member subtest). Actual controlled differential (separate exact base/candidate processes):
- Workbook old branding replaced by different stale-version OOXML after review, reader replaced and README wrong head replaced: baseline 3/3 silently packaged changed bytes; candidate mixed 0, HOLD/no candidate 3/3.
- A peer output appearing after initial preflight: old exclusive-create exception deletes actual synthetic peer; candidate refuses and preserves peer bytes.
- Normal exact archive contents and receipt, observed source substitution between stat/read, archive wrong member despite valid CRC, direct symlink rejection, oversized sparse input rejection, peer replacement after publication (no receipt, never delete peer) tested. Source bytes in stable case unchanged; owned temp directory cleanup confirmed.

Results: CANDIDATE_TEST.log, BASELINE_TEST.log, DIFFERENTIAL.log, differential.py. Source can still change after final recheck, and noncooperative path/parent directory replacement or same-metadata tamper cannot be authenticated; no claim of simultaneous immutable cross-input snapshot or trusted signature. Stage directory privacy relies on local filesystem/account; unsupported POSIX hardlink fails closed. Windows rename, Windows file identity support, NTFS/SMB semantics, large-file memory performance (bounded captures can use up to about 221 MB plus work), Excel/VBA, Authenticode, real print, independent manual approval and formal release NOT_RUN/HOLD. ZIP member payloads exact; archive metadata/timestamps from generated entries are not intended to reproduce prior archive byte identity. No Workflow, PC, Runner, Actions, network/fees, customer data or GitHub writes by author. Internal 6.2 Astra/Ultra requested; actual backend/usage unverified.

Independent review of these exact candidates requested; native release acceptance not asserted. Prior Run53073111665 was not rerun.
