"""File-based proxy loader and simple validator (root-level)."""

from __future__ import annotations

import httpx
import asyncio
from pathlib import Path
from typing import Dict, Optional, Tuple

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
        return ProxyRecord(name=name_or_url, url=name_or_url)

    async def validate(self, proxy: ProxyRecord, timeout: float = 6.0, url: str = "http://httpbin.org/ip") -> Tuple[bool, str]:
        """Перевірка проксі з поверненням причини помилки.

        Використовує параметр `proxy` (сумісний з більшістю версій httpx), щоб
        уникнути помилки про невідомий аргумент `proxies`.
        """
        try:
            async with httpx.AsyncClient(proxy=proxy.url, timeout=timeout, verify=False) as client:
                rep = await client.get(url)
                if rep.status_code == 200:
                    return True, "OK"
                return False, f"HTTP {rep.status_code}"
        except Exception as exc:
            return False, str(exc)

    async def validate_all(self, concurrency: int = 25, timeout: float = 6.0, url: str = "http://httpbin.org/ip") -> dict:
        results: dict[str, Tuple[bool, str]] = {}
        sem = asyncio.Semaphore(concurrency)

        async def _one(name: str, proxy: ProxyRecord):
            async with sem:
                ok, reason = await self.validate(proxy, timeout=timeout, url=url)
                results[name] = (ok, reason)

        await asyncio.gather(*[_one(n, p) for n, p in self.proxies.items()])
        return results
