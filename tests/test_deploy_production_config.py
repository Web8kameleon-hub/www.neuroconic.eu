import os
from pathlib import Path
import shlex
import subprocess
import textwrap
import unittest


WORKFLOW = Path(".github/workflows/deploy-production.yml")
REQUIRED = (
    "DEPLOY_HOST",
    "DEPLOY_USER",
    "DEPLOY_SSH_KEY",
    "DEPLOY_REF",
    "CANONICAL_REPO_TOKEN",
)


class DeployProductionConfigTests(unittest.TestCase):
    def run_validation(self, overrides):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        script = workflow.split("      - name: Validate deployment configuration\n", 1)[
            1
        ].split("        run: |\n", 1)[1].split("\n      - name:", 1)[0]
        env = os.environ.copy()
        env.update({name: "configured" for name in REQUIRED})
        env.update(overrides)
        assignments = "\n".join(
            f"{name}={shlex.quote(env.get(name, ''))}" for name in REQUIRED
        )
        return subprocess.run(
            [
                "bash",
                "-e",
                "-o",
                "pipefail",
                "-c",
                f"{assignments}\n{textwrap.dedent(script)}",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_all_required_values_allow_validation(self):
        result = self.run_validation({})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_missing_values_are_reported_without_disclosing_values(self):
        result = self.run_validation({"CANONICAL_REPO_TOKEN": "", "DEPLOY_HOST": ""})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Missing CANONICAL_REPO_TOKEN.", result.stdout)
        self.assertIn("Missing DEPLOY_HOST.", result.stdout)
        self.assertNotIn("configured", result.stdout + result.stderr)

    def test_gram_token_is_not_required_on_runner(self):
        result = self.run_validation({"GRAM_GITHUB_TOKEN": ""})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_each_required_value_blocks_validation(self):
        for name in REQUIRED:
            with self.subTest(name=name):
                result = self.run_validation({name: ""})
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f"Missing {name}.", result.stdout)

    def test_default_path_is_available_to_deploy_step(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn(
            "DEPLOY_PATH: ${{ secrets.DEPLOY_PATH || '/opt/neuroconic' }}", workflow
        )
        self.assertIn('bash -s -- "$DEPLOY_PATH" "$DEPLOY_REF"', workflow)
