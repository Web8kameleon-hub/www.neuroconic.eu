from __future__ import annotations

import backend.main as backend_main
from neurosonic_lightning_bridge import ProcessingEngine


def test_echo_normalization_detects_equivalent_text() -> None:
    prompt = "Go   or\nno go"
    response = "  go or no GO  "

    assert backend_main._normalize_for_echo(prompt) == backend_main._normalize_for_echo(response)


def test_runtime_metadata_extracts_real_bridge_fields() -> None:
    provider, model, generated_tokens = backend_main._extract_runtime_metadata(
        {
            "provider": "ollama",
            "model_name": "llama3.1:8b",
            "eval_count": "84",
        }
    )

    assert provider == "ollama"
    assert model == "llama3.1:8b"
    assert generated_tokens == 84


def test_runtime_metadata_rejects_non_numeric_token_values() -> None:
    provider, model, generated_tokens = backend_main._extract_runtime_metadata(
        {"source": "bridge", "model": "local", "tokens": "unknown"}
    )

    assert provider == "bridge"
    assert model == "local"
    assert generated_tokens is None


def test_trace_step_has_required_contract_fields() -> None:
    trace = backend_main._trace_step(
        step="validator",
        component="pipeline.validator",
        entered=True,
        status="ok",
        duration_ms=12.34567,
        input_hash_value="input",
        output_hash_value="output",
        details={"reasoning_validated": True},
    )

    assert trace == {
        "step": "validator",
        "component": "pipeline.validator",
        "entered": True,
        "status": "ok",
        "duration_ms": 12.346,
        "input_hash": "input",
        "output_hash": "output",
        "details": {"reasoning_validated": True},
    }


def test_xcl_engine_generation_params_are_fully_deterministic() -> None:
    params = backend_main._generation_params_for_engine(ProcessingEngine.XCL)

    assert params == {"temperature": 0.0, "top_p": 1.0}


def test_generated_answer_does_not_inherit_lightning_hash_or_source_verification(monkeypatch):
    import asyncio
    import hashlib

    from neurosonic_lightning_bridge import LightningResult
    from neurosonic_llm_bridge import LLMResult

    monkeypatch.setattr(
        backend_main.bridge, "process",
        lambda *args: LightningResult("process-id", "processed", "input", "bridge-hash", 0, "bridge"),
    )
    monkeypatch.setattr(
        backend_main.llm_bridge, "generate",
        lambda *args, **kwargs: LLMResult("Hello!", "ollama", "test-model", 5),
    )

    result = asyncio.run(backend_main.shell_think(backend_main.ShellThinkRequest(prompt="hi")))

    assert result["success"] is True
    assert result["verified"] is False
    assert result["verification"]["source_verified"] is False
    assert result["verification"]["integrity_verified"] is False
    assert result["sources"] == []
    assert result["trace"]["output_hash"] == hashlib.sha256(b"Hello!").hexdigest()
    assert any(step["step"] == "memory" and not step["entered"] for step in result["trace"]["pipeline"])


def test_unaccented_albanian_greeting_uses_local_conversation_route(monkeypatch):
    import asyncio

    def unexpected_call(*args, **kwargs):
        raise AssertionError("A standalone Albanian greeting should not invoke remote processing")

    monkeypatch.setattr(backend_main.bridge, "process", unexpected_call)
    monkeypatch.setattr(backend_main.llm_bridge, "generate", unexpected_call)
    result = asyncio.run(backend_main.shell_think(
        backend_main.ShellThinkRequest(prompt="mirdita neurosonic")
    ))

    assert result["intent"] == {"type": "greeting", "language": "sq"}
    assert result["response"].startswith("Mirëdita! Jam Neurosonic AI.")
    assert result["generation"] == "local_conversation"
    assert result["verified"] is False
    assert [step["step"] for step in result["trace"]["pipeline"]] == [
        "ui_prompt", "scanner", "intent", "planner", "response",
    ]


def test_albanian_request_carries_session_history_and_public_genome_context(monkeypatch):
    import asyncio

    from neurosonic_lightning_bridge import LightningResult
    from neurosonic_llm_bridge import LLMResult

    def capture(prompt, system, **options):
        assert prompt == "Mirdita Neurosonic, çfarë është HVO?"
        assert options["history"] == [
            {"role": "user", "content": "Po kërkoj informacione për memorien."},
            {"role": "assistant", "content": "Cilin modul dëshiron të shqyrtosh?"},
        ]
        assert "latest request is likely Albanian" in system
        assert 'NGI-MEM-0002' in system
        return LLMResult("HVO është një modul memorieje.", "ollama", "test-model", 5)

    monkeypatch.setattr(
        backend_main.bridge, "process",
        lambda *args: LightningResult("process-id", "processed", "input", "bridge-hash", 0, "bridge"),
    )
    monkeypatch.setattr(backend_main.llm_bridge, "generate", capture)

    request = backend_main.ShellThinkRequest(
        prompt="Mirdita Neurosonic, çfarë është HVO?",
        history=[
            {"role": "user", "content": "Po kërkoj informacione për memorien."},
            {"role": "assistant", "content": "Cilin modul dëshiron të shqyrtosh?"},
        ],
    )
    result = asyncio.run(backend_main.shell_think(request))

    assert result["success"] is True
    assert result["intent"] == {"type": "question", "language": "sq"}
    assert result["sources"] == ["/api/genome"]
    assert result["verification"]["source_verified"] is False
    steps = {step["step"]: step for step in result["trace"]["pipeline"]}
    assert steps["memory"]["details"]["messages"] == 2
    assert steps["knowledge"]["details"]["registry_packages"] >= 1


def test_workspace_identity_and_support_are_grounded_in_german(monkeypatch):
    import asyncio

    def unexpected_call(*args, **kwargs):
        raise AssertionError("Product onboarding should use the workspace's own description")

    monkeypatch.setattr(backend_main.bridge, "process", unexpected_call)
    monkeypatch.setattr(backend_main.llm_bridge, "generate", unexpected_call)

    prompts = (
        "guten tag eurosonic",
        "wie kanst du mich unterschtuzen",
        "Unterstützung bei der Nutzung von Eurosonic oder brauchen Sie Informationen darüber",
        "Was ist Neurosonic?",
    )
    for index, prompt in enumerate(prompts):
        result = asyncio.run(backend_main.shell_think(backend_main.ShellThinkRequest(prompt=prompt)))
        assert result["generation"] == "local_conversation"
        assert result["intent"]["language"] == "de"
        assert result["intent"]["type"] == ("greeting" if index == 0 else "product_help")
        assert "Neurosonic" in result["response"]
        assert "Clisonix" in result["response"] or index == 0


def test_product_onboarding_does_not_capture_explicit_external_or_multitopic_questions():
    assert backend_main._shell_product_reply("What is Eurosonic?") is None
    assert backend_main._shell_product_reply("Was ist das Eurosonic-Festival?") is None
    assert backend_main._shell_product_reply("Guten Tag, erkläre HVO.") is None
    assert backend_main._shell_product_reply("Çfarë është Neurosonic?")[1] == "sq"
