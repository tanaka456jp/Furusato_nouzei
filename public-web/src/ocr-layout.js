"use strict";
/**
 * Negative-only layout audit of a single PDF.js text layer.
 * Detects contradictions where a printed label and nearby amount have
 * geometrical evidence. NEVER invents missing values and NEVER upgrades HOLD.
 */
(function(root,factory){
 const api=factory();
 if(typeof module==="object"&&module.exports)module.exports=api;
 else root.FurusatoPdfLayout=api;
}(typeof window!=="undefined"?window:this,function(){
 "use strict";
 const LABELS=[
  {key:"salaryGross",pattern:/^(?:給与)?支払金額[:：]?$/},
  {key:"salaryIncomeReference",pattern:/^給与所得控除後の金額(?:\(調整控除後\))?[:：]?$/},
  {key:"deductionsReference",pattern:/^所得控除の額の合計額[:：]?$/},
  {key:"socialInsurance",pattern:/^社会保険料等の金額[:：]?$/
  }
 ];
 function clean(v){return String(v||"").normalize("NFKC").replace(/\s+/g,"").trim();}
 function number(s){
  if(!/^(?:0|[1-9][0-9]{0,11}|[1-9][0-9]{0,2}(?:,[0-9]{3}){1,3})(?:円)?$/.test(s))
    return null;
  const n=Number(s.replace(/[円,]/g,""));
  return Number.isSafeInteger(n)&&n>=0&&n<=1000000000000?n:null;
 }
 function audit(items,expected){
  if(!Array.isArray(items)||items.length===0||items.length>4000||
     !expected||typeof expected!=="object"||Array.isArray(expected))
   return {status:"UNVERIFIED",checkedFields:[],reasons:["POSITION_DATA_NOT_VERIFIED"]};
  const spans=[];
  for(const item of items){
   if(typeof item?.str!=="string"||item.str.length>240||
      !Array.isArray(item.transform)||item.transform.length!==6)continue;
   const x=Number(item.transform[4]),y=Number(item.transform[5]);
   if(!Number.isFinite(x)||!Number.isFinite(y))continue;
   spans.push({s:clean(item.str),x,y});
  }
  const anchors=[],numbers=[];
  for(const span of spans){
   for(const f of LABELS)
    if(f.pattern.test(span.s))anchors.push({key:f.key,x:span.x,y:span.y});
   const n=number(span.s);
   if(n!==null)numbers.push({n,x:span.x,y:span.y});
  }
  const reasons=[],checked=[];
  for(const f of LABELS){
   const marks=anchors.filter(a=>a.key===f.key);
   if(marks.length>1){
    reasons.push("LAYOUT_DUPLICATE_LABEL_"+f.key);continue;
   }
   if(marks.length!==1)continue;
   const mark=marks[0];
   // PDF coordinates normally have y increasing upward.
   // Accept only a strict, small neighboring region; do NOT infer far cells.
   const candidates=numbers.filter(n=>{
     const dx=n.x-mark.x,dy=mark.y-n.y;
     return dy>=-4&&dy<=30&&dx>=-8&&dx<=110;
   });
   const unique=Array.from(new Set(candidates.map(x=>x.n)));
   if(unique.length>1||candidates.length>1){
    reasons.push("LAYOUT_AMBIGUOUS_AMOUNT_"+f.key);continue;
   }
   if(unique.length===1){
    checked.push(f.key);
    if(!Number.isSafeInteger(expected[f.key])||expected[f.key]!==unique[0])
     reasons.push("LAYOUT_VALUE_MISMATCH_"+f.key);
   }
  }
  return {status:reasons.length?"CONFLICT":
    checked.length===LABELS.length?"MATCH":"PARTIAL",
    checkedFields:checked,reasons,autoApproved:false};
 }

 // Strong, fail-closed extraction for digital PDF slips whose field LABELS
 // and amounts are separate positioned text items. Every extracted amount
 // still requires human comparison with the original displayed document.
 function extract(items){
  function hold(kind,reasons){
   return {
    schema:"furusato-slip-position-review/v1",
    status:"REQUIRES_SOURCE_REVIEW",positionStatus:kind,
    year:null,candidates:{},reasons:reasons,
    eligibleForManualTransfer:false,autoApproved:false,originalCompared:false
   };
  }
  if(!Array.isArray(items)||items.length===0||items.length>4000)
   return hold("UNVERIFIED",["LAYOUT_SOURCE_UNVERIFIED"]);
  var spans=[];
  for(var i=0;i<items.length;i++){
   var item=items[i];
   if(typeof item?.str!=="string"||item.str.length>240||
      !Array.isArray(item.transform)||item.transform.length!==6)
     continue;
   var x=Number(item.transform[4]),y=Number(item.transform[5]);
   if(!Number.isFinite(x)||!Number.isFinite(y))continue;
   spans.push({s:clean(item.str),x:x,y:y,id:i});
  }
  if(!spans.some(v=>/^給与所得(?:の)?源泉徴収票$/.test(v.s)))
   return hold("UNVERIFIED",["LAYOUT_DOCUMENT_TITLE_MISSING"]);
  var years=[];
  for(const v of spans){
   const eras={令和:2018,平成:1988,昭和:1925};
   var m=/^(令和|平成|昭和)(元|[1-9][0-9]?)年分$/.exec(v.s);
   if(m)years.push(eras[m[1]]+(m[2]==="元"?1:Number(m[2])));
   m=/^((?:19|20)[0-9]{2})年分$/.exec(v.s);
   if(m)years.push(Number(m[1]));
   if(!Object.prototype.hasOwnProperty.call(eras,v.s))continue;
   const digit=spans.filter(d=>/^(?:元|[1-9][0-9]?)$/.test(d.s)&&d.x>v.x+4&&
     d.x<v.x+70&&Math.abs(d.y-v.y)<=6);
   for(const d of digit){
    const suffix=spans.filter(e=>e.s==="年分"&&e.x>d.x+1&&
      e.x<d.x+62&&Math.abs(e.y-v.y)<=6);
    for(const e of suffix)years.push(eras[v.s]+(d.s==="元"?1:Number(d.s)));
   }
  }
  // Two even identical fully parsed years may indicate a merged/slipped page.
  if(years.length!==1)
   return hold(years.length>1?"CONFLICT":"UNVERIFIED",
     ["LAYOUT_YEAR_NOT_UNIQUE"]);
  if(![2025,2026].includes(years[0]))return hold("CONFLICT",["LAYOUT_YEAR_UNSUPPORTED"]);
  var candidates={},seenIds=new Set(),reasons=[],missing=[];
  for(const f of LABELS){
   const anchors=spans.filter(v=>f.pattern.test(v.s));
   if(anchors.length>1){
    reasons.push("LAYOUT_DUPLICATE_LABEL_"+f.key);continue;
   }
   if(anchors.length<1){
    missing.push(f.key);continue;
   }
   const label=anchors[0];
   const found=spans.filter(v=>{
     const dx=v.x-label.x,dy=label.y-v.y;
     return number(v.s)!==null&&dx>=-8&&dx<=110&&dy>=-4&&dy<=32;
   });
   if(found.length>1){
    reasons.push("LAYOUT_AMBIGUOUS_AMOUNT_"+f.key);continue;
   }
   if(found.length<1){
    missing.push(f.key);continue;
   }
   if(seenIds.has(found[0].id)){
    reasons.push("LAYOUT_AMOUNT_REUSED_"+f.key);continue;
   }
   seenIds.add(found[0].id);
   candidates[f.key]=number(found[0].s);
  }
  if(reasons.length)
   return hold("CONFLICT",reasons);
  if(missing.length||Object.keys(candidates).length!==LABELS.length)
   return hold("UNVERIFIED",missing.map(k=>"LAYOUT_FIELD_MISSING_"+k));
  return {
   schema:"furusato-slip-position-review/v1",
   status:"REQUIRES_SOURCE_REVIEW",positionStatus:"COMPLETE_CANDIDATES",
   year:years[0],candidates:candidates,reasons:[],
   eligibleForManualTransfer:true,
   autoApproved:false,originalCompared:false
  };
 }

 // A complete text-layer extraction and a complete coordinate extraction
 // must NEVER disagree silently. Only supplies negative evidence. Neither
 // view is an independent reading of the rendered/printed source image.
 function crossCheckExtracted(digital,positioned){
  var unavailable={status:"NOT_COMPARABLE",reasons:[],autoApproved:false};
  if(!digital||!positioned||
     digital.eligibleForManualTransfer!==true||
     positioned.eligibleForManualTransfer!==true)
   return unavailable;
  var reasons=[];
  if(![2025,2026].includes(digital.year)||digital.year!==positioned.year)
   reasons.push("PDF_TEXT_COORDINATE_YEAR_MISMATCH");
  for(const field of LABELS){
   var a=digital.candidates&&digital.candidates[field.key];
   var b=positioned.candidates&&positioned.candidates[field.key];
   if(!Number.isSafeInteger(a)||!Number.isSafeInteger(b)||a!==b)
    reasons.push("PDF_TEXT_COORDINATE_AMOUNT_MISMATCH_"+field.key);
  }
  return {status:reasons.length?"CONFLICT":"MATCH",reasons,
   autoApproved:false};
 }


 // PDF.js may encounter compact files containing a huge text layer.
 // Reject malformed/oversized text BEFORE concatenation or candidate review;
 // nothing from such a file is shown or passed to the tax calculation.
 function boundedTextLayer(items){
  const fail=function(reason){
   return {status:"HOLD",text:"",items:[],reasons:[reason],sourcePersisted:false};
  };
  if(!Array.isArray(items)||items.length>4000)
   return fail("PDF_TEXT_ITEM_COUNT_INVALID");
  // A true scanned PDF has no selectable text. This is not corruption;
  // it must be passed to image rasterization + the full OCR HOLD gates.
  if(items.length===0)return {
   status:"EMPTY",text:"",items:[],reasons:[],sourcePersisted:false
  };
  var count=0,valid=[],chunks=[];
  for(const item of items){
   if(!item||typeof item!=="object")return fail("PDF_TEXT_ITEM_INVALID");
   if(typeof item.str!=="string"){
    // PDF.js may include non-text marked content; never try to parse it.
    if(item.str!==undefined)return fail("PDF_TEXT_ITEM_INVALID");
    continue;
   }
   if(item.str.length>240||!Array.isArray(item.transform)||
      item.transform.length!==6||
      item.transform.some(v=>typeof v!=="number"||!Number.isFinite(v)))
    return fail("PDF_TEXT_ITEM_MALFORMED");
   count+=item.str.length+1;
   if(count>120000)return fail("PDF_TEXT_TOTAL_LIMIT");
   valid.push(item);
   chunks.push(item.str+(item.hasEOL?"\n":" "));
  }
  if(!valid.length)return {
   status:"EMPTY",text:"",items:[],reasons:[],sourcePersisted:false
  };
  return {status:"OK",text:chunks.join(""),items:valid,
   reasons:[],sourcePersisted:false};
 }

 // Recognize only native-text, unrotated A4 landscape with independently
 // anchored left/right withholding forms. Never use a partial split.
 // The per-half text layer retains its original coordinates and order.
 function splitTwoUp(items,view,rotation){
  const single={status:"SINGLE"},hold={status:"HOLD"};
  if(!Array.isArray(view)||view.length!==4||view.some(v=>!Number.isFinite(v))||
     Math.abs(view[2]-view[0]-841.89)>2||Math.abs(view[3]-view[1]-595.28)>2)return single;
  if(!Array.isArray(items)||items.length>4000)return hold;
  const mid=(view[0]+view[2])/2, halves=[[],[]];
  let crossing=false;
  for(const item of items){
   if(typeof item?.str!=="string"||!clean(item.str))continue;
   const t=item.transform;
   if(!Array.isArray(t)||t.length!==6||t.some(v=>!Number.isFinite(v))||
      !Number.isFinite(item.width)||item.width<0)return hold;
   const x=t[4],end=x+item.width;
   if(x<mid&&end>mid+0.5)crossing=true;
   halves[x>=mid?1:0].push(item);
  }
  const lines=part=>{
   const groups=[];
   for(const i of [...part].sort((a,b)=>b.transform[5]-a.transform[5]||a.transform[4]-b.transform[4])){
    const y=i.transform[5];
    let g=groups[groups.length-1];
    if(!g||Math.abs(g.y-y)>3){g={y,items:[]};groups.push(g);}
    g.items.push(i);
   }
   return groups.map(g=>clean(g.items.sort((a,b)=>a.transform[4]-b.transform[4]).map(i=>i.str).join("")));
  };
  const title="給与所得の源泉徴収票";
  const labels=["支払金額","給与所得控除後の金額","所得控除の額の合計額","源泉徴収税額","社会保険料等の金額"];
  const counts=halves.map(part=>{
   const ls=lines(part);
   const n=word=>ls.reduce((sum,line)=>sum+line.split(word).length-1,0);
   return {title:n(title),labels:labels.map(n)};
  });
  const duplicate=counts.reduce((n,c)=>n+c.title,0)>=2||
   labels.every((_,i)=>counts[0].labels[i]+counts[1].labels[i]>=2);
  if(!duplicate)return single;
  if(rotation!==0||crossing||counts.some(c=>c.title!==1||c.labels.some(n=>n!==1)))return hold;
  const parts=halves.map(part=>boundedTextLayer(part));
  if(parts.some(part=>part.status!=="OK"))return hold;
  return {status:"SPLIT",parts};
 }

 return {audit:audit,extract:extract,crossCheckExtracted:crossCheckExtracted,boundedTextLayer:boundedTextLayer,splitTwoUp:splitTwoUp};
}));