"""Консольный чат-бот. Запуск из корня проекта: python src/chatbot.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import load_config  # noqa: E402
from rag_pipeline import RagPipeline  # noqa: E402
from retriever import Retriever  # noqa: E402

HELLO = "Здравствуйте! Я помощник по работе с системой РПД. Задайте вопрос (команды: /сброс — очистить диалог, /выход)."


def build_pipeline(offline: bool = False) -> RagPipeline:
    cfg = load_config()
    if offline:
        from chunking import chunk_documents
        from document_loader import load_documents
        from embeddings import TfidfEmbedder
        from indexer import index_knowledge_base
        from vector_store import MemoryStore

        embed_fn = TfidfEmbedder().fit([c.embed_text for c in chunk_documents(load_documents(cfg["knowledge_base_dir"]))])
        store = MemoryStore()
        index_knowledge_base(cfg["knowledge_base_dir"], store, embed_fn, progress=lambda *_: None)
    else:
        from embeddings import embed_texts
        from vector_store import ChromaStore

        embed_fn = embed_texts
        store = ChromaStore(cfg["vector_db_dir"], cfg["collection"])
        if store.count() == 0:
            raise SystemExit("Индекс пуст. Сначала выполните: python scripts/build_index.py")
    import llm

    # лексический режим даёт значения сходства ~0.1-0.3, поэтому порог для него ниже
    min_score = 0.1 if offline else cfg["retrieval"]["min_score"]
    retriever = Retriever(store, embed_fn, cfg["retrieval"]["top_k"], min_score)
    prompt = Path(cfg["system_prompt_file"]).read_text(encoding="utf-8")
    role = cfg.get("default_role", "teacher")
    return RagPipeline(retriever, llm.chat, prompt, cfg["chat"]["history_turns"],
                       audiences=cfg.get("roles", {}).get(role))


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")
    pipeline = build_pipeline(offline="--offline" in sys.argv)
    if "--role" in sys.argv:
        role = sys.argv[sys.argv.index("--role") + 1]
        roles = load_config().get("roles", {})
        if role not in roles:
            raise SystemExit(f"Неизвестная роль {role!r}. Доступны: {', '.join(roles)}")
        pipeline = pipeline.for_audiences(roles[role])
        print(f"[роль: {role}]")
    print(HELLO)
    while True:
        try:
            q = input("\nВы: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not q:
            continue
        if q.lower() in ("/выход", "/exit", "exit", "quit"):
            break
        if q.lower() in ("/сброс", "/reset"):
            pipeline.reset()
            print("Диалог очищен.")
            continue
        try:
            ans = pipeline.answer(q)
            print("\nБот:", ans.render())
            if "--debug" in sys.argv:
                import llm

                print(f"\n[debug] модель: {llm.last_model or 'LLM не вызывалась'}; "
                      f"оценки фрагментов: {[round(h.score, 2) for h in ans.hits]}")
        except Exception as e:  # noqa: BLE001
            print(f"\nОшибка при обращении к модели: {type(e).__name__}: {str(e)[:300]}")
            print("Проверьте: python scripts/check_llm.py")


if __name__ == "__main__":
    main()
