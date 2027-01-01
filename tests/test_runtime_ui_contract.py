from __future__ import annotations

import json
from pathlib import Path

import backend.main as backend_main
from neurosonic_gram_adapter import CanonicalGramAdapter


def test_runtime_registry_payload_matches_installed_packages() -> None:
    """The shell registry is derived from the installed Genome, not UI literals."""
    payload = backend_main._genome_runtime_payload()

    assert payload["total"] == len(payload["packages"])
    assert all("category" in package for package in payload["packages"])


def test_dna_shell_uses_the_unified_runtime_contract() -> None:
    """The live shell reads its status and modules from the one runtime endpoint."""
    source = Path("neurosonic_dna_ui.html").read_text(encoding="utf-8")

    assert "apiGet('/api/ui/runtime')" in source
    assert "renderRuntimeCategory" in source
    assert "Quantum Package" not in source
    assert "3,847 nodes" not in source


def test_dna_shell_exposes_truthful_megalayer_runtime() -> None:
    source = Path("neurosonic_dna_ui.html").read_text(encoding="utf-8")

    assert "data-plugin=\"megalayer\"" in source
    assert "renderMegaLayerRuntime" in source
    assert "megalayer: runtime.megalayer" in source
    assert "Declared · not an executed workload count" in source


def test_gram_adapter_reports_missing_configuration_without_fallback() -> None:
    """GRAM stays unavailable until a canonical endpoint is explicitly configured."""
    status = CanonicalGramAdapter(base_url="").status()

    assert status["configured"] is False
    assert status["available"] is False
    assert "not configured" in status["reason"]


def test_gram_adapter_accepts_truthful_runtime_health_states(monkeypatch) -> None:
    adapter = CanonicalGramAdapter(base_url="http://gram:9710")
    monkeypatch.setattr(
        adapter,
        "_request_json",
        lambda path, payload=None: {
            "status": "healthy",
            "service": "clx-gram-server",
        },
    )

    assert adapter.status()["available"] is True


def test_gram_adapter_rejects_degraded_runtime_state(monkeypatch) -> None:
    adapter = CanonicalGramAdapter(base_url="http://gram:9710")
    monkeypatch.setattr(
        adapter,
        "_request_json",
        lambda path, payload=None: {
            "status": "degraded",
            "service": "clx-gram-server",
        },
    )

    assert adapter.status()["available"] is False


def test_compose_wires_canonical_gram_on_internal_network() -> None:
    compose = Path("docker-compose.yml").read_text(encoding="utf-8")
    env_example = Path(".env.example").read_text(encoding="utf-8")

    assert "neurosonic-gram:canonical" in compose
    assert "pull_policy: never" in compose
    assert "NEUROSONIC_GRAM_BASE_URL: ${NEUROSONIC_GRAM_BASE_URL:-http://gram:9710}" in compose
    assert "NEUROSONIC_GRAM_BASE_URL=http://gram:9710" in env_example
    assert "GRAM_GITHUB_OWNER: Web8kameleon-hub" in compose
    assert "GRAM_GITHUB_LEVEL: ${GRAM_GITHUB_LEVEL:-metadata}" in compose
    assert "GRAM_GITHUB_CONTENT_ENABLED=false" in env_example
    assert "GRAM_GITHUB_TOKEN=" in env_example


def test_compose_wires_canonical_megalayer_on_internal_network() -> None:
    compose = Path("docker-compose.yml").read_text(encoding="utf-8")
    env_example = Path(".env.example").read_text(encoding="utf-8")

    assert 'profiles: ["megalayer"]' not in compose
    assert "neurosonic-megalayer:canonical" in compose
    assert compose.count("pull_policy: never") == 2
    assert "NEUROSONIC_MEGALAYER_BASE_URL: http://megalayer:8040" in compose
    assert "MEGALAYER_IMAGE=neurosonic-megalayer:canonical" in env_example
    assert "MEGA_MAX_QUERY_CHARS=10000" in env_example
    assert compose.count("megalayer:\n        condition: service_healthy") == 2
    rollout = Path("scripts/rolling_update_backends.sh").read_text(encoding="utf-8")
    assert 'wait_component_ready "MegaLayer"' in rollout
    assert "/api/megalayer/health" in rollout


def test_deploy_workflows_authenticate_private_runtime_images() -> None:
    workflows = [
        Path(".github/workflows/autodeploy.yml").read_text(encoding="utf-8"),
        Path(".github/workflows/deploy-production.yml").read_text(encoding="utf-8"),
    ]

    for workflow in workflows:
        assert "CANONICAL_REPO_TOKEN" in workflow
        assert "secrets.RELEASE_PAT" in workflow
        assert "GRAM_GITHUB_TOKEN" not in workflow
        assert "NEUROSONIC_GRAM_BASE_URL" in workflow
        assert "scripts/build_canonical_gram.sh" in workflow
        assert "scripts/build_canonical_megalayer.sh" in workflow
        assert 'docker login ghcr.io' not in workflow


def test_autodeploy_fails_when_deployment_secrets_are_incomplete() -> None:
    workflow = Path(".github/workflows/autodeploy.yml").read_text(encoding="utf-8")

    assert "Require complete deployment configuration" in workflow
    assert "if: steps.check.outputs.ready != 'true'" in workflow
    assert "Deployment was not performed because required secrets are missing." in workflow
    assert "GRAM_GITHUB_TOKEN" not in workflow


def test_rollout_requires_canonical_gram_health() -> None:
    script = Path("scripts/rolling_update_backends.sh").read_text(encoding="utf-8")

    assert 'wait_component_ready "GRAM"' in script
    assert "/api/gram/health" in script


def test_canonical_gram_build_reads_only_canonical_source() -> None:
    script = Path("scripts/build_canonical_gram.sh").read_text(encoding="utf-8")

    assert "Web8kameleon-hub/clisonix.com.git" in script
    assert "/packages/__init__.py" in script
    assert "/packages/gram/" in script
    assert "/packages/gram/**" in script
    assert "packages/gram/Dockerfile" in script
    assert 'chmod -R a+rX "$source_dir"' in script
    assert "neurosonic-gram:canonical" in script


def test_canonical_megalayer_build_reads_only_canonical_source() -> None:
    script = Path("scripts/build_canonical_megalayer.sh").read_text(encoding="utf-8")

    assert "Web8kameleon-hub/clisonix.com.git" in script
    assert "/packages/megalayer/" in script
    assert "/ocean-core/mega_layer_engine.py" in script
    assert "/ocean-core/mega_execution.py" in script
    assert "packages/megalayer/Dockerfile" in script
    assert 'chmod -R a+rX "$source_dir"' in script
    assert "neurosonic-megalayer:canonical" in script


def test_rollout_attaches_isolated_longodb_to_frontend_network() -> None:
    script = Path("scripts/rolling_update_backends.sh").read_text(encoding="utf-8")
    assert "docker network connect neurosonic_default" in script
    assert "longodb-prod" in script


def test_popup_backend_loads_runtime_environment() -> None:
    script = Path("scripts/popup_backend.ps1").read_text(encoding="utf-8")

    assert '$EnvFile = Join-Path $ProjectRoot ".env"' in script
    assert "[Environment]::SetEnvironmentVariable($Name, $Value, \"Process\")" in script


def test_pwa_starts_in_live_shell_without_cached_html_routes() -> None:
    """Installed PWA opens the live shell and never substitutes cached page HTML."""
    manifest = json.loads(Path("manifest.webmanifest").read_text(encoding="utf-8"))
    worker = Path("service-worker.js").read_text(encoding="utf-8")

    assert manifest["start_url"] == "/dna-ui"
    assert "event.request.mode === 'navigate'" in worker
    assert "'/ui-composer'" not in worker


def test_ui_composer_uses_live_panel_services() -> None:
    """Composer requests panels from the backend instead of constructing browser-only data."""
    source = Path("personal_node/ui_composer_dynamic.html").read_text(encoding="utf-8")

    assert 'postJson("/api/ui/chat"' in source
    assert 'postJson("/api/ui/design"' in source
    assert 'getJson("/api/ui/runtime")' in source
    assert "buildDynamicWorkspace" not in source
    assert "Mock Magic" not in source


def test_clinical_edf_reports_are_local_pdf_protocols_with_expiry() -> None:
    source = Path("neurosonic_dna_ui.html").read_text(encoding="utf-8")

    assert "edfPdfReport" in source
    assert "EDF_REPORT_TTL_MS = 10 * 60 * 1000" in source
    assert "INCOMPLETE_DATA_RECORD" in source
    assert "buildEdfPdf" in source
    assert "URL.revokeObjectURL(activeEdfReport.pdfUrl)" in source
    assert "application/pdf" in source
    assert "Technical validation only. Not a clinical diagnosis." in source


def test_rolling_deploy_retries_the_real_think_smoke() -> None:
    """A transient proxy response must not abort a healthy rolling update."""
    source = Path("scripts/rolling_update_backends.sh").read_text(encoding="utf-8")

    assert "wait_think_smoke()" in source
    assert 'wait_think_smoke "$THINK_URL" "$HEALTH_TIMEOUT_SECONDS" "$POLL_INTERVAL_SECONDS"' in source


def test_rolling_deploy_recreates_proxy_after_both_backends() -> None:
    source = Path("scripts/rolling_update_backends.sh").read_text(encoding="utf-8")

    assert 'up -d --force-recreate --no-deps web' in source
    assert 'wait_service_healthy "web"' in source
    assert "API health failed after reverse proxy recreate" in source
