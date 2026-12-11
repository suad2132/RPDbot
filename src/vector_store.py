"""Векторные хранилища с одинаковым интерфейсом.

ChromaStore — основное хранилище (на диске). MemoryStore — простое хранилище
в памяти для тестов и запуска без ChromaDB. Чтобы перейти на другую базу
(Qdrant, pgvector), достаточно написать класс с теми же методами.
"""
import math
from dataclasses import dataclass


@dataclass
class Hit:
    id: str
    text: str
    meta: dict
    score: float  # сходство: чем больше, тем ближе (косинусное, максимум 1)


class MemoryStore:
    def __init__(self):
        self._items = []

    def reset(self):
        self._items = []

    def count(self) -> int:
        return len(self._items)

    def add(self, ids, embeddings, documents, metadatas):
        for i, e, d, m in zip(ids, embeddings, documents, metadatas):
            self._items.append((i, _unit(e), d, m))

    def query(self, embedding, k: int, audiences: list[str] | None = None) -> list[Hit]:
        q = _unit(embedding)
        scored = [
            Hit(i, d, m, sum(a * b for a, b in zip(q, e)))
            for i, e, d, m in self._items
            if audiences is None or m.get("audience", "teacher") in audiences
        ]
        return sorted(scored, key=lambda h: -h.score)[:k]


class ChromaStore:
    def __init__(self, path, collection: str = "rpd_kb"):
        import chromadb  # импорт здесь, чтобы проект работал и без chromadb (MemoryStore)

        self._client = chromadb.PersistentClient(path=str(path))
        self._name = collection
        self._col = self._get()

    def _get(self):
        return self._client.get_or_create_collection(self._name, metadata={"hnsw:space": "cosine"})

    def reset(self):
        try:
            self._client.delete_collection(self._name)
        except Exception:  # коллекции может ещё не быть
            pass
        self._col = self._get()

    def count(self) -> int:
        return self._col.count()

    def add(self, ids, embeddings, documents, metadatas):
        self._col.add(ids=list(ids), embeddings=list(embeddings), documents=list(documents), metadatas=list(metadatas))

    def query(self, embedding, k: int, audiences: list[str] | None = None) -> list[Hit]:
        # фильтр по аудитории выполняется внутри базы: недоступные роли фрагменты
        # вообще не попадают ни в поиск, ни в модель
        where = {"audience": {"$in": list(audiences)}} if audiences is not None else None
        r = self._col.query(query_embeddings=[embedding], n_results=max(1, min(k, self.count() or 1)), where=where)
        return [
            Hit(i, d, m, 1.0 - dist)
            for i, d, m, dist in zip(r["ids"][0], r["documents"][0], r["metadatas"][0], r["distances"][0])
        ]


def _unit(v):
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]
