"""Индексация: Markdown-документы → фрагменты → эмбеддинги → векторное хранилище."""
from chunking import chunk_documents
from document_loader import load_documents


def index_knowledge_base(kb_dir, store, embed_fn, batch_size: int = 16, progress=print) -> int:
    """Полностью перестраивает индекс. Возвращает число фрагментов.

    Чтобы добавить новый документ, положите .md-файл (с блоком метаданных в начале)
    в папку knowledge_base и запустите индексацию заново.
    """
    chunks = chunk_documents(load_documents(kb_dir))
    store.reset()
    for i in range(0, len(chunks), batch_size):
        part = chunks[i : i + batch_size]
        store.add(
            ids=[c.chunk_id for c in part],
            embeddings=embed_fn([c.embed_text for c in part]),
            documents=[c.text for c in part],
            metadatas=[c.meta for c in part],
        )
        progress(f"  проиндексировано {min(i + batch_size, len(chunks))} из {len(chunks)}")
    return len(chunks)
