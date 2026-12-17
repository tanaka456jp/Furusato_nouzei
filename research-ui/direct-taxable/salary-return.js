"use strict";
// Research-only annual return calculation from reviewed salary components.
// Integer thousand-yen taxable base; local intermediate amounts in millionths.
function returnTrial(c,d){
 const {income,nationalDeductions,residentTaxable,personalDifference,ratioPpm,municipality,confirmed}=c;
 const ints=[income,nationalDeductions,residentTaxable,personalDifference,ratioPpm,d];
 if(confirmed!==true||!ints.every(Number.isSafeInteger)||ints.some(x=>x<0)||income>8500000||nationalDeductions>=income||residentTaxable>income||residentTaxable%1000||!["standard","designated"].includes(municipality)||![900000,848950,797900,695800,665170,563070].includes(ratioPpm))return {status:"HOLD",certifiedLimit:null};
 const n=Math.floor((income-nationalDeductions)/1000)*1000,x=d-2000;
 if(d<2000||d%1000||d*10>income*3||x>n)return {status:"HOLD",certifiedLimit:null};
 function tax(t){const p=t<=1950000?t*5/100:t<=3300000?t*10/100-97500:t<=6950000?t*20/100-427500:t*23/100-636000;return p+Math.floor(p*21/1000);}
 const r=residentTaxable,pd=personalDifference;
 const levy=BigInt(r)*100000n-BigInt(Math.min(r*2,r<=2000000?Math.min(pd,r):Math.max(50000,pd-r+2000000)))*50000n;
 let local=0;
 for(const share of municipality==="standard"?[3n,2n]:[4n,1n]){
  const raw=levy*share/5n,base=raw/100000000n*100n;
  const special=BigInt(x)*BigInt(ratioPpm)*share/5n,cap=base*200000n;
  const credit=BigInt(x)*100000n*share/5n+(special<cap?special:cap);
  const after=raw>credit?(raw-credit)/100000000n*100n:0n;
  local+=Number(base-after);
 }
 const national=tax(n)-tax(n-x);
 return {status:"RESEARCH",nationalSaving:national,localSaving:local,cost:d-national-local,certifiedLimit:null};
}
if(typeof module!=="undefined")module.exports={returnTrial};
