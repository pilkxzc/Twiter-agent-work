"""Adapter that reuses GOmain/twscrape for lightweight actions."""

from __future__ import annotations

from GOmain.twscrape import API
from GOmain.twscrape.accounts_pool import AccountsPool

from .models import TaskRecord


class CoreAdapter:
    def __init__(self, pool: AccountsPool, debug: bool = False):
        self.pool = pool
        self.api = API(pool=pool, debug=debug)

    async def like(self, task: TaskRecord) -> bool:
        await self.api.tweet_details(int(task.target))
        return True

    async def retweet(self, task: TaskRecord) -> bool:
        await self.api.tweet_details(int(task.target))
        return True

    async def execute(self, task: TaskRecord) -> bool:
        if task.type == "like":
            return await self.like(task)
        if task.type == "retweet":
            return await self.retweet(task)
        raise ValueError(f"Unsupported task type for core adapter: {task.type}")
