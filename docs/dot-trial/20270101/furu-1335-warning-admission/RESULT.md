# Formal warning admission and re-edit boundary (2027-01-01 13:35 JST)
Status: local synthetic regression PASS; independent review and Windows/Excel/real-person acceptance separate.

Fixed trees:
- Dedicated: 5f86f29c3f66a2d1001ab05880753c913fc658d2
- Formal detached cumulative: a43061d5a54ab46b1eadbc5c8a4a61b4abfc68dd
- PR9 minimal detached: 57b06f3d8dad794203675ce13f37a72ed38c91b6

## Reproduced defect
The formal/minimal `make_automatic_reference` used `extracted.get("warnings") or []` and a prefix-only fatal list. Unrecognized ASCII tokens, missing/null/false/empty non-list metadata, and explicitly unverified/OCR codes could pass. Real `bulk_salary_only.all_page_rows` (document acquisition injected only) initially evaluates warnings, but target-year AUTO_REFERENCE subsequently overwrites HOLD with PROVISIONAL. Real `pack_editor_source`, `batch_manual_edit.recalculate_file` and bridge serialization could also pass a saved unrecognized token through repeated editing, because the common automatic gate still ignored it. Synthetic ordinary annual salary fixture produced ¥109,000. This is a warning-boundary defect, not a change in any tax formula. Actual customer source files and unknown future reader generation were not used.

## Final V2 correction
Use the existing dedicated fixed known-source code vocabulary (bounded known field suffixes) in formal/minimal automatic admission; reject missing/malformed/unknown as WARNINGS_INVALID. Recognized UNVERIFIED_/OCR_REQUIRES_VERIFICATION follow the existing dedicated fatal path. Preserve recognized contextual/nonfatal warnings and special SOURCE_TAX_NOT_RECONCILED reason. Preserve known reader diagnostics including actual G73 conflicting count emitted by extract_codes; fixed-casing is preserved in editor wire. Unknown or malformed source diagnostics are not copied verbatim, but become fixed INVALID_EDITOR_WARNING_METADATA. Low-level editor_warning_codes serializer unchanged (length/overflow contract preserved). The year-order diagnostic cannot hide an unknown warning. A nonstring warning list is rejected by evaluate_page before set construction; the affected person's sanitized row and healthy sibling continue. Formal existing original-G06 provenance tag stays valid only when created from the source calculation or replayed as editor metadata; a reader warning cannot impersonate that tag. A duplicate provenance tag remains HOLD on subsequent edits rather than becoming valid after serializer deduplication. Re-edit does not remove known fatal warnings.

No tax formula, deduction table, official master, PDF reader, VBA, workflow, real slips, PC/runner or formal branch was changed. The dedicated product was already guarded, so only a test fixture/hook is proposed there. Independent review identified the literal actual G73 warning omission in V1; V2 includes exact enum and test. Existing historical source warnings that are explicitly approved remain governed by the existing calculation conditions, not a broader semantic or source-authenticity certification. For example, this change does not re-evaluate preexisting contextual blank-G26 logic. Source/edit wire integrity against intentional arbitrary replacement and actual original identity remain distinct. Excel/VBA runtime, WEB and real 11-slip acceptance NOT_RUN.

## Exact intentional candidate blobs
Dedicated `dedicated-tested/`:
- tools/test_batch_manual_edit.py 708bf265bc9cbf14a706a6d2a1023d95794a606b; product unchanged
- tools/test_warning_source_admission.py d2751265de5aabb83e162762a4897ada48cf437d

Formal cumulative `formal-v2/`:
- tools/automatic_slip_reference.py 1b03d4defab1fe349b5ff08fbf06a0b9da1cd4ff
- tools/bulk_salary_only.py 427f193306d2dec5c47a565711637f831bbe20d8
- tools/batch_manual_edit.py 2a396151866a5e1f6a59ac80c913e3b1b589eb23
- tools/test_batch_manual_edit.py 54311224992f39b1f68c442040c0766bbd12f9ca
- tools/test_warning_source_admission.py d2751265de5aabb83e162762a4897ada48cf437d

PR9 minimal `pr9-v2/`:
- tools/automatic_slip_reference.py f0cd100f29e7ff073fa4500b70ac7ab1c79972a5
- tools/bulk_salary_only.py 5ce5e237cbe287deb91ae7d91aa1894bd4d7ccf8
- tools/test_batch_manual_edit.py 479b200a8e9ba3e40b3d76cd17ddd07375335106
- tools/test_warning_source_admission.py d2751265de5aabb83e162762a4897ada48cf437d

Only intentional paths above to be integrated; copied pinned dependencies are not changes. Test hook is additive import in existing batch test entry; no Workflow modification.

## Actual local verification
Each exact branch comparison: 4 supported source forms × (23 bad + 4 good) =108 cases; real direct model, batch import, actual ASCII files and recalc twice. Source acquisition is mocked to deliberately emit future/damaged warning metadata, not actual tax document extraction. Good 16 remained AUTO_REFERENCE/PROVISIONAL ¥109,000 at all four stages. Bad92:
- Old formal/minimal: 72 false direct AUTO_REFERENCE,72 false import PROVISIONAL,36 false edit1,36 false edit2,4 edit whole-operation failures; healthy sibling import92/92, completed repeat88/92.
- V2 formal/minimal: zero bad numerical reference in all four stages; healthy sibling 92/92 at all stages and zero aborted edits. Exact outcomes equal dedicated's existing behavior.
- Comparison script b192256fc2d2302b244be17709a675573e60ea83; old formal/pr9 comparison JSON b0e268d2054c1efb072afa58ea4eb354c7025422; dedicated/new formal/new PR9 comparison JSON e1c61d11ca4401846b044984860f7f22b7dde6ab.
- Separate fixture exercises every mixed bad source twice with unchanged and edited affected fields, raw preexisting editor tokens, actual G73 conflict extraction, and formal G06 tag origin and duplicate replay. New standalone tests: formal5/5, PR9 4/4 +1 explicit skip (no G06), dedicated4/4 +1 explicit skip.
- Existing batch/editor, low-blank source (actual synthetic PDFium), zero tax, source deduction, mortgage, zero-filing note, and field-number actual PDF CLI suites executed with exact source dependencies and the additive new fixture: formal56/56; minimal58/58 +1 skip; dedicated61/61 +1 skip.
- Logs: dedicated-tested-final-existing.log dad79c8425b4fcaae5a8ca5a461659708df14545, formal-v2-final-existing.log 93f8d5487426c1642a258d6d64986ecb9b2ef62a, pr9-v2-final-existing.log 2a3b436a23b4ef6b55b4426d0df43b3255168cdb. Earlier dependency-incomplete attempts preserved; missing local pinned fixture/VBA dependencies restored, no product code changed for those setup errors.

Internal requested Astra Ultra, actual backend/model usage and common usage quota data not independently available. No external delegation, remote write, workflow or paid operation performed.
