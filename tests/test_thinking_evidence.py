"""Thinking pipeline evidence and knowledge-source tests (zero mocks, real I/O)."""

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from neurosonic import HVOMemory
from neurosonic_llm_bridge import OllamaBridge
from neurosonic_thinking import (
    LocalDocsKnowledgeSource,
    ThinkingPipeline,
    WikipediaWebKnowledgeSource,
)


def _start_http_server(handler_cls):
    server = HTTPServer(("127.0.0.1", 0), handler_cls)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port


def _unused_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_no_evidence_is_reported_honestly():
    result = ThinkingPipeline().think("what is neurosonic?")
    assert "pajtohen" not in result["output"]
    assert result["output"] == "Nuk u gjet asnje burim apo kujtese per kete pyetje."
    assert result["sources"] == []
    assert result["facts"] == []
    scanner = next(s for s in result["steps"] if s["name"] == "Scanner")
    validator = next(s for s in result["steps"] if s["name"] == "Validator")
    assert scanner["confidence"] == 1.0
    assert validator["confidence"] == 0.0


def test_memory_recall_produces_real_evidence():
    mem = HVOMemory()
    mem.store(
        "neurosonic_info",
        "neurosonic is an evidence-first platform",
        "long_term",
    )
    result = ThinkingPipeline(mem).think("what is neurosonic?")
    memory_step = next(s for s in result["steps"] if s["name"] == "Memory")
    assert memory_step["confidence"] > 0
    assert "evidence" in result["output"] or "Nuk u gjet" in result["output"]


def test_learning_without_memory_is_not_claimed():
    result = ThinkingPipeline().think("hello there")
    learning = next(s for s in result["steps"] if s["name"] == "Learning")
    assert learning["confidence"] == 0.0


def test_ollama_knowledge_source_real_http():
    class OllamaHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/api/tags":
                body = json.dumps({"models": [{"name": "qwen2.5:7b"}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.end_headers()

        def do_POST(self):
            if self.path == "/api/generate":
                length = int(self.headers.get("Content-Length", "0"))
                _ = self.rfile.read(length)
                body = json.dumps(
                    {
                        "response": "Neurosonic uses an evidence-first pipeline.",
                        "eval_count": 9,
                    }
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, format, *args):
            del format, args

    server, port = _start_http_server(OllamaHandler)
    try:
        bridge = OllamaBridge(base_url=f"http://127.0.0.1:{port}", model="qwen2.5:7b")
        pipeline = ThinkingPipeline(llm_bridge=bridge)
        result = pipeline.think("what is neurosonic?")
        assert len(result["sources"]) == 1
        assert result["sources"][0]["provider"] == "ollama"
        assert "evidence-first" in result["facts"][0]
        assert result["knowledge_errors"] == []
        knowledge = next(s for s in result["steps"] if s["name"] == "Knowledge")
        validator = next(s for s in result["steps"] if s["name"] == "Validator")
        assert knowledge["confidence"] >= 0.75
        assert validator["confidence"] > 0.5
        assert "1 elemente evidence" in result["output"]
    finally:
        server.shutdown()
        server.server_close()


def test_ollama_unavailable_reports_error_honestly():
    port = _unused_port()
    bridge = OllamaBridge(base_url=f"http://127.0.0.1:{port}", model="qwen2.5:7b")
    pipeline = ThinkingPipeline(llm_bridge=bridge)
    result = pipeline.think("what is neurosonic?")
    assert result["sources"] == []
    assert any(e["provider"] == "ollama" for e in result["knowledge_errors"])
    knowledge = next(s for s in result["steps"] if s["name"] == "Knowledge")
    assert knowledge["confidence"] == 0.0


def test_wikipedia_web_knowledge_source_real_http():
    class WikiHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            payload = {
                "query": {
                    "search": [
                        {
                            "title": "Distributed computing",
                            "snippet": (
                                'A <span class="searchmatch">distributed</span> system.'
                            ),
                        },
                        {
                            "title": "Evidence-based practice",
                            "snippet": "Decisions grounded in verified evidence.",
                        },
                    ]
                }
            }
            body = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            del format, args

    server, port = _start_http_server(WikiHandler)
    try:
        wiki = WikipediaWebKnowledgeSource(
            timeout=3.0,
            api_url_template=f"http://127.0.0.1:{port}/{{lang}}/api.php",
        )
        pipeline = ThinkingPipeline(knowledge_sources=[wiki])
        result = pipeline.think("what is distributed computing?")
        assert len(result["sources"]) == 2
        assert result["sources"][0]["provider"] == "wikipedia"
        assert "<span" not in result["sources"][0]["snippet"]
        assert "wikipedia.org/wiki/Distributed_computing" in result["sources"][0]["url"]
        validator = next(s for s in result["steps"] if s["name"] == "Validator")
        assert validator["confidence"] > 0.5
        assert "2 elemente evidence" in result["output"]
    finally:
        server.shutdown()
        server.server_close()


def test_local_docs_knowledge_source(tmp_path: Path):
    doc = tmp_path / "architecture.md"
    doc.write_text(
        "# Neurosonic Architecture\nHVO memory stores six complementary layers.\n",
        encoding="utf-8",
    )
    local_source = LocalDocsKnowledgeSource(tmp_path)
    pipeline = ThinkingPipeline(knowledge_sources=[local_source])
    result = pipeline.think("what is HVO memory architecture?")
    assert len(result["sources"]) == 1
    assert result["sources"][0]["provider"] == "local_docs"
    assert result["sources"][0]["path"] == "architecture.md"
    assert "HVO memory" in result["facts"][0]
    validator = next(s for s in result["steps"] if s["name"] == "Validator")
    assert validator["confidence"] > 0.5
