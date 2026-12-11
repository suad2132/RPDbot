"""Разбиение документов на фрагменты (chunks).

Принципы:
1. Фрагмент не рвёт один шаг инструкции: нумерованный пункт, жирный абзац-заголовок,
   рисунок вместе с подписью и описанием образуют неделимую группу.
2. Группы склеиваются подряд, пока фрагмент не достигнет MAX_CHARS.
3. Контекст сохраняется двумя способами: в начало текста для эмбеддинга добавляется
   путь «документ → раздел → подраздел», а последняя короткая группа предыдущего
   фрагмента повторяется в следующем (overlap).
4. Для каждого фрагмента запоминаются первая и последняя страница оригинала.
"""
import re
from dataclasses import dataclass, field

from document_loader import Document

TARGET_CHARS = 900     # к этому размеру стремимся при склейке групп
MAX_CHARS = 1400       # жёсткий предел для фрагмента (кроме неделимой группы)
OVERLAP_CHARS = 250    # повторяем в следующем фрагменте группу не длиннее этого

PAGE_RE = re.compile(r"^<!-- page: (\d+) -->$")
COMMENT_RE = re.compile(r"^<!--.*-->$")
HEADING_RE = re.compile(r"^(#{1,3})\s+(.*)$")
STEP_RE = re.compile(r"^\s*\d+\.\s+")
BOLD_LINE_RE = re.compile(r"^\*\*[^*].*\*\*:?$")
IMAGE_RE = re.compile(r"^<!-- image: ")


@dataclass
class Chunk:
    chunk_id: str
    text: str                 # текст, который показывается и отправляется в LLM
    embed_text: str           # текст с контекстом для эмбеддинга
    meta: dict = field(default_factory=dict)


@dataclass
class _Group:
    lines: list
    page_start: int
    page_end: int
    headings: tuple

    @property
    def text(self) -> str:
        return "\n".join(self.lines).strip()


def _groups(doc: Document) -> list[_Group]:
    """Превращает текст документа в неделимые группы абзацев."""
    page = int(str(doc.meta.get("pages", "0")).split("-")[0] or 0)
    headings: list[str] = []
    groups: list[_Group] = []
    cur: _Group | None = None

    def start(line_page):
        nonlocal cur
        cur = _Group([], line_page, line_page, tuple(headings))
        groups.append(cur)

    prev_blank = True
    for raw in doc.body.split("\n"):
        line = raw.rstrip()
        m = PAGE_RE.match(line.strip())
        if m:
            page = int(m.group(1))  # конец уже начатой группы не двигаем: он зависит только от её строк
            continue
        if COMMENT_RE.match(line.strip()) and not IMAGE_RE.match(line.strip()):
            continue  # служебные комментарии (editorial и т.п.)
        if not line.strip():
            prev_blank = True
            if cur:
                cur.lines.append("")
            continue
        h = HEADING_RE.match(line)
        if h:
            level = len(h.group(1))
            headings[:] = headings[: level - 1] + [h.group(2).strip()]
            cur = None  # заголовок не хранится как отдельная группа: он идёт в контекст
            prev_blank = True
            continue
        begins = (
            cur is None
            or IMAGE_RE.match(line.strip())
            or (prev_blank and (STEP_RE.match(line) or BOLD_LINE_RE.match(line.strip())))
        )
        if begins:
            # подпись и описание рисунка присоединяем к самому рисунку
            if not (cur and cur.lines and IMAGE_RE.match(cur.lines[0].strip()) and not IMAGE_RE.match(line.strip())
                    and len(cur.lines) < 8 and re.match(r"^\*?Рисунок|^> \*\*Описание", line.strip())):
                start(page)
        cur.lines.append(line)
        cur.page_end = page
        prev_blank = False
    return [g for g in groups if g.text]


def _clean(text: str) -> str:
    """Убирает служебные комментарии для показа и эмбеддинга."""
    text = re.sub(r"<!--.*?-->", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def chunk_document(doc: Document) -> list[Chunk]:
    chunks: list[Chunk] = []
    buf: list[_Group] = []
    carry: _Group | None = None   # группа для overlap

    def flush():
        nonlocal buf, carry
        if not buf:
            return
        text = _clean("\n\n".join(g.text for g in buf))
        if not text:
            buf = []
            return
        heads = buf[-1].headings if len(set(g.headings for g in buf)) == 1 else buf[0].headings
        idx = len(chunks) + 1
        pages = [g.page_start for g in buf] + [g.page_end for g in buf]
        meta = {
            "document": doc.meta.get("document", doc.name),
            "file": doc.name,
            "section": " → ".join(heads) if heads else doc.meta.get("section", ""),
            "source_section": doc.meta.get("section", ""),
            "page_start": min(pages),
            "page_end": max(pages),
            "topics": ", ".join(doc.meta.get("topics", [])),
            "audience": str(doc.meta.get("audience", "teacher")),  # для кого документ: teacher / department
        }
        context = f"Документ: {meta['document']}\nФайл: {doc.name}\nРаздел: {meta['section']}\nТемы: {meta['topics']}\n\n"
        chunks.append(Chunk(f"{doc.name}#{idx:03d}", text, context + text, meta))
        last = buf[-1]
        carry = last if len(last.text) <= OVERLAP_CHARS else None
        buf = []

    for g in _groups(doc):
        size = sum(len(x.text) for x in buf)
        # заголовок раздела сменился и фрагмент уже достаточно большой — закрываем
        # в сводных файлах (derived) каждый раздел относится к своим страницам, поэтому не склеиваем разделы
        new_topic = bool(doc.meta.get("derived")) and bool(buf) and g.headings != buf[-1].headings
        if buf and (size + len(g.text) > MAX_CHARS or (size >= TARGET_CHARS) or new_topic):
            flush()
            if carry and carry.headings == g.headings:
                buf = [carry]
        buf.append(g)
    flush()
    # крошечный последний фрагмент (например, одна подпись к рисунку) присоединяем к предыдущему:
    # сам по себе он не содержит ответа, но занимал бы место в выдаче поиска
    if (len(chunks) >= 2 and len(chunks[-1].text) < 150 and not doc.meta.get("derived")
            and len(chunks[-2].text) + len(chunks[-1].text) <= MAX_CHARS + 300):
        last, prev = chunks.pop(), chunks[-1]
        prev.text = prev.text + "\n\n" + last.text
        prev.embed_text = prev.embed_text + "\n\n" + last.text
        prev.meta["page_end"] = max(prev.meta["page_end"], last.meta["page_end"])
    return chunks


def chunk_documents(docs: list[Document]) -> list[Chunk]:
    out: list[Chunk] = []
    for d in docs:
        out.extend(chunk_document(d))
    return out
