"""File-backed account management with optional legacy pool export."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Iterable, Optional

from twscrape.accounts_pool import AccountsPool

from .config import ACCOUNTS_DIR, LEGACY_DB_PATH, PROFILES_DIR
from .models import AccountRecord


class AccountManager:
    def __init__(self, accounts_dir: Path = ACCOUNTS_DIR, profiles_dir: Path = PROFILES_DIR):
        self.accounts_dir = accounts_dir
        self.profiles_dir = profiles_dir
        self._accounts: Dict[str, AccountRecord] = {}

    def load(self) -> None:
        self._accounts.clear()
        for path in self.accounts_dir.glob("*.json"):
            rec = AccountRecord.from_file(path)
            rec.profile_path = rec.profile_path or (self.profiles_dir / rec.username)
            rec.browser_profile = str(rec.profile_path)
            rec.profile_path.mkdir(parents=True, exist_ok=True)
            self._accounts[rec.username] = rec

    @property
    def accounts(self) -> Dict[str, AccountRecord]:
        if not self._accounts:
            self.load()
        return self._accounts

    def list_active(self) -> list[AccountRecord]:
        return [acc for acc in self.accounts.values() if acc.is_active()]

    def get(self, username: str) -> Optional[AccountRecord]:
        return self.accounts.get(username)

    async def materialize_pool(self, reset: bool = False) -> AccountsPool:
        """Create a legacy AccountsPool backed by sqlite for the core module.

        The sqlite file is treated as ephemeral. The JSON files remain the
        single source of truth.
        """
        if reset and LEGACY_DB_PATH.exists():
            LEGACY_DB_PATH.unlink()

        pool = AccountsPool(db_file=str(LEGACY_DB_PATH))
        # ensure migration runs
        await pool.get_all()

        for acc in self.list_active():
            await pool.add_account(**acc.to_pool_kwargs())
            await pool.set_active(acc.username, True)
        return pool

    async def ensure_accounts_ready(self) -> AccountsPool:
        if not self.accounts:
            self.load()
        return await self.materialize_pool(reset=False)

    def upsert_account(self, record: AccountRecord) -> Path:
        path = self.accounts_dir / f"{record.username}.json"
        payload = {
            "username": record.username,
            "cookies": record.cookies,
            "user_agent": record.user_agent,
            "proxy": record.proxy,
            "profile_path": str(record.profile_path) if record.profile_path else None,
            "status": record.status,
            "meta": record.meta,
        }
        path.write_text(json.dumps(payload, indent=2))
        self._accounts[record.username] = record
        return path


async def bootstrap_accounts(records: Iterable[AccountRecord]) -> AccountsPool:
    mgr = AccountManager()
    mgr.load()
    for rec in records:
        mgr.upsert_account(rec)
    return await mgr.ensure_accounts_ready()
