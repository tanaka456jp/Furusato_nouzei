import sys, importlib.util, tempfile, hashlib
from pathlib import Path
import fitz,pypdfium2
base=Path(sys.argv[1]);new=Path(sys.argv[2])
sys.path.insert(0,str(base))
from withholding_reader import pdf_words
def load(path,alias):
 spec=importlib.util.spec_from_file_location(alias,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
old=load(base/"recipient_name.py","old_name")
new=load(new/"recipient_name.py","new_name")
counts={'valid':0,'old_ambiguous':0,'new_held':0,'residual_fused':0,'unchanged_bytes':0}
with tempfile.TemporaryDirectory() as temp:
 for i,(x2,expect) in enumerate([(130,'valid'),(140,'valid'),(155,'valid'),(220,'valid'),(305,'cross'),(310,'cross'),(315,'cross'),(319,'cross'),(103,'fused'),(106,'fused'),(110,'fused'),(112,'fused')]):
  doc=fitz.open();p=doc.new_page(width=595,height=842)
  for x,y,t,font in [(282,114,"支払を受ける者","japan"),(47,160,"氏名","japan"),(77,160,"E03","helv"),(100,160,"山田","japan"),(x2,160,"太郎","japan"),(334,160,"代表取締役","japan")]:
   p.insert_text((x,y),t,fontname=font,fontsize=8)
  fp=Path(temp)/f"synthetic-{i}.pdf";doc.save(fp);doc.close();before=hashlib.sha256(fp.read_bytes()).digest()
  pdf=pypdfium2.PdfDocument(fp);page=pdf[0];txt=page.get_textpage()
  words=pdf_words(txt,page.get_height());txt.close();page.close();pdf.close()
  o=old.from_e03(words);n=new.from_e03(words)
  assert hashlib.sha256(fp.read_bytes()).digest()==before;counts['unchanged_bytes']+=1
  if expect=='valid':assert o is not None and n==o;counts['valid']+=1
  elif expect=='cross':
   assert o is not None and n is None,(x2,words)
   counts['old_ambiguous']+=1;counts['new_held']+=1
  else:
   # PDFium can merge two overprinted sources into one word; this remains outside the word-box guard.
   if o is not None and n==o:counts['residual_fused']+=1
print(counts)
