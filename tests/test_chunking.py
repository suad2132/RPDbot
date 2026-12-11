import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from chunking import MAX_CHARS, chunk_documents  # noqa: E402
from document_loader import load_documents  # noqa: E402

KB = ROOT / "knowledge_base"


def test_loader_skips_service_files():
    names = [d.name for d in load_documents(KB)]
    assert "00_title_and_toc.md" not in names
    assert "_conversion_notes.md" not in names
    assert "05_approval_process.md" in names


def test_every_chunk_has_metadata():
    for c in chunk_documents(load_documents(KB)):
        assert c.meta["page_start"] >= 2 and c.meta["page_end"] >= c.meta["page_start"]
        assert c.meta["section"] and c.meta["document"]


def test_chunks_are_not_huge():
    sizes = [len(c.text) for c in chunk_documents(load_documents(KB))]
    assert max(sizes) < MAX_CHARS * 2.5


def test_key_phrases_are_kept_whole():
    text = "\n".join(c.text for c in chunk_documents(load_documents(KB)))
    for phrase in ["Пожалуйста, заполните все обязательные поля!", "Подготовлена", "rpd@fa.ru"]:
        assert phrase in text


def test_error_message_and_fix_in_same_chunk():
    chunks = chunk_documents(load_documents(KB))
    hit = [c for c in chunks if "Пожалуйста, заполните все обязательные поля!" in c.text and "Знать" not in c.text[:0]]
    assert any("переключиться" in c.text for c in hit)
