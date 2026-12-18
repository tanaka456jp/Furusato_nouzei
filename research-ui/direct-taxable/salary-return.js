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

function housingTrial(c,d,h){
 const hold={status:"HOLD",certifiedLimit:null};
 if(!c||!h||returnTrial(c,d).status!=="RESEARCH"||h.reviewed!==true||c.relativeSpecialIncome!==0)return hold;
 const {year,basic,moveYear,acquisition,possible}=h;
 if(![year,basic,moveYear,possible].every(Number.isSafeInteger)||![2025,2026].includes(year)||moveYear<2016||moveYear>year||basic<480000||basic>1040000||possible<=0||possible>100000000)return hold;
 const ordinary=acquisition==="ordinary",special=acquisition==="specified"&&moveYear<=2021||acquisition==="reviewed_2022_transition"&&moveYear===2022;
 if(!ordinary&&!special)return hold;
 const n=Math.floor((c.income-c.nationalDeductions)/1000)*1000,x=d-2000,r=c.residentTaxable,pd=c.personalDifference;
 const levy=BigInt(r)*100000n-BigInt(Math.min(r*2,r<=2000000?Math.min(pd,r):Math.max(50000,pd-r+2000000)))*50000n;
 function stage(t,donation){
 const principal=t<=1950000?t*5/100:t<=3300000?t*10/100-97500:t<=6950000?t*20/100-427500:t*23/100-636000;
 const cap=t===0?0:Math.min(ordinary?97500:136500,Math.floor((t+(moveYear<=2025?basic-480000:0))*(ordinary?5:7)/100));
 const used=Math.min(principal,possible),net=principal-used,transfer=Math.min(possible-used,cap);
 let local=0,localHousing=0;
 for(const share of c.municipality==="standard"?[3n,2n]:[4n,1n]){
 const raw=levy*share/5n,base=raw/100000000n*100n;
 const requested=BigInt(transfer)*1000000n*share/5n, housing=requested<raw?requested:raw;
 const special=BigInt(donation)*BigInt(c.ratioPpm)*share/5n,limit=base*200000n;
 const credit=BigInt(donation)*100000n*share/5n+(special<limit?special:limit);
 local+=Number(raw>housing+credit?(raw-housing-credit)/100000000n*100n:0n);
 localHousing+=Number(housing)/1000000;
 }
 return {cap,national:net+Math.floor(net*21/1000),local,unused:possible-used-localHousing};
 }
 const before=stage(n,0),after=stage(n-x,x),nationalSaving=before.national-after.national,localSaving=before.local-after.local;
 return {status:"RESEARCH",before,after,nationalSaving,localSaving,cost:d-nationalSaving-localSaving,additionalUnusedHousing:after.unused-before.unused,certifiedLimit:null};
}

function housingMaximum(c,h){
 const hold={status:"HOLD",certifiedLimit:null};
 const base=housingTrial(c,2000,h);
 if(base.status!=="RESEARCH"||base.cost!==2000)return hold;
 const upper=Math.floor(Math.min(c.income*0.3,Math.floor((c.income-c.nationalDeductions)/1000)*1000+2000)/1000)*1000;
 if(upper<2000||upper>3000000)return hold;
 let next=null;
 for(let d=upper;d>=2000;d-=1000){
  const q=housingTrial(c,d,h);
  if(q.status!=="RESEARCH")return hold;
  if(q.cost<=2000)return {status:"RESEARCH",upper,maximum:d,cost:q.cost,nextGridCost:next,certifiedLimit:null};
  next=q.cost;
 }
 return hold;
}

function housingComparison(c,d,h,filing){
 const hold={status:"HOLD",certifiedLimit:null};
 if(!filing||!Number.isSafeInteger(filing.recipientCount)||filing.recipientCount<1||filing.recipientCount>1788||!["filingRequired","otherReturnPlanned","applicationConfirmed"].every(k=>typeof filing[k]==="boolean")||!Number.isSafeInteger(filing.netMedical)||filing.netMedical<0||filing.netMedical>100000000)return hold;
 const q=housingTrial(c,d,h);
 if(q.status!=="RESEARCH")return hold;
 const result={status:"RESEARCH",returnCost:q.cost,oneStopCost:null,difference:null,comparison:null,certifiedLimit:null};
 if(filing.recipientCount>5||filing.filingRequired||filing.otherReturnPlanned||!filing.applicationConfirmed||h.moveYear===h.year||filing.netMedical>0)return result;
 const n=Math.floor((c.income-c.nationalDeductions)/1000)*1000;
 const principal=n<=1950000?n*5/100:n<=3300000?n*10/100-97500:n<=6950000?n*20/100-427500:n*23/100-636000;
 const transfer=Math.min(Math.max(0,h.possible-principal),q.before.cap);
 const r=c.residentTaxable,pd=c.personalDifference,x=d-2000,ratio=BigInt(c.ratioPpm);
 const levy=BigInt(r)*100000n-BigInt(Math.min(r*2,r<=2000000?Math.min(pd,r):Math.max(50000,pd-r+2000000)))*50000n;
 let local=0;
 for(const share of c.municipality==="standard"?[3n,2n]:[4n,1n]){
 const raw=levy*share/5n,base=raw/100000000n*100n;
 const request=BigInt(transfer)*1000000n*share/5n,housing=request<raw?request:raw;
 const special=BigInt(x)*ratio*share/5n,cap=base*200000n;
 const credit=BigInt(x)*100000n*share/5n*ratio+(special<cap?special:cap)*900000n;
 const net=(raw-housing)*ratio-credit;
 local+=Number(net>0n?net/(100000000n*ratio)*100n:0n);
 }
 const cost=d-q.before.local+local,delta=q.cost-cost;
 return {...result,oneStopCost:cost,difference:delta,comparison:delta>0?"ONE_STOP_LOWER":delta<0?"RETURN_LOWER":"EQUAL"};
}
if(typeof module!=="undefined")module.exports={returnTrial,housingTrial,housingMaximum,housingComparison};
