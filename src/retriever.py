"""Семантический поиск релевантных фрагментов."""
from vector_store import Hit


class Retriever:
    def __init__(self, store, embed_fn, top_k: int = 5, min_score: float = 0.35):
        self.store = store
        self.embed_fn = embed_fn
        self.top_k = top_k
        self.min_score = min_score

    def search(self, question: str, audiences: list[str] | None = None) -> list[Hit]:
        """Все top_k ближайших фрагментов (без отсечения по порогу).

        audiences — для каких аудиторий документы доступны (None = все)."""
        vec = self.embed_fn([question])[0]
        return self.store.query(vec, self.top_k, audiences)

    def retrieve(self, question: str, audiences: list[str] | None = None) -> list[Hit]:
        """Только фрагменты с сходством не ниже порога."""
        return [h for h in self.search(question, audiences) if h.score >= self.min_score]
