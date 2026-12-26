# V6 — explicitly read G20 owns its observed token, not other rows

Review-only proposal for single-slip native text PDF. All case names and values here are fictional. Supersedes V5’s narrower blank-label guard. Do not apply V4 or V5’s own test results to the final V6 product.

**Differential observation.** An orphan “1” in a witnessed value strip should stop, not supply a family count. On V5, adding a distant footer G20 paired with its own “0” changed that unresolved row from HOLD to AUTO_REFERENCE 7,000. This reproduces the independent reviewer’s issue. Legitimate solitary explicit G20=0, G20=1 and even a direct G20=1 on an atypical column are preserved normal controls. A sparse form with no independent local strip, and a spurious populated G20 with no identifiable conflicting evidence, cannot be diagnosed by this specific check.

**Implementation.** Use the existing strict bounded native G20 reader before checking orphan numbers. If it has one valid observed count, exclude its actual numeric word by object identity *and* existing spatial ownership, not all matching text or every number on that page. A second identical number is a separate observation. No other putative orphan is promoted to a tax field. Blank and unit-only labels exempt no word. Invalid typed, fused, repeated and out-of-bound counts retain the original existing rejection path. If another unowned number remains in the established strip, hold the affected person, remove the unreliable count, and leave amounts blank. The other code-ownership and “Page” exemptions, paint checks, scalar geometry and two-up code remain unchanged.

**Targeted differential.** V5 with V6’s new 10-page regression: 5/10 wrong provisional approvals. V6: 10/10 expected (one unittest method, 7.237s). This includes a remote zero/one plus orphan of identical/different numeric value, and awkward but legitimately labelled layout, neighbouring field and page-margin controls. Other authored and inherited tests are reported separately. Routine Linux synthetic validation only; no taxpayer files or PC/Excel.

**Pins.** Target reader 676e89907da611c8e311267e925513e00b5960cb; target focused test 4f5a1c784b1fb037104eb4dd864e903b0249a456; two-up remains c50b1509fce7875dc3154e73a1968925a306a1af. All 3 compatible starting-point patches were checked with git apply --check on their exact starting files:
- V3 to V6: 49e72c751426e012d2fc0a930cff76498e5f5da0ac624ce32587fe24ffd487cd
- V4 to V6: d3e7ff997a28eeb58d75d9332c6f0939ef13eb248ca99dca9ba5d1ced32b84b8
- V5 to V6: d20b0ecff7624200fb7b37cfd9bebe19e271fd2b3cc8ea5f17a800523b2539b9

**Remaining limits.** No sign-off on actual 11 taxpayers, general OCR, authenticity of the printed form, comprehensive tax correctness, Windows/Excel real acceptance, or shipment. Sparse source geometry, deliberately unmodelled layouts and wholly missing evidence still warrant limits. No new GitHub/runner access or fee. Independent reviewer should specifically challenge misaligned but actually-owned sources and other nearby groups; no changes to HOLD boundaries beyond fixed narrow errors.
