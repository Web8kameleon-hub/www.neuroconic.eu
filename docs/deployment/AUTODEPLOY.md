# Production Autodeploy

Both workflows call [the full CI suite](../../.github/workflows/ci.yml)
before SSH. Only a successful run for the pinned commit permits deployment.
AutoDeploy uses the main push SHA and stops if origin/main has advanced.
For manual deployment, run Deploy Production from main with a full commit
SHA or exact tag name. The resolved commit must be in main history.
Both workflows serialize through production-deploy and verify detached HEAD
before starting the rolling update.

## Required configuration

Both workflows use GitHub Actions **repository secrets**, configured under
Settings → Secrets and variables → Actions. Neither job selects a GitHub
environment, so environment-only secrets are not available to them.

- `DEPLOY_HOST`: hostname or IP address of the server.
- `DEPLOY_USER`: non-root SSH user permitted to manage the deployment checkout.
- `DEPLOY_SSH_KEY`: private SSH key for that user.
- `GHCR_TOKEN`: token with `read:packages` access to the private GRAM and
  MEGALAYER images.
  `RELEASE_PAT` is accepted as a fallback with equivalent permissions.

Configure GRAM_GITHUB_TOKEN on the host for runtime sync if needed.

Optional repository secrets: `DEPLOY_PATH`, the absolute checkout path (defaults
to `/opt/neuroconic`), and `GHCR_USERNAME` (defaults to the repository owner).
After adding missing secrets, start a new manual production deployment with the
intended ref.

Both workflows fail on missing required credentials.

Optional runtime secrets synced by the automatic workflow into server `.env`:

- `NEUROSONIC_AUTH_SECRET`
- `STRIPE_SECRET_KEY`
- `STRIPE_WEBHOOK_SECRET`
- `STRIPE_PRICE_ID`

The host must already have Git, Docker Engine, Docker Compose, and the project
checkout. The workflow verifies `/api/health` inside the backend container after
Compose completes.
