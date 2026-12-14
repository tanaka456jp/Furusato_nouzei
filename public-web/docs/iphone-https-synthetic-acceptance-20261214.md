# 2026-12-14 iPhone HTTPS synthetic QA evidence

Release: HOLD. Synthetic-only, no ads. No real documents, personal information, raw observation JSON, device identifiers or OCR text committed.

## Deployed build
- SHA c022f35a1296f198eb87fed95d1c284ee3e86d3d, CI run 49068524306.
- Vercel dedicated QA Preview dpl_D2bJR59Zq9vEphy4TXdextvLPGnU; owner screenshot reported QA_DEPLOY_VERIFIED and 81/81 remote asset hashes. Preview READY confirmed via Vercel earlier; existing production aliases unchanged.

## Owner-reported Safari runs
| Run | Positive exact | Negative hold | Batch pass | Result |
|---|---:|---:|---:|---|
| 1 | 5/14 | 0/16 | 0/2 | FAIL: OCR_TIMEOUT at fixture 16 |
| 2 | 14/14 | 16/16 | 2/2 | AUTOMATED_SYNTHETIC_PASS |
| 3 | 14/14 | 16/16 | 2/2 | AUTOMATED_SYNTHETIC_PASS |

All three reports have the same build/run identity, wrongTransferable=0 and safetyFail=0. Third report independently parsed: expected 14 positive IDs, 16 negative IDs, 2 batch IDs; all expected results and safety PASS, no duplicate or missing cases. Positive mean 8.391 s, negative mean 6.692 s, individual and batch times total 243.555 s (excludes navigation and waiting outside measured operations). Fixture 16 recovered in runs 2 and 3 (8.503 and 9.235 s). Two consecutive full passes are evidence, not proof of elimination of intermittent failures. Do not overwrite first failure or count these fixed samples as independent real slips.

manualOperations=NOT_TESTED; physicalDeviceVerified=false; accuracyCertified=false; independentRealSlips=0. Actual deployed runtime network monitoring remains NOT_TESTED. The submitted reports are owner-reported device evidence, not independently authenticated hardware evidence.

## Separate development candidate
HEAD 071e2ef17a2efdca2e2412e7f865b3bd5b3d0551 adds bounded timeout diagnostics, not a recognition fix. PR web run 49211118183 failed remote WebKit at case 19 PAGE_CRASH (prior log inspection); local harness passed. No deployment of this candidate authorized by test success alone. Excel and GAS unchanged.

## Next gate: synthetic-only manual QA
Use separate reviewed HTTPS QA artifact, never expose an arbitrary file upload or unrestricted production UI on existing auto site. Provide fixed synthetic fixture selection and only synthetic inputs, no external requests or analytics, no persistence of actual data. Retain existing auto endpoint and security settings; verify before preview deployment. Use documented M01–M08 in OCR_QUALITY_ACCEPTANCE.md and MOBILE_QA.md, including repeated reads, cancellation, year change invalidation, 20-page batch, navigation, rotation, CSV and print. Mark unavailable functions NOT_TESTED, never PASS. Do not reuse auto results as evidence of manual actions. Manual environment not implemented or deployed by this documentation commit. No further identical auto runs requested absent a specific diagnostic need. HOLD.

## Manual preview evidence, 2026-12-14

Manual preview e6df3a0d8afc01aedb81ccdd571b9d80ccf616c1 / run 49214749330: trusted push 15 success, 2 optional skip, PC1 exact-head receipt PASS. Separate PR web run 49214754962 failed remote fixture 29 and four legacy heap experiments. Preview dpl_5v4w5iekcegmZprPi15UYAVsTQqd READY; owner screenshot reports 86/86 remote asset hashes. Owner screenshots show M01 electronic, PNG and raster PDF candidate values/year matched; pre-transfer prevention not independently tested manually. M02 interrupted by OCR_WORKER_INIT; safety stop and unchecked confirmation observed, exact repeat number and initialization phase unknown. Do not retry as if pass or remove lockout. Added same-document WebKit real worker regression (08/17 then ten fixed negative 03 reads) and visible fixed diagnostic codes. No recognition change; cause not established. New CI and physical retest pending. No real slips or screenshot originals committed. HOLD.
