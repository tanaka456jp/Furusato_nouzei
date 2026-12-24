# R8 ordinary salary and R9 Kyoto personal-relief crosscheck — independent D

## Decision
LIMITED_REVIEWED for fixed synthetic-only candidate 7615a584714e3318863960b86807cf51c3ce25d4, test 1bc08cba2012272fffb77e737f4847664af08e85. Related source blobs recorded in result.json. No existing Excel/Web/product or donation-ceiling integration. The initial V1 reviewed under-16 count versus contradictory dependent-existence facts could pass; V2 rejects False/None when source under-16 count is positive, and True when count is zero, without forcing a January 1 snapshot to equal December 31.

## Official rules reviewed (R8 year-end and R9 local)
- NTA salary-income Fifth Table (No.1410 and salary-tax guide): 2026 special low-income flat bands, exact 4,000-yen band algorithm below 6.6m and ordinary ratio thereafter; [No.1410](https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1410.htm), [salary guide](https://www.nta.go.jp/publication/pamph/koho/kurashi/html/02_1.htm).
- National basic deduction up to 489万円 income 104万円; up to 655万円 67万円; following 62万円 before high-income phaseout. [NTA No.1199](https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1199.htm). Ordinary year end taxable income floor to 千円, progressive amount ×102.1%, floor to 百円: [No.2662](https://www.nta.go.jp/taxes/shiraberu/taxanswer/gensen/2662.htm), [No.2260](https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/2260.htm).
- National widow 27万円 ([No.1170](https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1170.htm)), single parent 35万円, child income 62万円 from Dec 1 2026 and own income ≤500万円 ([No.1171](https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1171.htm)); marital category separately reviewed rather than inferred.
- Kyoto R9 resident 43万円 basic, widow 26万円, single parent 30万円; use [city income-deduction table](https://www.city.kyoto.lg.jp/gyozai/page/0000028135.html) together with [R9 reform](https://www.city.kyoto.lg.jp/gyozai/page/0000354723.html) (updated child income 62万円, salary minimum deduction 74万円). 
- [Kyoto tax exemption](https://www.city.kyoto.lg.jp/gyozai/page/0000028121.html): statutory Jan1 life assistance or qualifying personal status with aggregate ≤135万円, separately dependent-count thresholds income levy 45万円 if no eligible dependents, otherwise 35万円×(1+eligible dependents)+42万円. Do not infer from national zero tax. Separate income basis and review of eligible dependent count.
- [Kyoto adjustment deduction](https://www.city.kyoto.lg.jp/gyozai/page/0000028147.html): base difference 5万円 plus statutory personal difference widow/father 1万円, mother 5万円. The father's statutory difference is not simple national-minus-local actual relief. Kyoto designated city 8% municipal / 2% prefectural and adjustment 4% / 1%; final per-component ¥100 rounding per [Kyoto calculation guide](https://www.city.kyoto.lg.jp/gyozai/cmsfiles/contents/0000001/1469/keisann.pdf).

## Independent evidence
```
python -B furu-personal-salary-d-20261224/review.py
```
Independent Decimal direct statutory quick-rate calculation (not candidate's marginal-slice implementation). 22,437 full salary/income/payment/personal-status/under-16/tax-threshold/rounding cases and 63 additional statutory Jan1 exemption cases, 22,500 total numerical cases all exact expected outputs. Includes 3,901 ordinary matrix examples of zero national year-end tax with positive Kyoto resident income levy. 106 malformed/mismatched or unknown evidence checks plus four dependent fact consistency assertions (two repeated; two distinct reverse-direction cases) all HOLD with no local tax output; no authority and donation NOT_EVALUATED. Source inputs unchanged. Synthetic examples:
- Gross ¥1,500,000, social ¥200,000, no personal relief: national ¥0, Kyoto income levy ¥10,500.
- Widow gross ¥2,090,000 / ¥2,090,001, social ¥40,000: national ¥0 both, Kyoto income levy ¥0 / ¥59,000.
- Gross ¥2,260,000, social ¥130,000, single-parent one eligible under-16: national ¥0; reviewed mother ¥59,100, reviewed father ¥61,100 in Kyoto.

## Limits
Exact synthetic facts only (ordinary whole-year tax resident, single employer, source salary/deductions/social/basic/count/salary adjustment/tax values separately reviewed, no other income, relief, credits, local reductions or carry-forward, gross ≤850万円, no disability case, Kyoto R9). Social insurance combined/inner amounts, source authenticity, real identity, age/kinship/income facts, document extraction, filing or one-stop, actual FY9 assessment, uniform per-capita/forest levies and exact donation ceiling are NOT_EVALUATED. No real customer data, PDF, Excel/Web/UI or Windows/Runner tested. Research only; no changes to product/remote repository. Backend model/usage not independently measurable.
