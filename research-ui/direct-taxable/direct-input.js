"use strict";
// Pure research input contract; no network, storage, product integration or ceiling.
function validate(v){
 const integer=x=>typeof x==="number"&&Number.isSafeInteger(x);
 const fail=reason=>({status:"HOLD",reason,limit:null});
 if(v.year!==2026||v.confirmed!==true)return fail("YEAR_OR_CONDITIONS");
 if(!["same","different"].includes(v.mode))return fail("MODE_REQUIRED");
 if(v.mode==="same"&&(v.residentOrdinary!==null||v.residentLong!==null))return fail("OLD_RESIDENT_VALUES");
 const n=[v.nationalOrdinary,v.nationalLong],r=v.mode==="same"?n:[v.residentOrdinary,v.residentLong];
 if([...n,...r,v.totalIncome,v.personalDifference].some(x=>!integer(x)))return fail("REQUIRED_INTEGER");
 if([...n,...r].some(x=>x<=0||x%1000!==0||x>200000000)||v.totalIncome<=25000000||v.totalIncome>200000000||Math.max(n[0]+n[1],r[0]+r[1])>v.totalIncome||v.personalDifference<0||v.personalDifference>=r[0])return fail("RESEARCH_SCOPE");
 if(v.remainder!==null&&(!integer(v.remainder)||v.remainder<0||v.remainder>999))return fail("REMAINDER");
 return {status:"RESEARCH_INPUT_READY",residentOrdinary:r[0],residentLong:r[1],limit:null};
}
if(typeof module==="object")module.exports={validate};
else window.DirectTaxableResearch=Object.freeze({validate});
