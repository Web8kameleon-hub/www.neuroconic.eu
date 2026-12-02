from concurrent.futures import ThreadPoolExecutor

from neurosonic_dna import NeurosonicDNA
from neurosonic_evolution import NeurosonicEvolutionEngine
from neurosonic_genome import NeurosonicGenome
from neurosonic_lightning_bridge import NeurosonicLightningBridge


def test_proposal_is_visible_to_both_replicas_and_survives_restart(tmp_path):
    path = str(tmp_path / "runtime.sqlite3")
    dna, genome = NeurosonicDNA(), NeurosonicGenome()
    blue = NeurosonicEvolutionEngine(dna, genome, state_db=path)
    green = NeurosonicEvolutionEngine(dna, genome, state_db=path)

    with ThreadPoolExecutor() as pool:
        first = pool.submit(blue.propose_new_rule, "First proposal")
        second = pool.submit(green.propose_new_rule, "Second proposal")
        assert {first.result()["id"], second.result()["id"]} == {"PROP-0001", "PROP-0002"}

    restarted = NeurosonicEvolutionEngine(dna, genome, state_db=path)
    snapshot = restarted.get_proposals_snapshot()
    assert {row["description"] for row in snapshot["proposals"]} == {
        "First proposal", "Second proposal"
    }
    assert snapshot["stats"]["total_proposals"] == snapshot["stats"]["pending_proposals"] == 2


def test_print_and_pipeline_counts_are_shared_between_replicas(monkeypatch, tmp_path):
    monkeypatch.setattr(NeurosonicLightningBridge, "_check_health", lambda self: True)
    path = str(tmp_path / "runtime.sqlite3")
    blue = NeurosonicLightningBridge(state_db=path)
    green = NeurosonicLightningBridge(state_db=path)
    monkeypatch.setattr(blue, "_request", lambda *args: {"status": "completed", "output": "result"})
    monkeypatch.setattr(green, "_request", lambda *args: {"status": "error"})

    assert blue.print_result("input").status == "completed"
    assert blue.execute_pipeline("input")["status"] == "completed"
    assert green.print_result("input").error == "Lightning operation failed"

    for replica in (blue, green, NeurosonicLightningBridge(state_db=path)):
        stats = replica.get_statistics()
        assert stats["scope"] == "deployment"
        assert stats["total_prints"] == 2
        assert stats["total_pipelines"] == 1
        assert stats["errors"] == 1
