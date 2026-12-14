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

## PC2 physical Safari automation plan, 2026-12-14

Owner requested USB-connected PC2 automation instead of repeated manual taps. The previous TaxTheoryAudioApp PR28 read-only Windows USB readiness workflow was inspected: PC2 runner TaxTheoryAudioApp-PC2, label tax-theory-pc2, host DESKTOP-MVV1FD4. It checked Apple device detection and AltServer, but did not prove remote Safari control. It is a separate repository; no changes to its runner, access, source or existing apps. No confirmed dedicated Furusato PC2 runner or live USB connection. Do not count a connected cable as a completed Safari test.

Trusted push Run 49228589820: M02 same-page real WebKit worker test passed two positive image/raster warm-ups and all ten negative fixture 03 reads with no navigation. Separate local auto harness failed fixture 27 ORIGINAL, OCR_WORKER_RECOGNIZE_WASM_MEMORY; remote harness passed; physical Windows job skipped. Root cause still open. No OCR safety or tax logic changes.

Prepared a standalone owner-started PC2 one-shot diagnostic candidate (ZIP SHA256 b243190658560fff7ac7d56d962bf3224b6005d4208a029b1a548afdd3a0a788, supplied to owner in chat, not part of this source commit). Uses the already deployed manual preview e6df3a0d8afc01aedb81ccdd571b9d80ccf616c1, pinned manifest SHA256 83f350f44f8c276c3afcafb29f0384b30eb832718b8d595f71b9b4b1f7c8ba3e. Checks static 86 assets before any control, requires existing Python/pymobiledevice3 compatible API, existing paired single USB iPhone on PC2, and owner-enabled Safari Web Inspector/Remote Automation. Opens dedicated automation session only, no arbitrary URL or private tabs, no pairing or app install, no persistent task, no credentials/device IDs/actual slips in receipts. M01 three fixed cases plus M02 ten repeated negative reads, first failure stops; fixed stage/phase codes only. Python compile, generated JS syntax and mocked success/failure flow passed; actual USB, Windows and Safari adapter not tested. M03-M08 and runtime network monitoring remain pending. Source adapter documentation: https://developer.apple.com/documentation/safari-developer-tools/ios-enabling-webdriver and https://doronz88.github.io/pymobiledevice3/latest/cli/webinspector/. Before automatic connection-trigger scheduling, verify compatible adapter and dedicated project runner or local trigger under owner authority; no unattended registration performed. HOLD.

### PC2 connection-ready v2 handoff

Owner-started, bounded eight-hour USB wait, two matching observations of a single USB device, no persisted device serial, no automatic pairing, no registry/task/service changes. A separate USB/pairing probe does not start Safari. Added async adapter API checks, local USB environment guard, duplicate launch lock (same extracted folder), bounded diagnostic stage receipts and static verification before Safari. ZIP SHA256 a80c60cc9f016bca0c6785a6d4a90277d3356b2bf46091f8487eb58042356233. Python compile and mock 13-case/failure, USB arrival/multiple-device/service-error tests passed in Linux; actual PC2 Windows, installed adapter, pairing and Safari execution unverified. No runner or automatic result collection installed. Prior PR run 49228595809 M02 failed during warm-up fixture 08 at ORIGINAL; this does not override earlier 10/10 pass or the physical M02 failure. Keep release HOLD. Owner must arm the local kit once, then connect iPhone; no repeated manual OCR taps required if adapter succeeds. Receipt is local until owner transfers it.

### PC2 v3 consent-gate and offline receipt verification

PR run 49232789899: ordinary web jobs 14/14 PASS, legacy heap research 8/12 PASS, physical Windows job skipped. Local mobile harness reported 14 exact, 16 HOLD, 2 batch PASS, externalRequests=0, and same-document real OCR 10/10 PASS (job 151461410505). Earlier failures retained; no root-cause fix or release claim.

Owner-started kit v3 SHA256 68a8c2bc0c841d483ce84c05f85694384e9fe17c007a73a416f566185b6c4474, fixed existing manual preview e6df3a0d8afc01aedb81ccdd571b9d80ccf616c1 / run 49214749330. Extends v2 with explicit pre-consent transfer rejection, post-consent exact four-field transfer and cleared source state, same-document guard, per-case duration and atomic local receipt. Offline v3 receipt verifier checks build/run, scope, 13-case order, preconditions, all three consent checks, fixed row schema, duration and HOLD. Python compilation, mock OCR/USB/consent failure tests, and receipt test 12/12 passed in Linux, archive integrity checked. No actual PC2, USB, adapter, iPhone Safari or real-source test. No persistent task, installation, device writes, new deployment, or external receipt transmission. The owner needs to arm the kit once; verified receipts remain owner-reported, not independently authenticated device evidence. M03-M08 and runtime network monitoring are not tested. Existing Runner and TaxTheoryAudioApp untouched. HOLD.

### Dedicated Furusato PC2 runner path

Historical trusted workflow at 4ed80283cba6dab156b71a077e882f823dd2064e confirms existing PC2 labels self-hosted, Windows, furusato-excel, pc2 and allowed runner name PC2-Furusato-Excel or suffix -Furusato-PC2. Old queued job 141902456672 is now cancelled. Added separate explicitly triggered workflow, trusted branch only, no PR jobs, no other repository runner, no checkout or new install, fixed v3 ZIP SHA256 from runner account Downloads, host and runner-name guards, one bounded 30-minute USB session, validated synthetic-only result artifact or sanitized HOLD reason. This does not register a runner or persistent connection trigger. No confirmation of actual runner availability or ZIP on PC2. Latest normal push 49251026409 failed WebKit format fixture 09 faint PAGE_CRASH and remote fixture 31 OCR_WORKER_INIT / JPN_INIT_API; PR ordinary 14/14 success, old research 8/12. Receipt CI self-test 12/12 PASS. Do not certify physical device or publish. HOLD.

### First successful PC2 physical Safari automation (2026-12-14 JST)

Private dedicated QA runner completed run 49278745053 job 151619443108 SUCCESS, 20:53 JST. Verified v3 receipt pinned build e6df3a0d8afc01aedb81ccdd571b9d80ccf616c1 / 49214749330, 86 static assets, paired USB and Safari automation. M01 3/3 with pre-consent and post-consent checks 3/3 each, M02 same-document 10/10, no stage/phase error; 89.331 seconds sum of case durations, repeats 7.352–8.049 seconds. Restricted evidence retained in private QA repo. Earlier physical M02 failure and intermittent CI failures remain open; one successful physical automation is not proof of recurrence prevention. No private document access or public deployment. Manual operation M03–M08, independent real slips, independently authenticated device and runtime network verification pending; release HOLD. Public PC2 USB workflow removed; PC2 must remain registered only in private QA repo. Existing PC1 workflow unchanged.

### Second consecutive PC2 physical automation and M03 preparation

Private run 49278745053 job 151621308783 SUCCESS at 20:57 JST. Pinned existing v3 M01 3/3, before/after consent 3/3 each, M02 10/10, 86 verified assets, durations sum 93.059 seconds, repeat range 7.358–8.693 seconds. Two consecutive successful physical runs; earlier intermittent failures not considered fixed. Evidence retained only in private QA repo. No need to repeat identical M01/M02 while preparing expanded coverage. Review found a test-only selection race: old source remained selectable during asynchronous fixed fixture retrieval (including same-name reload). Invalidate prior product source before retrieval; add delayed fetch + clear smoke regression (not physical M03). New code CI pending; existing deployed v3 unchanged. M03 active-OCR swap, M04–M08 and runtime network verification pending. HOLD.

### M04 hosted regression preparation

Added electronic synthetic source checks: year change and change-back invalidate consent; amount edit before transfer blocks old candidate while retaining the manual amount; edit after valid transfer preserves original source year/gross and requires re-attestation. Uses existing product event handlers and fixed fixture, no tax logic changes, no external data. Hosted CI and physical M04 not yet verified; prior-year forecast and full calculation acceptance remain pending. Existing deployed manual preview unchanged. HOLD.

### M05 hosted cancellation/retry regression

Added real batch reader test with fixed 20-page raster fixture 04: cancel during page processing, wait for reader settlement, assert empty source/table and disabled calculate/export/print, then read fixed mixed two-page electronic fixture 07 with exactly one positive candidate and one content HOLD, no engine failure, and clear again. No OCR mocking, no retry substitution, no real slips. M03/M04 CI was still running when this test was added. Full 20-page completion, mixed raster fixture 18 retry and physical device M05 remain untested; new hosted CI not yet confirmed. Existing deployed preview unchanged; HOLD.
