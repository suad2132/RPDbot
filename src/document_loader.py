"""Загрузка Markdown-документов базы знаний.

Каждый файл состоит из блока метаданных (front matter между строками ---)
и текста. Файлы с `index: false` и файлы, имя которых начинается с `_`,
в индекс не попадают.
"""
from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class Document:
    path: Path
    meta: dict
    body: str
    name: str = field(init=False)

    def __post_init__(self):
        self.name = self.path.name


def parse_front_matter(text: str) -> tuple[dict, str]:
    """Отделяет блок метаданных от текста. Если блока нет, метаданные пустые."""
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            meta = yaml.safe_load(text[4:end]) or {}
            return meta, text[end + 5:]
    return {}, text


def load_documents(kb_dir: str | Path) -> list[Document]:
    """Читает все подходящие .md-файлы папки (в алфавитном порядке)."""
    docs = []
    for path in sorted(Path(kb_dir).glob("*.md")):
        if path.name.startswith("_") or path.name.lower() == "readme.md":
            continue
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
        if meta.get("index", True) is False:
            continue
        docs.append(Document(path=path, meta=meta, body=body))
    return docs
