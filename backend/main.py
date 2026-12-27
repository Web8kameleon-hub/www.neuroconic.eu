#!/usr/bin/env python3
# ruff: noqa: I001
"""
NEUROSONIC BACKEND API - FastAPI
Ekspozon modulet Neurosonic si REST API per frontend-in.
"""

import hashlib
import ipaddress
import json
import os
import re
import sys
import threading
import time
import unicodedata
import uuid
from collections import Counter, deque
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import Request as URLRequest, urlopen
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool

# Shto parent directory per import - absolute path
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, _project_root)
os.chdir(_project_root)

from neurosonic_auth import AuthError, NeurosonicAuth
from neurosonic_clisonix_bridge import ClisonixAuthBillingBridge, ClisonixBridgeError
from neurosonic_payments import NeurosonicPayments, PaymentsError, is_entitlement_active
from neurosonic_compatibility import NeurosonicCompatibilityMatrix
from neurosonic_data_intelligence import (
    PlirisDatenFilter,
    SeltenDatenAnalyzer,
    SelfLearningCycleManager,
)
from neurosonic_dna import NeurosonicDNA
from neurosonic_evolution import NeurosonicEvolutionEngine
from neurosonic_genome import NeurosonicGenome
from neurosonic_gram_adapter import CanonicalGramAdapter, GramAdapterError
from neurosonic_lightning_bridge import (
    LightningMode,
    NeurosonicLightningBridge,
    PrintQuality,
    ProcessingEngine,
)
from neurosonic_llm_bridge import OllamaBridge
from neurosonic_megalayer_adapter import (
    CanonicalMegaLayerAdapter,
    MegaLayerAdapterError,
)
from neurosonic_open_data import OpenDataRegistry
from neurosonic_thinking import ThinkingPipeline
from neurosonic_ui_designer import PersonalNodeStore, UIDesignEngine
from src import __version__ as NEUROSONIC_VERSION

app = FastAPI(
    title="Neurosonic Trinity+ASI API",
    description="Backend API per Neurosonic - DNA, Genome, Compatibility, Evolution, Lightning SPP",
    version=NEUROSONIC_VERSION,
)

_cors_origins = [
    origin.strip()
    for origin in os.environ.get("CORS_ORIGINS", "").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class SlidingWindowRateLimiter:
    def __init__(self, limit: int, window_seconds: int) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._requests: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def acquire(self, key: str, now: float | None = None) -> tuple[bool, int]:
        timestamp = time.monotonic() if now is None else now
        cutoff = timestamp - self.window_seconds
        with self._lock:
            recent = self._requests.setdefault(key, deque())
            while recent and recent[0] <= cutoff:
                recent.popleft()
            if len(recent) >= self.limit:
                retry_after = max(
                    1, int(recent[0] + self.window_seconds - timestamp) + 1
                )
                return False, retry_after
            recent.append(timestamp)

            if len(self._requests) > self.limit * 10:
                stale = [
                    client
                    for client, timestamps in self._requests.items()
                    if not timestamps or timestamps[-1] <= cutoff
                ]
                for client in stale:
                    del self._requests[client]
            return True, 0


_CHAT_RATE_LIMIT = max(1, int(os.environ.get("NEUROSONIC_CHAT_RATE_LIMIT", "30")))
_CHAT_RATE_WINDOW_SECONDS = max(
    1, int(os.environ.get("NEUROSONIC_CHAT_RATE_WINDOW_SECONDS", "60"))
)
chat_rate_limiter = SlidingWindowRateLimiter(
    _CHAT_RATE_LIMIT, _CHAT_RATE_WINDOW_SECONDS
)


def _request_rate_key(request: Request) -> str:
    return (
        request.headers.get("cf-connecting-ip")
        or request.headers.get("x-real-ip")
        or (request.client.host if request.client else "unknown")
    )


@app.middleware("http")
async def limit_chat_requests(request: Request, call_next):
    limited_paths = {"/api/shell/think", "/api/megalayer/process"}
    if request.method == "POST" and request.url.path in limited_paths:
        allowed, retry_after = chat_rate_limiter.acquire(_request_rate_key(request))
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many chat requests. Please retry later."},
                headers={"Retry-After": str(retry_after)},
            )
    return await call_next(request)


# Inicializo modulet Neurosonic
dna = NeurosonicDNA()
genome = NeurosonicGenome()
matrix = NeurosonicCompatibilityMatrix(dna, genome)
state_db = os.environ.get("NEUROSONIC_STATE_DB")
evolution = NeurosonicEvolutionEngine(dna, genome, state_db=state_db)
bridge = NeurosonicLightningBridge(dna=dna, genome=genome, state_db=state_db)
llm_bridge = OllamaBridge()
selten_analyzer = SeltenDatenAnalyzer()
pliris_filter = PlirisDatenFilter()
self_learning = SelfLearningCycleManager()
ui_designer = UIDesignEngine()
personal_node_store = PersonalNodeStore(root_dir=os.path.join(_project_root, "personal_node", "profiles"))
auth = NeurosonicAuth(root_dir=os.path.join(_project_root, "personal_node", "auth"))
payments = NeurosonicPayments(auth=auth)
gram_adapter = CanonicalGramAdapter()
megalayer_adapter = CanonicalMegaLayerAdapter()
cloud_bridge = ClisonixAuthBillingBridge()
open_data_registry = OpenDataRegistry()

print("=" * 60)
print("  NEUROSONIC BACKEND API GATI!")
print("  DNA | GENOME | COMPATIBILITY | EVOLUTION | LIGHTNING")
print("=" * 60)


# ========================================================================
# Pydantic Models
# ========================================================================


class ModuleVerifyRequest(BaseModel):
    module_id: str
    config: dict[str, Any]


class EvolutionProposeRequest(BaseModel):
    description: str
    category: str = "governance"
    impact_level: str = "medium"


class ScanRequest(BaseModel):
    source: str
    mode: LightningMode = LightningMode.TIDEWAVE


class ProcessRequest(BaseModel):
    data: str
    engine: ProcessingEngine = ProcessingEngine.HYBRID
    ai_enhance: bool = True


class PrintRequest(BaseModel):
    data: str
    quality: PrintQuality = PrintQuality.STIGMA


class PipelineRequest(BaseModel):
    source: str
    scan_mode: LightningMode = LightningMode.TIDEWAVE
    process_engine: ProcessingEngine = ProcessingEngine.HYBRID
    print_quality: PrintQuality = PrintQuality.STIGMA


class BatchRequest(BaseModel):
    sources: list[str]


class GramGraphRequest(BaseModel):
    nodes: list[Any]
    edges: list[list[Any]]
    node_scores: dict[str, float] | None = None
    edge_scores: dict[str, float] | None = None


class RegisterRequest(BaseModel):
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


class ShellHistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        content = value.strip()
        if not content:
            raise ValueError("History content cannot be empty")
        return content


class ShellThinkRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=12000)
    engine: ProcessingEngine | None = None
    task_type: str = "auto"
    history: list[ShellHistoryMessage] = Field(default_factory=list, max_length=6)

    @field_validator("prompt")
    @classmethod
    def validate_prompt(cls, value: str) -> str:
        prompt = value.strip()
        if not prompt:
            raise ValueError("Prompt cannot be empty")
        return prompt


class MegaLayerProcessRequest(BaseModel):
    query: str = Field(min_length=1, max_length=10_000)

    @field_validator("query")
    @classmethod
    def validate_query(cls, value: str) -> str:
        query = value.strip()
        if not query:
            raise ValueError("Query cannot be empty")
        return query


class SeltenDatenRequest(BaseModel):
    records: list[dict[str, Any]]
    key_fields: list[str] | None = None
    rarity_threshold: float = 0.1
    min_occurrences: int = 1


class PlirisDatenRequest(BaseModel):
    records: list[dict[str, Any]]


class SelfLearningCycleRequest(BaseModel):
    goal: str
    context: dict[str, Any] = {}
    engine: ProcessingEngine | None = None
    task_type: str = "auto"
    ai_enhance: bool = True


class UIDesignRequest(BaseModel):
    prompt: str
    profile_id: str = "default"
    owner_id: str = "local-user"
    preferences: dict[str, Any] = Field(default_factory=dict)
    save: bool = True


class UIChatMessage(BaseModel):
    role: str
    content: str


class UIChatRequest(BaseModel):
    message: str
    profile_id: str = "default"
    owner_id: str = "local-user"
    history: list[UIChatMessage] = Field(default_factory=list)
    save: bool = True


class UIPanelSaveRequest(BaseModel):
    panel: dict[str, Any]


class UIPluginAttachRequest(BaseModel):
    address: str
    name: str | None = None
    plugin_type: str = "auto"
    connector_scope: str = "general"
    metadata: dict[str, Any] = Field(default_factory=dict)
    liability_ack: bool = False
    sensitive_data_ack: bool = False


class UIGitSaveRequest(BaseModel):
    repository_path: str
    relative_output_path: str | None = None
    commit: bool = False
    commit_message: str | None = None
    liability_ack: bool = False


_OWNER_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_SENSITIVE_METADATA_KEY_PATTERN = re.compile(
    r"(password|passwd|pwd|secret|token|api[_-]?key|private[_-]?key|auth)",
    re.IGNORECASE,
)
_BLOCKED_HOSTNAMES = {
    "localhost",
    "metadata.google.internal",
    "169.254.169.254",
    "169.254.170.2",
    "100.100.100.200",
}


def _resolve_trusted_owner_id(request: Request) -> str:
    header_owner = (request.headers.get("x-neurosonic-owner-id") or "").strip()
    env_owner = (os.environ.get("NEUROSONIC_OWNER_ID") or "").strip()
    candidate = header_owner or env_owner or "local-user"
    if _OWNER_ID_PATTERN.match(candidate):
        return candidate
    return "local-user"


def _is_private_or_local_host(hostname: str) -> bool:
    lowered = hostname.strip().lower().rstrip(".")
    if not lowered:
        return True
    if lowered in _BLOCKED_HOSTNAMES:
        return True
    if lowered.endswith((".localhost", ".local")):
        return True

    try:
        ip_value = ipaddress.ip_address(lowered)
    except ValueError:
        return False

    return (
        ip_value.is_private
        or ip_value.is_loopback
        or ip_value.is_link_local
        or ip_value.is_multicast
        or ip_value.is_reserved
        or ip_value.is_unspecified
    )


def _validate_plugin_metadata(metadata: dict[str, Any]) -> None:
    for key in metadata:
        if _SENSITIVE_METADATA_KEY_PATTERN.search(str(key)):
            raise ValueError("metadata contains sensitive key names and is not allowed")


def _validate_plugin_address(address: str) -> None:
    raw = (address or "").strip()
    if not raw:
        raise ValueError("address is required")
    if len(raw) > 2048:
        raise ValueError("address is too long")
    if any(ord(ch) < 32 for ch in raw):
        raise ValueError("address contains control characters")

    if raw.startswith("/"):
        raise ValueError("internal paths are not allowed for plugin address")

    parsed = urlparse(raw)
    scheme = (parsed.scheme or "").lower()

    if "@" in raw and "://" not in raw:
        return

    if not scheme:
        raise ValueError("address must be an email or an absolute URL with scheme")

    if scheme not in {"https", "http", "bank", "swift", "iban", "office365"}:
        raise ValueError("address scheme is not allowed")

    hostname = (parsed.hostname or "").strip()
    if hostname and _is_private_or_local_host(hostname):
        raise ValueError("plugin address points to private or local network")

    if scheme in {"https", "http"} and not hostname:
        raise ValueError("http/https address must include a hostname")


def _detect_task_type(prompt: str, context: dict[str, Any] | None = None) -> str:
    context = context or {}
    combined = f"{prompt} {json.dumps(context, ensure_ascii=False)}".lower()

    vision_markers = ["vision", "image", "foto", "ocr", "video", "document", "scan"]
    reasoning_markers = [
        "reasoning",
        "analysis",
        "logic",
        "plan",
        "governance",
        "policy",
        "compliance",
        "audit",
    ]
    code_markers = ["code", "python", "api", "debug", "refactor", "test"]

    if any(marker in combined for marker in vision_markers):
        return "vision"
    if any(marker in combined for marker in reasoning_markers):
        return "reasoning"
    if any(marker in combined for marker in code_markers):
        return "code"
    return "text"


def _resolve_processing_engine(
    explicit_engine: ProcessingEngine | None,
    task_type: str,
    prompt: str,
    context: dict[str, Any] | None = None,
) -> ProcessingEngine:
    if explicit_engine is not None:
        return explicit_engine

    normalized = (task_type or "auto").strip().lower()
    if normalized == "auto":
        normalized = _detect_task_type(prompt, context)

    routing = {
        "vision": ProcessingEngine.CLI_I,
        "reasoning": ProcessingEngine.CLX,
        "code": ProcessingEngine.XCL,
        "text": ProcessingEngine.HYBRID,
        "general": ProcessingEngine.HYBRID,
    }
    return routing.get(normalized, ProcessingEngine.HYBRID)


def _normalize_for_echo(text: str) -> str:
    """Normalize textual output before comparing it with the request prompt."""
    return " ".join((text or "").split()).strip().lower()


def _extract_runtime_metadata(
    result_data: Any,
) -> tuple[str | None, str | None, int | None]:
    """Extract provider, model and generated token data from a bridge result."""
    if not isinstance(result_data, dict):
        return None, None, None

    provider = result_data.get("provider") or result_data.get("source")
    model = result_data.get("model") or result_data.get("model_name")
    generated_tokens_raw = (
        result_data.get("generated_tokens")
        or result_data.get("tokens")
        or result_data.get("eval_count")
    )
    try:
        generated_tokens = (
            int(generated_tokens_raw) if generated_tokens_raw is not None else None
        )
    except (TypeError, ValueError):
        generated_tokens = None
    return provider, model, generated_tokens


def _trace_step(
    step: str,
    component: str,
    entered: bool,
    status: str,
    duration_ms: float,
    input_hash_value: str,
    output_hash_value: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create one measured, structured pipeline trace step."""
    return {
        "step": step,
        "component": component,
        "entered": entered,
        "status": status,
        "duration_ms": round(duration_ms, 3),
        "input_hash": input_hash_value,
        "output_hash": output_hash_value,
        "details": details or {},
    }
# Per-engine generation parameters. Engine selection (see
# _resolve_processing_engine above) previously had zero effect on actual
# generation - every engine silently shared the same Ollama sampling
# settings. XCL is Neurosonic's designated code engine and must behave
# deterministically (temperature=0, top_p=1 -> greedy/argmax decoding.
# same input, same output every time), which matters for reproducible code
# generation/refactoring. CLX (reasoning) and CLI_I (vision) get a small
# amount of temperature for well-formed-but-not-rigid analysis. HYBRID and
# CLISONIC (general/creative conversation) use the bridge's own
# OLLAMA_TEMPERATURE/OLLAMA_TOP_P defaults (see neurosonic_llm_bridge.py).
_ENGINE_GENERATION_PARAMS: dict[ProcessingEngine, dict[str, float]] = {
    ProcessingEngine.XCL: {"temperature": 0.0, "top_p": 1.0},
    ProcessingEngine.CLX: {"temperature": 0.3, "top_p": 0.9},
    ProcessingEngine.CLI_I: {"temperature": 0.3, "top_p": 0.9},
}


def _generation_params_for_engine(engine: ProcessingEngine) -> dict[str, Any]:
    params = _ENGINE_GENERATION_PARAMS.get(engine, {})
    return {"temperature": params.get("temperature"), "top_p": params.get("top_p")}


# ========================================================================
# Endpoints
# ========================================================================


@app.get("/")
async def root():
    return {
        "name": "Neurosonic Trinity+ASI",
        "version": NEUROSONIC_VERSION,
        "status": "online",
        "modules": [
            "dna",
            "genome",
            "compatibility",
            "evolution",
            "lightning",
            "ui_designer",
        ],
        "ui": {
            "dashboard": "/dashboard",
            "dashboard_file": "/neurosonic_dashboard.html",
            "dna_ui": "/dna-ui",
            "dna_ui_file": "/neurosonic_dna_ui.html",
            "ui_composer": "/ui-composer",
            "frontend_entry": "/index.html",
        },
        "docs": "/docs",
    }


@app.get("/neurosonic_dashboard.html", include_in_schema=False)
async def dashboard():
    """Shërben dashboard-in nga i njëjti origin me API-n."""
    return FileResponse(os.path.join(_project_root, "neurosonic_dashboard.html"))


@app.get("/dashboard", include_in_schema=False)
async def dashboard_alias():
    """Alias i qartë për dashboard-in e API/ops."""
    return FileResponse(os.path.join(_project_root, "neurosonic_dashboard.html"))


@app.get("/index.html", include_in_schema=False)
async def frontend_index():
    """Shërben hyrjen historike të frontend-it."""
    return FileResponse(os.path.join(_project_root, "index.html"))


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    """Shërben favicon pa 404 për kërkesat e browser-it."""
    return FileResponse(
        os.path.join(_project_root, "og-neurosonic.svg"),
        media_type="image/svg+xml",
    )


@app.get("/dna-ui", include_in_schema=False)
async def dna_ui():
    """UI e dedikuar për ADN-në."""
    return FileResponse(os.path.join(_project_root, "neurosonic_dna_ui.html"))


@app.get("/neurosonic_dna_ui.html", include_in_schema=False)
async def dna_ui_file():
    """Alias historik për UI e ADN-së."""
    return FileResponse(os.path.join(_project_root, "neurosonic_dna_ui.html"))


@app.get("/dna-dashboard", include_in_schema=False)
async def dna_dashboard_alias():
    """Alias i qartë për dashboard-in DNA UI."""
    return FileResponse(os.path.join(_project_root, "neurosonic_dna_ui.html"))


@app.get("/ui-composer", include_in_schema=False)
async def ui_composer():
    """UI Composer lokal për krijimin e paneleve personale."""
    return FileResponse(
        os.path.join(_project_root, "personal_node", "ui_composer_dynamic.html")
    )


@app.get("/api/health")
async def health():
    lightning_service = bridge._check_health()
    bridge.service_available = lightning_service
    llm_service = llm_bridge.is_available()
    return {
        "status": "healthy",
        "timestamp": time.time(),
        "dna_integrity": dna._hash == dna._compute_dna_hash(),
        "dna_hash": dna._hash,
        "genome_packages": len(genome.packages),
        "lightning_service": lightning_service,
        "llm_service": llm_service,
        "llm_model": llm_bridge.model,
        "api_version": NEUROSONIC_VERSION,
        "dev_shell": auth.dev_shell_status(),
    }


@app.post("/api/auth/register")
async def auth_register(payload: RegisterRequest):
    if cloud_bridge.configured:
        try:
            return cloud_bridge.register(payload.email, payload.password)
        except ClisonixBridgeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
    try:
        result = auth.register(payload.email, payload.password)
    except AuthError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result


@app.post("/api/auth/login")
async def auth_login(payload: LoginRequest):
    if cloud_bridge.configured:
        try:
            return cloud_bridge.login(payload.email, payload.password)
        except ClisonixBridgeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
    try:
        result = auth.login(payload.email, payload.password)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return result


@app.get("/api/auth/me")
async def auth_me(request: Request):
    authorization = request.headers.get("authorization", "")
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Mungon Bearer token")
    if cloud_bridge.configured:
        try:
            return cloud_bridge.me(authorization)
        except ClisonixBridgeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
    token = authorization[7:].strip()
    try:
        claims = auth.verify_token(token)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    user = auth.get_user_by_email(claims["email"])
    if not user:
        raise HTTPException(status_code=404, detail="Përdoruesi nuk u gjet")
    return user


def _require_user(request: Request) -> dict[str, Any]:
    """Verifikon Bearer token dhe kthen profilin e përdoruesit të loguar."""
    authorization = request.headers.get("authorization", "")
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Mungon token i autorizimit")
    token = authorization[7:].strip()
    try:
        claims = auth.verify_token(token)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    user = auth.get_user_by_email(claims["email"])
    if not user:
        raise HTTPException(status_code=404, detail="Përdoruesi nuk u gjet")
    return user


@app.post("/api/billing/checkout")
async def billing_checkout(request: Request):
    """Krijon një Stripe Checkout Session (1 EUR, one-time) për përdoruesin e loguar."""
    authorization = request.headers.get("authorization", "")
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Mungon token i autorizimit")
    if cloud_bridge.configured:
        try:
            return cloud_bridge.billing_checkout(authorization)
        except ClisonixBridgeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
    user = _require_user(request)
    try:
        result = payments.create_checkout_session(email=user["email"])
    except PaymentsError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return result


@app.get("/api/billing/status")
async def billing_status(request: Request):
    """Kthen nëse përdoruesi i loguar ka akses aktiv (entitlement jo i skaduar)."""
    authorization = request.headers.get("authorization", "")
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Mungon token i autorizimit")
    if cloud_bridge.configured:
        try:
            return cloud_bridge.billing_status(authorization)
        except ClisonixBridgeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
    user = _require_user(request)
    entitlement = user.get("entitlement")
    return {
        "active": is_entitlement_active(entitlement),
        "entitlement": entitlement,
    }


@app.post("/api/billing/webhook")
async def billing_webhook(request: Request):
    """Endpoint-i Stripe webhook. Verifikon nënshkrimin dhe aktivizon entitlement."""
    payload = await request.body()
    signature = request.headers.get("stripe-signature", "")
    if cloud_bridge.configured:
        try:
            return cloud_bridge.billing_webhook(payload, signature)
        except ClisonixBridgeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
    try:
        result = payments.handle_webhook(payload, signature)
    except PaymentsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result


@app.get("/api/dna")
async def get_dna():
    return {
        "name": dna.name,
        "immutable": dna.immutable,
        "hash": dna._hash,
        "stats": dna.get_stats(),
        "rules": {
            "constitution": [
                {"id": k, "name": v["name"], "description": v["text"]}
                for k, v in dna.CONSTITUTION.items()
            ],
            "security": [
                {"id": k, "name": v.split(" - ")[0], "description": v}
                for k, v in dna.SECURITY_RULES.items()
            ],
            "data": [
                {"id": k, "name": v.split(" - ")[0], "description": v}
                for k, v in dna.DATA_RULES.items()
            ],
            "api": [
                {"id": k, "name": v.split(" - ")[0], "description": v}
                for k, v in dna.API_RULES.items()
            ],
            "memory": [
                {"id": k, "name": v.split(" - ")[0], "description": v}
                for k, v in dna.MEMORY_RULES.items()
            ],
            "governance": [
                {"id": k, "name": v.split(" - ")[0], "description": v}
                for k, v in dna.GOVERNANCE_RULES.items()
            ],
            "quality": [
                {"id": k, "name": v.split(" - ")[0], "description": v}
                for k, v in dna.QUALITY_RULES.items()
            ],
            "core_values": [
                {"id": k, "name": k.upper(), "description": v}
                for k, v in dna.CORE_VALUES.items()
            ],
        },
    }


@app.get("/api/genome")
async def get_genome():
    return _genome_runtime_payload()


def _genome_runtime_payload() -> dict[str, Any]:
    """Build the installed-package registry used by API and runtime UI."""
    packages = genome.list_packages()
    categories = genome.get_packages_by_category()
    cat_map = {}
    for cat, pkgs in categories.items():
        for p in pkgs:
            cat_map[p["id"]] = cat
    for pkg in packages:
        pkg["category"] = cat_map.get(pkg["id"], "other")
    return {
        "total": len(packages),
        "categories": {
            cat: [p["id"] for p in pkgs] for cat, pkgs in categories.items()
        },
        "packages": packages,
        "stats": genome.get_stats(),
    }


_CITY_LABS_SNAPSHOT_URL = "https://www.clisonix.com/api/city-labs/api/v1/labs?live=true"


@app.get("/api/ui/city-labs")
def ui_city_labs():
    """Expose the public City Labs registry to the same-origin workspace."""
    request = URLRequest(_CITY_LABS_SNAPSHOT_URL, headers={
        "Accept": "application/json",
        "User-Agent": "Neurosonic Workspace (+https://www.neurosonic.eu)",
    })
    try:
        with urlopen(request, timeout=6) as response:
            snapshot = json.loads(response.read(256 * 1024))
        labs = snapshot.get("laboratories") if isinstance(snapshot, dict) else None
        if not isinstance(labs, list) or not all(
            isinstance(lab, dict)
            and all(isinstance(lab.get(key), str) and lab[key].strip()
                    for key in ("lab_id", "name", "city", "country", "function"))
            and re.fullmatch(r"[A-Za-z0-9_]+", lab["lab_id"])
            for lab in labs
        ):
            raise ValueError("Invalid City Labs registry")
    except (URLError, OSError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="City Labs registry unavailable") from exc

    return {"laboratories": [
        {
            **{key: lab[key] for key in ("lab_id", "name", "city", "country", "function")},
            "status": lab.get("status") if lab.get("status") in ("healthy", "degraded", "unavailable") else "unverified",
            "analysis_ready": lab.get("analysis_ready") is True,
        }
        for lab in labs
    ]}


@app.get("/api/ui/runtime")
async def ui_runtime():
    """Return one live, source-backed snapshot for the Neurosonic shell."""
    return {
        "timestamp": time.time(),
        "health": await health(),
        "lightning": bridge.get_statistics(),
        "genome": _genome_runtime_payload(),
        "gram": gram_adapter.status(),
        "megalayer": megalayer_adapter.status(),
        "cloud": cloud_bridge.status(),
        "open_data": open_data_registry.stats(),
    }


@app.get("/api/open-data")
async def open_data_sources(
    country: str | None = None,
    category: str | None = None,
    q: str | None = None,
    api_only: bool = False,
    limit: int = 25,
    offset: int = 0,
):
    """Search the frozen free/open data source manifest (no network calls)."""
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    if q:
        rows = open_data_registry.search(q, limit=limit, api_only=api_only)
    else:
        rows = open_data_registry.all_sources(
            country=country,
            category=category,
            api_only=api_only,
            limit=limit,
            offset=offset,
        )
    return {
        "total": len(rows),
        "limit": limit,
        "offset": offset,
        "sources": rows,
        "stats": open_data_registry.stats(),
        "timestamp": time.time(),
    }


@app.get("/api/open-data/stats")
async def open_data_stats():
    """Statistics for the free/open data source manifest."""
    return {"timestamp": time.time(), **open_data_registry.stats()}


@app.get("/api/cloud/bridge")
async def cloud_bridge_status():
    """Expose clisonix/kloud bridge status for runtime diagnostics."""
    return cloud_bridge.status()


@app.get("/api/gram/health")
async def gram_health():
    """Expose the canonical GRAM connection state without inventing a fallback."""
    return gram_adapter.status()


@app.get("/api/megalayer/health")
async def megalayer_health():
    """Expose the canonical MegaLayer state without inventing fallback data."""
    return megalayer_adapter.status()


@app.post("/api/megalayer/process")
async def megalayer_process(req: MegaLayerProcessRequest):
    """Execute one bounded query through the canonical MegaLayer service."""
    payload = req.model_dump() if hasattr(req, "model_dump") else req.dict()
    try:
        return await run_in_threadpool(megalayer_adapter.process, payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except MegaLayerAdapterError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/gram/json")
async def gram_json(req: GramGraphRequest):
    """Forward a validated graph to the configured canonical GRAM service."""
    payload = req.model_dump() if hasattr(req, "model_dump") else req.dict()
    try:
        return gram_adapter.process_graph(payload)
    except (GramAdapterError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/compatibility/verify")
async def verify_compatibility(req: ModuleVerifyRequest):
    result = matrix.verify_module(req.module_id, req.config)
    report = matrix.generate_report(result)
    total_checks = len(result.checks) if result.checks else 0
    passed_checks = sum(1 for passed in result.checks.values() if passed)
    score = (passed_checks / total_checks) * 100 if total_checks else 0.0
    payload_hash = hashlib.sha256(
        json.dumps(
            {
                "module_id": result.module_id,
                "module_name": result.module_name,
                "compatible": result.compatible,
                "checks": result.checks,
                "violations": result.violations,
            },
            sort_keys=True,
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()
    timestamp = time.time()
    return {
        "module_id": result.module_id,
        "compatible": result.compatible,
        "score": score,
        "violations": result.violations,
        "checks": result.checks,
        "hash": payload_hash,
        "timestamp": timestamp,
        "report": report,
    }


@app.get("/api/evolution/analyze")
async def analyze_architecture():
    analysis = evolution.analyze_architecture()
    return analysis


@app.post("/api/evolution/propose")
async def propose_change(req: EvolutionProposeRequest):
    proposal = evolution.propose_new_rule(
        description=req.description,
        category=req.category,
        impact_level=req.impact_level,
    )
    return proposal


@app.get("/api/evolution/proposals")
async def get_proposals():
    return evolution.get_proposals_snapshot()


@app.post("/api/ui/design")
async def create_ui_design(req: UIDesignRequest, request: Request):
    owner_id = _resolve_trusted_owner_id(request)
    schema = ui_designer.generate_schema(
        prompt=req.prompt,
        preferences=req.preferences,
        owner_id=owner_id,
    )
    film = ui_designer.build_experience_film(
        req.prompt,
        schema,
        profile_id=req.profile_id,
        owner_id=owner_id,
    )
    save_meta = None
    if req.save:
        save_meta = personal_node_store.save_profile(req.profile_id, schema)
        film_meta = personal_node_store.save_experience_film(req.profile_id, film)
        save_meta["experience_film"] = film_meta

    return {
        "success": True,
        "profile_id": req.profile_id,
        "schema": schema,
        "experience_film": film,
        "saved": req.save,
        "storage": save_meta,
        "timestamp": time.time(),
    }


_UI_CHAT_SYSTEM_PROMPT = """You are a friendly, non-technical UI design assistant inside Neurosonic.
You talk to everyday people who have never coded and just describe, in their own words,
what personal dashboard/panel they want. Never mention JSON, schemas, APIs, or code to the user.

You must reply with ONLY a single JSON object (no markdown fences, no extra text) with this shape:
{
  "reply": "a conversational reply IN ENGLISH explaining what you built or asking a smart follow-up question",
  "title": "a short friendly title for the panel",
  "widgets": [
    {"type": "hero|timeline|status|markdown|list|counter|calendar|weather|console|image-dropzone|policy-grid|chat|links|table|chart",
     "title": "widget title", "col": 12, "content": "optional text content"}
  ]
}

Always reply in English, regardless of what language the user writes in - this
product is used by a global, English-speaking audience.
Be genuinely thoughtful, not generic: notice specifics in what the user said and
reflect them back, suggest a widget combination that actually fits their stated
goal (not just a default set), and when useful, briefly explain *why* a widget
helps them. Keep "reply" warm, creative and human - like a sharp, attentive
designer friend who's actually listening, never a robotic template.
If the request is vague, still produce a reasonable first draft of widgets and ask one smart,
specific clarifying question in "reply" (not a generic "what would you like?").
Always output valid JSON and nothing else."""


def _extract_json_object(text: str) -> dict[str, Any] | None:
    """Nxjerr objektin e parë JSON të vlefshëm nga teksti i LLM-it.

    Modelet lokale ndonjëherë shtojnë tekst përpara/pas JSON-it (p.sh.
    <think> blloqe arsyetimi). Kjo funksion gjen kllapën e parë '{' dhe
    përpiqet të parse-ojë progresivisht deri te kllapa përfundimtare '}'.
    """
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        parsed = json.loads(text[start : end + 1])
        return parsed if isinstance(parsed, dict) else None
    except (json.JSONDecodeError, ValueError):
        return None


# Chat quality guardrails: local models occasionally degrade into repetitive
# or truncated "noise" instead of a coherent answer. These are deterministic,
# measurable heuristics (not another LLM call) applied before trusting output.
# Bounded generously (not a hard "keep it short" constraint) so a genuinely
# thoughtful, detailed reply isn't chopped mid-explanation.
_UI_CHAT_MAX_REPLY_CHARS = 2000
_UI_CHAT_MAX_RETRIES = 1
_UI_CHAT_HISTORY_TURNS = 12


def _is_reply_noisy(text: str, min_unique_ratio: float = 0.5, min_words: int = 8) -> bool:
    """Detects repetitive/degraded LLM output using vocabulary diversity.

    A coherent reply of any reasonable length uses mostly distinct words
    (empirically >=0.65 unique-word ratio even for longer, naturally
    repetitive text). Degraded/looping model output collapses onto a small
    set of words and phrases repeated many times (observed ~0.25 ratio in
    real garbled responses), which this catches regardless of language.
    An absolute repeated-trigram count is used as a secondary signal for
    shorter texts where the ratio alone is less reliable.
    """
    words = re.findall(r"[\w'-]+", text.lower())
    if len(words) < min_words:
        return False

    unique_ratio = len(set(words)) / len(words)
    if unique_ratio < min_unique_ratio:
        return True

    trigrams = [" ".join(words[i : i + 3]) for i in range(len(words) - 2)]
    if trigrams:
        _, top_trigram_count = Counter(trigrams).most_common(1)[0]
        if top_trigram_count >= 4:
            return True

    return False


def _sanitize_chat_reply(text: str) -> str:
    """Trims an LLM reply to a bounded, UI-friendly length."""
    text = text.strip()
    if len(text) <= _UI_CHAT_MAX_REPLY_CHARS:
        return text
    truncated = text[:_UI_CHAT_MAX_REPLY_CHARS].rsplit(" ", 1)[0]
    return truncated.rstrip(",.;: ") + "…"


@app.post("/api/ui/chat")
async def ui_chat(req: UIChatRequest, request: Request):
    """Conversational endpoint to create/update the user's personal panel.

    Unlike /api/ui/design (which requires a technical prompt + preferences
    JSON), this endpoint accepts only the user's free-form message and
    returns a conversational reply plus the new/updated panel schema.
    """
    owner_id = _resolve_trusted_owner_id(request)
    message = req.message.strip()

    if not message:
        return {
            "success": False,
            "reply": "Tell me a bit about the panel you'd like, and we'll get started right away!",
            "profile_id": req.profile_id,
            "schema": None,
            "timestamp": time.time(),
        }

    existing = personal_node_store.load_profile(req.profile_id)
    existing_schema = existing.get("schema") if isinstance(existing, dict) else None

    history_text = "\n".join(
        f"{item.role}: {item.content}" for item in req.history[-_UI_CHAT_HISTORY_TURNS:]
    )
    context_note = (
        f"\nExisting panel title: {existing_schema.get('title')}" if existing_schema else ""
    )
    llm_prompt = (
        f"{history_text}\nuser: {message}{context_note}\n\n"
        "Respond now with the JSON object described in your instructions."
    )

    llm_result = None
    plan = None
    for attempt in range(_UI_CHAT_MAX_RETRIES + 1):
        candidate = llm_bridge.generate(llm_prompt, system=_UI_CHAT_SYSTEM_PROMPT)
        candidate_plan = _extract_json_object(candidate.text) if candidate.text else None
        llm_result = candidate
        plan = candidate_plan

        if candidate.error or not candidate_plan:
            continue

        candidate_reply = candidate_plan.get("reply")
        if isinstance(candidate_reply, str) and not _is_reply_noisy(candidate_reply):
            break
        # Noisy/repetitive reply: retry once with the same prompt before
        # accepting it (small local models sometimes recover on retry).

    llm_error = llm_result.error if llm_result is not None else "no response"
    if llm_result is None or llm_error or not plan:
        # LLM didn't respond, or returned text that wasn't valid JSON: never
        # fake success, just an honest message and the existing schema (if any).
        return {
            "success": False,
            "reply": (
                "I couldn't generate the panel this time "
                f"({llm_error or 'unformatted response'}). Please try "
                "rephrasing your request."
            ),
            "profile_id": req.profile_id,
            "schema": existing_schema,
            "llm_error": llm_error,
            "timestamp": time.time(),
        }

    widget_plan = plan.get("widgets") if isinstance(plan.get("widgets"), list) else None
    schema = ui_designer.generate_schema(
        prompt=message,
        preferences={},
        owner_id=owner_id,
        widget_plan=widget_plan,
        title_override=plan.get("title") if isinstance(plan.get("title"), str) else None,
    )
    if isinstance(existing_schema, dict) and existing_schema.get("integrations", {}).get("plugins"):
        schema["integrations"]["plugins"] = existing_schema["integrations"]["plugins"]

    save_meta = None
    film = ui_designer.build_experience_film(
        message,
        schema,
        profile_id=req.profile_id,
        owner_id=owner_id,
    )
    if req.save:
        save_meta = personal_node_store.save_profile(req.profile_id, schema)
        film_meta = personal_node_store.save_experience_film(req.profile_id, film)
        save_meta["experience_film"] = film_meta

    reply_text = plan.get("reply")
    if not isinstance(reply_text, str) or not reply_text.strip():
        reply_text = "Here's your new panel! Let me know what you'd like to change."
    elif _is_reply_noisy(reply_text):
        # Still noisy after retries: keep the (structurally valid) panel, but
        # never show garbled text to the user.
        reply_text = "Here's your new panel! (I had trouble phrasing a reply this time - let me know what you'd like to change.)"
    else:
        reply_text = _sanitize_chat_reply(reply_text)

    return {
        "success": True,
        "reply": reply_text.strip(),
        "profile_id": req.profile_id,
        "schema": schema,
        "experience_film": film,
        "saved": req.save,
        "storage": save_meta,
        "provider": llm_result.provider if llm_result else None,
        "model": llm_result.model if llm_result else None,
        "timestamp": time.time(),
    }


@app.get("/api/ui/panels")
async def list_ui_panels():
    return {
        "total": len(personal_node_store.list_profiles()),
        "profiles": personal_node_store.list_profiles(),
    }


@app.get("/api/ui/panels/{profile_id}")
async def get_ui_panel(profile_id: str):
    data = personal_node_store.load_profile(profile_id)
    if data is None:
        return {
            "success": False,
            "profile_id": profile_id,
            "error": "Profile not found",
            "timestamp": time.time(),
        }

    return {
        "success": True,
        "profile_id": profile_id,
        "panel": data,
        "timestamp": time.time(),
    }


@app.post("/api/ui/panels/{profile_id}")
async def save_ui_panel(profile_id: str, req: UIPanelSaveRequest):
    save_meta = personal_node_store.save_profile(profile_id, req.panel)
    return {
        "success": True,
        "profile_id": profile_id,
        "storage": save_meta,
        "timestamp": time.time(),
    }


@app.post("/api/ui/panels/{profile_id}/git-save")
async def save_ui_panel_to_git(profile_id: str, req: UIGitSaveRequest):
    if not req.liability_ack:
        return {
            "success": False,
            "profile_id": profile_id,
            "error": "liability_ack must be true",
            "notice": "Neurosonic is not responsible for third-party subscriptions, billing, repository access, or provider contracts.",
            "service_role": "api-support-only",
            "dna_immutable": True,
            "timestamp": time.time(),
        }

    try:
        export_meta = personal_node_store.export_profile_to_git(
            profile_id=profile_id,
            repository_path=req.repository_path,
            relative_output_path=req.relative_output_path,
            commit=req.commit,
            commit_message=req.commit_message,
        )
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        return {
            "success": False,
            "profile_id": profile_id,
            "error": str(exc),
            "notice": "User remains responsible for third-party subscriptions, contracts, permissions, and git account configuration.",
            "service_role": "api-support-only",
            "dna_immutable": True,
            "timestamp": time.time(),
        }

    return {
        "success": True,
        "profile_id": profile_id,
        "git_export": export_meta,
        "notice": "Profile saved to user-owned repository. Neurosonic provides API support only.",
        "service_role": "api-support-only",
        "dna_immutable": True,
        "timestamp": time.time(),
    }


@app.get("/api/ui/plugins/{profile_id}")
async def list_ui_plugins(profile_id: str):
    data = personal_node_store.load_profile(profile_id)
    if data is None:
        return {
            "success": False,
            "profile_id": profile_id,
            "plugins": [],
            "error": "Profile not found",
            "dna_immutable": True,
            "timestamp": time.time(),
        }

    schema = data.get("schema", {}) if isinstance(data, dict) else {}
    plugins = ui_designer.extract_plugins(schema)
    return {
        "success": True,
        "profile_id": profile_id,
        "plugins": plugins,
        "total": len(plugins),
        "dna_immutable": True,
        "timestamp": time.time(),
    }


@app.post("/api/ui/plugins/{profile_id}")
async def attach_ui_plugin(profile_id: str, req: UIPluginAttachRequest, request: Request):
    if not req.liability_ack:
        return {
            "success": False,
            "profile_id": profile_id,
            "error": "liability_ack must be true",
            "notice": "Third-party service billing and contracts remain user responsibility.",
            "dna_immutable": True,
            "timestamp": time.time(),
        }

    scope = (req.connector_scope or "general").strip().lower()
    if scope in {"banking", "finance"} and not req.sensitive_data_ack:
        return {
            "success": False,
            "profile_id": profile_id,
            "error": "sensitive_data_ack must be true for banking/finance scope",
            "notice": "User remains fully responsible for third-party financial contracts and billing.",
            "dna_immutable": True,
            "timestamp": time.time(),
        }

    try:
        _validate_plugin_address(req.address)
        _validate_plugin_metadata(req.metadata)
    except ValueError as exc:
        return {
            "success": False,
            "profile_id": profile_id,
            "error": str(exc),
            "notice": "Plugin address rejected by security policy.",
            "dna_immutable": True,
            "timestamp": time.time(),
        }

    profile = personal_node_store.load_profile(profile_id)
    if profile is None:
        owner_id = _resolve_trusted_owner_id(request)
        schema = ui_designer.generate_schema(
            prompt="Personal UI panel",
            preferences={},
            owner_id=owner_id,
        )
        profile = {
            "profile_id": profile_id,
            "schema": schema,
            "updated_at": time.time(),
        }

    schema = profile.get("schema", {}) if isinstance(profile, dict) else {}
    plugin = ui_designer.normalize_plugin(
        address=req.address,
        name=req.name,
        plugin_type=req.plugin_type,
        connector_scope=req.connector_scope,
        metadata=req.metadata,
    )
    updated_schema = ui_designer.attach_plugin_to_schema(schema, plugin)
    save_meta = personal_node_store.upsert_profile_payload(
        profile_id,
        {
            "profile_id": profile_id,
            "schema": updated_schema,
        },
    )

    return {
        "success": True,
        "profile_id": profile_id,
        "plugin": plugin,
        "storage": save_meta,
        "notice": "Plugin attached to local personal node. DNA/backend core remains immutable.",
        "service_role": "api-support-only",
        "dna_immutable": True,
        "timestamp": time.time(),
    }


@app.post("/api/lightning/scan")
async def lightning_scan(req: ScanRequest):
    result = bridge.scan(req.source, req.mode)
    return {
        "id": result.id,
        "status": result.status,
        "data": result.data,
        "source": result.source,
        "hash": result.hash,
        "confidence": result.confidence,
        "error": result.error,
        "timestamp": result.timestamp,
    }


@app.post("/api/lightning/process")
async def lightning_process(req: ProcessRequest):
    result = bridge.process(req.data, req.engine, req.ai_enhance)
    return {
        "id": result.id,
        "status": result.status,
        "data": result.data,
        "hash": result.hash,
        "confidence": result.confidence,
        "error": result.error,
        "timestamp": result.timestamp,
    }


@app.post("/api/lightning/print")
async def lightning_print(req: PrintRequest):
    result = bridge.print_result(req.data, req.quality)
    return {
        "id": result.id,
        "status": result.status,
        "data": result.data,
        "source": result.source,
        "hash": result.hash,
        "confidence": result.confidence,
        "error": result.error,
        "timestamp": result.timestamp,
    }


@app.post("/api/lightning/pipeline")
async def lightning_pipeline(req: PipelineRequest):
    result = bridge.execute_pipeline(
        req.source, req.scan_mode, req.process_engine, req.print_quality
    )
    return result


@app.post("/api/lightning/batch")
async def lightning_batch(req: BatchRequest):
    result = bridge.batch_process(req.sources)
    return result


@app.get("/api/lightning/stats")
async def lightning_stats():
    return bridge.get_statistics()


@app.get("/api/lightning/profile")
async def lightning_profile():
    return bridge.get_profile()


@app.post("/api/data/selten/discover")
async def selten_daten_discover(req: SeltenDatenRequest):
    return selten_analyzer.detect_rare(
        records=req.records,
        key_fields=req.key_fields,
        rarity_threshold=req.rarity_threshold,
        min_occurrences=req.min_occurrences,
    )


@app.post("/api/data/pliris/filter")
async def pliris_daten_filter(req: PlirisDatenRequest):
    return pliris_filter.filter_protocol_free(req.records)


@app.post("/api/self-learning/cycle")
async def self_learning_cycle(req: SelfLearningCycleRequest):
    selected_engine = _resolve_processing_engine(
        explicit_engine=req.engine,
        task_type=req.task_type,
        prompt=req.goal,
        context=req.context,
    )

    def _engine_callback(prompt: str, engine_name: str) -> dict[str, Any]:
        engine = ProcessingEngine(engine_name)
        result = bridge.process(prompt, engine, req.ai_enhance)
        if result.error or result.status == "error":
            return {
                "success": False,
                "status": "service_unavailable",
                "error": result.error or "Processing failed",
                "engine": engine.value,
                "timestamp": time.time(),
            }

        response_text = ""
        if isinstance(result.data, (dict, list)):
            response_text = json.dumps(result.data, ensure_ascii=False)
        elif result.data is None:
            response_text = ""
        else:
            response_text = str(result.data)

        return {
            "success": True,
            "status": result.status,
            "response": response_text,
            "hash": result.hash,
            "confidence": result.confidence,
            "engine": engine.value,
            "timestamp": time.time(),
        }

    return self_learning.create_cycle(
        goal=req.goal,
        context=req.context,
        llm_engine=selected_engine.value,
        engine_callback=_engine_callback,
    )


@app.get("/api/self-learning/cycles")
async def self_learning_cycles(limit: int = 20):
    return self_learning.get_cycles(limit=limit)


_SHELL_PRODUCT_OVERVIEW = {
    "en": (
        "Neurosonic is an AI workspace by Clisonix. In Think, I can explain a topic, summarize text you "
        "provide, or help draft and compare ideas. Recent turns provide context and you can inspect the "
        "execution trace. Knowledge lists registered modules. In Clinical & Research, you can check the "
        "structure of a de-identified EDF or EDF+ EEG file locally in your browser."
    ),
    "de": (
        "Neurosonic ist der KI-Arbeitsbereich von Clisonix. In Think kann ich Themen erklären, eingefügten "
        "Text zusammenfassen und beim Schreiben oder Vergleichen von Ideen helfen. Du kannst im selben Chat "
        "nachfragen und den Ausführungsverlauf öffnen. Unter Knowledge findest du registrierte Module. "
        "In Clinical & Research kannst du die Struktur einer de-identifizierten EDF- oder EDF+-EEG-Datei "
        "direkt im Browser prüfen."
    ),
    "sq": (
        "Neurosonic është hapësira e punës me AI e Clisonix. Te Think mund të të shpjegoj një temë, të "
        "përmbledh tekstin që sjell ose të të ndihmoj të shkruash e të krahasosh ide. Mund të bësh pyetje "
        "pasuese në të njëjtën bisedë dhe të shohësh gjurmën e ekzekutimit. Te Knowledge gjen modulet e "
        "regjistruara. Te Clinical & Research mund të kontrollosh strukturën e një skedari EEG pa të dhëna "
        "identifikuese, në formatin EDF ose EDF+, brenda shfletuesit."
    ),
}

_SHELL_PRODUCT_QUESTIONS = {
    "de": (
        r"wer bist du|was ist neurosonic(?: ai)?|was (?:machst|kannst) du(?: alles)?|"
        r"wie kann?st du mir helfen|wie kann?st du mich (?:unterstutzen|unterschtuzen)|"
        r"(?:ich brauche )?unterstutzung bei der nutzung von (?:neurosonic|eurosonic)"
        r"(?: oder brauchen sie informationen daruber)?"
    ),
    "sq": (
        r"kush je(?: ti)?|cfare (?:eshte|ben) neurosonic(?: ai)?|cfare (?:eshte|ben)(?: cfare ben)?|"
        r"cfare mund te besh|si mund te me ndihmosh"
    ),
    "en": (
        r"who are you|what (?:is|does) neurosonic(?: ai)?(?: do)?|what (?:can you do|do you do)|"
        r"how can you help(?: me)?"
    ),
}


def _shell_product_reply(prompt: str) -> tuple[str, str, str] | None:
    """Cover greetings and direct product questions without changing other requests."""
    plain = unicodedata.normalize("NFKD", prompt.casefold())
    plain = " ".join(re.sub(r"[^\w\s]", " ", "".join(
        char for char in plain if not unicodedata.combining(char)
    )).split())
    if re.fullmatch(r"guten (?:tag|morgen|abend)(?: (?:neurosonic|eurosonic)(?: ai)?)?", plain):
        greeting = " ".join(plain.split()[:2]).title()
        return "greeting", "de", f"{greeting}! Ich bin Neurosonic AI. Wie kann ich dir helfen?"
    for language, questions in _SHELL_PRODUCT_QUESTIONS.items():
        if re.fullmatch(questions, plain):
            return "product_help", language, _SHELL_PRODUCT_OVERVIEW[language]

    if re.search(r"\b(?:festival|konzert|concert|airline)\b", plain):
        return None
    direct_product_questions = {
        "de": r"(?:was ist|was macht|wie hilft|wie kann(?:st)? du).*neurosonic",
        "sq": r"(?:cfare eshte|cfare ben|si mund te me ndihmosh|kush je).*neurosonic",
        "en": r"(?:what is|what does|how can|who are you).*neurosonic",
    }
    for language, pattern in direct_product_questions.items():
        if re.search(pattern, plain):
            return "product_help", language, _SHELL_PRODUCT_OVERVIEW[language]
    return None


_SHELL_THINK_SYSTEM_PROMPT = (
    "You are the assistant inside Neurosonic Workspace by Clisonix. "
    "When the user asks how you can help or how to use this workspace, explain Neurosonic's features. "
    "Distinguish Neurosonic from other organizations or products. An explicit question about a separate "
    "entity can be answered on its own. Honor recognizable spelling variations in the user's language. "
    "Think carefully before answering. For non-trivial questions, reason step by "
    "step internally, weigh alternatives, and check your own logic before giving "
    "the final answer - but present only the polished conclusion and the "
    "reasoning the user actually needs, not raw scratch notes. "
    "Be substantive and specific rather than generic: give concrete details, "
    "examples, edge cases, and trade-offs when they add real value, instead of "
    "vague platitudes. When the request is creative (writing, brainstorming, "
    "naming, storytelling), be genuinely imaginative and original - avoid the "
    "most obvious or cliche answer. When the request is technical or factual, "
    "prioritize correctness and precision over sounding impressive; if you are "
    "not sure of something, say so plainly rather than inventing a confident "
    "answer. Match the depth of your answer to the complexity of the question: "
    "a quick question deserves a quick, clear answer; a hard problem deserves a "
    "thorough one. "
    "Reply in the user’s language unless they ask for another. When asked to analyze "
    "a specific system or policy without the relevant evidence, ask for that evidence. "
    + _SHELL_PRODUCT_OVERVIEW["en"]
)


def _shell_registry_context(prompt: str) -> list[dict[str, str]]:
    """Select context from the same package registry that the shell exposes."""
    tokens = set(re.findall(r"[\w-]+", prompt.casefold()))
    if not tokens.intersection({"neurosonic", "genome", "hvo", "modules", "modulet", "paketat"}) and not any(
        token.startswith("ngi-") for token in tokens
    ):
        return []

    matches = []
    for package in _genome_runtime_payload()["packages"]:
        name = package["name"]
        package_tokens = set(re.findall(r"[\w-]+", name.casefold())) - {"engine", "service", "neurosonic"}
        if tokens.intersection(package_tokens) or package["id"].casefold() in tokens:
            matches.append({key: package[key] for key in ("id", "name", "category", "version", "description")})
    return matches[:5]


def _shell_open_data_context(prompt: str) -> list[dict[str, Any]]:
    """Select free/open data sources from the frozen registry for the shell."""
    tokens = set(re.findall(r"[\w-]+", prompt.casefold()))
    data_cues = {
        "data",
        "datasets",
        "dataset",
        "sources",
        "source",
        "api",
        "apis",
        "statistics",
        "stats",
        "registry",
        "portal",
        "open-data",
        "open",
        "dataset",
        "burim",
        "burime",
        "te",
        "dhena",
        "statistika",
        "regjistri",
    }
    if not tokens.intersection(data_cues):
        return []
    query = " ".join(sorted(t for t in tokens if len(t) >= 3 and t not in data_cues))
    if not query:
        return []
    matches = open_data_registry.search(query, limit=5)
    return [
        {
            "name": source.get("name"),
            "url": source.get("url"),
            "category": source.get("category"),
            "country": source.get("country"),
            "description": source.get("description"),
            "api_available": source.get("api_available", False),
        }
        for source in matches
    ]


def _shell_open_data_battalion(prompt: str) -> dict[str, Any]:
    """Dispatch a real, local, evidence-backed open-data search for the shell.

    The shape mirrors the OS-CLX operational hierarchy (user -> Brigade ->
    Battalion -> Toga): the source registry is a *Brigade*, the queryable
    manifest search is a *Battalion*, and each matched source with its name,
    URL, category and country is a *Toga*. No simulated results are produced:
    when the registry has no match, the response says so explicitly.
    """
    tokens = set(re.findall(r"[\w-]+", prompt.casefold()))
    data_cues = {
        "data",
        "datasets",
        "dataset",
        "sources",
        "source",
        "api",
        "apis",
        "statistics",
        "stats",
        "registry",
        "portal",
        "open-data",
        "open",
        "burim",
        "burime",
        "dhena",
        "statistika",
        "regjistri",
    }
    if not tokens.intersection(data_cues):
        return {"engaged": False, "brigades": []}
    query = " ".join(sorted(t for t in tokens if len(t) >= 3 and t not in data_cues))
    if not query:
        return {"engaged": False, "brigades": []}
    matches = open_data_registry.search(query, limit=5)
    togas = [
        {
            "id": f"toga-{index}",
            "label": source.get("name", ""),
            "url": source.get("url", ""),
            "country": source.get("country", ""),
            "category": source.get("category", ""),
            "api_available": source.get("api_available", False),
            "evidence": "open_data_manifest",
        }
        for index, source in enumerate(matches, start=1)
    ]
    return {
        "engaged": True,
        "query": query,
        "brigades": [
            {
                "name": "OpenDataRegistryBrigade",
                "source": "backend/data/open_data_sources.json",
                "battalions": [
                    {
                        "name": "manifest_search_battalion",
                        "togas": togas,
                    }
                ],
                "matched": len(togas),
            }
        ],
    }


@app.post("/api/shell/think")
async def shell_think(req: ShellThinkRequest):
    started_at = time.time()
    counter = time.perf_counter()
    prompt = req.prompt.strip()
    input_hash = hashlib.sha256(prompt.encode("utf-8")).hexdigest() if prompt else ""
    steps: list[dict[str, Any]] = []

    def record(name, started, *, status="ok", entered=True, output_hash="", details=None):
        duration = (time.perf_counter() - started) * 1000 if entered else 0
        steps.append(_trace_step(name, f"pipeline.{name}", entered, status, duration, input_hash, output_hash, details))

    def reply(
        status,
        *,
        text="",
        error=None,
        engine=None,
        generation=None,
        intent=None,
        bridge_result=None,
        model_result=None,
        context=None,
        data_context=None,
        data_battalion=None,
        echo=False,
    ):
        timestamp = time.time()
        elapsed = (time.perf_counter() - counter) * 1000
        success = error is None
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest() if text else ""
        if success:
            record("response", time.perf_counter(), output_hash=digest, details={"length": len(text)})
        result = {
            "success": success,
            "status": status,
            "response": text if success else "",
            "hash": bridge_result.hash if bridge_result else None,
            "confidence": bridge_result.confidence if bridge_result else None,
            "engine": engine,
            "router": engine,
            "provider": model_result.provider if model_result else None,
            "model": model_result.model if model_result else None,
            "execution": "completed" if success else status,
            "generation": generation,
            "generated_tokens": model_result.tokens if model_result else None,
            "intent": intent,
            "latency_ms": elapsed,
            "timestamp": timestamp,
            "verified": False,
            "verification": {
                "integrity_verified": False,
                "source_verified": False,
                "reasoning_validated": success and generation == "model",
            },
            "trace": {
                "trace_id": trace_id,
                "engine": engine,
                "started_at": started_at,
                "finished_at": timestamp,
                "elapsed_ms": elapsed,
                "input_hash": input_hash,
                "output_hash": digest,
                "echo_detected": echo,
                "pipeline": steps,
            },
            "sources": (["/api/genome"] if context else [])
            + (["/api/open-data"] if data_context else []),
            "open_data_battalion": data_battalion,
        }
        if error is not None:
            result["error"] = error
            if model_result:
                result["raw_response"] = text
        return result

    trace_id = uuid.uuid4().hex
    record("ui_prompt", counter, status="ok" if prompt else "failed", details={"length": len(prompt)})
    if not prompt:
        return reply("error", error="Prompt is empty")

    automatic = req.engine is None and (req.task_type or "auto").strip().lower() == "auto"
    product_reply = _shell_product_reply(prompt) if automatic else None
    pipeline = ThinkingPipeline()
    _, detected = pipeline.inspect_prompt(prompt)
    intent = {"type": detected["type"], "language": detected["language"] if detected["language"] == "sq" else None}
    if product_reply:
        intent = {"type": product_reply[0], "language": product_reply[1]}
    for stage in pipeline.steps:
        name = stage.name.lower()
        details = intent if name == "intent" else {"words": stage.output_data["words"]}
        steps.append(_trace_step(name, f"pipeline.{name}", True, "ok", stage.duration * 1000,
                                 input_hash, "", details))

    started = time.perf_counter()
    if product_reply:
        record("planner", started, details={"route": "local_conversation"})
        return reply("processed", text=product_reply[2], engine="local",
                     generation="local_conversation", intent=intent)
    if detected["greeting"] and automatic:
        record("planner", started, details={"route": "local_conversation"})
        greeting = {
            "mirëmëngjes": "Mirëmëngjes!", "miremengjes": "Mirëmëngjes!",
            "mirëmbrëma": "Mirëmbrëma!", "mirembrema": "Mirëmbrëma!",
            "përshëndetje": "Përshëndetje!", "pershendetje": "Përshëndetje!", "tung": "Tung!",
        }.get(detected["greeting"], "Mirëdita!")
        return reply("processed", text=f"{greeting} Jam Neurosonic AI. Si mund të të ndihmoj sot?",
                     engine="local", generation="local_conversation", intent=intent)

    selected = _resolve_processing_engine(req.engine, req.task_type, prompt)
    record("planner", started, details={"route": selected.value})
    started = time.perf_counter()
    history = [message.model_dump() for message in req.history if message.content.strip()]
    record("memory", started, entered=bool(history), status="ok" if history else "skipped",
           details={"scope": "current_conversation", "messages": len(history)})

    started = time.perf_counter()
    context = _shell_registry_context(prompt)
    data_context = _shell_open_data_context(prompt)
    data_battalion = _shell_open_data_battalion(prompt)
    record(
        "knowledge",
        started,
        status="ok" if context or data_context else "no_matches",
        details={
            "registry_packages": len(context),
            "open_data_sources": len(data_context),
            "open_data_battalions": len(data_battalion.get("brigades", [])),
        },
    )

    started = time.perf_counter()
    bridge_result = await run_in_threadpool(bridge.process, prompt, selected, True)
    failed = bridge_result.error or bridge_result.status == "error"
    record("bridge_process", started, status="error" if failed else "ok",
           output_hash=bridge_result.hash or "", details={"engine": selected.value})
    if failed:
        return reply("service_unavailable", error=bridge_result.error or "Processing failed",
                     engine=selected.value, intent=intent, bridge_result=bridge_result)

    system = _SHELL_THINK_SYSTEM_PROMPT
    if intent["language"] == "sq":
        system += " The latest request is likely Albanian. Handle unaccented Albanian spellings and answer in Albanian unless instructed otherwise."
    if context:
        system += " Matching records from the public Neurosonic Genome registry: " + json.dumps(context, ensure_ascii=False)
    if data_context:
        system += (
            " Matching free/open data sources from the Neurosonic Open Data registry: "
            + json.dumps(data_context, ensure_ascii=False)
        )

    started = time.perf_counter()
    generation_params = _generation_params_for_engine(selected)
    model_result = await run_in_threadpool(
        llm_bridge.generate,
        prompt,
        system=system,
        history=history or None,
        **generation_params,
    )
    record("llm_generate", started, status="error" if model_result.error else "ok",
           details={"provider": model_result.provider, "model": model_result.model})

    started = time.perf_counter()
    output = model_result.text.strip()
    echo = bool(output) and _normalize_for_echo(output) == _normalize_for_echo(prompt)
    error = model_result.error or ("Echo response detected" if echo else None)
    if not output and error is None:
        error = "No model response"
    record("validator", started, status="failed" if error else "ok",
           details={"checks": ["non_empty_output", "anti_echo"]})

    return reply(
        "degraded" if echo else "failed" if error else bridge_result.status,
        text=output,
        error=error,
        engine=selected.value,
        generation="model",
        intent=intent,
        bridge_result=bridge_result,
        model_result=model_result,
        context=context,
        data_context=data_context,
        data_battalion=data_battalion,
        echo=echo,
    )


# ========================================================================
# Main
# ========================================================================

if __name__ == "__main__":
    import uvicorn

    print("\n🔌 Neurosonic Backend API duke u nisur...")
    host = os.environ.get("NEUROSONIC_HOST", "127.0.0.1")
    port = int(os.environ.get("NEUROSONIC_PORT", "8000"))
    print(f"   Backend listening on {host}:{port}\n")
    uvicorn.run(app, host=host, port=port, reload=False)
