# Missing current-year mortgage amount after a past move-in: hold with action

Base c66cf3a49b4abead7da486afc307a255193ed4ce.

With one verified claim and a supported occupancy date before the source year,
the year of entry does not quantify the source year's allowable housing credit.
For missing current-year possible credit and either absent applied credit or an
explicit integer zero applied, the old calculator selected only a generic review.
The patch retains HOLD and all amounts blank, but gives the existing specific
MORTGAGE_POSSIBLE_AMOUNT_MISSING reason. An explicit current zero for both boxes
is not treated as a missing possible amount. Malformed values remain on existing
review paths. This is a diagnostic improvement, NOT a relaxed calculation gate
or a change to tax amounts or the order of whole-batch processing.

Call chain: tools/bulk_salary_only.py all_page_rows -> make_automatic_reference
-> compare_mortgage_modes -> existing exception-to-reason map and existing
allow-list in bulk_salary_only.py. The focused tests executed the actual
make_automatic_reference entry with synthetic structured extraction dictionaries
of three source formats, NOT real PDF reading, Excel rendering, or Windows.
No external files, real taxpayers, addresses, or model calls.

Matrix: 18 normal reason variants (3 formats x 3 past years x absent/applied=0),
8 malformed/other-scope controls, one current valid reference control. Old: 18
wrong reasons, no amount leaked. New: all 27 expectations hold; all 9 batch
and 6 independent filing unittest methods also pass. Total 18 distinct methods
including the three new methods. Before/after: before2.txt, after2.txt.
Patch: focused.patch. Software binary/packaged UI, Web, issued Excel, actual
11 records, and individual donation amounts have not been tested by this change.
No commit, CI dispatch, workflow/access change, or launch.

Original tools/batch_mortgage_one_stop.py df9476a6eaab93b989a77053aa30144821b24c3a
New tools/batch_mortgage_one_stop.py 31cdca4e34894ac5a049a863ec037018553f7805
New tools/test_prior_occupancy_without_annual_credit.py 8876c0a405eeb074f7366d89e0cb28c951d6fc7f

Primary reference (not a tax law change): Kyoto City's entry-year/current-year
housing credit guidance https://www.city.kyoto.lg.jp/gyozai/page/0000027932.html .

Additional actual native PDF checks: two fictional one-page Japanese
ReportLab invariant PDFs (missing G29 vs explicit zero), parsed by PDFium to
withholding_reader.extract and bulk_salary_only.all_page_rows. Same input bytes
before/after. Original returned generic individual review on 2/2; revised returned
the missing-possible-amount reason on 2/2. Reference and filing amounts blank on
both versions. This is Linux PDF-to-batch-row verification, not Windows or UI.
Reproduce: ORIGINAL=1 python native_probe.py; python native_probe.py.
File SHAs: ed9bddb9ccb0c52e71bba1df2db09461a57cc25917a313042a2addbcce1808e4
and dd03dd7b4776e8635a0dbb1a7a850f21d71430ac4867dac9c2432efb002b8afd.
