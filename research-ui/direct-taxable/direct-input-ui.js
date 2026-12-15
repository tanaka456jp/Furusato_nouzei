"use strict";
(()=>{const $=id=>document.getElementById(id),form=$("case");
const n=id=>$(id).value===""?null:$(id).valueAsNumber;
const messages={YEAR_OR_CONDITIONS:"年分・標準条件を確認",MODE_REQUIRED:"同額・別額を選択",OLD_RESIDENT_VALUES:"住民税別額欄の旧値を確認",REQUIRED_INTEGER:"必須金額を整数で入力",RESEARCH_SCOPE:"研究条件外・金額を確認",REMAINDER:"端数は0～999円"};
function values(){return {year:Number($("year").value),mode:$("mode").value,nationalOrdinary:n("nationalOrdinary"),nationalLong:n("nationalLong"),residentOrdinary:n("residentOrdinary"),residentLong:n("residentLong"),totalIncome:n("totalIncome"),personalDifference:n("personalDifference"),remainder:n("remainder"),confirmed:$("confirmed").checked};}
function update(){const r=window.DirectTaxableResearch.validate(values());$("status").textContent=r.status==="RESEARCH_INPUT_READY"?"入力条件確認済み（研究範囲のみ）":messages[r.reason];$("researchResult").textContent="";$("research").disabled=r.status!=="RESEARCH_INPUT_READY"||!$("municipality").value;$("trialResult").textContent="";$("trial").disabled=$("research").disabled||n("trialDonation")===null;}
$("research").addEventListener("click",()=>{
 const v=values(),municipality=$("municipality").value;
 const extended=v.remainder===0&&n("landRemainder")===0;
 const r=extended?window.DirectTaxableResearch.crossBucketGrid(v,municipality,0,0):window.DirectTaxableResearch.researchGrid(v,municipality);
 const scope=extended?"総合課税＋一般長期譲渡の研究範囲":"総合課税内のみ（両区分の端数0円未確認）";
 $("researchResult").textContent=r.status!=="RESEARCH_ONLY_RELEASE_HOLD"?"入力条件を再確認":scope+" ／ "+(r.boundary_passes?"探索範囲の終端でも条件を満たすため、最大額未確定（HOLD）":"研究上の最終合格候補（正式限度額ではない）："+r.last_passing_grid_point.toLocaleString("ja-JP")+"円")+" ／ "+r.checked_count.toLocaleString("ja-JP")+"候補検証";
});
$("trial").addEventListener("click",()=>{
 const v=values(),donation=n("trialDonation"),municipality=$("municipality").value;
 if(donation===null){$("trialResult").textContent="寄附額を入力";return;}
 const crossover=donation-2000>v.nationalOrdinary;
 const r=crossover?window.DirectTaxableResearch.crossBucketTrial(v,municipality,donation,v.remainder,n("landRemainder")):window.DirectTaxableResearch.researchGrid(v,municipality,donation);
 const yen=x=>x.toLocaleString("ja-JP")+"円";
 $("trialResult").textContent=r.status!=="RESEARCH_ONLY_RELEASE_HOLD"||typeof r.cost!=="number"?r.reason==="EXACT_ZERO_REMAINDERS_REQUIRED"?"両区分の端数を確認（0円の明示入力が必要）":"寄附額・研究条件を確認":(crossover?"総合課税への控除 "+yen(r.ordinary_applied)+" ／ 一般長期譲渡への控除 "+yen(r.land_applied)+" ／ ":"")+"所得税軽減 "+yen(r.national_saving)+" ／ 住民税軽減 "+yen(r.local_saving)+" ／ 研究上の自己負担 "+yen(r.cost);
});
form.addEventListener("input",update);form.addEventListener("change",update);form.addEventListener("submit",e=>e.preventDefault());form.addEventListener("reset",()=>queueMicrotask(update));window.addEventListener("pagehide",()=>form.reset());window.addEventListener("pageshow",e=>{if(e.persisted)form.reset();});update();})();