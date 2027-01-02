# Native G28/G45 optional amount integrity (2027-01-02)

Fixed bases: dedicated c9a9a82404858c2c298f77510feabde70b8d7574,
formal cumulative detached 68cc91e2b69b8dd705f282c3cd7b07e45acddf46,
PR9-min fffe154be135d586ae8980702726c122e6b98dab.

## Concrete failure

On actual synthetic single-slip PDF text, generic code extraction accepted
a valid-looking 0 token adjacent to visible '?' or '-' in G28 (earthquake
deduction reference) or G45 (old long-term premium reference). It also
admitted repeated identical zero code occurrences. Thus a malformed
printed optional box was silently treated as zero/missing and the real
batch entry point emitted ¥109,000 PROVISIONAL, preserved through two
no-edit TSV recalculations. The fixed dedicated version already held
short fused tags; formal/minimal did not. Long attached code-like tokens
aligned in a corroborated code column with a separate numeric payload
also falsely passed all three versions. No amount is inferred in the fix.

The existing source-bound G29 bounded-amount veto is generalized to take
an explicit tag and called for G28/G45. G29 retains the exact same
parameterized predicate through a compatibility wrapper. Exact repeated
or damaged short codes, malformed value lanes and locally corroborated
long damaged tags trigger the existing AMBIGUOUS_<field> vocabulary,
suppress the candidate field and preserve HOLD through the existing
warning/replay wire. Independent N/E/L labels retain their fences.
A true blank or a unit-only box remains distinct from explicit zero.
Distant long strings without corroborated code geometry remain unaffected.

No change to tax law, deduction calculations, tax masters, workbook,
VBA, G08 source guards, or accepted warning/wire trust boundary.
Formal/minimal legacy positive G45 initially provisional then replay-held,
and PR9 valid positive G28 initially held then replay-provisional, are
separate pre-existing limitations, not fixed by this malformed-amount
veto. Weak or overlapping code-like strings outside the established
geometry, hidden/nonprinting content, nonnative OCR and two-up reader
routes are not certified by this change. Explicit removal of source
warnings outside the protected editor is not authentication.

## Evidence

Three independently pinned lanes each generated 29 physical synthetic
PDF pages, used product extract/all_page_rows/write_batch_bridge and
recalculate_file twice, and checked original bytes unchanged. Initial
false ¥109,000 provisional -> HOLD: dedicated 8, formal 13,
PR9-min 13. Already-held cases retained: 8/2/2. Exact other cases retained:
13/14/14, which include known separate legacy residuals (not PASS claims).
The same 13 targeted malformed fixtures hold on all three candidates and
the explicit 12 blank/zero/neighbor/distant controls remain provisional.
All new regressions and existing direct G29 replay (2/2 per lane) pass.
Existing dedicated/formal coded quake, labelled quake and structured
payment tests 7/7 each. PR9-min no such exact test files exist at its
frozen tree. Native Excel/Windows/actual slips and statutory acceptance
NOT_RUN. Raw PDF/TSV contain only synthetic facts; no personal data.

Static VBA existing AMBIGUOUS_ prefix and field membership checked on
exact sources (dedicated 9a0d037e, formal 95417642, PR9 9a7558be).
Python physical replay PASS does not establish real Excel bridge or
source-shadow implementation at formal/minimal.

All patch applications cold-verified against fixed original blobs,
preserving exact candidate bytes; PINS.json enumerates source/test and
differential evidence hashes. Product and test files are local only;
no GitHub writes, PC, Runner, Actions, new dependencies, fees or real
data. Formal adoption subject to independent review and required gates.

## Existing direct suite and independent review

Formal full direct reader suite first ran 112 cases (109 successful, 2
missing-VBA fixture errors, one isolated missing-font fixture-module
failure). PR9-min first ran 105 cases (102 successful, same three
harness omissions). Restored original frozen VBA and test modules,
then the three failed methods passed on separate targeted retries
in both lanes, including the isolated missing-CJK worker. Combined
coverage: 112/112 formal, 105/105 PR9-min; NOT a single clean full run.
Dedicated first loader errored due the same missing VBA fixture;
full retry is recorded separately. No product or test relaxation.

Independent D: actual 36 native synthetic pages per lane and 2 no-edit
replays, 6/14/14 original erroneous provisional results become HOLD;
22 reader/amount/replay outputs exactly unchanged per lane; dedicated
8 previous HOLDs preserved with additional field-specific warning.
D confirmed G29 wrapper equivalent and no new inference. Limited review,
visible bounded geometry only. D's independent probe/JSON are not
self-review evidence.

Dedicated full retry finished **138/139**, single existing exact source
vocabulary contract failure. Re-ran failing method on the fixed
original base and reproduced it: Python _SOURCE_WARNING_CODES includes
UNSUPPORTED_G29_UNPARSED_AMOUNT, missing in the original VBA explicit
single-import vocabulary. The fatal prefix tuple is already equal; no
other difference. C reuses the existing AMBIGUOUS_ field vocabulary
already present in both, does not touch either vocabulary, and did not
introduce this failure. Existing G29 warning bridge defect remains a
separate corrective item; do not mark full dedicated suite PASS.
