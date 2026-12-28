from pathlib import Path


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
        assert "group: production-deploy" in gate
        assert "uses: ./.github/workflows/ci.yml" in gate
        assert "revision: " + pinned in gate
        assert "needs: " + dependencies in deploy
        assert "needs.ci-gate.result == 'success'" in deploy
        assert f"{variable}: {pinned}" in deploy
        assert f'git checkout --detach "${variable}"' in deploy
        assert "git reset --hard" not in deploy
        assert "inputs.ref" not in deploy
