"""Запуск бота в Docker: дождаться Ollama, при необходимости (пере)построить индекс, запустить сайт.

Индекс строится заново, если база знаний изменилась с прошлого запуска (сравнивается хэш файлов).
"""
import hashlib
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from config import load_config  # noqa: E402


def kb_fingerprint(kb_dir: Path) -> str:
    """Хэш имён и содержимого всех .md в базе знаний: меняется при любой правке."""
    h = hashlib.sha256()
    for f in sorted(Path(kb_dir).glob("*.md")):
        h.update(f.name.encode("utf-8"))
        h.update(f.read_bytes())
    return h.hexdigest()


def wait_for_ollama(embed, attempts: int = 40, delay: float = 3.0) -> None:
    for i in range(1, attempts + 1):
        try:
            embed(["проверка"])
            print("Ollama отвечает.", flush=True)
            return
        except Exception as e:  # noqa: BLE001
            print(f"Жду Ollama ({i}/{attempts}): {str(e)[:100]}", flush=True)
            time.sleep(delay)
    raise SystemExit("Ollama не отвечает. Проверьте, что сервис ollama запущен и модель bge-m3 скачана.")


def main() -> None:
    from embeddings import embed_texts
    from indexer import index_knowledge_base
    from vector_store import ChromaStore

    cfg = load_config()
    kb = Path(cfg["knowledge_base_dir"])
    if not any(p.name.lower() != "readme.md" and not p.name.startswith("_") for p in kb.glob("*.md")):
        raise SystemExit(
            "В папке knowledge_base нет файлов .md. Положите туда руководства (см. knowledge_base/README.md) "
            "и перезапустите: docker compose up"
        )
    wait_for_ollama(embed_texts)
    store = ChromaStore(cfg["vector_db_dir"], cfg["collection"])
    stamp_file = Path(cfg["vector_db_dir"]) / ".kb_hash"
    fp = kb_fingerprint(kb)
    old = stamp_file.read_text(encoding="utf-8").strip() if stamp_file.exists() else ""
    if store.count() == 0 or old != fp:
        print("Индексирую базу знаний…", flush=True)
        n = index_knowledge_base(kb, store, embed_texts)
        stamp_file.write_text(fp, encoding="utf-8")
        print(f"Готово: {n} фрагментов.", flush=True)
    else:
        print(f"Индекс актуален: {store.count()} фрагментов.", flush=True)

    sys.argv = [sys.argv[0], "--host", "0.0.0.0", "--no-browser"]
    from web_app import main as web_main

    web_main()


if __name__ == "__main__":
    main()
