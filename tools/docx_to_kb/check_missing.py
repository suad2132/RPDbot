import re,sys
def norm(s): return re.sub(r"[^0-9a-zа-яё]","",s.lower())
xml=open('src_docx/x/word/document.xml',encoding='utf8').read()
md=norm(open('src_docx/pandoc.md',encoding='utf8').read())
paras=re.findall(r'<w:p[ >].*?</w:p>',xml,flags=re.S)
seen=set();miss=[]
for p in paras:
    t=''.join(re.findall(r'<w:t(?: [^>]*)?>([^<]*)</w:t>',p))
    n=norm(t)
    if len(n)<3 or n in seen: continue
    seen.add(n)
    if n not in md: miss.append(t)
print(len(paras),len(miss))
for m in miss: print('-',m[:200])
