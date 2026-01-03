"""File-based proxy loader and simple validator."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Dict, Optional

import httpx

from .config import PROXIES_DIR
from .models import ProxyRecord


class ProxyManager:
    def __init__(self, proxies_dir: Path = PROXIES_DIR):
        self.proxies_dir = proxies_dir
        self._proxies: Dict[str, ProxyRecord] = {}

    def load(self) -> None:
        self._proxies.clear()
        for path in self.proxies_dir.glob("*.json"):
            rec = ProxyRecord.from_file(path)
            self._proxies[rec.name] = rec

    @property
    def proxies(self) -> Dict[str, ProxyRecord]:
        if not self._proxies:
            self.load()
        return self._proxies

    def get(self, name_or_url: Optional[str]) -> Optional[ProxyRecord]:
        if not name_or_url:
            return None
        if name_or_url in self.proxies:
            return self.proxies[name_or_url]
        # treat as raw url
        return ProxyRecord(name=name_or_url, url=name_or_url)

    async def validate(self, proxy: ProxyRecord, timeout: float = 5.0) -> bool:
        url = "https://httpbin.org/ip"
        try:
            async with httpx.AsyncClient(proxies=proxy.url, timeout=timeout, verify=False) as client:
                rep = await client.get(url)
                return rep.status_code == 200
        except Exception:
            return False

    async def validate_all(self) -> dict:
        results = {}
        for name, proxy in self.proxies.items():
            results[name] = await self.validate(proxy)
        return results
