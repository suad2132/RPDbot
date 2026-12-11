"""RAG-конвейер: вопрос → поиск → промпт → LLM (через LiteLLM) → ответ с источниками."""
import re
from dataclasses import dataclass, field

from retriever import Retriever
from vector_store import Hit

NO_INFO_PREFIX = "В руководстве нет информации"
OFF_TOPIC_PREFIX = "Я отвечаю только на вопросы по работе с системой РПД"
NO_INFO_ANSWER = (
    "В руководстве нет информации по этому вопросу. Попробуйте переформулировать вопрос "
    "или обратитесь в службу поддержки: rpd@fa.ru."
)


@dataclass
class Answer:
    text: str
    sources: list[str] = field(default_factory=list)
    hits: list[Hit] = field(default_factory=list)
    used_llm: bool = True

    def render(self) -> str:
        if not self.sources:
            return self.text
        return self.text + "\n\nИсточники:\n" + "\n".join(f"• {s}" for s in self.sources)


GUIDE_LABELS = {"teacher": "Руководство преподавателя", "department": "Руководство кафедры"}


def format_source(meta: dict, with_guide: bool = False) -> str:
    section = re.sub(r"\s*\(часть \d+[^)]*\)", "", meta.get("section", ""))
    a, b = meta.get("page_start"), meta.get("page_end")
    pages = f"стр. {a}" if a == b else f"стр. {a}–{b}"
    label = f"{GUIDE_LABELS.get(meta.get('audience', 'teacher'), '')}: " if with_guide else ""
    return f"{label}{section}, {pages}"


_MARKER = re.compile(r"[ \t]*[«\"]?\[\d{1,2}\][»\"]?")


_FRAG_REF = re.compile(r"[ \t]*\((?:см\.?\s*)?фр(?:агмент\w*|\.)\s*[\d,\s–\-и]+(?:,\s*пункт\s*\d+)?\)", re.IGNORECASE)


_FRAG_REF_PAGE = re.compile(r"\((?:см\.?\s*)?фр(?:агмент\w*|\.)\s*[\d,\s–\-и]+,\s*(?=стр)", re.IGNORECASE)


def strip_markers(text: str) -> str:
    """Убирает метки элементов скриншотов ([1], [2]…) и ссылки «(см. фрагмент 1)»."""
    text = _FRAG_REF_PAGE.sub("(", _MARKER.sub("", text))
    return _FRAG_REF.sub("", text)


def build_user_message(question: str, hits: list[Hit], with_guide: bool = False) -> str:
    blocks = []
    for n, h in enumerate(hits, 1):
        blocks.append(f"[Фрагмент {n}] {format_source(h.meta, with_guide)}\n{strip_markers(h.text)}")
    return (
        "Фрагменты руководства (используйте только их):\n\n"
        + "\n\n---\n\n".join(blocks)
        + f"\n\nВопрос преподавателя: {question}"
    )


class RagPipeline:
    def __init__(self, retriever: Retriever, chat_fn, system_prompt: str, history_turns: int = 3, max_sources: int = 3, source_margin: float = 0.06, audiences: list[str] | None = None):
        self.retriever = retriever
        self.chat_fn = chat_fn
        self.system_prompt = system_prompt
        self.history_turns = history_turns
        self.max_sources = max_sources
        self.source_margin = source_margin
        self.audiences = audiences  # какие документы доступны этой роли (None = все)
        self.history: list[tuple[str, str]] = []

    @property
    def _multi(self) -> bool:
        """Если доступно несколько руководств, в источниках указываем, из какого факт."""
        return bool(self.audiences) and len(self.audiences) > 1

    def for_audiences(self, audiences: list[str]) -> "RagPipeline":
        """Новый диалог с теми же настройками, но для другой роли."""
        return RagPipeline(self.retriever, self.chat_fn, self.system_prompt, self.history_turns,
                           self.max_sources, self.source_margin, audiences)

    def reset(self):
        self.history = []

    def _search_query(self, question: str) -> str:
        # Короткий уточняющий вопрос («а потом?») без контекста плохо ищется:
        # добавляем к нему предыдущий вопрос пользователя.
        if self.history and len(question.split()) < 4:
            return self.history[-1][0] + " " + question
        return question

    def answer(self, question: str) -> Answer:
        hits = self.retriever.retrieve(self._search_query(question), self.audiences)
        if not hits:
            return Answer(NO_INFO_ANSWER, [], [], used_llm=False)
        messages = [{"role": "system", "content": self.system_prompt}]
        for q, a in self.history[-self.history_turns :]:
            messages += [{"role": "user", "content": q}, {"role": "assistant", "content": a}]
        messages.append({"role": "user", "content": build_user_message(question, hits, self._multi)})
        text = strip_markers(self.chat_fn(messages)).strip()
        self.history.append((question, text))
        if text.startswith(NO_INFO_PREFIX) or text.startswith(OFF_TOPIC_PREFIX):
            return Answer(text, [], hits)
        seen, sources = set(), []
        best = max(h.score for h in hits)
        for h in hits:
            if h.score < best - self.source_margin:
                continue  # дальние по смыслу фрагменты в источники не выводим
            s = format_source(h.meta, self._multi)
            if s not in seen:
                seen.add(s)
                sources.append(s)
        return Answer(text, sources[: self.max_sources], hits)
