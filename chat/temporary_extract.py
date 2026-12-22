import sys,io,zipfile
data=io.BytesIO(sys.stdin.buffer.read(8388609))
ext=sys.argv[1]
def lines():
 if ext=='.pdf':
  from pypdf import PdfReader
  for i,page in enumerate(PdfReader(data).pages):
   text=page.extract_text()
   if text.strip():yield f"Page {i+1}\n{text}"
 else:
  with zipfile.ZipFile(data) as z:
   if sum(f.file_size for f in z.infolist())>64000000:raise ValueError()
  data.seek(0)
  if ext=='.xlsx':
   import openpyxl
   for sheet in openpyxl.load_workbook(data,read_only=True,data_only=True):
    yield sheet.title
    for row in sheet.values:yield '\t'.join('' if c is None else str(c) for c in row)
  else:
   import re
   from defusedxml.ElementTree import fromstring
   with zipfile.ZipFile(data) as z:
    for name in sorted(z.namelist(),key=lambda n:int(re.search(r'(\d+)\.xml$',n)[1]) if re.search(r'(\d+)\.xml$',n) else 0):
     if name in ('word/document.xml','content.xml') or re.fullmatch(r'ppt/slides/slide\d+\.xml',name):
      for p in fromstring(z.read(name)).iter():
       if p.tag.endswith('}p'):yield ''.join(p.itertext())
remaining=60000
for line in lines():
 line=line+'\n'
 sys.stdout.buffer.write(line[:remaining].encode())
 remaining-=len(line)
 if remaining<=0:
  sys.stdout.buffer.write(b'\n[Preview truncated]')
  break
