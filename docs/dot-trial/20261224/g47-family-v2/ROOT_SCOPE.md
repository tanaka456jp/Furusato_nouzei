# G47 income adjustment: verified family input, not amount alone — V2 limited
2026-12-24 12:35 JST scheduled work. Parent 69db567792ee09b415c406df16c707a2bcea588f, tree e85f9221d2b9a24b52e0142ad81fc1ff17e126e7. Separate dedicated branch only. No real slips, customer info or formal acceptance.

## Root cause and legal basis
A synthetic 9,000,000 yen gross / 7,000,000 adjusted G05 / 50,000 G47 / reconciled G06 and G08 was previously AUTO_REFERENCE (161,000 in the ordinary standard locality model) without family evidence, but when explicit under-16 count = 1 was present it incorrectly became HOLD because the detailed deduction reconciliation categorically disallowed G47. The amount alone cannot establish eligibility.
Official NTA No.1411 (2026-04-01 law) https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1411.htm : a resident with salary gross >8.5m and an eligible dependent under 23 or specified special disability; cap gross at 10m, subtract 8.5m, multiply 10%, round fractional yen up. Taxpayer/relative special disability and separate salary+pension adjustment need distinct evidence. NTA No.2662 https://www.nta.go.jp/taxes/shiraberu/taxanswer/gensen/2662.htm : offset against salary income, not an additional G06 deduction; recompute year-end source tax independently.
Local salary adjustment: https://www.city.kyoto.lg.jp/gyozai/page/0000028130.html and https://www.city.habikino.lg.jp/soshiki/soumu/zeimuka/shiminzei/tax_reform/11387.html (one-yen round-up stated, same under-23 route). R9 family-income requirements updated: https://www.city.kyoto.lg.jp/gyozai/page/0000354723.html. Existing ordinary resident tax / special 20% reference basis still scoped: https://www.city.kyoto.lg.jp/gyozai/page/0000054663.html and https://www.city.kyoto.lg.jp/gyozai/page/0000028147.html. No assumed real age/household/income/residency from a number.

## Implemented limit
Same source/target year 2025 or 2026, gross >8.5m and <=20m, positive exact integer G47 and exact G05 once adjusted, explicit positive under-16 or ordinary special dependent count, reconciled family counts and flags; ordinary deduction detail model and national/source-tax checks stay in place. No spouse, housing, special-relative, disability or pension route opened; no prior-year positive G47 projection. Structured JSON/CSV/TSV and explicitly edited scenario only, clean warnings. Native PDF/2-up positive G47 remains HOLD until printed count/age/eligibility proof is separately validated. No reclassification of fatal reader warnings. Source structured data is only a provisional hypothesis. The manual scenario recomputes hypothetical source withholding but preserves entered G08/G47 and source metadata; not proof of actual withholding. G47 reduces salary, never adds to deductions. Existing zero G47 behavior unchanged. Specific Japanese HOLD guidance added without new wire columns.

D V1 HOLD: adult count and age flag were recognized by the calculation but discarded by structured reader before verification, causing contradictory/invalid inputs to yield amounts and valid ordinary special-dependent inputs to be held. V2 preserves and type-checks all five known family fields only on positive typed G47 structured inputs, including prefilter in CSV/TSV, invalid fields fatal, zero-G47 reader scope unchanged.

## Fixed paths
tools/batch_source_deductions.py 017fa067c136e53e6c445c63bc12b4c4b9cc0d92
tools/automatic_slip_reference.py b2bdfbabe7e56bfd707d2030a5e2680906a3bdb6
tools/batch_manual_edit.py eed9f98eedfb64df3f40bf303c805f52fda3e2af
tools/bulk_salary_only.py 02c93d6bbb2123fb0ed0044613e415e41132136a
tools/withholding_reader.py f8af8d0bcb1c719cd629c0a0ea83e88f244cbf3e
vba/TaxLawUpdater.bas 60e673dc2f26905bf77cca38d8611f08d2a1939a
tools/test_g47_family_reference.py b6100bc000d0e1f190c80adc7e7405e818ff4cc9
Patch SHA256 89dfe819f7c46c1cd2c3836dacb7c7d0e76ef5327d043fb1d17555a5360b839c cold --fuzz=0 all seven files byte exact.

## Actual test scope
Local Linux unittest discover 121/121 (116 existing, five additional functions covering thresholds/amount, rejection, structured reader, genuine TSV manual rows and structured-field preservation). Independent D 637 distinct scenario checks, V1 42 mismatches, V2 zero; including 392 independent numeric reference scenarios, 98 cross-year holds, 33 structured contradictions and other actual valid structured/age cases, 30 actual manual TSV rows, 15 unchanged zero reader checks, static VBA label only. Do not add overlapping counts. D internal GPT-6.2 Astra/Ultra requested, actual backend and utilization unverified. No external delegation, extra fees, Windows, Excel/VBA execution, real 11 slip acceptance, Web equivalence, real filing or distribution. The existing PR9/R2, workflow and main remain separate. Independent acceptance still required.
