"use strict";
/** Pure synthetic PDF text-layer geometry; no real source documents. */
const assert=require("node:assert/strict");
const audit=require("../src/ocr-layout.js").audit;
const names=["支払金額","給与所得控除後の金額",
 "所得控除の額の合計額","社会保険料等の金額"];
const values=["7,000,000円","5,200,000円","1,670,000円","1,000,000円"];
const keys=["salaryGross","salaryIncomeReference","deductionsReference","socialInsurance"];
const expected={
 salaryGross:7000000,salaryIncomeReference:5200000,
 deductionsReference:1670000,socialInsurance:1000000
};
function item(str,x,y){return {str,transform:[1,0,0,1,x,y],width:90,height:10};}
const spans=[
 ...names.map((s,i)=>item(s,24+i*170,700)),
 ...values.map((s,i)=>item(s,24+i*170,680))
];
const matching=audit(spans,expected);
assert.equal(matching.status,"MATCH");
assert.equal(matching.autoApproved,false);
assert.deepEqual(matching.checkedFields,keys);
assert.deepEqual(matching.reasons,[]);
const conflict=spans.map(x=>({...x}));
conflict[4]=item("7,200,000円",24,680);
assert.equal(audit(conflict,expected).status,"CONFLICT");
assert.ok(audit(conflict,expected).reasons.includes("LAYOUT_VALUE_MISMATCH_salaryGross"));
const ambiguous=spans.concat([item("8,000,000円",70,676)]);
assert.equal(audit(ambiguous,expected).status,"CONFLICT");
assert.ok(audit(ambiguous,expected).reasons.includes("LAYOUT_AMBIGUOUS_AMOUNT_salaryGross"));
const duplicate=spans.concat([item("支払金額",24,700)]);
assert.equal(audit(duplicate,expected).status,"CONFLICT");
assert.ok(audit(duplicate,expected).reasons.includes("LAYOUT_DUPLICATE_LABEL_salaryGross"));
const partial=audit(spans.filter(x=>x.str!=="社会保険料等の金額"),expected);
assert.equal(partial.status,"PARTIAL");
assert.equal(partial.autoApproved,false);
assert.equal(audit(null,expected).status,"UNVERIFIED");
assert.equal(audit(spans,null).status,"UNVERIFIED");
assert.equal(audit([{str:"支払金額",transform:[1,0,0,1,"bad",700]}],expected).status,"PARTIAL");
const distant=spans.map(x=>({...x}));
distant[4]=item("7,200,000円",5000,100);
assert.notEqual(audit(distant,expected).status,"CONFLICT");
assert.equal(audit(spans,{...expected,salaryGross:7200000}).status,"CONFLICT");
const extract=require("../src/ocr-layout.js").extract;
const separateLabelAndValuePdf=spans.concat([
 item("給与所得の源泉徴収票",24,790),
 item("令和",24,750),item("8",62,750),item("年分",92,750)
]);
const review=extract(separateLabelAndValuePdf);
assert.equal(review.status,"REQUIRES_SOURCE_REVIEW");
assert.equal(review.positionStatus,"COMPLETE_CANDIDATES");
assert.equal(review.eligibleForManualTransfer,true);
assert.equal(review.autoApproved,false);
assert.equal(review.originalCompared,false);
assert.equal(review.year,2026);
assert.deepEqual(review.candidates,expected);
const duplicateAmount=extract(separateLabelAndValuePdf.concat([
 item("7,000,000円",28,679)
]));
assert.equal(duplicateAmount.eligibleForManualTransfer,false);
assert.equal(duplicateAmount.positionStatus,"CONFLICT");
assert.ok(duplicateAmount.reasons.includes("LAYOUT_AMBIGUOUS_AMOUNT_salaryGross"));
const duplicateYear=extract(separateLabelAndValuePdf.concat([
 item("令和8年分",600,750)
]));
assert.equal(duplicateYear.positionStatus,"CONFLICT");
assert.equal(duplicateYear.eligibleForManualTransfer,false);
const noTitle=extract(spans.concat([
 item("令和",24,750),item("8",62,750),item("年分",92,750)
]));
assert.equal(noTitle.eligibleForManualTransfer,false);
assert.equal(noTitle.positionStatus,"UNVERIFIED");
const missingSalary=extract(separateLabelAndValuePdf.filter(
 x=>x.str!=="7,000,000円"));
assert.equal(missingSalary.positionStatus,"UNVERIFIED");
assert.equal(missingSalary.eligibleForManualTransfer,false);
const heldAmbiguousField=extract(separateLabelAndValuePdf.concat([
 item("支払金額",24,700)
]));
assert.equal(heldAmbiguousField.positionStatus,"CONFLICT");
const adjusted=separateLabelAndValuePdf.map(x=>x.str==="給与所得控除後の金額"?
 item("給与所得控除後の金額（調整控除後）",x.transform[4],x.transform[5]):x);
assert.equal(extract(adjusted).eligibleForManualTransfer,true);

// Two complete extraction methods must agree exactly. An ordinary negative
// position audit can be PARTIAL if the field coordinates fall just outside
// its narrow band, so direct cross-checking is a distinct safety boundary.
const crossCheck=require("../src/ocr-layout.js").crossCheckExtracted;
const digital={eligibleForManualTransfer:true,year:2026,candidates:{...expected}};
const positioned={eligibleForManualTransfer:true,year:2026,candidates:{...expected}};
assert.equal(crossCheck(digital,positioned).status,"MATCH");
assert.equal(crossCheck(digital,positioned).autoApproved,false);
for(const key of keys){
 const changed={...positioned,candidates:{...expected,[key]:expected[key]+1}};
 const disagreement=crossCheck(digital,changed);
 assert.equal(disagreement.status,"CONFLICT");
 assert.ok(disagreement.reasons.includes(
   "PDF_TEXT_COORDINATE_AMOUNT_MISMATCH_"+key));
 assert.equal(disagreement.autoApproved,false);
}
const wrongYear=crossCheck(digital,{...positioned,year:2025});
assert.equal(wrongYear.status,"CONFLICT");
assert.ok(wrongYear.reasons.includes("PDF_TEXT_COORDINATE_YEAR_MISMATCH"));
assert.equal(crossCheck(digital,{...positioned,
 candidates:{...expected,socialInsurance:undefined}}).status,"CONFLICT");
assert.equal(crossCheck({...digital,eligibleForManualTransfer:false},positioned).status,"NOT_COMPARABLE");
assert.equal(crossCheck(digital,{...positioned,eligibleForManualTransfer:false}).status,"NOT_COMPARABLE");
// Contract: actual digital PDF orchestration must use the result as HOLD.
const fs=require("node:fs"),path=require("node:path");
const runtime=fs.readFileSync(path.join(__dirname,"..","src","ocr.js"),"utf8");
assert.match(runtime,/FurusatoPdfLayout\.crossCheckExtracted\(/);
assert.match(runtime,/crossCheck\.status==="CONFLICT"/);
assert.match(runtime,/digital\.yearConflict===true/);
// A valid, unique positioned year cannot override two conflicting explicit
// year references in the *same* PDF's full text layer.
const {reviewDigitalPdf}=require("../src/ocr-review.js");
const mixedYears=reviewDigitalPdf("令和8年分 給与所得の源泉徴収票\\n令和7年分");
assert.equal(mixedYears.yearConflict,true);
assert.equal(review.eligibleForManualTransfer,true);


// A compressed PDF may produce a huge or malformed text layer even if the
// uploaded file is under 8 MB. Refuse to construct a candidate in that case.
const bounded=require("../src/ocr-layout.js").boundedTextLayer;
const layer=bounded(separateLabelAndValuePdf);
assert.equal(layer.status,"OK");
assert.equal(layer.items.length,separateLabelAndValuePdf.length);
assert.equal(layer.sourcePersisted,false);
assert.equal(layer.text.includes("支払金額"),true);
const badItem=separateLabelAndValuePdf.map(x=>({...x}));
badItem[0]={...badItem[0],str:"X".repeat(241)};
assert.equal(bounded(badItem).status,"HOLD");
assert.equal(bounded(badItem).text,"");
assert.equal(bounded(badItem).items.length,0);
const badTransform=separateLabelAndValuePdf.map(x=>({...x}));
badTransform[0]={...badTransform[0],transform:[1,0,0,1,NaN,700]};
assert.equal(bounded(badTransform).status,"HOLD");
assert.equal(bounded(Array.from({length:4001},()=>item("abc",1,2))).status,"HOLD");
assert.equal(bounded(Array.from({length:600},()=>item("X".repeat(220),1,2))).status,"HOLD");
assert.deepEqual(bounded([]),{
 status:"EMPTY",text:"",items:[],reasons:[],sourcePersisted:false
});
assert.equal(bounded([{type:"beginMarkedContent"}]).status,"EMPTY");
assert.equal(bounded([{str:"X".repeat(241),
 transform:[1,0,0,1,0,0]}]).status,"HOLD");
assert.equal(bounded(Array.from({length:4001},()=>({type:"beginMarkedContent"}))).status,"HOLD");
assert.equal(bounded([null]).status,"HOLD");
assert.equal(bounded([item("OK",1,2),{type:"beginMarkedContent"}]).status,"OK");

// The runtime must preflight *streamed* text chunks before collecting the
// complete PDF text layer, then run the original strict geometry audit.
assert.match(runtime,/page\.streamTextContent\(\)/);
assert.match(runtime,/FurusatoPdfLayout\.boundedTextLayer\(items\)/);
assert.match(runtime,/items\.length\+part\.value\.items\.length>4000/);
assert.match(runtime,/chars>120000/);
assert.match(runtime,/session\.textReader\.cancel\(\)/);
assert.doesNotMatch(runtime,/await page\.getTextContent\(\)/);
const maxImage=/var MAX_PDF_IMAGE_PIXELS=16\*1024\*1024/.test(runtime);
assert.equal(maxImage,true,"PDF image decoder must have a hard pixel cap");
assert.match(runtime,/maxImageSize:MAX_PDF_IMAGE_PIXELS/);
for(const year of ["令和6年分","令和9年分","令和10年分","2024年分","平成30年分"]){
 const only=extract(spans.concat([item("給与所得の源泉徴収票",24,790),item(year,24,750)]));
 assert.equal(only.positionStatus,"CONFLICT");
 assert.deepEqual(only.reasons,["LAYOUT_YEAR_UNSUPPORTED"]);
 assert.equal(only.eligibleForManualTransfer,false);
 const mixed=extract(separateLabelAndValuePdf.concat([item(year,600,750)]));
 assert.equal(mixed.positionStatus,"CONFLICT");
 assert.equal(mixed.eligibleForManualTransfer,false);
}
const unsupportedSplit=extract(separateLabelAndValuePdf.map(x=>x.str==="8"?item("6",62,750):x));
assert.equal(unsupportedSplit.positionStatus,"CONFLICT");
assert.deepEqual(unsupportedSplit.reasons,["LAYOUT_YEAR_UNSUPPORTED"]);
assert.match(runtime,/!digital\.yearConflict&&!digital\.yearUnsupported/);
assert.match(runtime,/digital\.yearUnsupported===true/);
console.log("PUBLIC_OCR_PDF_POSITION_NEGATIVE_AND_SOURCE_CANDIDATE_AUDIT_SYNTHETIC_PASS; not accuracy proof");

// Synthetic native-text A4 landscape: two distinct taxpayers, arbitrary input order.
const splitTwoUp=require("../src/ocr-layout.js").splitTwoUp;
const makeHalf=(offset,amount)=>[
 ["給与所得の源泉徴収票",150,575,120],["支払金額",100,505,35],
 ["給与所得控除後の金額",180,505,70],["所得控除の額の合計額",260,505,70],
 ["源泉徴収税額",345,505,50],["社会保険料等の金額",120,420,70],
 [String(amount),125,475,35]
].map(([str,x,y,width])=>({str,width,transform:[1,0,0,1,x+offset,y]}));
const left=makeHalf(0,1234567),right=makeHalf(418,7654321),view=[0,0,841.89,595.28];
const separated=splitTwoUp([...right,...left],view,0);
assert.equal(separated.status,"SPLIT");
assert.ok(separated.parts[0].text.includes("1234567"));
assert.ok(!separated.parts[0].text.includes("7654321"));
assert.ok(separated.parts[1].text.includes("7654321"));
assert.ok(!separated.parts[1].text.includes("1234567"));
assert.equal(splitTwoUp(left,view,0).status,"SINGLE");
assert.equal(splitTwoUp([...left,...right.slice(0,-2)],view,0).status,"HOLD");
assert.equal(splitTwoUp([...left,...right],view,90).status,"HOLD");
assert.equal(splitTwoUp([...left,...right,{str:"999",width:20,transform:[1,0,0,1,415,475]}],view,0).status,"HOLD");
console.log("PUBLIC_NATIVE_TWO_UP_PARTITION_SYNTHETIC_PASS");

const readNativeHalf=require("../src/ocr-layout.js").readTwoUpHalf;
function nativeHalf(slot,gross,blankSocial=false){
 const items=[],offset=418.11*slot;
 const add=(str,x,y,width=12)=>items.push({str,width,transform:[1,0,0,1,x+offset,595.28-y]});
 add("令和8年分",100,24.79,50);add("給与所得の源泉徴収票",192.24,24.79,100);
 for(const [str,x,y] of [["支払金額",110,99],["給与所得控除後の金額",180,96],["所得控除の額の合計額",260,99],["源泉徴収税額",345,99],["社会保険料等の金額",120,175],["基礎控除の額",267,322.55],["新生命保険料",60.84,259.48],["旧生命保険料",130.29,259.48]])add(str,x,y,30);
 add(String(gross),120,119,35);add("3100000",200,119,35);add("1430000",275,119,35);
 add("85200",350,119,30);if(!blankSocial)add("750000",130,198,35);
 add("40000",220,198,30);add("90000",105,266,25);add("680000",310,327,30);
 add("架空一郎",270,88,35);
 return items;
}
const h0=nativeHalf(0,5100000),h1=nativeHalf(1,6100000,true);
const n0=readNativeHalf(h0,view,0),n1=readNativeHalf(h1,view,1);
assert.equal(n0.candidates.salaryGross,5100000);
assert.equal(n0.optionalCandidates.sourceTaxWithheld,85200);
assert.equal(n0.optionalCandidates.sourceInsurance_generalNew,90000);
assert.equal(n0.sourceIndicators.hasLifeInsurance,true);
assert.equal(n0.recipientName,"架空一郎");
assert.equal(n0.eligibleForManualTransfer,true);
assert.equal(n0.autoApproved,false);
assert.equal(n1.candidates.salaryGross,6100000);
assert.equal(n1.candidates.socialInsurance,undefined);
assert.deepEqual(n1.reasons,["TWO_UP_SOCIAL_AMOUNT_UNVERIFIED"]);
assert.equal(n1.eligibleForManualTransfer,false);
assert.equal(readNativeHalf(h0,view,1).year,null);
assert.equal(readNativeHalf([...h0,...h1],view,0).year,null);
assert.equal(readNativeHalf(h0.filter(i=>i.str!=="新生命保険料"),view,0).year,null);
assert.equal(readNativeHalf(h0.map(i=>i.str==="85200"?{...i,str:"-85200"}:i),view,0).year,null);
const nativeCore=require("../src/batch-core.js");
const nativeRow=nativeCore.fromPage(1,n0,2026),blankRow=nativeCore.fromPage(2,n1,2026);
assert.equal(nativeRow.sourceInsurance_generalNew,"90000");
assert.equal(nativeRow.targetInsurance_generalNew,"90000");
assert.equal(nativeRow.targetInsurance_otherClaimUnder23,"");
assert.equal(nativeRow.insuranceReviewed,false);
assert.equal(nativeRow.familyReviewed,false);
assert.equal(nativeRow.noExclusions,false);
assert.equal(nativeRow.donationLimitYen,null);
const priorNative=nativeCore.fromPage(1,{...n0,year:2025},2026);
assert.equal(priorNative.sourceInsurance_generalNew,"90000");
assert.equal(priorNative.targetInsurance_generalNew,"");
nativeCore.edit(nativeRow,"year","2025");
assert.equal(nativeRow.targetInsurance_generalNew,"");
assert.equal(nativeRow.sourceInsurance_generalNew,"90000");
assert.equal(nativeRow.confirmed,false);
const editedNative=nativeCore.fromPage(1,n0,2026);
nativeCore.edit(editedNative,"targetInsurance_generalNew","91000");
nativeCore.edit(editedNative,"targetInsurance_medicalNew","30000");
nativeCore.edit(editedNative,"year","2025");
assert.equal(editedNative.targetInsurance_generalNew,"91000");
assert.equal(editedNative.targetInsurance_medicalNew,"30000");
assert.equal(editedNative.insuranceReviewed,false);
assert.equal(editedNative.donationLimitYen,null);
const correctedNative=nativeCore.fromPage(1,n0,2026);
nativeCore.edit(correctedNative,"sourceInsurance_generalNew","92000");
assert.equal(correctedNative.targetInsurance_generalNew,"92000");
nativeCore.edit(correctedNative,"targetInsurance_generalNew","93000");
nativeCore.edit(correctedNative,"sourceInsurance_generalNew","94000");
assert.equal(correctedNative.targetInsurance_generalNew,"93000");
assert.equal(correctedNative.confirmed,false);
assert.equal(correctedNative.insuranceReviewed,false);
const correctedPrior=nativeCore.fromPage(1,{...n0,year:2025},2026);
nativeCore.edit(correctedPrior,"sourceInsurance_generalNew","95000");
assert.equal(correctedPrior.targetInsurance_generalNew,"");
console.log("PUBLIC_NATIVE_TWO_UP_SAME_YEAR_PREMIUM_CANDIDATES_PASS");
assert.equal(nativeRow.confirmed,false);
assert.equal(nativeCore.canConfirmSocialZero(blankRow),true);
assert.equal(blankRow.confirmed,false);
console.log("PUBLIC_NATIVE_TWO_UP_NUMERIC_PROFILE_SYNTHETIC_PASS");

assert.equal(readNativeHalf(h0.map(i=>i.str==="85200"?{...i,str:"85300"}:i),view,0).year,null,"Source withholding mismatch must HOLD");
