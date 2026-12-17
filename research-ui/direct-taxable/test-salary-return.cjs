"use strict";
const assert=require("node:assert/strict");
const {returnTrial}=require("./salary-return.js");
let count=0;
// Independent rational reference: all monetary intermediates use denominator 10000000.
function reference(c,d){
 const n=Math.floor((c.income-c.nationalDeductions)/1000)*1000,x=d-2000;
 const tax=t=>{let p=0;for(const [lo,hi,rate] of [[0,1950000,5],[1950000,3300000,10],[3300000,6950000,20],[6950000,9000000,23]])p+=Math.max(0,Math.min(t,hi)-lo)*rate/100;return p+Math.floor(p*21/1000)};
 const r=c.residentTaxable,p=c.personalDifference;
 const levy=r*1000000-Math.min(r*1000000,(r<=2000000?Math.min(p,r):Math.max(50000,p-r+2000000))*500000);
 let local=0;
 for(const share of c.municipality==="standard"?[3,2]:[4,1]){
 const raw=levy*share/5,base=Math.floor(raw/1000000000)*100;
 const credit=x*1000000*share/5+Math.min(x*c.ratioPpm*10*share/5,base*2000000);
 local+=base-Math.floor(Math.max(0,raw-credit)/1000000000)*100;
 }
 const national=tax(n)-tax(n-x);
 return {status:"RESEARCH",nationalSaving:national,localSaving:local,cost:d-national-local,certifiedLimit:null};
}
for(const municipality of ["standard","designated"])for(const n of [100000,1950000,1951000,3300000,3301000,6950000,6951000])for(const ratioPpm of [900000,848950,797900,695800,665170])for(const d of [2000,12000,103000]){
 if(d-2000>n)continue;
 const c={income:n+1000000,nationalDeductions:1000000,residentTaxable:n,personalDifference:50000,ratioPpm,municipality,confirmed:true};
 assert.deepEqual(returnTrial(c,d),reference(c,d));count++;
}
const c={income:4000000,nationalDeductions:1000000,residentTaxable:3000000,personalDifference:50000,ratioPpm:797900,municipality:"standard",confirmed:true};
for(const patch of [{confirmed:false},{ratioPpm:1},{residentTaxable:3000001},{nationalDeductions:4000000},{municipality:"unknown"}])assert.equal(returnTrial({...c,...patch},12000).status,"HOLD");
for(const d of [0,2001,1201000,NaN])assert.equal(returnTrial(c,d).status,"HOLD");
console.log("SALARY_RETURN_WEB_REFERENCE_PASS cases="+count+" gates=9; research only");
