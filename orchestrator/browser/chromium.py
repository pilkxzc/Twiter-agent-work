"""Chrome/Chromium automation used only for view simulation (root-level)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from selenium import webdriver
from selenium.webdriver.chrome.options import Options

try:  # allow fallback if undetected-chromedriver is unavailable
    import undetected_chromedriver as uc
except ImportError:  # pragma: no cover - optional
    uc = None

from ..models import AccountRecord, ProxyRecord


class BrowserView:
    def __init__(
        self,
        account: AccountRecord,
        proxy: Optional[ProxyRecord] = None,
        headless: bool = True,
        use_undetected: bool = False,
    ):
        self.account = account
        self.proxy = proxy
        self.headless = headless
        self.use_undetected = use_undetected and uc is not None
        self.driver: Optional[webdriver.Chrome] = None

    def _build_proxy_extension(self, proxy: ProxyRecord) -> Optional[Path]:
        """Create a lightweight extension to handle authenticated proxies."""
        parsed = urlparse(proxy.url)
        if not parsed.hostname or not parsed.port:
            return None
        if not parsed.username or not parsed.password:
            return None  # no auth, let Chrome handle via proxy-server flag

        safe_name = proxy.name.rstrip(". ").replace(":", "_").replace("/", "_").replace("\\", "_") or "proxy"
        ext_dir = (Path("orchestrator/runtime/proxy_exts") / safe_name).resolve()
        ext_dir.mkdir(parents=True, exist_ok=True)

        manifest = {
            "version": "1.0.0",
            "manifest_version": 2,
            "name": "Proxy Auth Extension",
            "permissions": [
                "proxy",
                "tabs",
                "unlimitedStorage",
                "storage",
                "<all_urls>",
                "webRequest",
                "webRequestBlocking",
            ],
            "background": {"scripts": ["background.js"]},
            "minimum_chrome_version": "22.0.0",
        }

        bg = f"""
var config = {{
  mode: "fixed_servers",
  rules: {{
    singleProxy: {{
      scheme: "{parsed.scheme or 'http'}",
      host: "{parsed.hostname}",
      port: {parsed.port}
    }},
    bypassList: ["localhost"]
  }}
}};

chrome.proxy.settings.set({{ value: config, scope: "regular" }}, function() {{}});

chrome.webRequest.onAuthRequired.addListener(
  function(details) {{
    return {{
      authCredentials: {{
        username: "{parsed.username}",
        password: "{parsed.password}"
      }}
    }};
  }},
  {{ urls: ["<all_urls>"] }},
  ["blocking"]
);
"""

        (ext_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        (ext_dir / "background.js").write_text(bg.strip(), encoding="utf-8")
        return ext_dir

    def _build_options(self) -> Options:
        opts = Options()
        if self.headless:
            opts.add_argument("--headless=new")
        opts.add_argument("--disable-gpu")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument("--no-sandbox")
        opts.add_argument(f"--user-agent={self.account.user_agent}")

        profile_dir = Path(self.account.profile_path or Path.cwd() / "profiles" / self.account.username).resolve()
        profile_dir.mkdir(parents=True, exist_ok=True)
        opts.add_argument(f"--user-data-dir={profile_dir}")

        if self.proxy:
            parsed = urlparse(self.proxy.url)
            proxy_target = None
            if parsed.hostname and parsed.port:
                scheme = parsed.scheme or "http"
                proxy_target = f"{scheme}://{parsed.hostname}:{parsed.port}"

            ext_dir = self._build_proxy_extension(self.proxy)
            if ext_dir:
                opts.add_argument(f"--load-extension={ext_dir}")
                opts.add_argument(f"--disable-extensions-except={ext_dir}")
            if proxy_target:
                opts.add_argument(f"--proxy-server={proxy_target}")
            else:
                opts.add_argument(f"--proxy-server={self.proxy.url}")

        # Stealth: hide automation flags
        opts.add_experimental_option("excludeSwitches", ["enable-automation"])
        opts.add_experimental_option("useAutomationExtension", False)
        opts.add_argument("--disable-blink-features=AutomationControlled")
        opts.add_argument("--start-maximized")
        opts.add_argument("--lang=en-US,en")
        opts.add_argument("--no-first-run")
        opts.add_argument("--disable-infobars")
        opts.add_argument("--disable-features=IsolateOrigins,site-per-process")
        opts.add_experimental_option("prefs", {"intl.accept_languages": "en-US,en"})
        return opts

    def __enter__(self):
        self.driver = self._start_driver()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def _start_driver(self) -> webdriver.Chrome:
        opts = self._build_options()
        if self.use_undetected:
            return uc.Chrome(options=opts)  # type: ignore[arg-type]
        driver = webdriver.Chrome(options=opts)
        self._apply_stealth(driver)
        return driver

    def _apply_stealth(self, driver: webdriver.Chrome):
        try:
            driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
                "source": """
Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
Object.defineProperty(navigator, 'languages', {get: () => ['en-US','en']});
Object.defineProperty(navigator, 'platform', {get: () => 'Win32'});
Object.defineProperty(navigator, 'hardwareConcurrency', {get: () => 8});
Object.defineProperty(navigator, 'deviceMemory', {get: () => 8});
const originalQuery = window.navigator.permissions.query;
window.navigator.permissions.query = (parameters) => parameters.name === 'notifications'
  ? Promise.resolve({ state: Notification.permission })
  : originalQuery(parameters);
"""
            })
        except Exception:
            pass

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
        self.driver = self._start_driver()
        return self

    def close(self):
        if self.driver:
            self.driver.quit()
            self.driver = None

    def view_once(self, url: str, view_seconds: int, scrolls: int, scroll_pause: float):
        with self as browser:
            browser.view(url=url, view_seconds=view_seconds, scrolls=scrolls, scroll_pause=scroll_pause)

    def export_auth(self):
        """Повертає (cookies_str, cookie_map, user_agent) для поточної сесії X/Twitter."""
        if not self.driver:
            raise RuntimeError("Browser not started.")

        cookies = {c.get("name"): c.get("value") for c in self.driver.get_cookies()}
        ua = self.driver.execute_script("return navigator.userAgent;")

        # побудуємо пріоритетний cookie string (auth_token + ct0, якщо є)
        parts = []
        if cookies.get("auth_token"):
            parts.append(f"auth_token={cookies['auth_token']}")
        if cookies.get("ct0"):
            parts.append(f"ct0={cookies['ct0']}")
        # додамо інші для сумісності
        for k, v in cookies.items():
            if k in {"auth_token", "ct0"}:
                continue
            parts.append(f"{k}={v}")
        cookies_str = "; ".join(parts)
        return cookies_str, cookies, ua
