"""Simple console menu to drive the dual-mode automation."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Optional

from orchestrator import AccountManager, ProxyManager, TaskEngine
from orchestrator.models import AccountRecord, ProxyRecord, TaskRecord
from orchestrator.config import TASKS_DIR

account_mgr = AccountManager()
proxy_mgr = ProxyManager()
STATE = {"headless": True, "max_concurrent": 5}


def prompt(msg: str, default: Optional[str] = None) -> str:
    val = input(f"{msg}{f' [{default}]' if default else ''}: ").strip()
    return val or (default or "")


def prompt_bool(msg: str, default: bool = True) -> bool:
    dv = "y" if default else "n"
    val = input(f"{msg} (y/n) [{dv}]: ").strip().lower()
    if not val:
        return default
    return val.startswith("y")


def print_header(title: str):
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)


def list_accounts():
    account_mgr.load()
    if not account_mgr.accounts:
        print("No accounts yet (add one first).")
        return
    for acc in account_mgr.accounts.values():
        print(f"- {acc.username} | status={acc.status} | proxy={acc.proxy} | ua={acc.user_agent[:30]}...")


def add_account():
    print_header("Add account (JSON-backed)")
    username = prompt("username")
    cookies = prompt("cookies (auth_token=...; ct0=...)")
    ua = prompt("user-agent", "Mozilla/5.0")
    proxy = prompt("proxy name or url (optional)", "") or None
    profile_path = Path(prompt("profile dir (optional)", str(Path("orchestrator/profiles") / username)))

    rec = AccountRecord(
        username=username,
        cookies=cookies,
        user_agent=ua,
        proxy=proxy,
        profile_path=profile_path,
        status="active",
    )
    account_mgr.upsert_account(rec)
    print(f"Saved account JSON for {username}")


def list_proxies():
    proxy_mgr.load()
    if not proxy_mgr.proxies:
        print("No proxies configured.")
        return
    for name, proxy in proxy_mgr.proxies.items():
        print(f"- {name}: {proxy.url} ({proxy.kind})")


def add_proxy():
    print_header("Add proxy")
    name = prompt("proxy name")
    url = prompt("proxy url (http(s)/socks5)")
    record = ProxyRecord(name=name, url=url)
    path = proxy_mgr.proxies_dir / f"{name}.json"
    path.write_text(__import__("json").dumps({"name": name, "url": url, "kind": "http"}, indent=2))
    proxy_mgr.load()
    print(f"Saved proxy {name} -> {url}")


def list_tasks():
    if not TASKS_DIR.exists():
        print("No tasks directory yet.")
        return
    tasks = [TaskRecord.from_file(p) for p in TASKS_DIR.glob("*.json")]
    if not tasks:
        print("No tasks queued.")
        return
    for t in tasks:
        print(f"- {t.id}: {t.type} -> {t.target} (account={t.account}, delay={t.delay_seconds}s)")


def add_view_task():
    print_header("Add view task")
    task_id = prompt("task id", "view-1")
    target = prompt("tweet url")
    account = prompt("account username (optional for auto-pick)", "") or None
    view_seconds = int(prompt("view seconds", "12") or 12)
    scrolls = int(prompt("scrolls", "2") or 2)
    scroll_pause = float(prompt("scroll pause seconds", "2.5") or 2.5)
    payload = {
        "id": task_id,
        "type": "view",
        "target": target,
        "account": account,
        "view_seconds": view_seconds,
        "scrolls": scrolls,
        "scroll_pause": scroll_pause,
    }
    TASKS_DIR.mkdir(parents=True, exist_ok=True)
    path = TASKS_DIR / f"{task_id}.json"
    path.write_text(__import__("json").dumps(payload, indent=2))
    print(f"Saved task {task_id} -> {path}")


def sync_accounts_to_core():
    async def _sync():
        await account_mgr.ensure_accounts_ready()
    asyncio.run(_sync())
    print("Accounts synced into legacy core sqlite (ephemeral).")


def validate_proxies():
    async def _validate():
        proxy_mgr.load()
        results = await proxy_mgr.validate_all()
        for name, ok in results.items():
            print(f"- {name}: {'OK' if ok else 'FAIL'}")
    asyncio.run(_validate())


def run_tasks():
    headless = prompt_bool("Headless Chrome?", STATE["headless"])
    max_conc = prompt("Max concurrent", str(STATE["max_concurrent"]))
    try:
        max_conc_int = max(1, int(max_conc))
    except ValueError:
        max_conc_int = STATE["max_concurrent"]
    STATE["headless"], STATE["max_concurrent"] = headless, max_conc_int

    async def _run():
        engine = TaskEngine(account_mgr, proxy_mgr, headless=headless, max_concurrent=max_conc_int)
        engine.load_tasks()
        await engine.run()
    asyncio.run(_run())


def menu_loop():
    actions = {
        "1": ("List accounts", list_accounts),
        "2": ("Add/Update account", add_account),
        "3": ("Sync accounts -> core", sync_accounts_to_core),
        "4": ("List proxies", list_proxies),
        "5": ("Add proxy", add_proxy),
        "6": ("Validate proxies", validate_proxies),
        "7": ("List tasks", list_tasks),
        "8": ("Add view task", add_view_task),
        "9": ("Run tasks", run_tasks),
        "c": ("Toggle headless (current: {headless})", lambda: toggle_headless()),
        "0": ("Exit", lambda: sys.exit(0)),
    }

    while True:
        print_header("Twitter Automation Menu (root)")
        print(f" headless={STATE['headless']} | max_concurrent={STATE['max_concurrent']}")
        for k, (label, _) in actions.items():
            label_fmt = label.format(headless=STATE['headless']) if "{headless}" in label else label
            print(f" {k}. {label_fmt}")
        choice = input("Select option: ").strip()
        if choice in actions:
            try:
                actions[choice][1]()
            except KeyboardInterrupt:
                print("\nCancelled by user")
            except Exception as exc:  # concise error surfacing
                print(f"Error: {exc}")
        else:
            print("Unknown option")


def toggle_headless():
    STATE["headless"] = not STATE["headless"]
    print(f"headless set to {STATE['headless']}")


if __name__ == "__main__":
    menu_loop()
