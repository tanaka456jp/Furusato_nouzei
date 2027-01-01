# 2027-01-01 15:35 JST — G29 long damaged/duplicate label source gate
## Fixed input
Dedicated 2f3aa4995562a2f7bd4e755630a70dcd7ef3e873; detached cumulative formal 05e3e17388617a9f7a6a6be169d32df5dbb9ef11; PR9-min 6746bc8841ef21aa4142e01896c9aeab7a9459f3; actual PR9 head remains 98d86fc41bbc166772d563cff1b2522fcacc5903. Read exact previous G29_REMAINING_HOLD.md (f814a936), G29_LONG_TOKEN.json (b23546ca). Previous V2 source exact reader71193ad1/8942783e/f479e3ba. No branch writes, other developer dispatch, actions, real data or tax-law formula/masters modified.

## Finding and scope
Old G29 veto recognizes short ASCII suffix (one/two letters), or joined non-Latin token. A long G29ABC can escape this scope: physical synthetic sole label plus explicit numeric amount and same-row duplicate before/beyond a valid G29 allow provisional 34,000 yen instead of review, despite amount ambiguity. Long token in a separate remarks field is legitimate and must not globally poison the record.

V1 adds a review-only lexical geometry check. When exactly one G29 exists, same-row long G29-prefixed ASCII token within two existing native amount spans and without an intervening exact native field causes review. When no exact G29 exists, require two other exact G-code anchors in the same column on different rows, one near the token, and a numeric token inside its bounded amount lane. Does not invent a field or fill/change an amount. D found V1 false HOLD for explicitly labelled same-row remarks outside the original amount lane. V2 fences only an exact 摘要/摘要欄/caption alias outside the established G29 lane and before the identifier. Author found V2 false HOLD on a sole long identifier explicitly preceded by adjacent same-row 摘要 even though aligned with code grid. V3 adds the explicit preceding nonoverlapping nearby remarks label exception only if no other exact field separates label and token. Original G29 lexical, numeric and blank gates remain intact. Only _native_g29_credit_veto in the native reader changed. No re-edit logic changes; existing fatal G29 warning flows through batch; no modification to two-up, tax formula, law master, or unrelated source fields. The separate B task owns blank/replay.

## Final V3
| Lane | withholding_reader.py | test_withholding_reader.py |
|---|---|---|
| Dedicated | e76dd07da70dd1664e96e096b59d836011dc767a | cc0f02640414011fa241881c3a7c2a1643b4bd02 |
| Formal | d5309e9f866d90d5038b14a4ff55bae5e8b73bfd | 43563c395c6b55070c3badd643b930593ca680fb |
| PR9-min | caa0935079c85bff56f5fccf0d7188123bf49124 | 0bae01131d0d65aca0e750e41e1e80496caf7021 |

Paths v3/{lane}/tools. V1 and V2 separately preserved under candidate/ and v2/; not adoption candidates.

## Actual local execution
Existing WithholdingTest suite 46/46 per lane (138/138). The existing physical G29 test now has 28 synthetic standalone pages and 28 mixed pages, actual native PDFium read, batch import and 2 unedited TSV replays, exact warnings and valid controls. Initial suite's only two errors were missing unchanged existing VBA source in isolated local tree; retrieved exact per-lane vba/TaxLawUpdater.bas (9a0d037e/95417642/9a7558be) then full tests passed. No execution of VBA/Excel.

Additional actual physical synthetic PDF 20 cases per lane comparison (single extract, mixed import and two TSV replays): prior three incorrect provisional cases (long_sole, long_before, long_after_far) HOLD on all three stages; twelve ordinary provisional controls preserved, five prior HOLD remain. Long-after in our exact geometry was already HOLD, not counted as a new correction. Low-income malformed long sole no longer infers applied-credit zero, retains warning and HOLD; genuine low blank original inferred zero persists (separately held by existing mortgage condition). A real separate remarks identifier, sole remarks, same-column distant remarks, same-row caption outside lane, colon and parenthesized caption, and adjacent preceding sole-caption all retain previous provisional result. Warning and field are checked independently, not only aggregate limit. No rows lost. 
- Script long_matrix_v2.py eb4e43e2e9673c82ca0c7691b6aa1504b4a724fb
- Actual old JSON same for all lanes: 3ec31bfd266fa57d7a763f5b2a21c4e2c19089bf
- Actual final V3 JSON same for all lanes: cadc641e62db5645fdd4fb940c8ce64c9c848c66
- V3 46/46 logs dedicated ed3f52bc6fd69b14458a4c195d4247ea35ee1890 / formal b7321f6e4cd34d33b6fccbf8b62d2399f56dc2b3 / PR9-min 12b90353378e6c70e5bb5a17c384906c447dea7a.
Independent D V3 review separately submitted to parent; author only records D's two actual earlier counterexamples as repaired evidence, not unverified independent PASS.

## Limits
This is bounded existing native source/token/row ownership, not visual paint authenticity, complete phrase/identifier semantics, OCR, paired-slip mortgage support, real 11 forms, Excel or Windows acceptance. Hidden/covered zero and other unrecognized layouts remain previous HOLD/unverified. Extremely distant or unaligned long tokens without sufficient grid/amount evidence are deliberately not globally classified; not a certification of their value or source. Explicit caption exception is geometrically bounded and does not prove original authenticity. Existing report/re-edit HOLD on missing/blank cases handled separately; no claim resolved here.
