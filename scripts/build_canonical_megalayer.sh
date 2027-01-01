#!/usr/bin/env bash
set -Eeuo pipefail

CANONICAL_REPO="${CANONICAL_REPO:-https://github.com/Web8kameleon-hub/clisonix.com.git}"
CANONICAL_REF="${CANONICAL_REF:-main}"
CANONICAL_REPO_TOKEN="${CANONICAL_REPO_TOKEN:-}"
MEGALAYER_IMAGE="${1:-${MEGALAYER_IMAGE:-neurosonic-megalayer:canonical}}"

if [[ -z "$CANONICAL_REPO_TOKEN" ]]; then
  echo "CLISONIX_REPO_TOKEN is required to read the canonical MegaLayer source." >&2
  exit 1
fi

source_dir="$(mktemp -d)"
cleanup() {
  rm -rf "$source_dir"
}
trap cleanup EXIT

auth_header="$(printf 'x-access-token:%s' "$CANONICAL_REPO_TOKEN" | base64 | tr -d '\r\n')"
git -c "http.extraHeader=Authorization: Basic $auth_header" \
  clone --depth 1 --filter=blob:none --sparse --branch "$CANONICAL_REF" \
  "$CANONICAL_REPO" "$source_dir"
printf '%s\n' \
  '/packages/__init__.py' \
  '/packages/megalayer/' \
  '/packages/megalayer/**' \
  '/ocean-core/mega_layer_engine.py' \
  '/ocean-core/mega_execution.py' \
  '/ocean-core/mega_layer_executor.py' \
  '/ocean-core/mega_layer_lattice.py' \
  '/ocean-core/mega_layer_resonance.py' |
  git -C "$source_dir" -c "http.extraHeader=Authorization: Basic $auth_header" \
    sparse-checkout set --no-cone --stdin

chmod -R a+rX "$source_dir"

docker build --pull \
  --file "$source_dir/packages/megalayer/Dockerfile" \
  --tag "$MEGALAYER_IMAGE" \
  "$source_dir"

docker image inspect "$MEGALAYER_IMAGE" >/dev/null
echo "Canonical MegaLayer image built: $MEGALAYER_IMAGE"
