# D independent final G72/G74 diagnostics V2 — LIMITED_REVIEWED

Verified candidate git blobs:
- Dedicated Python bulk_salary_only.py: 065e61d6bd478b33c7cb3c2d2f17c8ad2652745c.
- Formal Python bulk_salary_only.py: e60a39dd2f2f2aedefc89b0424bc71325189209e; batch_manual_edit.py c6a4855d8cd353f2e485992f6595ecd3e5df068f.
- VBA: dedicated 9a0d037ef07ec32a19e5f74155cc047e5e91bd18 / formal 4fc089ea9fc9e457f3ac4046cf15b75a597d8c96 (unchanged from reviewed V1; exact prior VBA 247a83a259ff197a6a7c835ec77a258fa574a48b / f6d0f4e117c1e3a29a2bb0d957b782684a461586).
- Shared exact regression file a61453dc27d08b5adf58017ad81cc26b682b1a21 executed by this reviewer: dedicated 4/4, formal 4/4, including real synthetic PDF CLI and static VBA consumer check. Native VBA not executed.

Independent repeat/extension: `diagnostics_v2.py` (blob71ef5f35e172fa73247e268702e485ce54104d97); `diagnostics_v2.json` (blob2c9d7db3607acea27d532762e654d19b8dfa7bfe). 26 independent synthetic pages x2 lanes x2 versions x2 phases =208 actual output rows. Every old/new row's fields compared: changes exclusively REASON (dedicated 12 import,10 recalc; formal14 import,10 recalc). Five normal rows per lane/phase retain provisional 34,000 synthetic yen; positive special-relatives remain HOLD with their prior income-detail reason. Exact new specific reason appears only for HOLD, blank reference and filing limit, all five primary numeric output fields present. The original PDF bytes were unchanged.

V1 gap closed: both formal G72/G74 with malformed G08 now emit MULTIPLE on import, and prior missing-required-edit reason on recalc; G04/G05/G06 missing similarly produce MULTIPLE on import. G26/G46 with new enum remain broad due explicit other warning. No-edit G06 recalc has always reconstructed total from entered components (synthetic 1,350,000 old/new); specific family diagnostic remains HOLD, not verification of original G06. The new reason therefore does not imply all original source facts are authenticated.

- 416 actual direct warning/format calls (104 per lane/version), duplicate known codes map together; unrelated or unrecognized explicit warnings broaden to multiple review; non-native/malformed list generic.
- 280 actual field-boundary calls (70 per lane/version); each candidate yields 50 absent/None/blank/boolean/floating values MULTIPLE and 20 exact integer values (incl explicit zero) specific. This proves new guard only concerns reason display, not source admissibility.
- 36 actual editor warning injection output rows (9 per lane/version), changes exclusively reason, existing normal and fatal-warning statuses retained.
- 96 actual direct writer tests (24 per lane/version). Every exact new reason combination invalid through status or nonblank amount (5 per candidate) rejects before touching sentinel; valid HOLD with blank amount serializes.

No material remaining regression in exact scoped diagnostic patch. Formal preexisting general reason grammar/serialization not an exhaustive allowlist; near aliases may still be serialized; this patch guards exact new reason only. Do not claim full untrusted bridge authenticity. VBA label maps new enum to 原票で確認 + 明瞭なPDFの再取込/個別確認, strict HOLD gate before output display, no calculation changes. Windows/Excel native actual 11 slips, final tax acceptance, and formal release remain NOT_RUN/HOLD. No PC/Runner/Actions, official branch writes, external delegation, paid operations or real taxpayer data used; only local synthetic Linux tests and static review.
