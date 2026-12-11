"""Единая точка работы с языковыми моделями через LiteLLM.

Остальной код вызывает только chat() и embed(), поэтому смена модели
делается в config/litellm_config.yaml без правки логики приложения.
"""
import os
from pathlib import Path

import re
import time

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "litellm_config.yaml"

CHAT_MODEL = os.getenv("CHAT_MODEL_NAME", "chat-model")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL_NAME", "embedding-model")

_router = None
last_model = ""  # какая модель ответила в последний раз (для режима --debug)


def get_router():
    global _router
    if _router is None:
        # тяжёлые библиотеки подключаем только при первом обращении к модели
        from dotenv import load_dotenv
        from litellm import Router

        load_dotenv(ROOT / ".env")
        cfg = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
        _router = Router(model_list=cfg["model_list"], **cfg.get("router_settings", {}))
    return _router


def chat(messages: list[dict], **kwargs) -> str:
    """Отправляет сообщения чат-модели и возвращает текст ответа."""
    global last_model
    resp = None
    for attempt in range(8):
        try:
            resp = get_router().completion(model=CHAT_MODEL, messages=messages, **kwargs)
            break
        except Exception as e:  # лимит запросов бесплатного тарифа: ждём и повторяем
            msg = str(e)
            if "rate_limit" not in msg and "429" not in msg and "RateLimit" not in msg:
                raise
            if attempt == 7:
                raise
            m = re.search(r"try again in ([\d.]+)(ms|s|m)", msg)
            wait = 20.0
            if m:
                wait = float(m.group(1)) * {"ms": 0.001, "s": 1, "m": 60}[m.group(2)] + 2
            print(f"[лимит запросов модели, жду {wait:.0f} с и повторяю]", flush=True)
            time.sleep(min(wait, 90))
    last_model = getattr(resp, "model", "") or ""
    return resp.choices[0].message.content


def embed(texts: list[str]) -> list[list[float]]:
    """Возвращает векторы для списка текстов."""
    resp = get_router().embedding(model=EMBEDDING_MODEL, input=texts)
    return [item["embedding"] for item in resp.data]
