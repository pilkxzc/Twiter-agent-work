# Twitter dual-mode automation

Dual-mode system: lightweight API actions reuse the existing core (`twscrape`), while view inflation and presence simulation run only through Chrome/Chromium.

## Modes
- API/lightweight: like and retweet through the current core (no browser). Uses legacy sqlite only as a cache; JSON is the source of truth.
- Browser: views only. Real Chrome profile per account, proxy isolated per profile, headless or visible.

## Layout
```
GOmain/
	twscrape/                 # existing core (keep as-is)
	orchestrator/
		models.py               # shared dataclasses for accounts/proxies/tasks
		account_manager.py      # JSON-backed accounts + legacy pool export
		proxy_manager.py        # JSON-backed proxies and validation
		core_adapter.py         # calls into twscrape for like/retweet
		task_engine.py          # file-queue scheduler
		browser/
			chromium.py           # Chrome view runner (per-profile, per-proxy)
	orchestrator/data/
		accounts/*.json         # account records
		proxies/*.json          # proxy records
		tasks/*.json            # queued tasks
	orchestrator/runtime/     # ephemeral sqlite for the core if needed
```

## Data files (JSON only)
- Account (`orchestrator/data/accounts/alice.json`)
```json
{
	"username": "alice",
	"cookies": "auth_token=...; ct0=...",
	"user_agent": "Mozilla/5.0 ...",
	"proxy": "proxy-alice",
	"profile_path": "orchestrator/profiles/alice",
	"status": "active"
}
```
- Proxy (`orchestrator/data/proxies/proxy-alice.json`)
```json
{
	"name": "proxy-alice",
	"url": "http://user:pass@1.2.3.4:8000",
	"kind": "http"
}
```
- Task (`orchestrator/data/tasks/view-demo.json`)
```json
{
	"id": "view-demo",
	"type": "view",
	"target": "https://x.com/user/status/123",
	"account": "alice",
	"view_seconds": 14,
	"scrolls": 3,
	"scroll_pause": 2.5
}
```

## Running
1) Install deps: `pip install -r requirements.txt` (Chrome/Chromium must be present on the host).
2) Add account cookies: `python quick_add_account.py` (stores into legacy sqlite; mirror to JSON as shown above for orchestration).
3) Validate account-only API access: `python quick_check.py`.
4) Run tasks from files (example):
```python
import asyncio
from orchestrator import AccountManager, ProxyManager, TaskEngine

account_mgr = AccountManager()
proxy_mgr = ProxyManager()
engine = TaskEngine(account_mgr, proxy_mgr, headless=True, max_concurrent=3)
engine.load_tasks()  # reads orchestrator/data/tasks/*.json
asyncio.run(engine.run())
```

## Notes
- No databases are required for orchestration; sqlite is used only as an adapter for the existing core when running API-mode actions.
- One account equals one proxy. Each account gets its own Chrome profile directory under `orchestrator/profiles/`.
- Browser mode is only for view tasks; do not route views through the API core.
