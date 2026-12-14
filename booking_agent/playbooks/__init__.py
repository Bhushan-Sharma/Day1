"""Playbook Manager: loads business-specific instructions for the active environment."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

_ROOT = Path(__file__).resolve().parent.parent
_DEFAULT_PATHS = {
    "clinic": _ROOT / "domains" / "clinic" / "playbook.md",
    "flourish": _ROOT / "domains" / "flourish" / "playbook.md",
    None: _ROOT / "playbooks" / "router.md",
}


class PlaybookManager:
    def __init__(self, paths: Optional[Dict[Optional[str], Path]] = None):
        self._paths = dict(_DEFAULT_PATHS)
        if paths:
            self._paths.update(paths)
        self._cache: Dict[Optional[str], str] = {}

    def get(self, environment: Optional[str]) -> str:
        """Playbook for an environment; ``None`` returns the router playbook (business unknown)."""
        if environment not in self._cache:
            path = self._paths.get(environment)
            if path is None:
                raise KeyError(f"No playbook registered for environment {environment!r}")
            self._cache[environment] = Path(path).read_text(encoding="utf-8")
        return self._cache[environment]
