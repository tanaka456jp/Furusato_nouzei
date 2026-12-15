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
// Integer arithmetic with bounded inputs: all intermediate values
// remain below Number.MAX_SAFE_INTEGER. Same restricted model as Python.
const brackets=[[1950000,5,0],[3300000,10,97500],[6950000,20,427500],[9000000,23,636000],[18000000,33,1536000],[40000000,40,2796000],[Infinity,45,4796000]];
function bracket(x){return brackets.find(b=>x<=b[0]);}
function researchGrid(v,municipality,trialDonation=null){
 return scanGrid(v,municipality,trialDonation,false);
}
function crossBucketGrid(v,municipality,ordinaryRemainder,landRemainder){
 const checked=validate(v);
 if(checked.status!=="RESEARCH_INPUT_READY")return checked;
 if(ordinaryRemainder!==0||landRemainder!==0||v.remainder!==0)return {status:"HOLD",reason:"EXACT_ZERO_REMAINDERS_REQUIRED",limit:null};
 const r=scanGrid(v,municipality,null,true);
 return r.status==="RESEARCH_ONLY_RELEASE_HOLD"?{...r,scope:"ordinary_and_general_long_land"}:r;
}
function scanGrid(v,municipality,trialDonation,includeLand){
 const checked=validate(v);
 if(checked.status!=="RESEARCH_INPUT_READY")return checked;
 if(!["standard","designated"].includes(municipality))return {status:"HOLD",reason:"MUNICIPALITY_REQUIRED",limit:null};
 const n=v.nationalOrdinary,land=v.nationalLong,r=checked.residentOrdinary,rl=checked.residentLong;
 const levy=r/10+rl/20,ratio=90000-1021*bracket(r-v.personalDifference)[1];
 const shares=municipality==="standard"?[3,2]:[4,1];
 const annual=(amount,landAmount)=>{const [,rate,offset]=bracket(amount);const p=amount*rate/100-offset+landAmount*15/100;return p+Math.floor(p*21/1000);};
 const initial=annual(n,land),upper=Math.floor(Math.min(n+(includeLand?land:0)+2000,Math.floor(v.totalIncome*3/10))/1000)*1000;
 if((upper-2000)/1000+1>60000)return {status:"HOLD",reason:"GRID_BOUND",limit:null};
 function trial(d){
  const x=d-2000;
  let local=0;
  for(const share of shares){
   const gross=levy*share/5;
   const credit=x*10000*share+Math.min(x*ratio*share,gross*100000);
   local+=(Math.floor(gross/100)-Math.floor(Math.max(0,gross*500000-credit)/50000000))*100;
  }
  const ordinaryApplied=Math.min(n,x),landApplied=x-ordinaryApplied;
  const national=initial-annual(n-ordinaryApplied,land-landApplied);
  return {national_saving:national,local_saving:local,cost:d-national-local};
 }
 if(trialDonation!==null){
  if(!Number.isSafeInteger(trialDonation)||trialDonation<2000||trialDonation>upper||trialDonation%1000!==0)
   return {status:"HOLD",reason:"TRIAL_SCOPE",limit:null};
  return {status:"RESEARCH_ONLY_RELEASE_HOLD",...trial(trialDonation),certified_limit:null};
 }
 let best=null;
 for(let d=2000;d<=upper;d+=1000)if(trial(d).cost<=2000)best=d;
 return {status:"RESEARCH_ONLY_RELEASE_HOLD",grid_upper:upper,checked_count:(upper-2000)/1000+1,last_passing_grid_point:best,boundary_passes:best===upper,certified_limit:null};
}
// Separate opt-in research helper. Only the isolated research UI may call it.
function crossBucketTrial(v,municipality,donation,ordinaryRemainder,landRemainder){
 const checked=validate(v);
 const fail=reason=>({status:"HOLD",reason,limit:null});
 if(checked.status!=="RESEARCH_INPUT_READY")return checked;
 if(!["standard","designated"].includes(municipality))return fail("MUNICIPALITY_REQUIRED");
 if(ordinaryRemainder!==0||landRemainder!==0||(v.remainder!==null&&v.remainder!==0))return fail("EXACT_ZERO_REMAINDERS_REQUIRED");
 const n=v.nationalOrdinary,l=v.nationalLong,r=checked.residentOrdinary,rl=checked.residentLong,x=donation-2000;
 if(!Number.isSafeInteger(donation)||donation<2000||donation%1000!==0||donation*10>v.totalIncome*3||x>n+l)return fail("CROSS_TRIAL_SCOPE");
 const oa=Math.min(n,x),la=x-oa;
 const annual=(n,l)=>{const [,rate,offset]=bracket(n);const p=n*rate/100-offset+l*15/100;return p+Math.floor(p*21/1000);};
 const national=annual(n,l)-annual(n-oa,l-la),levy=r/10+rl/20,ratio=90000-1021*bracket(r-v.personalDifference)[1];
 let local=0;
 for(const share of municipality==="standard"?[3,2]:[4,1]){
  const gross=levy*share/5,credit=x*10000*share+Math.min(x*ratio*share,gross*100000);
  local+=(Math.floor(gross/100)-Math.floor(Math.max(0,gross*500000-credit)/50000000))*100;
 }
 return {status:"RESEARCH_ONLY_RELEASE_HOLD",ordinary_applied:oa,land_applied:la,national_saving:national,local_saving:local,cost:donation-national-local,certified_limit:null};
}
if(typeof module==="object")module.exports={validate,researchGrid,crossBucketTrial,crossBucketGrid};
else window.DirectTaxableResearch=Object.freeze({validate,researchGrid,crossBucketTrial,crossBucketGrid});
