from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
ACCOUNTS_DIR = DATA_DIR / "accounts"
PROXIES_DIR = DATA_DIR / "proxies"
TASKS_DIR = DATA_DIR / "tasks"
RUNTIME_DIR = BASE_DIR / "runtime"
PROFILES_DIR = BASE_DIR / "profiles"

DEFAULT_MAX_CONCURRENT = 5
DEFAULT_DELAY_RANGE = (1.5, 4.0)
DEFAULT_RETRY_LIMIT = 3
DEFAULT_HEADLESS = True
DEFAULT_VIEW_SECONDS = 12
DEFAULT_SCROLLS = 2
DEFAULT_SCROLL_PAUSE = 2.5

# Ephemeral sqlite used only by legacy core if needed; main source of truth is JSON
LEGACY_DB_PATH = RUNTIME_DIR / "accounts.db"

for path in (DATA_DIR, ACCOUNTS_DIR, PROXIES_DIR, TASKS_DIR, RUNTIME_DIR, PROFILES_DIR):
    path.mkdir(parents=True, exist_ok=True)
