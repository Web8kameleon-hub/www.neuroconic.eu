from pathlib import Path

from scripts.release import auto_release


def test_production_requires_full_ci_for_the_deployed_commit():
    workflows = Path(".github/workflows")
    ci = (workflows / "ci.yml").read_text(encoding="utf-8")
    assert "workflow_call:" in ci
    assert "ref: ${{ inputs.revision || github.sha }}" in ci
    assert "run: python -m pytest -q\n" in ci
    for filename, revision, variable, dependencies in (
        ("autodeploy.yml", "github.sha", "GIT_REF", "ci-gate"),
        ("deploy-production.yml", "needs.resolve.outputs.sha", "DEPLOY_REF", "[resolve, ci-gate]"),
    ):
        workflow = (workflows / filename).read_text(encoding="utf-8")
        gate, deploy = workflow.split("\n  deploy:\n")
        pinned = "${{ " + revision + " }}"
        assert "group: neurosonic-main-release-deploy" in gate
        assert "uses: ./.github/workflows/ci.yml" in gate
        assert "revision: " + pinned in gate
        assert "needs: " + dependencies in deploy
        assert "needs.ci-gate.result == 'success'" in deploy
        assert f"{variable}: {pinned}" in deploy
        assert f'git checkout --detach "${variable}"' in deploy
        assert "git reset --hard" not in deploy
        assert "inputs.ref" not in deploy

    release = (workflows / "release-immutable.yml").read_text(encoding="utf-8")
    assert "group: neurosonic-main-release-deploy" in release


def test_ci_and_release_gate_run_same_ruff_and_pylint_checks():
    ci = Path(".github/workflows/ci.yml").read_text(encoding="utf-8")
    source = Path("scripts/release/auto_release.py").read_text(encoding="utf-8")
    requirements = Path("requirements-dev.txt").read_text(encoding="utf-8")

    assert "python scripts/check_ruff_ratchet.py" in ci
    assert (
        '("Ruff ratchet", [py, "scripts/check_ruff_ratchet.py"])'
        in source
    )
    assert "python -m pylint --errors-only --init-hook" in ci
    assert (
        '("Pylint", [py, "-m", "pylint", "--errors-only", "--init-hook"' in source
    )
    assert "pylint==4.2.1" in requirements


def test_release_bump_uses_single_source_backend_version(tmp_path, monkeypatch):
    files = {
        "__init__.py": '__version__ = "1.2.3"\n',
        "src/__init__.py": '__version__ = "1.2.3"\n',
        "pyproject.toml": 'version = "1.2.3"\n',
        "packages/npm/neurosonic-shell/package.json": '{"version": "1.2.3"}\n',
        "packages/crates/neurosonic-shell/Cargo.toml": 'version = "1.2.3"\n',
        "backend/main.py": (
            "from src import __version__ as NEUROSONIC_VERSION\n"
            "version=NEUROSONIC_VERSION\n"
        ),
    }
    for relative_path, content in files.items():
        path = tmp_path / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    monkeypatch.setattr(auto_release, "ROOT", tmp_path)
    touched = auto_release.bump_version_files("1.2.3", "1.2.4")

    assert "backend/main.py" not in touched
    assert (tmp_path / "backend/main.py").read_text(encoding="utf-8") == files[
        "backend/main.py"
    ]
    for relative_path in files:
        if relative_path != "backend/main.py":
            assert "1.2.4" in (tmp_path / relative_path).read_text(encoding="utf-8")
