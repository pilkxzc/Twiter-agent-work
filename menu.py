"""Просте консольне меню для керування dual-mode автоматизацією."""

from __future__ import annotations

import asyncio
import sys
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Tuple

from orchestrator import AccountManager, ProxyManager, TaskEngine
from orchestrator.models import AccountRecord, ProxyRecord, TaskRecord
from orchestrator.config import TASKS_DIR
from orchestrator.browser import BrowserView
from orchestrator.email_client import fetch_latest_code_via_api
from GOmain.twscrape.imap import imap_login, imap_get_email_code, EmailLoginError, EmailCodeTimeoutError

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
        print("Немає акаунтів (спочатку додайте).")
        return
    for acc in account_mgr.accounts.values():
        print(f"- {acc.username} | статус={acc.status} | проксі={acc.proxy} | UA={acc.user_agent[:30]}...")


def add_account():
    print_header("Додати/оновити акаунт (JSON)")
    username = prompt("логін")
    cookies = prompt("cookies (auth_token=...; ct0=...)")
    ua = prompt("user-agent", "Mozilla/5.0")
    proxy = prompt("назва або url проксі (необов'язково)", "") or None
    profile_path = Path(prompt("папка профілю (необов'язково)", str(Path("orchestrator/profiles") / username)))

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
        print("Проксі відсутні.")
        return
    for name, proxy in proxy_mgr.proxies.items():
        print(f"- {name}: {proxy.url} ({proxy.kind})")


def add_proxy():
    print_header("Додати/оновити проксі")
    name = prompt("назва проксі")
    raw = prompt("url або формат ip:port:login:pass")
    url = normalize_proxy(raw)
    path = proxy_mgr.proxies_dir / f"{name}.json"
    path.write_text(json.dumps({"name": name, "url": url, "kind": "http"}, indent=2))
    proxy_mgr.load()
    print(f"Збережено проксі {name} -> {url}")


def import_proxies_bulk():
    print_header("Масове додавання проксі")
    hint = "Формат рядків: name url  або просто url (тоді name береться з порядкового номера)"
    print(hint)
    file_path = prompt("шлях до txt/json", "proxies.txt")
    p = Path(file_path)
    if not p.exists():
        print("Файл не знайдено")
        return

    added = 0
    if p.suffix.lower() == ".json":
        try:
            items = json.loads(p.read_text())
            if isinstance(items, dict):
                items = [items]
            for i, item in enumerate(items, start=1):
                name = item.get("name") or f"proxy-{i}"
                url = item.get("url")
                if not url:
                    continue
                (proxy_mgr.proxies_dir / f"{name}.json").write_text(
                    json.dumps({"name": name, "url": url, "kind": item.get("kind", "http")}, indent=2)
                )
                added += 1
        except Exception as exc:
            print(f"Помилка читання JSON: {exc}")
            return
    else:
        lines = [x.strip() for x in p.read_text().splitlines() if x.strip()]
        for idx, line in enumerate(lines, start=1):
            parts = line.split()
            if len(parts) == 1:
                raw = parts[0]
                name = f"proxy-{idx}"
            else:
                name, raw = parts[0], parts[1]
            url = normalize_proxy(raw)
            (proxy_mgr.proxies_dir / f"{name}.json").write_text(
                json.dumps({"name": name, "url": url, "kind": "http"}, indent=2)
            )
            added += 1

    proxy_mgr.load()
    print(f"Додано/оновлено проксі: {added}")


def edit_proxy():
    proxy_mgr.load()
    if not proxy_mgr.proxies:
        print("Проксі відсутні.")
        return
    name = prompt("назва проксі для редагування")
    if name not in proxy_mgr.proxies:
        print("Не знайдено.")
        return
    current = proxy_mgr.proxies[name]
    new_url = prompt("новий url", current.url)
    (proxy_mgr.proxies_dir / f"{name}.json").write_text(
        json.dumps({"name": name, "url": new_url, "kind": current.kind}, indent=2)
    )
    proxy_mgr.load()
    print(f"Оновлено {name} -> {new_url}")


def delete_proxy():
    proxy_mgr.load()
    if not proxy_mgr.proxies:
        print("Проксі відсутні.")
        return
    names = prompt("вкажіть назви через кому або * щоб видалити всі", "").strip()
    if names == "*":
        for path in proxy_mgr.proxies_dir.glob("*.json"):
            path.unlink(missing_ok=True)
        proxy_mgr.load()
        print("Видалено всі проксі")
        return

    targets = [x.strip() for x in names.split(",") if x.strip()]
    removed = 0
    for t in targets:
        path = proxy_mgr.proxies_dir / f"{t}.json"
        if path.exists():
            path.unlink()
            removed += 1
    proxy_mgr.load()
    print(f"Видалено: {removed}")


def normalize_proxy(raw: str) -> str:
    """Підтримка форматів:
    - повний url (http://user:pass@ip:port)
    - ip:port:login:pass
    - ip:port (без логіна/пароля)
    """
    raw = raw.strip()
    if raw.startswith("http://") or raw.startswith("https://") or raw.startswith("socks"):
        return raw
    parts = raw.split(":")
    if len(parts) == 4:
        ip, port, login, pwd = parts
        return f"http://{login}:{pwd}@{ip}:{port}"
    if len(parts) == 2:
        ip, port = parts
        return f"http://{ip}:{port}"
    return raw


def parse_email_creds(raw: str) -> Tuple[Optional[str], Optional[str]]:
    raw = raw.strip()
    if not raw:
        return None, None
    if ":" not in raw:
        return raw, None
    email, pwd = raw.split(":", 1)
    return email.strip(), pwd.strip()


def list_tasks():
    if not TASKS_DIR.exists():
        print("Каталог tasks ще не створений.")
        return
    tasks = [TaskRecord.from_file(p) for p in TASKS_DIR.glob("*.json")]
    if not tasks:
        print("Черга задач порожня.")
        return
    for t in tasks:
        print(f"- {t.id}: {t.type} -> {t.target} (аккаунт={t.account}, затримка={t.delay_seconds}s)")


def add_view_task():
    print_header("Додати задачу view")
    task_id = prompt("id задачі", "view-1")
    target = prompt("url твіта")
    account = prompt("логін акаунта (необов'язково, якщо auto-pick)", "") or None
    view_seconds = int(prompt("час перегляду, c", "12") or 12)
    scrolls = int(prompt("кількість scroll", "2") or 2)
    scroll_pause = float(prompt("пауза між scroll, c", "2.5") or 2.5)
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
    path.write_text(json.dumps(payload, indent=2))
    print(f"Збережено задачу {task_id} -> {path}")


def sync_accounts_to_core():
    async def _sync():
        await account_mgr.ensure_accounts_ready()
    asyncio.run(_sync())
    print("Акаунти синхронізовано в core sqlite (тимчасово).")


def validate_proxies():
    async def _validate():
        proxy_mgr.load()
        results = await proxy_mgr.validate_all()
        ok_count = sum(1 for _, (ok, _) in results.items() if ok)
        fail_count = len(results) - ok_count
        for name, (ok, reason) in results.items():
            status = "OK" if ok else f"FAIL ({reason})"
            print(f"- {name}: {status}")
        print(f"Успішно: {ok_count} | Помилки: {fail_count}")

        if fail_count > 0:
            if prompt_bool("Видалити/відключити невдалі проксі?", False):
                for name, (ok, _) in results.items():
                    if ok:
                        continue
                    path = proxy_mgr.proxies_dir / f"{name}.json"
                    path.unlink(missing_ok=True)
                proxy_mgr.load()
                print("Невдалі проксі видалено")
    asyncio.run(_validate())


def test_accounts():
    """Проста перевірка акаунтів через API core."""
    async def _run():
        pool = await account_mgr.ensure_accounts_ready()
        from GOmain.twscrape import API  # lazy import

        api = API(pool=pool)
        accounts = await api.pool.accounts_info()
        active = [a for a in accounts if a.get("active")]
        if not active:
            print("Немає активних акаунтів")
            return
        try:
            user = await api.user_by_login("elonmusk")
            if user:
                print("API OK: отримано дані про @elonmusk")
            else:
                print("API відповів без помилки, але користувача не повернув")
        except Exception as exc:
            print(f"Помилка API: {exc}")
    asyncio.run(_run())


def test_tasks():
    """Валідація tasks JSON."""
    if not TASKS_DIR.exists():
        print("Каталог tasks відсутній.")
        return
    errors = 0
    for path in TASKS_DIR.glob("*.json"):
        try:
            data = json.loads(path.read_text())
            if "type" not in data or "target" not in data:
                raise ValueError("відсутні поля type/target")
            if data.get("type") not in {"view", "like", "retweet"}:
                raise ValueError("невідомий type")
        except Exception as exc:
            errors += 1
            print(f"{path.name}: помилка -> {exc}")
    if errors == 0:
        print("Усі tasks валідні")


def tests_menu():
    actions = {
        "1": ("Тест акаунтів (API)", test_accounts),
        "2": ("Перевірка проксі", validate_proxies),
        "3": ("Перевірка tasks JSON", test_tasks),
        "a": ("Запустити всі тести", run_all_tests),
        "0": ("Назад", lambda: None),
    }

    while True:
        print_header("Тести")
        for k, (label, _) in actions.items():
            print(f" {k}. {label}")
        choice = input("Обрати тест: ").strip()
        if choice == "0":
            return
        if choice in actions:
            try:
                actions[choice][1]()
            except Exception as exc:
                print(f"Помилка тесту: {exc}")
        else:
            print("Невідома опція")


def run_all_tests():
    print("Запуск всіх тестів...")
    test_accounts()
    validate_proxies()
    test_tasks()


def run_tasks():
    headless = prompt_bool("Запускати Chrome headless?", STATE["headless"])
    max_conc = prompt("Макс. паралельно", str(STATE["max_concurrent"]))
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
        "1": ("Список акаунтів", list_accounts),
        "2": ("Додати/оновити акаунт", add_account),
        "3": ("Синхронізувати акаунти -> core", sync_accounts_to_core),
        "4": ("Список проксі", list_proxies),
        "5": ("Додати/оновити проксі", add_proxy),
        "6": ("Масове додавання проксі (txt/json)", import_proxies_bulk),
        "7": ("Редагувати проксі", edit_proxy),
        "8": ("Видалити проксі", delete_proxy),
        "9": ("Перевірити проксі", validate_proxies),
        "t": ("Список задач", list_tasks),
        "v": ("Додати задачу view", add_view_task),
        "r": ("Запустити задачі", run_tasks),
        "b": ("Зареєструвати/залишити сесію через браузер", browser_register_account),
        "x": ("Тести", tests_menu),
        "c": ("Перемкнути headless (поточний: {headless})", lambda: toggle_headless()),
        "0": ("Вихід", lambda: sys.exit(0)),
    }

    while True:
        print_header("Меню автоматизації Twitter (root)")
        print(f" headless={STATE['headless']} | max_concurrent={STATE['max_concurrent']}")
        for k, (label, _) in actions.items():
            label_fmt = label.format(headless=STATE['headless']) if "{headless}" in label else label
            print(f" {k}. {label_fmt}")
        choice = input("Оберіть пункт: ").strip()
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
    print(f"headless = {STATE['headless']}")


def choose_proxy_name() -> Optional[str]:
    proxy_mgr.load()
    if not proxy_mgr.proxies:
        print("Проксі відсутні. Спочатку додайте (пункт 5 або 6).")
        return None
    print("Доступні проксі:")
    for name in sorted(proxy_mgr.proxies.keys()):
        print(f" - {name}")
    return prompt("назва проксі для акаунта")


def browser_register_account():
    """Відкриває Chrome з проксі, дає увійти вручну, збирає cookies/UA і зберігає акаунт."""
    print_header("Браузерна реєстрація/логін")
    username = prompt("логін акаунта (без @)")
    email_raw = prompt("email:пароль для коду (необов'язково)", "")
    email_addr, email_pwd = parse_email_creds(email_raw)
    proxy_name = choose_proxy_name()
    resolved_name = None
    if proxy_name:
        if proxy_name in proxy_mgr.proxies:
            resolved_name = proxy_name
        elif f"{proxy_name}." in proxy_mgr.proxies:  # поблажка, якщо ввели без крапки
            resolved_name = f"{proxy_name}."
        else:
            print("Проксі не знайдено")
            return
    proxy = proxy_mgr.proxies.get(resolved_name) if resolved_name else None

    if proxy:
        print("Швидка перевірка проксі...")
        try:
            ok, reason = asyncio.run(proxy_mgr.validate(proxy))
        except Exception as exc:
            print(f"Помилка перевірки проксі: {exc}")
            ok, reason = False, str(exc)
        if not ok:
            print(f"Проксі недоступний: {reason}")
            if not prompt_bool("Продовжити запуск браузера незважаючи на помилку?", False):
                return

    profile_path = Path("orchestrator/profiles") / username
    acc = AccountRecord(
        username=username,
        cookies="",
        user_agent="Mozilla/5.0",
        proxy=proxy_name,
        profile_path=profile_path,
        status="active",
    )

    imap_client = None
    use_api = False
    email_code = None
    api_available = bool(os.getenv("EMAIL_API_BASE"))
    if email_addr and email_pwd and api_available:
        use_api = prompt_bool("Спробувати отримати код через HTTP API пошти? (рекомендується)", True)
    min_time = datetime.now(timezone.utc)
    if email_addr and email_pwd and not use_api:
        try:
            imap_client = asyncio.run(imap_login(email_addr, email_pwd))
            print(f"IMAP підключено, слухаємо коди для {email_addr}...")
        except EmailLoginError:
            print("Не вдалося увійти в пошту (перевірте логін/пароль). Продовжуємо без автокоду.")
            imap_client = None
        except Exception as exc:
            print(f"Не вдалося підключитись до пошти: {exc}. Продовжуємо без автокоду.")
            imap_client = None

    print("Відкриваємо Chrome. Увійдіть у X/Twitter вручну, потім поверніться і натисніть Enter для збереження куків.")
    with BrowserView(account=acc, proxy=proxy, headless=False, use_undetected=True) as b:
        b.driver.get("https://x.com")
        if imap_client:
            print("Коли X попросить код, натисніть Enter — спробуємо зчитати його з пошти (IMAP).")
        input("Після входу натисніть Enter, щоб зберегти cookies...")

        if imap_client:
            try:
                email_code = asyncio.run(imap_get_email_code(imap_client, email_addr, min_t=min_time))
                print(f"Код з пошти (IMAP): {email_code}")
            except EmailCodeTimeoutError:
                print("Час очікування коду вичерпано.")
            except Exception as exc:
                print(f"Не вдалося отримати код з пошти: {exc}")
            try:
                imap_client.logout()
            except Exception:
                pass

        if use_api and not email_code:
            code_api = fetch_latest_code_via_api(email_addr, email_pwd)
            if code_api:
                email_code = code_api
                print(f"Код з HTTP API: {email_code}")
            else:
                print("Не вдалося отримати код через HTTP API.")

        cookies_str, cookies_map, ua = b.export_auth()

    if "auth_token" not in cookies_map:
        print("Не знайдено auth_token у cookies. Переконайтеся, що ви ввійшли в акаунт.")
        return

    acc.cookies = cookies_str
    acc.user_agent = ua
    if email_addr:
        acc.meta["email"] = email_addr
    if email_pwd:
        acc.meta["email_password"] = email_pwd
    if imap_client:
        acc.meta["last_code"] = email_code
        acc.meta["last_code_at"] = datetime.now(timezone.utc).isoformat()
    account_mgr.upsert_account(acc)
    print(f"Акаунт {username} збережено. proxy={proxy_name}, UA зчитано.")


if __name__ == "__main__":
    menu_loop()
