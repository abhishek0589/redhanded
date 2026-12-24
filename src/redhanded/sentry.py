"""Fetch the latest event of a Sentry issue (stdlib only).

Needs ``SENTRY_AUTH_TOKEN`` with ``event:read`` scope. Self-hosted Sentry:
set ``SENTRY_BASE_URL`` (default https://sentry.io).
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from typing import Any

_PATTERNS = [
    re.compile(r"https?://(?P<org>[\w-]+)\.sentry\.io/issues/(?P<issue>\d+)"),
    re.compile(r"https?://[^/]+/organizations/(?P<org>[\w-]+)/issues/(?P<issue>\d+)"),
]


def parse_issue_url(url: str) -> tuple[str, str]:
    for pattern in _PATTERNS:
        m = pattern.search(url)
        if m:
            return m["org"], m["issue"]
    raise ValueError(f"not a Sentry issue URL: {url}")


def latest_event(url: str, token: str | None = None) -> dict[str, Any]:
    org, issue = parse_issue_url(url)
    token = token or os.environ.get("SENTRY_AUTH_TOKEN")
    if not token:
        raise RuntimeError("set SENTRY_AUTH_TOKEN (event:read scope) to fetch Sentry issues")
    base = os.environ.get("SENTRY_BASE_URL", "https://sentry.io").rstrip("/")
    if not base.startswith(("https://", "http://")):
        raise ValueError("SENTRY_BASE_URL must be an http(s) URL")
    req = urllib.request.Request(  # noqa: S310 - scheme checked above
        f"{base}/api/0/organizations/{org}/issues/{issue}/events/latest/",
        headers={"Authorization": f"Bearer {token}", "User-Agent": "redhanded"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - scheme checked above
        return json.loads(resp.read().decode())
