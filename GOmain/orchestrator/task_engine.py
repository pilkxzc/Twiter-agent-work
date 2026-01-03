"""Lightweight task scheduler backed by JSON files."""

from __future__ import annotations

import asyncio
import random
from pathlib import Path
from typing import Callable, Iterable, List, Optional

from .config import DEFAULT_DELAY_RANGE, DEFAULT_HEADLESS, DEFAULT_MAX_CONCURRENT, TASKS_DIR
from .core_adapter import CoreAdapter
from .models import TaskRecord
from .account_manager import AccountManager
from .proxy_manager import ProxyManager
from .browser import BrowserView


class TaskEngine:
    def __init__(
        self,
        account_manager: AccountManager,
        proxy_manager: ProxyManager,
        headless: bool = DEFAULT_HEADLESS,
        max_concurrent: int = DEFAULT_MAX_CONCURRENT,
    ):
        self.account_manager = account_manager
        self.proxy_manager = proxy_manager
        self.headless = headless
        self.max_concurrent = max_concurrent
        self.tasks: List[TaskRecord] = []

    def load_tasks(self, directory: Path = TASKS_DIR) -> List[TaskRecord]:
        self.tasks = [TaskRecord.from_file(path) for path in directory.glob("*.json")]
        return self.tasks

    async def run(self) -> None:
        if not self.tasks:
            self.load_tasks()

        pool = await self.account_manager.ensure_accounts_ready()
        core = CoreAdapter(pool)

        sem = asyncio.Semaphore(self.max_concurrent)
        runners = [self._wrap_task(task, sem, core) for task in self.tasks]
        await asyncio.gather(*runners)

    async def _wrap_task(self, task: TaskRecord, sem: asyncio.Semaphore, core: CoreAdapter):
        async with sem:
            await asyncio.sleep(task.delay_seconds or random.uniform(*DEFAULT_DELAY_RANGE))
            return await self._execute(task, core)

    async def _execute(self, task: TaskRecord, core: CoreAdapter):
        if task.type in {"like", "retweet"}:
            await core.execute(task)
            task.mark_done()
            return

        if task.type == "view":
            account = self.account_manager.get(task.account) or self._pick_any_account()
            if not account:
                task.mark_failed("no account available")
                return

            proxy = self.proxy_manager.get(account.proxy)
            browser = BrowserView(account=account, proxy=proxy, headless=self.headless)
            browser.view_once(
                url=task.target,
                view_seconds=task.view_seconds,
                scrolls=task.scrolls,
                scroll_pause=task.scroll_pause,
            )
            task.mark_done()
            return

        raise ValueError(f"Unsupported task type: {task.type}")

    def _pick_any_account(self):
        active = self.account_manager.list_active()
        return random.choice(active) if active else None
