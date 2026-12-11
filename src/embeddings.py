"""Получение эмбеддингов.

embed_texts() — основной путь: модель эмбеддингов через LiteLLM (по умолчанию bge-m3 в Ollama).
TfidfEmbedder — простой лексический вариант БЕЗ нейросети: нужен для тестов и для запуска
без Ollama. Он ищет по совпадению слов, а не по смыслу, поэтому качество заметно ниже.
"""
import math
import re
import zlib


def embed_texts(texts: list[str], batch_size: int = 16) -> list[list[float]]:
    import llm

    out = []
    for i in range(0, len(texts), batch_size):
        out.extend(llm.embed(texts[i : i + batch_size]))
    return out


_WORD = re.compile(r"[а-яёa-z0-9@.]+")


def _tokens(text: str) -> list[str]:
    words = [w.strip(".") for w in _WORD.findall(text.lower().replace("ё", "е"))]
    return [w[:5] for w in words if len(w) >= 3 or w.isdigit()]


class TfidfEmbedder:
    def __init__(self, dim: int = 4096):
        self.dim = dim
        self.idf: dict[str, float] = {}
        self.default_idf = 1.0

    def fit(self, texts: list[str]):
        df: dict[str, int] = {}
        for t in texts:
            for w in set(_tokens(t)):
                df[w] = df.get(w, 0) + 1
        n = len(texts)
        self.idf = {w: math.log(1 + n / c) for w, c in df.items()}
        self.default_idf = math.log(1 + n)
        return self

    def __call__(self, texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            v = [0.0] * self.dim
            counts: dict[str, int] = {}
            for w in _tokens(t):
                counts[w] = counts.get(w, 0) + 1
            for w, c in counts.items():
                v[zlib.crc32(w.encode()) % self.dim] += (1 + math.log(c)) * self.idf.get(w, self.default_idf)
            n = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / n for x in v])
        return out
