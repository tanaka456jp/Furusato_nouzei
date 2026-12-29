# 2026-12-29 — Native single-slip recipient visibility gate (limited review)

Base: e8beb1f4444e96b35fbe0d950bbd09923246c44f. This isolates the single-slip recipient-name lane; the separate G04/G05/G06 two-up salary amount boundary candidate is not included.

Fixed blobs:
- tools/withholding_reader.py: 0778c3d8ccff97c7ed47566340414c0d0661782e
- tools/recipient_name.py: 7c87f6aba1f48e5407b507705350c078003e367e
- tools/two_up_withholding.py: f95b4a001f8902e71b334cdc1fa78a2db892f7d8
- tools/test_single_native_e03_visibility.py: 93d3a3d68ab1914ba4106ffde86b361f073bac43

For explicitly enabled native single-slip identity extraction, positive E03/name/label/heading candidates must have a bounded physical text-owner and visible-ink witness. A failed witness withholds the candidate name and affected calculation (UNSUPPORTED_MULTIFORM_RECIPIENT_REVIEW), rather than guessing. Default opt-out, unrelated two-up scope, existing no-positive-candidate behavior and source files are preserved. Limit the render geometry to existing 10,000pt-side / 20M-pixel policy; fail closed before rendering oversized geometry.

Evidence (synthetic only; Linux PDFium):
- Internal implementation: native 5/5 after V2, prior 16 native tests passed on earlier version. Twenty synthetic hidden/white/covered scenarios across name/heading/label/E03 and rendering channels held the affected candidate, with healthy siblings unchanged. No-edit recalculation held three cases.
- Independent review V2: eight real synthetic page geometry cases (four accepted and four held before target render); all eight healthy sibling results preserved. Earlier V1 review had 21 cases including legacy API; V2 is LIMITED_REVIEWED, not general PDF authenticity proof.
- Root independent seven synthetic multi-page PDF cases, exact V2 source: six hidden/white/covered identity signals declined with HOLD and no reported name, one genuinely visible target retained provisional 34,000 yen; seven healthy sibling results retained provisional 34,000 yen. No customer data.
- Root previously ran exact V2 native five methods successfully; complete broader suite only to be marked PASS if separately evidenced.

Remaining limits: no-positive-name candidates can still retain the prior anonymous provisional state; ambiguous overlap in legacy API can conservatively HOLD. Resource caps do not certify overall maximum file-processing time, every conceivable PDF visibility/occlusion operation, rendering integrity or product tax correctness. Windows/Excel/VBA real execution, Web, actual 11-slip acceptance and formal release NOT_RUN/HOLD. No formal PR/main, Workflow, Runner or configuration change. No external Work/Codex delegation, no charged API; internal model backend/shared usage metering unconfirmed.
