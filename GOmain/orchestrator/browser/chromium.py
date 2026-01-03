"""Chrome/Chromium automation used only for view simulation."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

from selenium import webdriver
from selenium.webdriver.chrome.options import Options

from ..models import AccountRecord, ProxyRecord


class BrowserView:
    def __init__(
        self,
        account: AccountRecord,
        proxy: Optional[ProxyRecord] = None,
        headless: bool = True,
    ):
        self.account = account
        self.proxy = proxy
        self.headless = headless
        self.driver: Optional[webdriver.Chrome] = None

    def _build_options(self) -> Options:
        opts = Options()
        if self.headless:
            opts.add_argument("--headless=new")
        opts.add_argument("--disable-gpu")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument("--no-sandbox")
        opts.add_argument(f"--user-agent={self.account.user_agent}")

        profile_dir = Path(self.account.profile_path or Path.cwd() / "profiles" / self.account.username)
        profile_dir.mkdir(parents=True, exist_ok=True)
        opts.add_argument(f"--user-data-dir={profile_dir}")

        if self.proxy:
            opts.add_argument(f"--proxy-server={self.proxy.url}")
        return opts

    def __enter__(self):
        self.driver = webdriver.Chrome(options=self._build_options())
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.driver:
            self.driver.quit()

    def view(self, url: str, view_seconds: int = 12, scrolls: int = 2, scroll_pause: float = 2.5):
        if not self.driver:
            raise RuntimeError("Browser not started. Use context manager or call start().")

        self.driver.get(url)
        sleep_left = max(view_seconds, 1)
        time.sleep(min(3, sleep_left))

        for _ in range(max(scrolls, 0)):
            self.driver.execute_script("window.scrollBy(0, document.body.scrollHeight/3);")
            time.sleep(scroll_pause)
            sleep_left = max(sleep_left - scroll_pause, 0)

        if sleep_left > 0:
            time.sleep(sleep_left)

    def start(self):
        self.driver = webdriver.Chrome(options=self._build_options())
        return self

    def close(self):
        if self.driver:
            self.driver.quit()
            self.driver = None

    def view_once(self, url: str, view_seconds: int, scrolls: int, scroll_pause: float):
        with self as browser:
            browser.view(url=url, view_seconds=view_seconds, scrolls=scrolls, scroll_pause=scroll_pause)
