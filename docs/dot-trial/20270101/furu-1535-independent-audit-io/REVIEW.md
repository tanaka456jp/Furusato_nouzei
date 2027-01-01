# Independent limited review, Furu 15:35 root salary/audit IO candidates

**Review: LIMITED_REVIEWED (Linux actual only).** Requested internal GPT-6.2 Astra/Ultra; actual backend and utilization unverified. No Windows/Excel/Runner/Actions/new cost/external/GitHub writes, no real source data.

## Salary audit JSON/receipt IO
Fixed base 94944a49f32b3891c8bcfec9a9a4f5c7724627cc, candidate 33c26e3e2bff29da020ef49fad39115df2778c2b, native fixture c5ee7962874c5b981483d9fd7a442620b59c562f. Exact diff adds duplicate-member rejection at JSON decoding and exclusive receipt creation. No calculation/oracle change.

Independent actual execution invokes exact base and candidate CLIs in separate subprocesses, with 28 physical synthetic JSON inputs:
- 22 conflicting/equal/escaped duplicate members at top-level, confirmation, source, workbook and family scopes, 2025 and 2026. Base returns MATCH_REFERENCE, new refuses all without receipt.
- 4 normal canonical JSON including UTF-8 BOM: byte-identical reports. 2 existing out-of-scope HOLD inputs: byte-identical reports and failure status retained.
- 8 candidate destination controls (existing file, same source, hardlink, broken symlink, each year) refuse without original/peer writes. Old broken symlink twice creates its missing target; candidate never follows it.
- All input file bytes checked unchanged. No synthetic private sentinel echoed by duplicate-member exception. Initial independent test expected wrong successful code for preexisting HOLD; corrected test assertion to require unchanged code 1 (not a product change).

Exclusive creation is a no-clobber defense only; not atomic receipt completion, crash-durable custody or protection from arbitrary path-parent replacement. Source JSON still read without snapshot/size cap, outside this narrow patch. No claim of broader JSON or tax authenticity.

review_salary.py blob 838b8e5e054c82125109055dd3beeff120a06f86, SHA256 18ef9a69af588fabae8c6681d985e27eea91e6a109f7aa39e7a0cc0550307dc7.
SALARY.log blob ce4d26a49ecd6ce2ca211b3a772aaa6c6ea74323, SHA256 3e2e444a132d33afe5035b816300c53779b9c9e05f37f9a340cd0dbe969bd9f1.

## All-page withholding audit snapshot
Fixed base a0ed345a01e7b7a9808244cfb8e6b1093356296a, candidate d4a4adbc1abc8d328ae355e309f0ddfb90679c94, fixture 89519b04c1bc0879d6db17842c66f5d92ae574fb. Both use withholding_reader 71193ad137961956302a5f6d85459a0b4c4305f2. Exact diff creates the existing bounded PdfBatchSnapshot only for --all-pages, passes same snapshot to count and every extract. Single-page behavior unchanged.

Independent actual PDFium product calls, seven paired executions (14 physical originals and 14 synthetic peers). Separate actual subprocess changes/removes source path after count or first extraction. 5 changed/deleted cases (including reduced and enlarged page count): base exception or incorrect source summary, candidate correct original summary and existing MATCH/MISMATCH result. 2 stable controls unchanged. File changes exclusively from deliberate synthetic fixture process. No original amounts printed. This proves same captured bytes for these cases, not identity before capture, authenticity of a real slip, arbitrary host tamper resistance, NTFS/Windows compatibility or legal tax result.

review_pdf.py blob 3bb4b8b159a4c79aa4a422c5bfe12c7fd000241e, SHA256 029ef01fb915aed85d35a02ac667f02bf9b0c7ea088a828ba671fc2a7d403428.
PDF.log blob 2c4ae8f7d8bb5ad3d1762aaff84cbbaf4e28b2b9, SHA256 e3a1673ebbc5e3f43d8ea7a1ffeca5902672ac3e72a37ef723c0ea592aa01e4b.

No changes needed within reviewed scope; existing separate release/Windows/actual 11 taxpayer source tests remain NOT_RUN/HOLD.
