import re,glob,sys,zipfile
# Запуск: python -I verify_kb.py <папка_базы_знаний> <файл.docx>
kb=sys.argv[1]
DOCX=sys.argv[2]
def norm(s): return re.sub(r"[^0-9a-zа-яё]","",s.lower())
txt=""
imgs=set()
for f in sorted(glob.glob(kb+'/*.md')):
    t=open(f,encoding='utf8').read()
    t=re.sub(r'^---\n.*?\n---\n','',t,flags=re.S)       # front matter
    for m in re.findall(r'<!-- image: (.+?) -->',t): imgs.update(x.strip() for x in m.split(','))
    t=re.sub(r'<!--.*?-->','',t)
    t=re.sub(r'^> \*\*Описание рисунка.*$','',t,flags=re.M)  # добавленные описания
    txt+=t+"\n"
N=norm(txt)
z=zipfile.ZipFile(DOCX)
xml=z.read('word/document.xml').decode('utf8')
paras=re.findall(r'<w:p[ >].*?</w:p>',xml,flags=re.S)
seen=set();miss=[];tot=0
for p in paras:
    t=''.join(re.findall(r'<w:t(?: [^>]*)?>([^<]*)</w:t>',p))
    n=norm(t)
    if len(n)<3 or n in seen: continue
    seen.add(n);tot+=1
    if n not in N: miss.append(t)
print('уникальных абзацев DOCX:',tot,' не найдено в KB:',len(miss))
for m in miss: print(' -',m[:160])
src=set(n.split('/')[-1] for n in z.namelist() if n.startswith('word/media/') and n.endswith('.png'))
print('изображений в DOCX (media):',len(src),' упомянуто в KB:',len(imgs&src),' нет:',sorted(src-imgs))
caps=set(re.findall(r'Рисунок (\d+)\.',txt))
print('подписей «Рисунок N.» в KB:',len(caps),'  отсутствуют номера 1..67:',[i for i in range(1,68) if str(i) not in caps])
