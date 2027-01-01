#!/usr/bin/env bash
set -Eeuo pipefail

COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.yml}"
PROJECT_ROOT="${PROJECT_ROOT:-$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)}"
HEALTH_URL="${HEALTH_URL:-https://127.0.0.1/api/health}"
THINK_URL="${THINK_URL:-https://127.0.0.1/api/shell/think}"
HEALTH_TIMEOUT_SECONDS="${HEALTH_TIMEOUT_SECONDS:-90}"
LLM_TIMEOUT_SECONDS="${LLM_TIMEOUT_SECONDS:-600}"
POLL_INTERVAL_SECONDS="${POLL_INTERVAL_SECONDS:-2}"
# A deployment must build from the checked-out revision. Recreating a
# container without rebuilding keeps the previous image and can report a
# successful rollout while still serving old backend and dashboard code.
BUILD_FIRST="${BUILD_FIRST:-1}"
SKIP_THINK_SMOKE="${SKIP_THINK_SMOKE:-0}"

if [[ "$COMPOSE_FILE" != /* ]]; then
  COMPOSE_FILE="$PROJECT_ROOT/$COMPOSE_FILE"
fi

wait_http_200() {
  local url="$1"
  local timeout="$2"
  local poll="$3"
  local deadline=$((SECONDS + timeout))

  while (( SECONDS < deadline )); do
    if curl -fsS -k --max-time 5 "$url" >/dev/null 2>&1; then
      return 0
    fi
    sleep "$poll"
  done

  return 1
}

wait_service_healthy() {
  local service="$1"
  local timeout="$2"
  local poll="$3"
  local deadline=$((SECONDS + timeout))

  while (( SECONDS < deadline )); do
    local container_id
    container_id="$(docker compose -f "$COMPOSE_FILE" ps -q "$service" 2>/dev/null || true)"

    if [[ -n "$container_id" ]]; then
      local status
      status="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$container_id" 2>/dev/null || echo "starting")"
      if [[ "$status" == "healthy" ]]; then
        return 0
      fi
    fi

    sleep "$poll"
  done

  return 1
}

wait_llm_ready() {
  local url="$1"
  local timeout="$2"
  local poll="$3"
  local deadline=$((SECONDS + timeout))

  while (( SECONDS < deadline )); do
    local payload
    payload="$(curl -fsS -k --max-time 5 "$url" 2>/dev/null || true)"
    if python3 - "$payload" <<'PY'
import json
import sys

try:
    health = json.loads(sys.argv[1])
except (json.JSONDecodeError, IndexError):
    raise SystemExit(1)

raise SystemExit(0 if health.get("llm_service") is True else 1)
PY
    then
      echo "  ✅ LLM ready (${OLLAMA_MODEL:-configured model})"
      return 0
    fi
    sleep "$poll"
  done

  echo "LLM did not become ready in time: $url" >&2
  return 1
}

wait_component_ready() {
  local component="$1"
  local url="$2"
  local timeout="$3"
  local poll="$4"
  local deadline=$((SECONDS + timeout))

  while (( SECONDS < deadline )); do
    local payload
    payload="$(curl -fsS -k --max-time 5 "$url" 2>/dev/null || true)"
    if python3 - "$payload" "$component" <<'PY'
import json
import sys

try:
    health = json.loads(sys.argv[1])
except (json.JSONDecodeError, IndexError):
    raise SystemExit(1)

component = sys.argv[2]
configured = health.get("configured") is True
available = health.get("available") is True
if not configured or not available:
    print(f"{component} unavailable: {health.get('reason', 'no reason provided')}", file=sys.stderr)
    raise SystemExit(1)
PY
    then
      echo "  ✅ $component ready"
      return 0
    fi
    sleep "$poll"
  done

  echo "$component did not become ready in time: $url" >&2
  return 1
}

invoke_think_smoke() {
  local url="$1"
  local body='{"prompt":"rolling update smoke check","task_type":"reasoning"}'
  local response

  response="$(curl -fsS -k -X POST -H 'Content-Type: application/json' --data "$body" --max-time 90 "$url")" || return 1

  python3 - "$response" <<'PY'
import json, sys
payload = sys.argv[1]
try:
    data = json.loads(payload)
except json.JSONDecodeError as exc:
    raise SystemExit(f"invalid JSON smoke response: {exc}")
if not isinstance(data, dict) or 'status' not in data:
    raise SystemExit("think smoke response is missing status")
print(f"Think smoke OK (status={data.get('status')}, engine={data.get('engine', 'unknown')})")
PY
}

wait_think_smoke() {
  local url="$1"
  local timeout="$2"
  local poll="$3"
  local deadline=$((SECONDS + timeout))

  while (( SECONDS < deadline )); do
    if invoke_think_smoke "$url"; then
      return 0
    fi
    sleep "$poll"
  done

  return 1
}

if [[ ! -f "$COMPOSE_FILE" ]]; then
  echo "docker-compose.yml not found: $COMPOSE_FILE" >&2
  exit 1
fi

printf '%s\n' "========================================"
printf '%s\n' "  NEUROSONIC ROLLING UPDATE"
printf '%s\n' "========================================"
printf 'Compose: %s\n' "$COMPOSE_FILE"
printf 'Root:    %s\n' "$PROJECT_ROOT"
printf '\n'

cd "$PROJECT_ROOT"

longodb_container="$(docker ps -aq --filter name='^/longodb-prod$' 2>/dev/null || true)"
if [[ -n "$longodb_container" ]]; then
  docker network connect neurosonic_default "$longodb_container" 2>/dev/null || true
fi

if [[ "$BUILD_FIRST" == "1" ]]; then
  echo "[0/4] Building application images..."
  docker compose -f "$COMPOSE_FILE" build backend backend_b
  lightning_edge_config=/opt/neuroconic/deploy/scanprocessprint.conf
  if [[ -e "$lightning_edge_config" ]]; then
    (
      override="$(mktemp)"
      trap 'rm -f -- "$override"' EXIT
      config_sha="$(sha256sum "$lightning_edge_config")"
      config_sha="${config_sha%% *}"
      cat > "$override" <<YAML
services:
  web:
    build:
      args:
        LIGHTNING_EDGE_CONFIG_SHA256: "${config_sha}"
      secrets:
        - lightning_edge_config
secrets:
  lightning_edge_config:
    file: "${lightning_edge_config}"
YAML
      docker compose -f "$COMPOSE_FILE" -f "$override" build web
    )
  else
    docker compose -f "$COMPOSE_FILE" build web
  fi
fi

echo "[1/4] Ensuring service topology is up..."
if ! docker compose -f "$COMPOSE_FILE" up -d --remove-orphans; then
  echo "Service topology failed; collecting GRAM diagnostics..." >&2
  docker compose -f "$COMPOSE_FILE" ps -a >&2 || true
  docker compose -f "$COMPOSE_FILE" logs --tail=200 gram >&2 || true
  exit 1
fi
docker compose -f "$COMPOSE_FILE" up -d --no-deps --remove-orphans backend backend_b web

if ! wait_http_200 "$HEALTH_URL" "$HEALTH_TIMEOUT_SECONDS" "$POLL_INTERVAL_SECONDS"; then
  echo "API health did not become 200 in time: $HEALTH_URL" >&2
  exit 1
fi

echo "  ✅ Initial health OK"

wait_llm_ready "$HEALTH_URL" "$LLM_TIMEOUT_SECONDS" "$POLL_INTERVAL_SECONDS"
wait_component_ready "GRAM" "${GRAM_HEALTH_URL:-https://127.0.0.1/api/gram/health}" "$HEALTH_TIMEOUT_SECONDS" "$POLL_INTERVAL_SECONDS"
wait_component_ready "MegaLayer" "${MEGALAYER_HEALTH_URL:-https://127.0.0.1/api/megalayer/health}" "$HEALTH_TIMEOUT_SECONDS" "$POLL_INTERVAL_SECONDS"

step=2
for service in backend backend_b; do
  echo "[$step/4] Recreating $service ..."
  docker compose -f "$COMPOSE_FILE" up -d --force-recreate --no-deps "$service"

  if ! wait_service_healthy "$service" "$HEALTH_TIMEOUT_SECONDS" "$POLL_INTERVAL_SECONDS"; then
    echo "Service $service did not become healthy." >&2
    exit 1
  fi

  # nginx (web) mund të mbajë një lidhje/adresë IP të vjetëruar te kontejneri
  # i ri-krijuar i backend-it, gjë që shkakton 502 kalimtare edhe pse
  # backend-i raporton "healthy" brenda. Bëj reload që nginx të rizgjidhë
  # upstream-in para se të kontrollojmë health-in publik.
  docker compose -f "$COMPOSE_FILE" exec -T web nginx -s reload 2>/dev/null || true

  if ! wait_http_200 "$HEALTH_URL" "$HEALTH_TIMEOUT_SECONDS" "$POLL_INTERVAL_SECONDS"; then
    echo "API health failed after recreate of $service" >&2
    exit 1
  fi

  if [[ "$SKIP_THINK_SMOKE" != "1" ]]; then
    if ! wait_think_smoke "$THINK_URL" "$HEALTH_TIMEOUT_SECONDS" "$POLL_INTERVAL_SECONDS"; then
      echo "Think smoke failed after recreate of $service" >&2
      exit 1
    fi
    echo "  ✅ Think smoke OK on $service"
  else
    echo "  ✅ Health OK on $service (smoke skipped)"
  fi

  step=$((step + 1))
done

# A reload may retain upstream container addresses from before both backend
# recreations. Recreate the proxy once the pool is complete so Docker DNS is
# resolved from the current service topology.
echo "[3/4] Recreating reverse proxy to refresh backend DNS..."
docker compose -f "$COMPOSE_FILE" up -d --force-recreate --no-deps web

if ! wait_service_healthy "web" "$HEALTH_TIMEOUT_SECONDS" "$POLL_INTERVAL_SECONDS"; then
  echo "Reverse proxy did not become healthy." >&2
  exit 1
fi

if ! wait_http_200 "$HEALTH_URL" "$HEALTH_TIMEOUT_SECONDS" "$POLL_INTERVAL_SECONDS"; then
  echo "API health failed after reverse proxy recreate" >&2
  exit 1
fi

echo "[4/4] Final service status:"
docker compose -f "$COMPOSE_FILE" ps

echo

echo "✅ Rolling update completed successfully."
