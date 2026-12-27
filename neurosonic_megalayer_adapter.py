"""Client for the canonical Clisonix MegaLayer service."""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


class MegaLayerAdapterError(RuntimeError):
    """Raised when the configured canonical MegaLayer service cannot respond."""


class CanonicalMegaLayerAdapter:
    """Read-only status client and bounded query adapter for MegaLayer."""

    def __init__(self, base_url: str | None = None, timeout_seconds: float = 15.0):
        configured_url = (
            base_url
            if base_url is not None
            else os.environ.get("NEUROSONIC_MEGALAYER_BASE_URL", "")
        )
        self.base_url = configured_url.strip().rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._validate_base_url()

    @property
    def configured(self) -> bool:
        return bool(self.base_url)

    def status(self) -> dict[str, Any]:
        if not self.configured:
            return {
                "configured": False,
                "available": False,
                "service": "canonical-megalayer",
                "reason": "NEUROSONIC_MEGALAYER_BASE_URL is not configured",
            }

        try:
            health = self._request_json("/health")
            runtime = self._request_json("/status")
        except MegaLayerAdapterError as exc:
            return {
                "configured": True,
                "available": False,
                "service": "canonical-megalayer",
                "endpoint": self.base_url,
                "reason": str(exc),
            }

        health_state = str(health.get("status", "")).lower()
        runtime_state = str(runtime.get("status", "")).lower()
        available = (
            health_state in {"ok", "healthy", "running"}
            and runtime_state in {"ok", "healthy", "running"}
        )
        return {
            "configured": True,
            "available": available,
            "service": runtime.get("service", "canonical-megalayer"),
            "endpoint": self.base_url,
            "source": {
                "health": health,
                "runtime": runtime,
            },
        }

    def process(self, payload: dict[str, Any]) -> dict[str, Any]:
        query = payload.get("query")
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query is required")
        if len(query) > 10_000:
            raise ValueError("query exceeds the 10000 character limit")
        if not self.configured:
            raise MegaLayerAdapterError(
                "NEUROSONIC_MEGALAYER_BASE_URL is not configured"
            )

        normalized = {"query": query.strip()}
        return self._request_json("/process", normalized)

    def _validate_base_url(self) -> None:
        if not self.base_url:
            return
        parsed = urlparse(self.base_url)
        if parsed.scheme not in {"https", "http"} or not parsed.netloc:
            raise ValueError(
                "NEUROSONIC_MEGALAYER_BASE_URL must be an absolute HTTP(S) URL"
            )

    def _request_json(
        self, path: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        request = Request(
            f"{self.base_url}{path}",
            data=body,
            headers={"Content-Type": "application/json"} if body else {},
            method="POST" if body is not None else "GET",
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                decoded = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, ValueError) as exc:
            raise MegaLayerAdapterError(str(exc)) from exc
        if not isinstance(decoded, dict):
            raise MegaLayerAdapterError(
                "canonical MegaLayer service returned a non-object JSON response"
            )
        return decoded
