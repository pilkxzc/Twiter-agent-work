# Twitter dual-mode automation (root)

Root folder is now the main project. `GOmain/` stays as legacy core; orchestration, browser automation, and the CLI menu live at the root under `orchestrator/`.

## Modes
- API/lightweight: like + retweet through `GOmain/twscrape` (no browser).
- Browser-only: views via Chrome/Chromium with per-account profiles + per-proxy routing.

## Layout
```
Twiter-agent-work/
  menu.py                    # interactive menu
  orchestrator/
    config.py                # paths + defaults (JSON only)
    models.py                # Account/Proxy/Task dataclasses
    account_manager.py       # JSON-backed accounts + legacy pool sync
    proxy_manager.py         # JSON-backed proxies + validation
    core_adapter.py          # bridges to GOmain/twscrape for API actions
    task_engine.py           # file-queue scheduler
    browser/
      chromium.py            # Chrome view runner (headless/non-headless)
    data/
      accounts/*.json        # account records
      proxies/*.json         # proxy records
      tasks/*.json           # queued tasks
    runtime/                 # ephemeral sqlite for core adapter
  GOmain/                    # existing core (keep as-is)
```

## JSON samples
- Account `orchestrator/data/accounts/alice.json`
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
- Proxy `orchestrator/data/proxies/proxy-alice.json`
```json
{
  "name": "proxy-alice",
  "url": "http://user:pass@1.2.3.4:8000",
  "kind": "http"
}
```
- Task `orchestrator/data/tasks/view-demo.json`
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

## Install
```
pip install -r GOmain/requirements.txt
```
(Chrome/Chromium and a matching driver must be on the host; `undetected-chromedriver` is optional.)

## Menu usage
```
python menu.py
```
Options: list/add accounts, sync accounts to the core, list/add/validate proxies, list/add view tasks, run tasks (dual-mode: API for like/retweet, Chrome for view).

## Notes
- Source of truth is JSON files; sqlite is only an adapter for the legacy core.
- One account = one proxy; each account gets its own Chrome profile dir under `orchestrator/profiles/`.
- View tasks never go through the API core; they always launch Chrome.
