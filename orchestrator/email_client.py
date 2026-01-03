"""HTTP mail API helper for fetching confirmation codes."""

from __future__ import annotations

import os
import re
from typing import Optional

import httpx

CODE_RE = re.compile(r"\b(\d{5,8})\b")


def _extract_code(subject: str | None, body_text: str | None) -> Optional[str]:
    for text in (subject or "", body_text or ""):
        m = CODE_RE.search(text)
        if m:
            return m.group(1)
    return None


def _try_firstmail(email: str) -> Optional[str]:
    base = os.getenv("EMAIL_API_BASE")
    token = os.getenv("EMAIL_API_TOKEN")
    if not base or "firstmail" not in base:
        return None
    url = base.rstrip("/") + "/messages"
    params = {"email": email, "limit": 1}
    if token:
        params["api_token"] = token
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json().get("data") or {}
            msgs = data.get("messages") or data.get("data") or []
            if not msgs:
                return None
            msg = msgs[0]
            code = _extract_code(msg.get("subject"), msg.get("body_text") or msg.get("body_html"))
            return code
    except Exception:
        return None


def fetch_latest_code_via_api(email: str, password: str, folder: str = "INBOX") -> Optional[str]:
    # First, try Firstmail-style GET API if configured
    code = _try_firstmail(email)
    if code:
        return code

    base = os.getenv("EMAIL_API_BASE")
    token = os.getenv("EMAIL_API_TOKEN")
    if not base:
        return None
    url = base.rstrip("/") + "/email/messages/latest"
    payload = {"email": email, "password": password, "folder": folder}
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json().get("data") or {}
            code = _extract_code(data.get("subject"), data.get("body_text") or data.get("body_html"))
            return code
    except Exception:
        return None
