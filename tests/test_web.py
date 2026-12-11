import http.client
import json
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from embeddings import TfidfEmbedder  # noqa: E402
from chunking import chunk_documents  # noqa: E402
from document_loader import load_documents  # noqa: E402
from indexer import index_knowledge_base  # noqa: E402
from rag_pipeline import RagPipeline  # noqa: E402
from retriever import Retriever  # noqa: E402
from vector_store import MemoryStore  # noqa: E402
from web_app import ChatService, make_handler  # noqa: E402


def _server():
    kb = ROOT / "knowledge_base"
    embed = TfidfEmbedder().fit([c.embed_text for c in chunk_documents(load_documents(kb))])
    store = MemoryStore()
    index_knowledge_base(kb, store, embed, progress=lambda *_: None)
    base = RagPipeline(Retriever(store, embed, 5, 0.1), lambda m: "1. Откройте «Мои РПД» (стр. 8).", "prompt")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(ChatService(base)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _post(port, path, obj):
    c = http.client.HTTPConnection("127.0.0.1", port)
    c.request("POST", path, json.dumps(obj), {"Content-Type": "application/json"})
    r = c.getresponse()
    return r.status, json.loads(r.read())


def test_web_flow():
    srv = _server()
    port = srv.server_address[1]
    try:
        c = http.client.HTTPConnection("127.0.0.1", port)
        c.request("GET", "/")
        r = c.getresponse()
        assert r.status == 200 and "Помощник по системе РПД" in r.read().decode("utf-8")
        st, j = _post(port, "/api/chat", {"session": "s1", "question": "Как открыть раздел Мои РПД?"})
        assert st == 200 and "Мои РПД" in j["text"] and j["sources"]
        assert _post(port, "/api/chat", {"session": "s1", "question": "  "})[0] == 400
        assert _post(port, "/api/chat", {"session": "s1", "question": "x" * 5000})[0] == 400
        assert _post(port, "/api/reset", {"session": "s1"})[0] == 200
    finally:
        srv.shutdown()
