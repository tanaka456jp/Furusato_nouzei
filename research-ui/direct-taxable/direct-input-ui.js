"use strict";
(()=>{const $=id=>document.getElementById(id),form=$("case");
const n=id=>$(id).value===""?null:$(id).valueAsNumber;
const messages={YEAR_OR_CONDITIONS:"年分・標準条件を確認",MODE_REQUIRED:"同額・別額を選択",OLD_RESIDENT_VALUES:"住民税別額欄の旧値を確認",REQUIRED_INTEGER:"必須金額を整数で入力",RESEARCH_SCOPE:"研究条件外・金額を確認",REMAINDER:"端数は0～999円"};
function values(){return {year:Number($("year").value),mode:$("mode").value,nationalOrdinary:n("nationalOrdinary"),nationalLong:n("nationalLong"),residentOrdinary:n("residentOrdinary"),residentLong:n("residentLong"),totalIncome:n("totalIncome"),personalDifference:n("personalDifference"),remainder:n("remainder"),confirmed:$("confirmed").checked};}
function update(){const r=window.DirectTaxableResearch.validate(values());$("status").textContent=r.status==="RESEARCH_INPUT_READY"?"入力条件確認済み（研究範囲のみ）":messages[r.reason];$("researchResult").textContent="";$("research").disabled=r.status!=="RESEARCH_INPUT_READY"||!$("municipality").value;$("trialResult").textContent="";$("trial").disabled=$("research").disabled||n("trialDonation")===null;}
$("research").addEventListener("click",()=>{const r=window.DirectTaxableResearch.researchGrid(values(),$("municipality").value);$("researchResult").textContent=r.status!=="RESEARCH_ONLY_RELEASE_HOLD"?"入力条件を再確認":r.boundary_passes?"探索範囲の終端でも条件を満たすため、最大額未確定（HOLD）":"研究上の最終合格候補（正式限度額ではない）："+r.last_passing_grid_point.toLocaleString("ja-JP")+"円／"+r.checked_count.toLocaleString("ja-JP")+"候補検証";});
$("trial").addEventListener("click",()=>{
 const r=window.DirectTaxableResearch.researchGrid(values(),$("municipality").value,n("trialDonation"));
 const yen=x=>x.toLocaleString("ja-JP")+"円";
 $("trialResult").textContent=r.status!=="RESEARCH_ONLY_RELEASE_HOLD"||typeof r.cost!=="number"?"寄附額・研究条件を確認":"所得税軽減 "+yen(r.national_saving)+" ／ 住民税軽減 "+yen(r.local_saving)+" ／ 研究上の自己負担 "+yen(r.cost);
});
form.addEventListener("input",update);form.addEventListener("change",update);form.addEventListener("submit",e=>e.preventDefault());form.addEventListener("reset",()=>queueMicrotask(update));window.addEventListener("pagehide",()=>form.reset());window.addEventListener("pageshow",e=>{if(e.persisted)form.reset();});update();})();