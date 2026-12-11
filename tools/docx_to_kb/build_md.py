"""Шаг 1: очистка pandoc-Markdown и привязка каждой строки к странице PDF.
Запуск: python3 -I build_md.py <pandoc.md> <src.pdf> <out_clean.md>
"""
import re
import subprocess
import sys

pandoc_md, pdf, out = sys.argv[1:4]

# ---------- 1. тексты страниц PDF ----------
def norm(s):
    return re.sub(r"[^0-9a-zа-яё]", "", s.lower())

n_pages = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout).group(1))
pages = []
for p in range(1, n_pages + 1):
    t = subprocess.run(["pdftotext", "-f", str(p), "-l", str(p), pdf, "-"], capture_output=True, text=True).stdout
    pages.append(norm(t))

# ---------- 2. очистка Markdown ----------
src = open(pandoc_md, encoding="utf8").read()
lines = src.split("\n")
clean = []
for ln in lines:
    raw = ln
    # изображения -> служебный комментарий
    m = re.search(r'<img src="media/media/(image\d+\.png)"', ln)
    if m:
        imgs = re.findall(r'<img src="media/media/(image\d+\.png)"', ln)
        clean.append("<!-- image: " + ", ".join(imgs) + " -->")
        rest = re.sub(r'<img[^>]*/>\s*', "", ln).strip()
        if rest:
            clean.append(rest)
        continue
    # цитаты pandoc
    ln = re.sub(r"^(\s*>\s?)+", "", ln)
    ln = ln.replace("<u>", "").replace("</u>", "")
    # внутренние якоря -> просто текст
    ln = re.sub(r"\[([^\]]+)\]\(#[^)]+\)", r"\1", ln)
    ln = ln.replace("\\[", "[").replace("\\]", "]")
    ln = ln.replace(" ", " ").rstrip()
    if re.fullmatch(r"\*\*\s*\*\*", ln.strip()) or ln.strip() in ("**", "<!-- -->"):
        continue
    clean.append(ln)

# схлопнуть пустые строки
res, prev_blank = [], False
for ln in clean:
    blank = not ln.strip()
    if blank and prev_blank:
        continue
    res.append(ln)
    prev_blank = blank

# ---------- 3. страницы ----------
cur = 3  # первая содержательная страница после оглавления (проверено по PDF)
out_lines = []
last_marker = None
started = False
for ln in res:
    txt = re.sub(r"<!--.*?-->", "", ln)
    key = norm(re.sub(r"\*|_|\[|\]\([^)]*\)", "", txt))[:28]
    page_for_line = None
    if ln.startswith("# **ОБЩЕЕ"):
        started = True
    if not started:
        out_lines.append((None, ln))
        continue
    if len(key) >= (8 if ln.startswith('#') else 12):
        for p in range(cur, min(cur + 4, n_pages) + 1):  # ищем вперёд максимум на 3 страницы
            if key in pages[p - 1]:
                page_for_line = p
                break
    if page_for_line is not None:
        cur = page_for_line
    out_lines.append((cur if page_for_line is not None else None, ln))

with open(out, "w", encoding="utf8") as f:
    for p, ln in out_lines:
        f.write(f"{p if p else ''}\t{ln}\n")
print("lines", len(out_lines), "pages", n_pages)
