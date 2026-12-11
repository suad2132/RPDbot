"""Веб-интерфейс чат-бота (только стандартная библиотека Python).

Запуск из корня проекта:  python src/web_app.py
Опции: --offline (лексический поиск без ChromaDB), --debug (показывать модель и оценки), --port 8000,
--host 127.0.0.1 (по умолчанию только этот компьютер; 0.0.0.0 нужен только внутри Docker), --no-browser.
"""
import json
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rag_pipeline import RagPipeline  # noqa: E402

WEB_DIR = Path(__file__).resolve().parent / "web"
MAX_QUESTION = 2000
MAX_SESSIONS = 200


class ChatService:
    """Хранит отдельный диалог для каждой вкладки браузера."""

    def __init__(self, base: RagPipeline, debug: bool = False, roles: dict | None = None, default_role: str = "teacher"):
        self.base = base
        self.debug = debug
        # роль → список доступных аудиторий; если не задано, доступно только то, что у base
        self.roles = roles or {default_role: base.audiences}
        self.default_role = default_role if default_role in self.roles else next(iter(self.roles))
        self.sessions: dict[tuple[str, str], RagPipeline] = {}
        self.lock = threading.Lock()

    def _role(self, role: str | None) -> str:
        # неизвестная роль → роль по умолчанию (наименьшие права), а не ошибка и не «все права»
        return role if role in self.roles else self.default_role

    def _pipeline(self, sid: str, role: str) -> RagPipeline:
        key = (sid, role)
        if key not in self.sessions:
            if len(self.sessions) >= MAX_SESSIONS:
                self.sessions.pop(next(iter(self.sessions)))
            self.sessions[key] = self.base.for_audiences(self.roles[role])
        return self.sessions[key]

    def chat(self, sid: str, question: str, role: str | None = None) -> dict:
        role = self._role(role)
        with self.lock:  # запросы к модели выполняем по одному
            ans = self._pipeline(sid, role).answer(question)
        out = {"text": ans.text, "sources": ans.sources}
        if self.debug:
            try:
                import llm

                model = llm.last_model if ans.used_llm else "LLM не вызывалась"
            except Exception:  # noqa: BLE001
                model = "?"
            out["debug"] = f"модель: {model}; оценки: {[round(h.score, 2) for h in ans.hits]}"
        return out

    def reset(self, sid: str):
        for key in [k for k in self.sessions if k[0] == sid]:
            self.sessions.pop(key, None)


def make_handler(service: ChatService):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # без шума в консоли
            pass

        def _send(self, code: int, body: bytes, ctype: str):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj: dict):
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self._send(200, (WEB_DIR / "index.html").read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/health":
                self._json(200, {"ok": True})
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self):
            try:
                n = int(self.headers.get("Content-Length", 0))
                data = json.loads(self.rfile.read(n) or b"{}")
            except (ValueError, json.JSONDecodeError):
                return self._json(400, {"error": "Некорректный запрос"})
            sid = str(data.get("session", "default"))[:64]
            if self.path == "/api/reset":
                service.reset(sid)
                return self._json(200, {"ok": True})
            if self.path == "/api/chat":
                q = str(data.get("question", "")).strip()
                if not q:
                    return self._json(400, {"error": "Пустой вопрос"})
                if len(q) > MAX_QUESTION:
                    return self._json(400, {"error": f"Вопрос длиннее {MAX_QUESTION} символов"})
                try:
                    return self._json(200, service.chat(sid, q, data.get("role")))
                except Exception as e:  # noqa: BLE001
                    msg = f"Ошибка при обращении к модели: {type(e).__name__}. Проверьте: python scripts/check_llm.py"
                    return self._json(500, {"error": msg})
            self._json(404, {"error": "not found"})

    return Handler


def main():
    from chatbot import build_pipeline

    argv = sys.argv
    port = int(argv[argv.index("--port") + 1]) if "--port" in argv else 8000
    host = argv[argv.index("--host") + 1] if "--host" in argv else "127.0.0.1"
    base = build_pipeline(offline="--offline" in argv)
    from config import load_config

    cfg = load_config()
    service = ChatService(base, debug="--debug" in argv, roles=cfg.get("roles"), default_role=cfg.get("default_role", "teacher"))
    server = ThreadingHTTPServer((host, port), make_handler(service))
    url = f"http://127.0.0.1:{port}/"
    print(f"Чат-бот запущен: {url}\nЧтобы остановить, нажмите Ctrl+C в этом окне.")
    if "--no-browser" not in argv:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nОстановлено.")


if __name__ == "__main__":
    main()
