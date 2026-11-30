"""Thinking pipeline must never claim verification without real evidence."""
from neurosonic import HVOMemory  # noqa: E402
from neurosonic_thinking import ThinkingPipeline


def test_no_evidence_is_reported_honestly():
    result = ThinkingPipeline().think("what is neurosonic?")
    assert "pajtohen" not in result["output"]
    assert result["output"] == "Nuk u gjet asnje burim apo kujtese per kete pyetje."
    validator = next(s for s in result["steps"] if s["name"] == "Validator")
    assert validator["confidence"] == 0.0


def test_memory_recall_produces_real_evidence():
    mem = HVOMemory()
    mem.store("neurosonic_info", "neurosonic is an evidence-first platform", "long_term")
    result = ThinkingPipeline(mem).think("what is neurosonic?")
    memory_step = next(s for s in result["steps"] if s["name"] == "Memory")
    assert memory_step["confidence"] > 0
    assert "evidence" in result["output"] or "Nuk u gjet" in result["output"]


def test_learning_without_memory_is_not_claimed():
    result = ThinkingPipeline().think("hello there")
    learning = next(s for s in result["steps"] if s["name"] == "Learning")
    assert learning["confidence"] == 0.0
