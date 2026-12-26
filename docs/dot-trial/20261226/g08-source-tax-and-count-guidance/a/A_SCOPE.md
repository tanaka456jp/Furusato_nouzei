# Isolated source-tax G08 containment guard
Baseline dedicated commit 76fce3b3d3fc6671951fd29a2cdafbdbb1e06b6f.
See RECEIPT.json and paired REGRESSION.log and BASELINE_REGRESSION.log.

Source-tax G08 generic extraction counts valid-looking numeral words and ignores
separate signs / broken tokens in the same cell. Repeated equal G08s did not
count as conflicting. Explicit neighbouring E/N/L anchors previously did not
end this cell. Fixed scope: veto the observed single-page G08 when a native
token sequence is not a complete numeral (optional trailing standalone 円),
or a second/fused G08 occurs, or that bounded amount cannot justify the
proposal. The guard never fills a missing tax. Source tax zero alone is not
a reason for HOLD. Generic source diagnosis is not personalized tax advice.

13 synthetic slips: six false provisionals removed; the compact damaged token
was already held on the baseline, now receives its own field warning; true zero,
comma thousands and no-source cases preserved. Batch retains their order.
Results use actual PDFium extraction of independent PyMuPDF-generated PDF,
not mock parser data, not actual client documents. Existing OCR,two-up,
rendering/ink, interactive editing, independent statutory tax assessment,
Excel, formal admission and private-file tests were not certified here.

Linux reproduction in stage/tools:
  python -m unittest -v test_native_g08_complete_amount test_zero_source_tax_readiness

The patch is relative to repository root, leaves original inputs untouched and
is not an approval for remote writes, broad Windows testing, deployment, or release.
