#!/usr/bin/env python3
"""Verify that public SPP hostnames serve the Lightning SPP app after deploy."""

from __future__ import annotations

import re
import sys
import time
import urllib.error
import urllib.request

ORIGINS = ("https://scanprocessprint.com", "https://www.scanprocessprint.com")
TITLE = re.compile(r"<title>\s*Lightning SPP\s*\|", re.IGNORECASE)


def fetch(url: str) -> bytes:
    request = urllib.request.Request(
        url, headers={"Cache-Control": "no-cache", "Pragma": "no-cache"}
    )
    with urllib.request.urlopen(request, timeout=12) as response:
        if not 200 <= response.status < 300:
            raise RuntimeError(f"{url} returned HTTP {response.status}")
        return response.read()


def verify(origin: str) -> None:
    last_error: Exception | None = None
    for attempt in range(1, 11):
        try:
            html = fetch(origin + "/").decode("utf-8", errors="replace")
            if not TITLE.search(html) or "Neurosonic" in html:
                raise RuntimeError(f"{origin}/ did not serve the Lightning SPP homepage")
            health = fetch(origin + "/api/health")
            if not health or health.lstrip().startswith(b"<!doctype html"):
                raise RuntimeError(f"{origin}/api/health did not return an API response")
            print(f"PASS {origin}: Lightning SPP identity and API health")
            return
        except (OSError, RuntimeError, urllib.error.URLError) as exc:
            last_error = exc
            if attempt < 10:
                time.sleep(3)
    raise RuntimeError(f"public SPP verification failed for {origin}: {last_error}")


if __name__ == "__main__":
    try:
        for host in ORIGINS:
            verify(host)
    except Exception as exc:
        print(f"FAIL {exc}", file=sys.stderr)
        raise SystemExit(1)
