# Native G35/G36 lexical review (2027-01-01 14:35 JST)

**EXPERIMENTAL HOLD; do not adopt candidate as completed fix.** Scope = only
original single-native PDF G35 (mortgage claim count) and G36 (possible
mortgage credit); G29 is independently handled by A. No tax formula, subtype,
VBA, schema, other input, or source authorization changes.

## Fixed source and defect
Bases direct from GitHub, byte-verified Git blobs in PINS.json:
dedicated ec56625ca9290c449beef8bffe42c3ce93400cb4, cumulative formal
c73c4295ac7976248a47c07a08f170075aba21d0, actual PR9
98d86fc41bbc166772d563cff1b2522fcacc5903. Candidate source-only files
{dedicated,formal,minimal}/candidate/tools/withholding_reader.py respectively
b339f71d67a935e5a21c23bde4cfa84a4bfeb29d,
43a1d67bd308334f09e7ff9c086774062f0bd5ac,
4cb5c08bde96ac5648b7a897dafc1cf7dd57edfc.
Generic numerical lookup ignores separate minus, plus, question mark, excess
tokens and certain duplicate/attached identifiers, even where they form the
same value lane. In a real synthetic PDF, malformed G35 count appears as 1
and G36 possible credit as 300000: falsely provisional 109000 yen after
import and after repeated re-edit. This is not evidence of a valid mortgage.

V1 veto inspects all extracted native tokens within original bounded lane,
keeps blank absent, accepts only one numeric token matching existing input
(and separate trailing 回 for G35 / 円 for G36); existing AMBIGUOUS_ field
warnings survive editor and suppress the limit. It retains rather than
fills genuine source numbers, and does not use labels to invent a new
value. The new code does not read customer data.

## Actual tests
Fixture test_native_housing_detail_review.py ef6edbc15399a93ef17ac6719e6967efa28aba0c.
Run in lane tools closure: python test_native_housing_detail_review.py (fixture located
next to this report; PYTHONPATH=lane/candidate/tools), actual fitz synthetic PDF,
PDFium reader and physical ASCII TSV, 31 people per lane × import / two
roundtrips. All three exact candidates pass. Full rows in
{lane}-{base,candidate}.json; differential.py c5bbcded37a5282a95d732a698e61cf87f916338.
Per lane/per stage old12 improper provisional 109000 yen → 12 HOLD (no
one-stop, filing, trial, or tax trace numbers), 4 malformed and 4 other
prior HOLD remain, 11 legitimate records byte-identical. 17 full rows equal
incl six of eight old HOLD. Previous source warnings may be augmented for the
other two. Siblings remain independent and input TSV bytes unmodified.
Standalone tests run PASS 3/3 both isolated and combined.

Independent reviewer B actual distinct 20 people ×3 lanes import/TSV
confirms eight old 109000→HOLD and five normal/prior holds. F independent
actual 28 pages reveals same-row G35ABC/G36ABC attached suffix beyond 2
alpha chars alongside exact anchor+positive amount still incorrectly permits
109000 and replay. Source lexical revision limited, further review required.
Hidden/covered native glyphs and unsupported-font symbols also outside
evidence; do not claim render/authentication/actual personal relief or tax
verification. V2 should examine long suffix in same-row ownership without
treating unrelated ordinary identifiers as form codes; separately test lost
native paints and graphics, but not infer source values. Preserve valid
trailing unit, blank, absent, grouped currency, and prior HOLD.

Combined isolated A V2 exact + C V1 files in {dedicated,formal,minimal}/combined:
81683603333a12ea1f81602ef8a5c5af330c7de2,
763cf868e17f380ee1cceba7015e5ff463bfb02f,
4ed8300bfcbf03bae45c0f41f15753dbfaac0d55. A V2 output replay of 15 actual
synthetic persons (import+two re-edits) exactly unchanged all three lanes,
logs {lane}-combined-a.log/json. Combined C fixture PASS all three;
non-adopted due F counterexample. No actual Windows/Excel/VBA, customer,
PC, Runner, Actions, GitHub write, paid/external service. No tax-law changes.
