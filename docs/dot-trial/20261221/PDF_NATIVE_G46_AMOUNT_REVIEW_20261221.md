# Native income-slip G46 basic-deduction evidence (narrow scope)
 
Dedicated integration parent: `faae759961bce99730f4b287413744f991030fe6`. The separate draft PR #9 head `4c1c45cb0fe0a4ad3c044c736528b02a88dcb74f`, main `7c502c997c2851f50398a9a2df831156c8b3ae51`, both workflow blobs and all payroll/calculation sources are outside this change. The four changed files match the independently replayed cumulative patch (SHA-256 `343c7b08c6cede29e343f49be9d66b145df2a098269a12d9684f37a25be2ab1f`). No source slip or extracted personal contents are recorded here.

| File | Fixed reviewed Git blob |
|---|---|
| `tools/withholding_reader.py` | `2ccef53e8b32163fb1c72c56115f381021dd84d3` |
| `tools/two_up_withholding.py` | `3b4cd9e8d1bb49deb3568b1a965305da64f3221e` |
| `tools/test_native_basic_amount.py` | `b26cbf08339f9e208a0240e9d51f4a3ff94efa58` |
| `tools/test_native_g26_included.py` | `31516eec520e35020bd3ac1c03fe63d8c9ac5e6b` |

When a fixed native G46 amount has ambiguous visible characters or geometry, report it as unobserved rather than producing a provisional reference from a partial number. For recognized two-up slips, virtual spaces inserted by PDFium do not split an otherwise continuous printed run in the same native text object across a G46 ownership edge. Real printed whitespace, unrelated glyphs and independent neighboring text objects are not absorbed. Outside glyphs can veto a number; they can never become part of it. Explicit zero, recognized positive amounts and neighboring fields remain separately evaluated. This evidence does not claim general OCR or pixel-level visibility.

- Developer: **96/96** targeted Linux regression methods with actual PDFium 153.0.7999.0 (12.378 seconds). Common tight/wide synthetic boundary set: 24/24 HOLD with no provisional reference (previously 20 false provisional and 4 already HOLD). Regression log SHA-256: `d481ce463c5808d87a6aad71d8d126b48b74301d0b9610e76156fc1dad343c74`.
- Independent D: **REVIEWED, native G46 scope only**. Independently reran 91 of the fixed 96 methods; the five disk-writing cases were not rerun by D. Independent contrast set: **94/94** (36 boundary cases and 58 normal, neighboring or UTF-8 controls), with 22 false positive v3 cases reduced to zero inside that set. In addition, 72 partner/last-page observations retained their valid results. The common 24 were all held with empty references. These overlapping groups are not combined as distinct totals.
- Independent replay: 25 parent blobs verified, 2 incremental and 4 cumulative changed paths; both reconstructed 26-file working copies matched. Four candidate and six unchanged calculation/oracle blobs matched across all three inspected placements. D observed 10:46:07.531–10:48:39.737 JST on 2026-12-21.
- Synthetic portrait formatting with a Japanese-font comma amount close to G47 retains the previously known HOLD. General OCR, arbitrary invisible native content, real slips, Windows/Excel/VBA, formal integration and tax eligibility remain unverified. No Runner/Actions dispatch or formal release was authorized by this review.
- GPT-6.2 Astra / Ultra was requested internally. Effective runtime backend, reasoning mode and shared usage-quota telemetry were not independently measured. No Work/Codex or external delegation was used.
