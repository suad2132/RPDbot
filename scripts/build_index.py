"""Индексация базы знаний в ChromaDB. Запуск из корня проекта: python scripts/build_index.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from config import load_config  # noqa: E402
from embeddings import embed_texts  # noqa: E402
from indexer import index_knowledge_base  # noqa: E402
from vector_store import ChromaStore  # noqa: E402


def main():
    cfg = load_config()
    print("Индексация папки:", cfg["knowledge_base_dir"])
    store = ChromaStore(cfg["vector_db_dir"], cfg["collection"])
    n = index_knowledge_base(cfg["knowledge_base_dir"], store, embed_texts)
    print(f"Готово: {n} фрагментов, в базе {store.count()}.")


if __name__ == "__main__":
    main()
