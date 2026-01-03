"""Root-level orchestration layer for dual-mode automation."""

from .models import AccountRecord, ProxyRecord, TaskRecord, TaskType
from .account_manager import AccountManager
from .proxy_manager import ProxyManager
from .task_engine import TaskEngine
from .core_adapter import CoreAdapter

__all__ = [
    "AccountManager",
    "ProxyManager",
    "TaskEngine",
    "CoreAdapter",
    "AccountRecord",
    "ProxyRecord",
    "TaskRecord",
    "TaskType",
]
