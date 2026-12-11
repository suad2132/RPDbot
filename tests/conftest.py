"""Тесты, которым нужны настоящие руководства, пропускаются, если папка knowledge_base пуста
(в репозитории её нет: это внутренние документы)."""
from pathlib import Path

import pytest

KB = Path(__file__).resolve().parents[1] / "knowledge_base"
NEEDS_KB_FILES = {"test_chunking.py", "test_web.py"}


def _has_guides() -> bool:
    """Есть ли в knowledge_base настоящие руководства (README.md и служебные файлы не считаются)."""
    return any(p.name.lower() != "readme.md" and not p.name.startswith("_") for p in KB.glob("*.md"))


def pytest_collection_modifyitems(config, items):
    if _has_guides():
        return
    skip = pytest.mark.skip(reason="нет файлов в knowledge_base/ (внутренние документы не хранятся в репозитории)")
    for item in items:
        if (Path(str(item.fspath)).name in NEEDS_KB_FILES
                or "retriever" in getattr(item, "fixturenames", ())
                or item.name == "test_real_kb_teacher_role_never_gets_department_chunks"):
            item.add_marker(skip)
