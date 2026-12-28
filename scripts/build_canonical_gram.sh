#!/usr/bin/env bash
set -Eeuo pipefail

CANONICAL_REPO="${CANONICAL_REPO:-https://github.com/Web8kameleon-hub/clisonix.com.git}"
CANONICAL_REF="${CANONICAL_REF:-main}"
CANONICAL_REPO_TOKEN="${CANONICAL_REPO_TOKEN:-}"
GRAM_IMAGE="${1:-${GRAM_IMAGE:-neurosonic-gram:canonical}}"

if [[ -z "$CANONICAL_REPO_TOKEN" ]]; then
  echo "CLISONIX_REPO_TOKEN is required to read the canonical GRAM source." >&2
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
printf '/packages/__init__.py\n/packages/gram/\n/packages/gram/**\n' |
  git -C "$source_dir" -c "http.extraHeader=Authorization: Basic $auth_header" \
    sparse-checkout set --no-cone --stdin

# Deployment uses umask 077. Docker preserves copied modes, while the image
# runs as UID 1001, so make the checked-out source readable before building.
chmod -R a+rX "$source_dir"

docker build --pull \
  --file "$source_dir/packages/gram/Dockerfile" \
  --tag "$GRAM_IMAGE" \
  "$source_dir"

docker image inspect "$GRAM_IMAGE" >/dev/null
echo "Canonical GRAM image built: $GRAM_IMAGE"
