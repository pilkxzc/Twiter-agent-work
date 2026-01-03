"""Data models shared by the orchestration and browser layers.

These are intentionally minimal so they can be safely serialized to JSON files
without introducing extra dependencies or storage engines.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Literal, Optional

TaskType = Literal["like", "retweet", "view"]


@dataclass
class AccountRecord:
    username: str
    cookies: str
    user_agent: str
    proxy: Optional[str] = None
    profile_path: Optional[Path] = None
    status: str = "active"
    browser_profile: Optional[str] = None
    meta: dict = field(default_factory=dict)

    @classmethod
    def from_file(cls, path: Path) -> "AccountRecord":
        data = json.loads(path.read_text())
        profile_path = data.get("profile_path") or data.get("browser_profile")
        return cls(
            username=data["username"],
            cookies=data["cookies"],
            user_agent=data.get("user_agent", ""),
            proxy=data.get("proxy"),
            profile_path=Path(profile_path) if profile_path else None,
            status=data.get("status", "active"),
            browser_profile=data.get("browser_profile"),
            meta=data.get("meta", {}),
        )

    def is_active(self) -> bool:
        return self.status.lower() == "active"

    def to_pool_kwargs(self) -> dict:
        """Return the kwargs expected by the legacy AccountsPool.add_account.

        Password/email fields are dummy because cookie-based auth is used.
        """
        dummy_password = self.meta.get("password", "placeholder_pass")
        dummy_email = self.meta.get("email", f"{self.username}@example.com")
        dummy_email_pass = self.meta.get("email_password", "placeholder_email_pass")
        return {
            "username": self.username,
            "password": dummy_password,
            "email": dummy_email,
            "email_password": dummy_email_pass,
            "user_agent": self.user_agent,
            "proxy": self.proxy,
            "cookies": self.cookies,
        }


@dataclass
class ProxyRecord:
    name: str
    url: str
    kind: str = "http"
    meta: dict = field(default_factory=dict)

    @classmethod
    def from_file(cls, path: Path) -> "ProxyRecord":
        data = json.loads(path.read_text())
        return cls(
            name=data.get("name") or path.stem,
            url=data["url"],
            kind=data.get("kind", "http"),
            meta=data.get("meta", {}),
        )


@dataclass
class TaskRecord:
    id: str
    type: TaskType
    target: str
    account: Optional[str] = None
    status: str = "pending"
    retries: int = 0
    max_retries: int = 3
    delay_seconds: float = 0.0
    view_seconds: int = 12
    scrolls: int = 2
    scroll_pause: float = 2.5
    meta: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.utcnow)

    @classmethod
    def from_file(cls, path: Path) -> "TaskRecord":
        data = json.loads(path.read_text())
        return cls(
            id=str(data.get("id") or path.stem),
            type=data["type"],
            target=data["target"],
            account=data.get("account"),
            status=data.get("status", "pending"),
            retries=int(data.get("retries", 0)),
            max_retries=int(data.get("max_retries", 3)),
            delay_seconds=float(data.get("delay_seconds", 0)),
            view_seconds=int(data.get("view_seconds", 12)),
            scrolls=int(data.get("scrolls", 2)),
            scroll_pause=float(data.get("scroll_pause", 2.5)),
            meta=data.get("meta", {}),
        )

    def should_retry(self) -> bool:
        return self.retries < self.max_retries

    def bump_retry(self) -> None:
        self.retries += 1
        self.status = "retrying"

    def mark_done(self) -> None:
        self.status = "done"

    def mark_failed(self, reason: str | None = None) -> None:
        self.status = "failed"
        if reason:
            self.meta["error"] = reason
``