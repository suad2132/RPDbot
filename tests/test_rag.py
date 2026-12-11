"""Тесты RAG без сети: лексический эмбеддер, хранилище в памяти и «поддельная» LLM.
Они проверяют нашу логику (поиск, промпт, источники, отказ), а не качество настоящей модели."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from chunking import chunk_documents  # noqa: E402
from document_loader import load_documents  # noqa: E402
from embeddings import TfidfEmbedder  # noqa: E402
from indexer import index_knowledge_base  # noqa: E402
from rag_pipeline import NO_INFO_ANSWER, RagPipeline, build_user_message  # noqa: E402
from retriever import Retriever  # noqa: E402
from vector_store import MemoryStore  # noqa: E402

KB = ROOT / "knowledge_base"
PROMPT = (ROOT / "SYSTEM_PROMPT.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def retriever():
    embed = TfidfEmbedder().fit([c.embed_text for c in chunk_documents(load_documents(KB))])
    store = MemoryStore()
    n = index_knowledge_base(KB, store, embed, progress=lambda *_: None)
    assert n == store.count() > 30
    return Retriever(store, embed, top_k=5, min_score=0.15)


def test_search_finds_login_section(retriever):
    hits = retriever.search("Как войти в систему РПД?")
    assert any(h.meta["file"] == "02_system_access.md" for h in hits[:3])


def test_search_finds_hours_error(retriever):
    hits = retriever.search("Почему не сохраняются часы трудоемкости?")
    assert any("Сумма введенных часов" in h.text for h in hits[:3])


def test_pipeline_builds_prompt_and_sources(retriever):
    seen = {}

    def fake_chat(messages):
        seen["messages"] = messages
        return "Нажмите «Войти» (стр. 5)."

    pipe = RagPipeline(retriever, fake_chat, PROMPT)
    ans = pipe.answer("Как войти в систему РПД?")
    msgs = seen["messages"]
    assert msgs[0]["role"] == "system" and "Ваш единственный источник знаний" in msgs[0]["content"]
    assert "[Фрагмент 1]" in msgs[-1]["content"] and "Вопрос преподавателя" in msgs[-1]["content"]
    assert ans.sources and "стр." in ans.sources[0]
    assert "Источники:" in ans.render()


def test_no_hits_does_not_call_llm():
    embed = TfidfEmbedder().fit(["альфа бета"])
    store = MemoryStore()
    store.add(["1"], embed(["альфа бета"]), ["альфа бета"], [{"page_start": 1, "page_end": 1, "section": "s", "file": "f"}])
    called = []
    pipe = RagPipeline(Retriever(store, embed, 3, 0.9), lambda m: called.append(m) or "x", PROMPT)
    ans = pipe.answer("квантовая хромодинамика")
    assert ans.text == NO_INFO_ANSWER and not called and not ans.used_llm


def test_model_no_info_answer_has_no_sources(retriever):
    pipe = RagPipeline(retriever, lambda m: "В руководстве нет информации по этому вопросу.", PROMPT)
    ans = pipe.answer("Как войти в систему РПД?")
    assert ans.sources == []


def test_history_added_for_short_followup(retriever):
    pipe = RagPipeline(retriever, lambda m: "ок", PROMPT)
    pipe.answer("Как отправить РПД на рассмотрение?")
    assert "отправить" in pipe._search_query("а потом?").lower()


def test_user_message_contains_pages(retriever):
    hits = retriever.retrieve("статус Подготовлена")
    assert "стр." in build_user_message("вопрос", hits)


def test_chroma_store_roundtrip(tmp_path):
    pytest.importorskip("chromadb")
    from vector_store import ChromaStore

    embed = TfidfEmbedder().fit(["кошка", "собака"])
    st = ChromaStore(tmp_path, "test_col")
    st.add(["a", "b"], embed(["кошка", "собака"]), ["кошка", "собака"], [{"n": 1}, {"n": 2}])
    assert st.query(embed(["кошка"])[0], 1)[0].id == "a"


def test_strip_markers():
    from rag_pipeline import strip_markers
    assert strip_markers("Нажмите «Войти» [3] и поле «[1]» готово") == "Нажмите «Войти» и поле готово"
    assert strip_markers("список [a] и [123]") == "список [a] и [123]"


def test_strip_fragment_refs():
    from rag_pipeline import strip_markers
    assert strip_markers("Нельзя сохранить (см. фрагменты 1, 3, 4). Дальше (стр. 25)") == "Нельзя сохранить. Дальше (стр. 25)"
    assert strip_markers("Готово (фр. 3, стр. 13‑14)") == "Готово (стр. 13‑14)"


def _role_pipeline(audiences):
    """Мини-база из двух руководств: общий вопрос есть в обоих, второй только у кафедры."""
    from embeddings import TfidfEmbedder
    from rag_pipeline import RagPipeline
    from retriever import Retriever
    from vector_store import MemoryStore

    texts = [
        ("t1", "Преподаватель заполняет компетенции и нажимает кнопку Сохранить", "teacher"),
        ("d1", "Заведующий кафедрой утверждает рабочие программы кафедры и назначает преподавателей", "department"),
    ]
    emb = TfidfEmbedder().fit([t for _, t, _ in texts])
    store = MemoryStore()
    store.add([i for i, _, _ in texts], emb([t for _, t, _ in texts]), [t for _, t, _ in texts],
              [{"audience": a, "section": "Раздел", "page_start": 1, "page_end": 1} for _, _, a in texts])
    seen = {}

    def chat(messages):
        seen["prompt"] = messages[-1]["content"]
        return "ответ"

    r = Retriever(store, emb, top_k=5, min_score=0.0)
    return RagPipeline(r, chat, "sys", audiences=audiences), seen


def test_teacher_never_sees_department_fragments():
    pipe, seen = _role_pipeline(["teacher"])
    ans = pipe.answer("Кто назначает преподавателей и утверждает рабочие программы кафедры?")
    assert all(h.meta["audience"] == "teacher" for h in ans.hits)
    assert "Заведующий кафедрой" not in seen["prompt"]


def test_department_sees_both_and_labels_sources():
    pipe, seen = _role_pipeline(["teacher", "department"])
    ans = pipe.answer("Кто назначает преподавателей и утверждает рабочие программы кафедры?")
    assert {h.meta["audience"] for h in ans.hits} == {"teacher", "department"}
    assert "Руководство кафедры" in seen["prompt"]
    assert any(s.startswith("Руководство кафедры") for s in ans.sources) or ans.sources == []


def test_web_unknown_role_falls_back_to_least_privilege():
    from web_app import ChatService
    pipe, _ = _role_pipeline(["teacher"])
    svc = ChatService(pipe, roles={"teacher": ["teacher"], "department": ["teacher", "department"]})
    assert svc._role("admin") == "teacher"
    assert svc._role(None) == "teacher"
    assert svc._role("department") == "department"


def test_chroma_audience_filter(tmp_path):
    """Фильтр по роли на настоящей ChromaDB: закрытый документ не должен находиться даже как ближайший."""
    pytest.importorskip("chromadb")
    from vector_store import ChromaStore

    embed = TfidfEmbedder().fit(["кошка", "собака"])
    st = ChromaStore(tmp_path, "test_aud")
    st.add(["a", "b"], embed(["кошка", "собака"]), ["кошка", "собака"],
           [{"audience": "department"}, {"audience": "teacher"}])
    q = embed(["кошка"])[0]
    assert st.query(q, 2, ["teacher"])[0].id == "b"
    assert [h.id for h in st.query(q, 2, ["teacher"])] == ["b"]
    assert {h.id for h in st.query(q, 2, ["teacher", "department"])} == {"a", "b"}


def test_real_kb_teacher_role_never_gets_department_chunks():
    """На настоящей базе знаний: вопросы кафедры с ролью «преподаватель» не находят фрагментов кафедры."""
    import json
    from pathlib import Path

    from chunking import chunk_documents
    from document_loader import load_documents
    from embeddings import TfidfEmbedder
    from indexer import index_knowledge_base
    from retriever import Retriever
    from vector_store import MemoryStore

    root = Path(__file__).resolve().parents[1]
    kb = root / "knowledge_base"
    emb = TfidfEmbedder().fit([c.embed_text for c in chunk_documents(load_documents(kb))])
    store = MemoryStore()
    index_knowledge_base(kb, store, emb, progress=lambda *_: None)
    r = Retriever(store, emb, top_k=5, min_score=0.0)
    questions = json.loads((root / "tests" / "eval_questions_department.json").read_text(encoding="utf-8"))
    for q in questions:
        assert all(h.meta["audience"] == "teacher" for h in r.search(q["question"], ["teacher"]))
    # а роли «кафедра» первый результат по вопросу кафедры должен быть из руководства кафедры
    dep_first = sum(r.search(q["question"], ["teacher", "department"])[0].meta["audience"] == "department" for q in questions)
    assert dep_first >= len(questions) * 0.6


def test_kb_fingerprint_changes_with_content(tmp_path):
    sys.path.insert(0, str(ROOT / "scripts"))
    from docker_start import kb_fingerprint

    (tmp_path / "a.md").write_text("один", encoding="utf-8")
    h1 = kb_fingerprint(tmp_path)
    assert h1 == kb_fingerprint(tmp_path)
    (tmp_path / "a.md").write_text("два", encoding="utf-8")
    assert kb_fingerprint(tmp_path) != h1
