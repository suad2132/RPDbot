"""Проверка подключения: тестовый запрос к чат-модели и к модели эмбеддингов.

Запуск из корня проекта:  python scripts/check_llm.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import llm  # noqa: E402


def main() -> int:
    ok = True
    print("1) Чат-модель...")
    try:
        answer = llm.chat([{"role": "user", "content": "Ответь одним словом: «работает»."}])
        print("   Ответ модели:", answer.strip())
    except Exception as e:  # noqa: BLE001
        ok = False
        print("   ОШИБКА:", type(e).__name__, str(e)[:400])

    print("2) Модель эмбеддингов...")
    try:
        vec = llm.embed(["Как войти в систему РПД?"])[0]
        print("   Получен вектор длиной", len(vec))
    except Exception as e:  # noqa: BLE001
        ok = False
        print("   ОШИБКА:", type(e).__name__, str(e)[:400])

    print("Итог:", "всё работает" if ok else "есть ошибки, см. выше")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
