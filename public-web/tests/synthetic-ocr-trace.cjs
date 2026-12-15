"use strict";
// Synthetic-only trace, serializable for Playwright page.evaluate.
function installSyntheticOcrTrace(){
    function dimensions(image){
      if(ArrayBuffer.isView(image)&&image.BYTES_PER_ELEMENT===1){
        const b=new Uint8Array(image.buffer,image.byteOffset,image.byteLength);
        if(b.length>=33&&[137,80,78,71,13,10,26,10,0,0,0,13,73,72,68,82].every((v,i)=>b[i]===v)){
          const view=new DataView(b.buffer,b.byteOffset,b.byteLength),width=view.getUint32(16),height=view.getUint32(20);
          if(width>0&&height>0&&width*height<=10000000)return {width,height,encoding:"PNG"};
        }
        if(b[0]===80&&b[1]===54){
          const m=/^P6\n([1-9][0-9]{0,7}) ([1-9][0-9]{0,7})\n255\n/.exec(new TextDecoder().decode(b.subarray(0,64)));
          if(m){const width=Number(m[1]),height=Number(m[2]);
            if(width*height<=10000000&&b.length===m[0].length+width*height*3)return {width,height,encoding:"PNM"};}
        }
      }else if(Number.isSafeInteger(image?.width)&&Number.isSafeInteger(image?.height)&&image.width>0&&image.height>0){
        return {width:image.width,height:image.height,encoding:"CANVAS"};
      }
      return {width:null,height:null,encoding:"UNKNOWN"};
    }
    window.__syntheticOcrTrace=[];
    const create=Tesseract.createWorker;
    Tesseract.createWorker=async function(...args){
      const worker=await create.apply(this,args);
      let language=args[0];
      const reinitialize=worker.reinitialize?.bind(worker);
      if(reinitialize)worker.reinitialize=async function(next,...rest){
        const result=await reinitialize(next,...rest);
        language=next;
        window.__syntheticOcrTrace.push({kind:"reinitialize",language});
        return result;
      };
      const recognize=worker.recognize.bind(worker);
      const set=worker.setParameters?.bind(worker);
      if(set)worker.setParameters=async function(parameters,...rest){
        window.__syntheticOcrTrace.push({kind:"parameters",parameters:{...parameters}});
        return set(parameters,...rest);
      };
      worker.recognize=async function(image,...rest){
        const size=dimensions(image),activeLanguage=language;
        const pending=recognize(image,...rest);
        // Test-only gate around a REAL English recognition. Do not alter
        // OCR results or the production worker; let cancellation occur
        // while a recognition promise is outstanding.
        if(activeLanguage==="eng"&&window.__pauseSyntheticEnglish){
          window.__pauseSyntheticEnglish=false;
          window.__syntheticEnglishStarted=true;
          pending.catch(()=>{});
          await new Promise(resolve=>{window.__releaseSyntheticEnglish=resolve;});
        }
        const result=await pending;
        const data=result?.data;
        const lines=[];
        for(const block of data?.blocks||[])
          for(const para of block.paragraphs||[])
            for(const line of para.lines||[])
              if(lines.length<100)lines.push({text:String(line.text||"").slice(0,240),bbox:line.bbox});
        window.__syntheticOcrTrace.push({kind:"recognize",...size,language:activeLanguage,
          text:String(data?.text||"").slice(0,3000),confidence:data?.confidence??null,lines});
        return result;
      };
      return worker;
    };
}
module.exports={installSyntheticOcrTrace};
