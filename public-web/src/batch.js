"use strict";
/**
 * Local-only, serial batch processor for a PDF of one slip per page.
 * Recipient labels stay local to the browser/CSV; never upload source or OCR text.
 * No auto-approval, no auto-merge of separate slips for the same taxpayer.
 */
(function(){
 const input=document.getElementById("batchPdf");
 const scan=document.getElementById("batchScan");
 const clear=document.getElementById("batchClear");
 const calculate=document.getElementById("batchCalculate");
 const commonMunicipality=document.getElementById("batchCommonMunicipality");
 const applyMunicipality=document.getElementById("batchApplyMunicipality");
 const download=document.getElementById("batchDownload");
 const shareCsv=document.getElementById("batchShareCsv"),shareHelp=document.getElementById("batchShareHelp");
 let shareEpoch=0,shareBusy=false;
 const print=document.getElementById("batchPrint");
 const directPdf=document.getElementById("batchDirectPdf");
 const status=document.getElementById("batchStatus");
 const printHelp=document.getElementById("batchPrintHelp");
 const table=document.getElementById("batchTable");
 const body=document.getElementById("batchRows");
 const targetYear=document.querySelector('#calculator select[name="year"]');
 if(!input||!scan||!clear||!calculate||!download||!print||
    !status||!table||!body)return;
 const core=window.FurusatoBatchCore;
 const reader=window.FurusatoBatchPdf;
 if(!core||!reader)return;
 let rows=[],generation=0,running=false,computed=false;
 const headerCells=[...table.querySelectorAll("thead th")];
 headerCells.forEach((th,i)=>{th.id="batch-col-"+i;th.setAttribute("role","columnheader");});
 const optionalMobileResults=".batch-family-result,.batch-insurance-result,.batch-other-result,.batch-medical-result,.batch-high-result,.batch-mortgage-result,.batch-settlement-result,.batch-settlement-status,.batch-settlement-economics,.batch-settlement-reference";
 function refreshMobileEmpty(td){if(td.matches(optionalMobileResults))td.dataset.mobileEmpty=String(td.textContent==="—");}
 const monetary=["salaryGross","salaryIncomeReference",
  "deductionsReference","socialInsurance"];
 const yen=v=>Number.isSafeInteger(v)?
    v.toLocaleString("ja-JP")+"円":"—";
 // Fixed codes only: never retain exception text, source values or paths.
 const readStages=Object.freeze(["OCR_WORKER_INIT","OCR_WORKER_RECOGNIZE","OCR_WORKER_RECOGNIZE_IMAGE_READ","OCR_WORKER_RECOGNIZE_FILE_READ","OCR_WORKER_RECOGNIZE_RUNTIME","OCR_WORKER_RECOGNIZE_WASM_MEMORY","OCR_WORKER_RECOGNIZE_WASM_TRAP","OCR_WORKER_RECOGNIZE_WASM_EXCEPTION","OCR_WORKER_RECOGNIZE_JS_TYPE","OCR_WORKER_RECOGNIZE_JS_RANGE","OCR_WORKER_RECOGNIZE_ENCODE","OCR_WORKER_PARAMETERS","OCR_WORKER_TERMINATE","OCR_WORKER_INIT_TIMEOUT","OCR_WORKER_RECOGNIZE_TIMEOUT","OCR_WORKER_PARAMETERS_TIMEOUT","OCR_WORKER_TERMINATE_TIMEOUT","BILINGUAL_RECHECK_FAILED","BATCH_PAGE_READ"]);
 const readPhases=Object.freeze(["RAW_VETO","ORIGINAL","ENHANCED","SEPARATE_CROP","FIELD_CROP","BILINGUAL_CROP","GRID_DIGIT","GRID_HEADER","GRID_LABEL","JPN_INIT_START","JPN_INIT_CORE","JPN_INIT_MODEL","JPN_INIT_API","ENG_INIT_START","ENG_INIT_CORE","ENG_INIT_MODEL","ENG_INIT_API"]);
 function readFailure(error){
  const code=error?.message,phase=error?.ocrPhase;
  return {stage:readStages.includes(code)?code:"BATCH_PAGE_READ",
   phase:readPhases.includes(phase)?phase:null,
   memoryDetail:code==="OCR_WORKER_RECOGNIZE_WASM_MEMORY"&&["WASM_BOUNDS","WASM_OOM","WASM_GROWTH_DENIED"].includes(error?.ocrMemoryDetail)?error.ocrMemoryDetail:null};
 }
 const engineFailureStages=new Set(["OCR_WORKER_INIT","OCR_WORKER_INIT_TIMEOUT","OCR_WORKER_TERMINATE","OCR_WORKER_TERMINATE_TIMEOUT","OCR_WORKER_RECOGNIZE_RUNTIME","OCR_WORKER_RECOGNIZE_WASM_MEMORY","OCR_WORKER_RECOGNIZE_WASM_TRAP","OCR_WORKER_RECOGNIZE_WASM_EXCEPTION","OCR_WORKER_RECOGNIZE_TIMEOUT","OCR_WORKER_PARAMETERS_TIMEOUT"]);
 function say(text){status.textContent=text;}
 function readCompletion(total,split=false){
  const failed=rows.filter(row=>row.readFailure),held=rows.filter(row=>!row.readFailure&&!row.sourceValid).length;
  const candidates=total-failed.length-held;
  let message=total+"ページの処理が終了しました（確認候補"+candidates+"ページ、原票確認待ち"+held+"ページ、読取不能"+failed.length+"ページ）。";
  if(failed.length){
   message+="読取不能のページは未確認のまま計算できません。";
   if(failed.some(row=>engineFailureStages.has(row.readFailure.stage)))message+="端末内OCRに障害が発生しました。確認候補のページは先に確認・試算できます。障害ページは電子PDF・手入力をご利用いただくか、必要な結果を保存後、ページを再読み込みして原票を選び直してください。";
   else message+="読取不能のページは原票を確認し、電子PDF・手入力をご利用ください。";
  }
  if(split)message=message.replaceAll("ページ","人分");
  return message+"受給者氏名、参照原票年分、対象年見込額と追加控除を個別に確認してください。";
 }
 function updateButtons(){
  scan.disabled=running;
  if(commonMunicipality&&applyMunicipality){
   const available=!running&&rows.some(r=>r.sourceValid&&r.municipality==="");
   commonMunicipality.disabled=!available;
   applyMunicipality.disabled=!available||!["standard","designated"].includes(commonMunicipality.value);
  }
  calculate.disabled=running||!rows.length;
  download.disabled=running||!rows.length||!computed;
  if(shareCsv)shareCsv.disabled=download.disabled||shareBusy;
  if(download.disabled){shareEpoch++;shareBusy=false;if(shareHelp){shareHelp.hidden=true;shareHelp.textContent="";}}
  print.disabled=running||!rows.length||!computed;
  if(directPdf)directPdf.disabled=print.disabled;
  if(print.disabled&&printHelp){printHelp.hidden=true;printHelp.textContent="";document.body.classList.remove("batch-print");}
 }
 function cell(tr,content,className){
  const td=document.createElement("td");
  if(typeof content==="string")td.textContent=content;
  if(className)td.className=className;
  tr.appendChild(td);
  return td;
 }
 function formControl(tag,attrs){
  const el=document.createElement(tag);
  for(const [name,value] of Object.entries(attrs||{})){
   if(name==="text")el.textContent=value;
   else if(name==="checked"||name==="disabled")el[name]=Boolean(value);
   else el.setAttribute(name,value);
  }
  return el;
 }
 function refreshCandidateNotes(tr,row,index){
  const insurance=tr.querySelector('[data-field="socialInsurance"]').parentNode;
  const zeroButton=insurance.querySelector("[data-confirm-social-zero]");
  if(core.canConfirmSocialZero(row)){
   if(!zeroButton){
    insurance.appendChild(formControl("p",{class:"batch-basic-note",text:"原票が本当に空欄（控除対象額なし）の場合だけ押してください。"}));
    insurance.appendChild(formControl("button",{type:"button",class:"secondary batch-confirm-basic","data-confirm-social-zero":String(index),text:"原票空欄を確認し0円設定"}));
   }
  }else if(zeroButton){
   insurance.querySelector("p.batch-basic-note")?.remove();
   zeroButton.remove();
  }
  const deduction=tr.querySelector('[data-field="deductionsReference"]').parentNode;
  if(row.deductionsOverrideActive&&!deduction.querySelector(".batch-override-tag")){
   deduction.classList.add("batch-deduction-manual");
   deduction.appendChild(formControl("span",{class:"batch-override-tag",text:"⚠ 手入力上書き中・自動追随なし"}));
  }
 }
 function render(){
  const openFamilyRows=new Set([...body.children].map((tr,i)=>tr.querySelector(".batch-family-editor:not(.batch-insurance-editor):not(.batch-other-editor) details")?.open?i:-1));
  const openInsuranceRows=new Set([...body.children].map((tr,i)=>tr.querySelector(".batch-insurance-editor details")?.open?i:-1));
  const openOtherRows=new Set([...body.children].map((tr,i)=>tr.querySelector(".batch-other-editor details")?.open?i:-1));
  const openHighRows=new Set([...body.children].map((tr,i)=>tr.querySelector(".batch-high-editor details")?.open?i:-1));
  const openSettlementRows=new Set([...body.children].map((tr,i)=>tr.querySelector(".batch-settlement-editor details")?.open?i:-1));
  const openMortgageRows=new Set([...body.children].map((tr,i)=>tr.querySelector(".batch-mortgage-editor details")?.open?i:-1));
  body.replaceChildren();
  table.hidden=rows.length===0;
  rows.forEach((r,i)=>{
   const tr=document.createElement("tr");
   if(r.readFailure){
    tr.dataset.readFailureStage=r.readFailure.stage;
    if(r.readFailure.phase)tr.dataset.readFailurePhase=r.readFailure.phase;
    if(r.readFailure.memoryDetail)tr.dataset.readFailureMemoryDetail=r.readFailure.memoryDetail;
   }
   cell(tr,core.pageLabel(r));
   const label=cell(tr,"");
   const name=formControl("input",{
    type:"text",autocomplete:"off",maxLength:"40",
    "aria-label":"PDF "+core.pageLabel(r)+" ページの受給者氏名（訂正可）",
    "data-row":String(i),"data-field":"label",
    placeholder:"氏名を入力"
   });
   name.value=r.label;
   label.appendChild(name);
   const source=cell(tr,"");
   const sourceSelect=formControl("select",{
     "aria-label":"PDF "+r.page+" ページの参照源泉票年分",
     "data-row":String(i),"data-field":"sourceYear"
   });
   for(const [value,text] of [["","未読取"],["2025","2025"],["2026","2026"]])
     sourceSelect.appendChild(formControl("option",{value,text}));
   sourceSelect.value=r.sourceYear===null?"":String(r.sourceYear);
   source.appendChild(sourceSelect);
   const target=cell(tr,"");
   const yearSelect=formControl("select",{
     "aria-label":"PDF "+r.page+" ページの試算対象年",
     "data-row":String(i),"data-field":"year"
   });
   for(const val of ["2025","2026"])
     yearSelect.appendChild(formControl("option",{value:val,text:val}));
   yearSelect.value=String(r.year??2026);
   target.appendChild(yearSelect);
   const v=r.candidates;
   for(const field of monetary){
     const td=cell(tr,"","batch-candidate");
     const control=formControl("input",{
       type:"text",inputMode:"numeric",maxLength:"12",
       autocomplete:"off",spellcheck:"false",
       "data-row":String(i),"data-field":field,
       "aria-label":"PDF "+r.page+" ページの"+field+"（円、対象年の見込額）"
     });
     control.value=Number.isSafeInteger(v?.[field])?String(v[field]):"";
     td.appendChild(control);
     if(field==="socialInsurance"&&r.socialZeroManuallyConfirmed===true)td.appendChild(formControl("span",{class:"batch-basic-note",text:"原票年：空欄を手動確認して0円"}));
   }
   refreshCandidateNotes(tr,r,i);
   const isEstimate=core.canOutputEstimate(r);
   const applied=cell(tr,"","batch-deduction-applied");
   // Keep the physical cell order identical to the column headings.
   tr.insertBefore(applied,tr.children[7]);
   applied.textContent=isEstimate?yen(r.appliedDeductionsYen):"—";
   const filing=cell(tr,"");
   const select=formControl("select",{
    "aria-label":"対象者 "+r.page+" の手続き",
    "data-row":String(i),"data-field":"filing"
   });
   for(const [value,text] of [["one-stop","ワンストップ"],
                               ["return","確定申告"]]){
    const o=formControl("option",{value,text});
    select.appendChild(o);
   }
   select.value=r.filing;select.disabled=false;
   filing.appendChild(select);
   for(const field of ["confirmed","noExclusions","forecastReviewed"]){
    const td=cell(tr,"","batch-check");
    const checkbox=formControl("input",{
     type:"checkbox", "data-row":String(i),"data-field":field,
     "aria-label":"対象者 "+r.page+" "+(field==="confirmed"?
       "原票と対象年見込額を照合済み":field==="forecastReviewed"?
       "前年参考の値を対象年の見込額に補正済み":
       "追加控除など未対応条件なしを確認済み"),
     checked:r[field],
     disabled:!r.sourceValid||(field==="forecastReviewed"&&r.sourceYear===r.year)
    });
    td.appendChild(checkbox);
    if(field==="confirmed"){
     const complete=r.confirmed&&r.noExclusions&&(r.sourceYear===r.year||r.forecastReviewed);
     td.appendChild(formControl("span",{class:"batch-basic-note",text:r.sourceYear===r.year?
      "原票の年分・4金額・追加控除や未対応条件の有無を確認済みの場合に押してください。":
      "原票の年分・4金額、試算年への見込額補正、追加控除や未対応条件の有無を確認済みの場合に押してください。"}));
     td.appendChild(formControl("button",{type:"button",class:"secondary batch-confirm-basic","data-confirm-basic":String(i),disabled:!r.sourceValid||complete,text:complete?"基本確認済み":"原票・見込額・適用条件をまとめて確認"}));
    }
   }
   cell(tr,isEstimate?yen(r.donationLimitYen):"—","batch-result");
   const filingMethod=core.outputComparison(r)?.filingMethod;
   const filingNote=filingMethod==="FULL_GRID"?"／確申：全件探索最大":filingMethod==="PREFIX_ONLY"?"／確申：連続範囲（最大未確認）":"";
   cell(tr,isEstimate?r.status+filingNote:core.canOutputNoTax(r)?r.status+"："+r.reason:("HOLD："+((r.status==="概算"||r.status==="前年参考概算"||r.status==="控除余地なし")?
     "確認状態が変わりました。再試算してください":r.reason)),"batch-reason");
   const municipality=cell(tr,"");
   const municipalitySelect=formControl("select",{"aria-label":"対象者 "+r.page+" の課税自治体区分","data-row":String(i),"data-field":"municipality"});
   for(const [value,text] of [["","未確認"],["standard","標準市町村"],["designated","政令指定都市"]])
    municipalitySelect.appendChild(formControl("option",{value,text}));
   municipalitySelect.value=r.municipality;municipality.appendChild(municipalitySelect);
   cell(tr,isEstimate?yen(r.residentLevyYen):"—","batch-resident-levy");
   const comparison=core.outputComparison(r);
   cell(tr,yen(comparison?.oneStop),"batch-comparison");
   cell(tr,yen(comparison?.filing),"batch-comparison");
   const trialCell=cell(tr,"","batch-trial-input");
   const trialControl=formControl("input",{type:"text",inputMode:"numeric",maxLength:"12",autocomplete:"off",
    "aria-label":"対象者 "+r.page+" の試算寄附額（円、空欄は自動）",
    "data-row":String(i),"data-field":"trialInput",placeholder:"空欄は自動"});
   trialControl.value=r.trialInput;trialCell.appendChild(trialControl);
   cell(tr,yen(comparison?.trial?.donation),"batch-comparison");
   cell(tr,yen(comparison?.trial?.selfPay),"batch-comparison");
   cell(tr,yen(comparison?.trial?.excess),"batch-comparison");
   const economics=core.outputEconomics(r);
   cell(tr,yen(economics?.savingYen),"batch-economics");
   cell(tr,economics?.breakEvenPercent??"—","batch-economics");
   const giftCell=cell(tr,"","batch-trial-input");
   const giftControl=formControl("input",{type:"text",inputMode:"numeric",maxLength:"2",autocomplete:"off",
    "aria-label":"対象者 "+r.page+" の返礼品評価率（％）","data-row":String(i),"data-field":"giftRate"});
   giftControl.value=r.giftRate;giftCell.appendChild(giftControl);
   cell(tr,yen(economics?.giftValueYen),"batch-economics");
   cell(tr,yen(economics?.netBenefitYen),"batch-economics");
   cell(tr,comparison?.trialStatus??"HOLD","batch-trial-status");
   const familyCell=cell(tr,"","batch-family-editor");
   const details=formControl("details");details.open=openFamilyRows.has(i)||Object.keys(r.familyCountHints||{}).length>0||r.spouseIncomeHint!==undefined;
   details.appendChild(formControl("summary",{text:"家族明細を入力・確認"}));
   const countLabels={"familySpecificCount":"特定扶養親族","familyElderlyCount":"老人扶養親族","familyOtherCount":"その他の控除対象扶養親族","familySpecialRelativeCount":"特定親族","familyUnder16Count":"16歳未満の扶養親族"};
   if(r.spouseIncomeHint!==undefined)details.appendChild(formControl("p",{text:"原票の配偶者合計所得（G43）候補："+yen(r.spouseIncomeHint)+"。年齢とともに原票年の家族明細へ入力してください。"}));
   const hints=Object.entries(r.familyCountHints||{}).map(([k,n])=>countLabels[k]+"："+n+"人");
   if(hints.length)details.appendChild(formControl("p",{class:"batch-family-count-hint",text:"原票年の人数候補："+hints.join("／")+"。原票と照合し、個々の年齢・所得を入力してください。記載なしは0人と断定しません。"}));
   for(const [key,title] of [["familySourceText","原票年の家族"],["familyTargetText","試算年の家族"]]){
    const label=formControl("label",{text:title});
    const area=formControl("textarea",{"data-row":String(i),"data-field":key,
     "aria-label":"対象者 "+r.page+" "+title,rows:"4",maxlength:"3000",
     autocomplete:"off",spellcheck:"false",placeholder:"S,40,600000\nR,20,600000,0"});
    area.value=r[key];label.appendChild(area);details.appendChild(label);
   }
   details.appendChild(formControl("button",{type:"button",class:"secondary",text:"原票年の家族を試算年へコピー（上書き・年齢更新）","data-copy-family":String(i)}));
   const review=formControl("label",{text:" 原票年・試算年の全家族と控除条件を確認済み"});
   const familyCheck=formControl("input",{type:"checkbox","data-row":String(i),"data-field":"familyReviewed",
    checked:r.familyReviewed,"aria-label":"対象者 "+r.page+" の家族明細照合済み"});
   review.prepend(familyCheck);details.appendChild(review);familyCell.appendChild(details);
   cell(tr,isEstimate?yen(r.familySummary?.sourceTotal):"—","batch-family-result");
   cell(tr,isEstimate?yen(r.familySummary?.national):"—","batch-family-result");
   cell(tr,isEstimate?yen(r.familySummary?.resident):"—","batch-family-result");
   const insuranceCell=cell(tr,"","batch-family-editor batch-insurance-editor");
   const insuranceDetails=formControl("details");insuranceDetails.open=openInsuranceRows.has(i);
   insuranceDetails.appendChild(formControl("summary",{text:"保険料明細を入力・確認"}));
   if(Object.keys(r.sameYearPremiumPrefill||{}).length)
    insuranceDetails.appendChild(formControl("p",{class:"batch-basic-note",text:"原票年と試算年が同じため、読み取れた年間保険料だけを試算年の候補にも入力しました。空欄・適用条件を個別に確認してください。"}));
   const deductionHints=[["sourceLifeDeductionHint","生命保険料控除額"],["sourceEarthDeductionHint","地震保険料控除額"]].filter(([k])=>Number.isSafeInteger(r.insuranceDeductionHints?.[k])&&r.insuranceDeductionHints[k]>0).map(([k,l])=>l+"："+yen(r.insuranceDeductionHints[k]));
   if(deductionHints.length)insuranceDetails.appendChild(formControl("p",{text:"原票の控除額候補："+deductionHints.join("／")+"。年間支払保険料ではありません。原票年の計算額と照合します。"}));
   const premiumLabels=["新一般生命","旧一般生命","介護医療","新個人年金","旧個人年金","地震","旧長期損害"];
   for(const prefix of ["source","target"]){
    const group=formControl("fieldset");
    group.appendChild(formControl("legend",{text:prefix==="source"?"原票年の年間保険料":"試算年の年間保険料"}));
    core.PREMIUM_KEYS.forEach((k,n)=>{
     const key=prefix+"Insurance_"+k;
     const label=formControl("label",{text:premiumLabels[n]+"（円）"});
     const field=formControl("input",{type:"text",inputmode:"numeric",maxlength:"12",autocomplete:"off",
      "data-row":String(i),"data-field":key,placeholder:"0",
      "aria-label":"対象者 "+r.page+" "+(prefix==="source"?"原票年":"試算年")+" "+premiumLabels[n]});
     field.value=r[key];label.appendChild(field);group.appendChild(label);
    });
    const flagKey=prefix+"Insurance_otherClaimUnder23";
    const label=formControl("label",{text:"令和8年：本人の扶養明細に含めない、他の所得者が扶養控除等を受ける23歳未満の扶養親族による生命保険料控除特例"});
    const field=formControl("select",{"data-row":String(i),"data-field":flagKey,"aria-label":"対象者 "+r.page+" "+(prefix==="source"?"原票年":"試算年")+" の生命保険料控除特例（他の所得者の扶養）"});
    for(const [value,text] of [["","該当なし"],["yes","該当あり（年齢・所得62万円以下等を確認済み）"]])field.appendChild(formControl("option",{value,text}));
    field.value=r[flagKey];label.appendChild(field);group.appendChild(label);
    insuranceDetails.appendChild(group);
   }
   const copyPremiums=formControl("button",{type:"button",text:"原票年の保険料を試算年へコピー（上書き）","data-copy-premiums":String(i),class:"secondary"});
   insuranceDetails.appendChild(copyPremiums);
   const insuranceReview=formControl("label",{text:" 原票年・試算年の保険料区分・金額・重複なし・適用条件を確認済み"});
   insuranceReview.prepend(formControl("input",{type:"checkbox","data-row":String(i),"data-field":"insuranceReviewed",
    checked:r.insuranceReviewed,"aria-label":"対象者 "+r.page+" の保険料明細照合済み"}));
   insuranceDetails.appendChild(insuranceReview);insuranceCell.appendChild(insuranceDetails);
   for(const k of ["sourceTotal","nationalLife","residentLife","nationalEarth","residentEarth"])
    cell(tr,isEstimate?yen(r.insuranceSummary?.[k]):"—","batch-insurance-result");
   cell(tr,isEstimate&&r.insuranceSummary?(r.insuranceSummary.enhanced?"適用":"対象外"):"—","batch-insurance-result");
   const otherCell=cell(tr,"","batch-family-editor batch-other-editor");
   const otherDetails=formControl("details");otherDetails.open=openOtherRows.has(i);
   otherDetails.appendChild(formControl("summary",{text:"その他所得控除明細を入力・確認"}));
   otherDetails.appendChild(formControl("p",{text:"該当なしは「なし」。本人,配偶者,寡婦等,子番号,学生,掛金,親族ごとの障害区分（家族明細順）。障害: none/ordinary/special/cohabitingSpecial。寡婦等: none/widowDivorced/widowBereaved/singleParentFather/singleParentMother。子なし=0、学生なし=0・あり=1、掛金は社会保険料等の内書き。例（親族なし）: ordinary,none,none,0,0,120000"}));
   for(const [key,title] of [["otherSourceText","原票年"],["otherTargetText","試算年"]]){
    const label=formControl("label",{text:title+"のその他所得控除"});
    const field=formControl("textarea",{"data-row":String(i),"data-field":key,rows:"3",maxlength:"3000",autocomplete:"off","aria-label":"対象者 "+r.page+" "+title+"のその他所得控除"});
    field.value=r[key];label.appendChild(field);otherDetails.appendChild(label);
   }
   const otherReview=formControl("label",{text:" 原票年・試算年の障害区分・婚姻・子・学校・所得・内書き掛金・全適用要件を確認済み"});
   otherReview.prepend(formControl("input",{type:"checkbox","data-row":String(i),"data-field":"otherReviewed",checked:r.otherReviewed,"aria-label":"対象者 "+r.page+" のその他所得控除確認済み"}));
   otherDetails.appendChild(otherReview);otherCell.appendChild(otherDetails);
   for(const k of ["sourceTotal","sourceContribution","national","resident","contribution","socialOnly"])
    cell(tr,isEstimate?yen(r.otherSummary?.[k]):"—","batch-other-result");
   const medicalCell=cell(tr,"","batch-medical-editor");
   const amount=formControl("input",{type:"text",inputmode:"numeric",maxlength:"12",autocomplete:"off","data-row":String(i),"data-field":"medicalNetPaidYen","aria-label":"対象者 "+r.page+" 補填後の対象医療費支払額（任意）",placeholder:"空欄＝なし",title:"補填対象ごとの差引残額の合計。補填金の余りは他の医療費から差し引かない。通常の医療費控除を自動計算"});
   amount.value=r.medicalNetPaidYen;medicalCell.appendChild(amount);
   for(const key of core.MEDICAL_SUMMARY_KEYS)cell(tr,isEstimate?yen(r.medicalSummary?.[key]):"—","batch-medical-result");
   const highCell=cell(tr,"","batch-high-editor");
   const highDetails=formControl("details");highDetails.hidden=!core.highActive(r);highDetails.open=openHighRows.has(i);
   highDetails.appendChild(formControl("summary",{text:"高額給与の確認（850万円超）"}));
   highDetails.appendChild(formControl("p",{text:"該当する家族・保険料・その他控除を入力し、原票年のG46・G47を確認。該当しない控除は空欄で可。"}));
   for(const [key,title] of [["sourceBasicYen","原票の基礎控除（G46）"],["sourceAdjustmentYen","原票の所得金額調整控除（G47・該当なしは0）"],["sourceAdjustmentExtras","原票年：他方が扶養控除を適用する該当親族"],["targetAdjustmentExtras","試算年：他方が扶養控除を適用する該当親族"]]){
    const label=formControl("label",{text:title});
    const extras=key.endsWith("Extras"),field=formControl(extras?"textarea":"input",{"data-row":String(i),"data-field":key,"aria-label":"対象者 "+r.page+" "+title,autocomplete:"off",maxlength:extras?"3000":"8",...(extras?{rows:"2",placeholder:"年齢,合計所得,特別障害者(0/1)"}:{type:"text",inputmode:"numeric"})});
    field.value=r[key];label.appendChild(field);highDetails.appendChild(label);
   }
   const highReview=formControl("label",{text:" 原票・試算年の所得金額調整控除条件（該当なし含む）・他の控除の有無を確認済み"});
   highReview.prepend(formControl("input",{type:"checkbox","data-row":String(i),"data-field":"highReviewed",checked:r.highReviewed}));highDetails.appendChild(highReview);highCell.appendChild(highDetails);
   for(const key of core.HIGH_SUMMARY_KEYS)cell(tr,isEstimate?yen(r.highSummary?.[key]):"—","batch-high-result");
   const mortgageCell=cell(tr,"","batch-mortgage-editor");
   const mortgageDetails=formControl("details");mortgageDetails.open=openMortgageRows.has(i);
   mortgageDetails.appendChild(formControl("summary",{text:"住宅ローン控除（該当者のみ）"}));
   mortgageDetails.appendChild(formControl("p",{text:"控除額（G29）と控除可能額（G36）は別項目です。G29が空欄なら0円と推定せず、年末調整の適用状況を確認してください。G29が正の金額でG36が原票上空欄の場合のみG36は入力不要です。G29が0円のケースは個別確認が必要です。前年の控除可能額を使用し、ローン残高の変動は考慮しません。初年度は原票住宅控除2欄を空欄、専用欄に確認済み控除可能額、入居年＝試算年、5％区分、確定申告を選択してください。通常の医療費控除も併用できます。補填後の対象医療費を医療費欄に入力してください。"}));
   for(const [key,title] of [["mortgageSourceApplied","原票の住宅借入金等特別控除額（円）"],["mortgageSourcePossible","原票の住宅借入金等特別控除可能額（円・原票空欄なら空欄）"],["mortgageFirstYearPossible","初年度の控除可能額（円・初年度のみ）"],["mortgageMoveInYear","入居年（西暦）"],["mortgageCapClass","住民税の控除限度額区分"]]){
    const label=formControl("label",{text:title});
    const field=formControl(key==="mortgageCapClass"?"select":"input",{"data-row":String(i),"data-field":key,"aria-label":"対象者 "+r.page+" "+title,autocomplete:"off",...(key==="mortgageCapClass"?{}:{type:"text",inputmode:"numeric",maxlength:key==="mortgageMoveInYear"?"4":"6"})});
    if(key==="mortgageCapClass")for(const [value,text] of [["","選択"],["standard5","5％・97,500円"],["transitional7","7％・136,500円（経過措置）"]])field.appendChild(formControl("option",{value,text}));
    field.value=r[key];label.appendChild(field);mortgageDetails.appendChild(label);
   }
   const mortgageReview=formControl("label",{text:" 原票記載（継続時）または初年度控除可能額・適用要件・他の税額控除なしを確認済み"});
   mortgageReview.prepend(formControl("input",{type:"checkbox","data-row":String(i),"data-field":"mortgageReviewed",checked:r.mortgageReviewed}));mortgageDetails.appendChild(mortgageReview);mortgageCell.appendChild(mortgageDetails);
   for(const key of core.MORTGAGE_SUMMARY_KEYS)cell(tr,isEstimate?yen(r.mortgageSummary?.[key]):"—","batch-mortgage-result");
   const settlementCell=cell(tr,"","batch-settlement-editor");
   const settlementDetails=formControl("details");settlementDetails.open=openSettlementRows.has(i);
   settlementDetails.appendChild(formControl("summary",{text:"納付・還付の参考比較（任意）"}));
   if(r.sourceWithheldHint?.year===r.originalYear&&r.sourceYear===r.originalYear&&[2025,2026].includes(r.originalYear))
    settlementDetails.appendChild(formControl("p",{text:"原票（"+r.sourceWithheldHint.year+"年分）の源泉徴収税額候補："+yen(r.sourceWithheldHint.amount)+"。試算年の税額は原票を確認して別途入力してください。"}));
   settlementDetails.appendChild(formControl("p",{text:"確定申告のみ。試算年の金額を入力。該当なしは0、未確認は空欄。寄附前後とも同じ前払税額の当初確定申告で比較します。主表示・経済性は従来の年税額基準です。"}));
   for(const [key,title] of [["settlementYear","精算対象年（西暦）"],["settlementWithheld","試算年の源泉徴収税額"],["settlementAdvance","試算年の予定納税額"]]){
    const label=formControl("label",{text:title});
    const field=formControl("input",{type:"text",inputmode:"numeric",maxlength:key==="settlementYear"?"4":"9",autocomplete:"off","data-row":String(i),"data-field":key,"aria-label":"対象者 "+r.page+" "+title});
    field.value=r[key];label.appendChild(field);settlementDetails.appendChild(label);
   }
   const sr=formControl("label",{text:" 試算年・税額・全額納付済み・同じ前払税額の当初確定申告を確認済み"});
   sr.prepend(formControl("input",{type:"checkbox","data-row":String(i),"data-field":"settlementReviewed",checked:r.settlementReviewed}));settlementDetails.appendChild(sr);settlementCell.appendChild(settlementDetails);
   const settlement=core.outputSettlement(r);
   cell(tr,settlement?.status??"—","batch-settlement-status");
   for(const key of core.SETTLEMENT_KEYS)cell(tr,yen(settlement?.values?.[key]),"batch-settlement-result");
   const se=core.outputSettlementEconomics(r);
   cell(tr,yen(se?.savingYen),"batch-settlement-economics");
   cell(tr,se?.breakEvenPercent??"—","batch-settlement-economics");
   cell(tr,yen(se?.netBenefitYen),"batch-settlement-economics");
   const srResult=settlement?.reference;
   cell(tr,srResult?.status??"—","batch-settlement-reference");
   for(const key of ["maximum","prefix","selfPay"])cell(tr,yen(srResult?.values?.[key]),"batch-settlement-reference");
   cell(tr,String(srResult?.values?.checked??"—"),"batch-settlement-reference");
   for(const select of tr.querySelectorAll("select:not([data-field=mortgageCapClass])")){
    const span=document.createElement("span");span.className="batch-print-value";
    span.textContent=select.selectedOptions[0]?.textContent??"未確認";select.parentNode.appendChild(span);
   }
   // The mobile layout uses the very same editable cells and audit snapshot.
   // Header text is static UI copy, never derived from source documents.
   tr.setAttribute("role","row");
   [...tr.children].forEach((td,i)=>{
    const heading=headerCells[i];
    if(heading){td.setAttribute("headers",heading.id);td.dataset.columnLabel=heading.textContent.trim();}
    td.setAttribute("role","cell");refreshMobileEmpty(td);
   });
   body.appendChild(tr);
  });
  updateButtons();
 }
 function clearEstimates(){
  computed=false;
  for(const row of rows){
   core.invalidate(row);
   row.reason=row.sourceValid?"再試算・個別確認待ち":
     "原票を安全に読み取れませんでした";
  }
  updateButtons();
 }
 function reset(){
  generation++;
  if(running)reader.cancel();
  input.value="";
  if(commonMunicipality)commonMunicipality.value="";
  rows=[];computed=false;
  say("一覧を消去しました。PDF・個人情報は保存していません。");
  render();
 }
 clear.addEventListener("click",reset);
 // History restoration is a fresh session: discard rows and cancel
 // pending reads. Generation checks also reject late OCR completions.
 function clearHistorySession(){
  document.body.classList.remove("batch-print");
  reset();
 }
 window.addEventListener("pagehide",clearHistorySession);
 window.addEventListener("pageshow",event=>{if(event.persisted===true)clearHistorySession();});
 input.addEventListener("change",()=>{
  generation++;
  if(running)reader.cancel();
  rows=[];computed=false;
  if(commonMunicipality)commonMunicipality.value="";
  say("新しいPDFを選択しました。前の対象者一覧は破棄しました。");
  render();
 });
 scan.addEventListener("click",async()=>{
  if(running)return;
  const file=input.files&&input.files.length===1?input.files[0]:null;
  if(!file||file.type!=="application/pdf"||
     file.size<=0||file.size>reader.maxBytes){
   say("1～20ページのPDFを1件選択してください（8MB以下）。");
   return;
  }
  if(!reader.beginBatch()){
   say("別のOCRが実行中です。完了後に再試行してください。");
   return;
  }
  const requested=++generation;
  const plannedYear=Number(targetYear?.value||"2026");
  const stale=()=>requested!==generation||
    Number(targetYear?.value||"2026")!==plannedYear||
    !(input.files&&input.files[0]===file);
  if(commonMunicipality)commonMunicipality.value="";
  rows=[];computed=false;running=true;
  render();
  let opened=null;
  try{
   say("PDFを端末内で解析中です。ページごとに一人ずつ確認してください。");
   opened=await reader.open(file,stale);
   if(stale())return;
   const doc=opened.document;
   if(doc.numPages<1||doc.numPages>core.MAX_ROWS){
    say("PDFのページ数は1～20までです。読取は停止しました。");
    return;
   }
   for(let page=1;page<=doc.numPages;page++){
    if(stale())break;
    say("端末内で "+page+" / "+doc.numPages+" ページを確認中…");
    let row;
    try{
     const review=await reader.readPage(doc,opened.session,page,stale);
     if(stale())break;
     // A failed auxiliary read must not qualify as a genuine negative.
     if(Array.isArray(review?.reasons)&&review.reasons.includes("BILINGUAL_RECHECK_FAILED"))throw Error("BILINGUAL_RECHECK_FAILED");
     if(Array.isArray(review)){
      if(review.length!==2)throw Error("BATCH_PAGE_READ");
      if(rows.length+2>core.MAX_ROWS){rows=[];render();say("源泉徴収票は最大20人分です。PDFを分けてください。");return;}
      for(let slot=0;slot<2;slot++){
       const entry=review[slot];
       const r=core.fromPage(rows.length+1,entry,plannedYear);
       r.sourcePage=page;r.sourceSlot=slot===0?"L":"R";
       if(!r.sourceValid&&entry?.reasons?.includes("PDF_MULTIFORM_HALF_REVIEW"))r.reason="左右分割した原票の年分・金額を確認できません。原票を個別確認してください。";
       rows.push(r);
      }
      render();continue;
     }
     row=core.fromPage(rows.length+1,review,plannedYear);
    }catch(error){
     if(stale())break;
     const failure=readFailure(error);
     row=core.holdRow(rows.length+1,engineFailureStages.has(failure.stage)?"読取不能：端末内OCR障害・原票確認が必要":"読取不能：手入力・原票確認が必要");
     row.readFailure=failure;
     row.year=plannedYear;
    }
    if(rows.length>=core.MAX_ROWS){rows=[];render();say("源泉徴収票は最大20人分です。PDFを分けてください。");return;}
    row.sourcePage=page;rows.push(row);
    render();
   }
   if(!stale())
    say(readCompletion(rows.length,rows.some(r=>r.sourceSlot)));
  }catch(_){
   if(!stale())say("PDFを解析できません。1～20ページ、8MB以下、対応する原票配置か確認してください。数値は表示しません。");
  }finally{
   if(opened){
    try{await reader.close(opened.session);}catch(_){}
   }
   running=false;reader.endBatch();
   updateButtons();
  }
 });
 function invalidateEditedRow(row){
  core.invalidate(row);
  row.reason="入力が変更されました。対象年見込額・控除条件の再確認待ち";
  computed=false;
  // Do not rebuild the table while typing (that would steal focus).
  // Immediately erase the prior number from the LIVE DOM so native Ctrl+P
  // and screenshots cannot retain an estimate for an edited recipient.
  const index=rows.indexOf(row),tr=body.children[index];
  if(tr){
   const amounts=tr.querySelectorAll(".batch-result,.batch-deduction-applied,.batch-resident-levy,.batch-comparison,.batch-economics,.batch-family-result,.batch-insurance-result,.batch-other-result,.batch-medical-result,.batch-high-result,.batch-mortgage-result,.batch-settlement-result,.batch-settlement-status,.batch-settlement-economics,.batch-settlement-reference");
   const highDetails=tr.querySelector(".batch-high-editor details");if(highDetails)highDetails.hidden=!core.highActive(row);
   const reason=tr.querySelector(".batch-reason");
   amounts.forEach(el=>{el.textContent="—";refreshMobileEmpty(el);});
   if(reason)reason.textContent="HOLD："+row.reason;
   for(const checkbox of tr.querySelectorAll('input[type="checkbox"][data-field]')){
    const field=checkbox.dataset.field;
    checkbox.checked=row[field]===true;
    if(field==="confirmed"||field==="noExclusions"||field==="forecastReviewed")
     checkbox.disabled=!row.sourceValid||(field==="forecastReviewed"&&row.sourceYear===row.year);
   }
   const basic=tr.querySelector("[data-confirm-basic]");if(basic){const complete=row.confirmed&&row.noExclusions&&(row.sourceYear===row.year||row.forecastReviewed);basic.disabled=!row.sourceValid||complete;basic.textContent=complete?"基本確認済み":"原票・見込額・適用条件をまとめて確認";}
   const trialStatus=tr.querySelector(".batch-trial-status");if(trialStatus)trialStatus.textContent="HOLD";
  }
  updateButtons();
 }
 body.addEventListener("click",ev=>{
  const zero=ev.target?.closest?.("[data-confirm-social-zero]");
  if(zero){
   if(running||!body.contains(zero)||!reconcileLiveInputs())return;
   const row=rows[Number(zero.dataset.confirmSocialZero)];
   if(!core.confirmSocialZero(row)){say("原票年の金額を確認してください。空欄確認の対象外です。");return;}
   invalidateEditedRow(row);render();say("対象者 "+row.page+" の原票空欄を手動確認して0円設定しました。見込額・適用条件を再確認してください。");return;
  }
  const basic=ev.target?.closest?.("[data-confirm-basic]");
  if(basic){
   if(running||!body.contains(basic)||!reconcileLiveInputs())return;
   const i=Number(basic.dataset.confirmBasic),row=rows[i];
   if(!Number.isSafeInteger(i)||!row||!core.confirmBasic(row)){say("原票年分・金額・自治体区分・未対応条件を確認してください。");return;}
   invalidateEditedRow(row);render();say("対象者 "+row.page+" の基本確認を反映しました。該当する個別控除は別途確認してください。");return;
  }
  const family=ev.target?.closest?.("[data-copy-family]");
  if(family){
   if(running||!body.contains(family)||!reconcileLiveInputs())return;
   const i=Number(family.dataset.copyFamily),row=rows[i];
   if(!Number.isSafeInteger(i)||!row||!core.copySourceFamily(row)){say("原票年の家族明細を確認してください。その他控除・所得金額調整控除の親族明細がある場合は個別入力してください。");return;}
   invalidateEditedRow(row);render();say("対象者 "+row.page+" の家族明細をコピーしました。試算年の所得・家族構成・適用条件を確認してください。");return;
  }
  const button=ev.target?.closest?.("[data-copy-premiums]");
  if(!button||running||!body.contains(button)||!reconcileLiveInputs())return;
  const i=Number(button.dataset.copyPremiums),row=rows[i];
  if(!Number.isSafeInteger(i)||!row)return;
  if(!core.copySourcePremiums(row)){say("原票年の年間保険料を正しく入力してください。");return;}
  invalidateEditedRow(row);render();
  say("対象者 "+row.page+" の原票年の年間保険料を試算年にコピーしました。変更があれば訂正し、再確認してください。");
 });
 // For an explicit source-premium edit, keep the still-automatic
 // counterpart visible without replacing the active input. If the target
 // DOM has an unreported edit, preserve it before updating the source.
 function editLiveField(row,key,value,tr){
  const target=key.startsWith("sourceInsurance_")?"target"+key.slice("source".length):null;
  const control=target&&tr?.querySelector('[data-field="'+target+'"]');
  const automatic=target&&Object.prototype.hasOwnProperty.call(row.sameYearPremiumPrefill||{},target);
  if(automatic&&control&&control.value!==row[target])core.edit(row,target,control.value);
  core.edit(row,key,value);
  if(automatic&&control&&Object.prototype.hasOwnProperty.call(row.sameYearPremiumPrefill||{},target))control.value=row[target];
 }
 body.addEventListener("input",ev=>{
  const idx=Number(ev.target?.dataset?.row);
  const key=ev.target?.dataset?.field;
  if(!Number.isSafeInteger(idx)||!rows[idx])return;
  if(key==="label"||key==="trialInput"||key==="giftRate"||key==="familySourceText"||key==="familyTargetText"||(core.PREMIUM_FIELDS.includes(key)||core.OTHER_FIELDS.includes(key)||core.MEDICAL_FIELDS.includes(key)||core.HIGH_FIELDS.includes(key)||core.MORTGAGE_FIELDS.includes(key)||core.SETTLEMENT_FIELDS.includes(key))||monetary.includes(key)){
   editLiveField(rows[idx],key,ev.target.value,body.children[idx]);
   if(key==="medicalNetPaidYen"&&/^[1-9][0-9]{0,11}$/.test(ev.target.value)&&Number(ev.target.value)<=100000000000){
    rows[idx].filing="return";body.children[idx].querySelector('[data-field="filing"]').value="return";
   }
   invalidateEditedRow(rows[idx]);
  }
 });
 body.addEventListener("change",ev=>{
  const idx=Number(ev.target?.dataset?.row);
  const key=ev.target?.dataset?.field;
  if(!Number.isSafeInteger(idx)||!rows[idx])return;
  const row=rows[idx];
  if(key==="familySourceText"||key==="familyTargetText"||(core.PREMIUM_FIELDS.includes(key)||core.OTHER_FIELDS.includes(key)||core.MEDICAL_FIELDS.includes(key)||core.HIGH_FIELDS.includes(key)||core.MORTGAGE_FIELDS.includes(key)||core.SETTLEMENT_FIELDS.includes(key))){
   // The input listener already records typing; avoid replacing the editor
   // on blur, which could swallow a click on the confirmation checkbox.
   if(row[key]!==ev.target.value){editLiveField(row,key,ev.target.value,body.children[idx]);
    if(key==="medicalNetPaidYen"&&/^[1-9][0-9]{0,11}$/.test(ev.target.value)&&Number(ev.target.value)<=100000000000){
     row.filing="return";body.children[idx].querySelector('[data-field="filing"]').value="return";
    }
    invalidateEditedRow(row);}
   return;
  }
  const amountField=monetary.includes(key);
  if(key==="label"||key==="trialInput"||key==="giftRate"||amountField){
   core.edit(row,key,ev.target.value);
   // Keep the next input or confirmation button mounted when this input
   // loses focus. Only synchronize the changed field and its row state.
   ev.target.value=String(amountField?row.candidates?.[key]??"":row[key]);
   invalidateEditedRow(row);
   if(amountField)refreshCandidateNotes(body.children[idx],row,idx);
   return;
  }
  if(key==="sourceYear"||key==="year"||key==="municipality"){
   core.edit(row,key,ev.target.value);
  }else if(key==="filing"&&["one-stop","return"].includes(ev.target.value)){
   row.filing=ev.target.value;
   row.confirmed=false;row.noExclusions=false;row.forecastReviewed=false;row.familyReviewed=false;row.insuranceReviewed=false;row.otherReviewed=false;row.highReviewed=false;row.mortgageReviewed=false;row.settlementReviewed=false;
  }else if(["confirmed","noExclusions","forecastReviewed","familyReviewed","insuranceReviewed","otherReviewed","highReviewed","mortgageReviewed","settlementReviewed"].includes(key)){
   row[key]=ev.target.checked===true;
  }else return;
  const wasFocused=document.activeElement===ev.target;
  invalidateEditedRow(row);
  render();
  if(wasFocused)body.children[idx].querySelector('[data-field="'+key+'"]')?.focus({preventScroll:true});
 });
 if(targetYear)targetYear.addEventListener("change",()=>{
  if(running){generation++;reader.cancel();}
  rows.forEach(row=>core.edit(row,"year",targetYear.value));
  computed=false;render();
 });
 commonMunicipality?.addEventListener("change",updateButtons);
 applyMunicipality?.addEventListener("click",()=>{
  const value=commonMunicipality.value;
  if(running||!["standard","designated"].includes(value)||!reconcileLiveInputs())return;
  let count=0;
  for(const row of rows){
   if(!row.sourceValid||row.municipality!=="")continue;
   core.edit(row,"municipality",value);
   invalidateEditedRow(row);count++;
  }
  commonMunicipality.value="";
  render();
  say(count+"人分の未選択自治体区分を入力しました。既に選択した区分は変更していません。各人の原票・適用条件は個別確認してください。");
 });
 calculate.addEventListener("click",()=>{
  if(running||!rows.length||!reconcileLiveInputs())return;
  const engine=window.FurusatoEngine;
  const guard=window.FurusatoEstimateGuard?.canDisplayEstimate;
  const selectedReference=window.FurusatoEstimateGuard?.selectedReference;
  rows.forEach(row=>core.calculate(row,engine,guard,selectedReference,window.FurusatoResidentLevy,window.FurusatoFamilyTax,window.FurusatoFamilySource));
  computed=true;render();
  const allowed=rows.filter(core.canOutputEstimate).length,noTax=rows.filter(core.canOutputNoTax).length;
  say("対象 "+rows.length+"件：概算 "+allowed+"件、控除余地なし "+noTax+"件、HOLD "+(rows.length-allowed-noTax)+
    "件。前年資料は見込額としての確認が必要です。HOLD行の寄附上限額は空欄です。");
 });
 // Browser autofill or programmatic edits may bypass input/change events.
 function reconcileLiveInputs(){
  let changed=false;
  for(const element of body.querySelectorAll("[data-row][data-field]")){
   const row=rows[Number(element.dataset.row)],key=element.dataset.field;
   if(!row)continue;
   const actual=element.type==="checkbox"?element.checked:element.value;
   const expected=monetary.includes(key)?String(row.candidates?.[key]??""):
    element.type==="checkbox"?row[key]:String(row[key]??"");
   // Missing target year is visually represented by the default 2026.
   if(key==="year"&&row.year===null&&actual==="2026")continue;
   if(actual!==expected){
    if(element.type==="checkbox")row[key]=false;
    else if(key==="filing"){row.filing=actual;row.confirmed=false;row.noExclusions=false;row.forecastReviewed=false;row.familyReviewed=false;row.insuranceReviewed=false;row.otherReviewed=false;row.highReviewed=false;row.mortgageReviewed=false;row.settlementReviewed=false;}
    else editLiveField(row,key,actual,body.children[Number(element.dataset.row)]);
    invalidateEditedRow(row);changed=true;
   }
  }
  if(changed)render();
  return !changed;
 }
 function validOutput(){
  return reconcileLiveInputs()&&computed&&!running&&rows.length>0;
 }
 download.addEventListener("click",()=>{
  if(!validOutput())return;
  const blob=new Blob([core.csv(rows)],{type:"text/csv;charset=utf-8"});
  const url=URL.createObjectURL(blob);
  const a=document.createElement("a");
  try{
   a.href=url;a.download="furusato_batch_review.csv";
   a.hidden=true;document.body.appendChild(a);
   a.click();
  }finally{
   a.remove();
   setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
 });
 // Optional native file sharing avoids opening a blob preview or navigating
 // away from this page. Only an explicit user click may open a share sheet.
 // No recipient is preselected; the user should choose local Files.
 if(shareCsv&&shareHelp)shareCsv.addEventListener("click",()=>{
  if(shareBusy||!validOutput())return;
  shareHelp.hidden=false;
  const guide="このブラウザはCSV共有に対応していません。「結果一覧をCSV保存」を使用してください。";
  if(typeof navigator.share!=="function"||typeof navigator.canShare!=="function"||typeof File!=="function"){
   shareHelp.textContent=guide;return;
  }
  let payload;
  try{
   payload={files:[new File([core.csv(rows)],"furusato_batch_review.csv",{type:"text/csv"})]};
   if(!navigator.canShare(payload)){shareHelp.textContent=guide;return;}
  }catch(_){shareHelp.textContent=guide;return;}
  const token=++shareEpoch;shareBusy=true;shareCsv.disabled=true;
  shareHelp.textContent="CSVには氏名・金額が含まれる場合があります。共有画面で「ファイルに保存」など端末内の保存先を選択してください。";
  function finish(error){
   if(token!==shareEpoch)return;
   shareBusy=false;
   if(!validOutput()){updateButtons();return;}
   updateButtons();
   shareHelp.textContent=!error?"共有操作が終了しました。保存先を端末で確認してください。":error.name==="AbortError"?"CSVの保存操作を中止しました。":"共有画面を開けませんでした。「結果一覧をCSV保存」を使用してください。";
  }
  try{Promise.resolve(navigator.share(payload)).then(()=>finish(null),finish);}
  catch(error){finish(error);}
 });
 print.addEventListener("click",()=>{
  if(!validOutput())return;
  document.body.classList.add("batch-print");
  if(printHelp){printHelp.hidden=false;printHelp.textContent="印刷画面を要求しました。表示されない場合は、Safariなど標準ブラウザで開き直し、必要な入力・資料の選択と試算をやり直してください。印刷が開かない場合は、別のPDF作成・保存ボタンを使用できます。";}
  try{window.print();}catch(_){document.body.classList.remove("batch-print");if(printHelp)printHelp.textContent="印刷画面を開けませんでした。標準ブラウザで再試算し、印刷をお試しください。";}
 });
 if(directPdf)directPdf.addEventListener("click",()=>{
  if(!validOutput()||!printHelp||!window.FurusatoLocalPdf)return;
  const lines=["一括試算結果（PDFページ別の要約・氏名なし）","概算であり、自己負担2,000円を保証するものではありません。HOLDの限度額は出力しません。"];
  for(const row of rows){
   const accepted=core.canOutputEstimate(row),noTax=core.canOutputNoTax(row);
   lines.push("PDFページ "+core.pageLabel(row)+"　"+(accepted?row.status:noTax?"控除余地なし":"HOLD"));
   if(!accepted)continue;
   const c=core.outputComparison(row);
   lines.push("試算対象："+row.year+"年 ／ "+(row.municipality==="standard"?"標準市町村":"政令指定都市")+" ／ "+(row.filing==="return"?"確定申告":"ワンストップ"));
   lines.push("寄附上限額の概算："+yen(row.donationLimitYen)+"　住民税所得割："+yen(row.residentLevyYen));
   if(c)lines.push("ワンストップ参考："+yen(c.oneStop)+"　確定申告参考："+yen(c.filing));
   if(c?.trial)lines.push("試算寄附額："+yen(c.trial.donation)+"　自己負担見込："+yen(c.trial.selfPay));
   if(row.deductionsOverrideActive)lines.push("所得控除合計の手入力上書きあり（自動追随なし）");
  }
  const pdfEpoch=shareEpoch;
  window.FurusatoLocalPdf.offer(lines,"furusato_batch_result.pdf",directPdf,printHelp,
   ()=>directPdf.isConnected&&printHelp.isConnected&&pdfEpoch===shareEpoch&&validOutput());
 });
 window.addEventListener("beforeprint",()=>{reconcileLiveInputs();});
 window.addEventListener("afterprint",()=>{
  document.body.classList.remove("batch-print");
 });
 render();
}());
