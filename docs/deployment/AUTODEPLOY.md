# Production Autodeploy

The workflow [deploy-production.yml](../../.github/workflows/deploy-production.yml)
is manually dispatched with a commit SHA or tag. It does not check CI status;
verify CI for the selected revision before deploying.

For direct Hetzner autodeploy on every push to `main`, use
[autodeploy.yml](../../.github/workflows/autodeploy.yml). This workflow runs CI
guards first, then connects over SSH and executes
`scripts/rolling_update_backends.sh` on the target host.

## Required configuration

Both workflows use GitHub Actions **repository secrets**, configured under
Settings → Secrets and variables → Actions. Neither job selects a GitHub
environment, so environment-only secrets are not available to them.

- `DEPLOY_HOST`: hostname or IP address of the server.
- `DEPLOY_USER`: non-root SSH user permitted to manage the deployment checkout.
- `DEPLOY_SSH_KEY`: private SSH key for that user.
- `GHCR_TOKEN`: token with `read:packages` access to the private GRAM and
  MEGALAYER images.
- `GRAM_GITHUB_TOKEN`: fine-grained token with `Contents: read` and
  `Metadata: read` access to the private repositories GRAM synchronizes.

Optional repository secrets: `DEPLOY_PATH`, the absolute checkout path (defaults
to `/opt/neuroconic`), and `GHCR_USERNAME` (defaults to the repository owner).
After adding missing secrets, start a new manual production deployment with the
intended ref.

The manual workflow fails when a required credential is missing; the automatic
workflow skips deployment with a warning.

Optional runtime secrets synced by the automatic workflow into server `.env`:

- `NEUROSONIC_AUTH_SECRET`
- `STRIPE_SECRET_KEY`
- `STRIPE_WEBHOOK_SECRET`
- `STRIPE_PRICE_ID`

The host must already have Git, Docker Engine, Docker Compose, and the project
checkout. The workflow verifies `/api/health` inside the backend container after
Compose completes.

## Safety properties

- The automatic workflow requires its CI gate to succeed before deployment.
- The manual workflow checks out the supplied ref in detached mode; its operator
  is responsible for selecting a CI-verified revision.
- Manual deployments are serialized with the `production-deploy` concurrency group.
- SSH host keys are collected before the connection.
