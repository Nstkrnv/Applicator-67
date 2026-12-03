"""Which vacancies earlier runs have already judged, so each costs one LLM call."""

import json
import os
from datetime import date, timedelta
from pathlib import Path

from app.config.config_files import ConfigFileError

#: Entries older than this are dropped; a listing that old is gone anyway.
RETENTION_DAYS = 90


class SeenStore:
    def __init__(self, path: Path, seen: dict[str, str]) -> None:
        self._path = path
        self._seen = seen

    @classmethod
    def load(cls, path: Path) -> "SeenStore":
        if not path.exists():
            return cls(path, {})
        try:
            data = json.loads(path.read_text(encoding="utf-8") or "{}")
        except (OSError, json.JSONDecodeError) as error:
            # Not reset: starting over would re-judge, and re-pay for, everything.
            raise ConfigFileError(
                f"VACANCY_SEARCH_STATE ({path}) cannot be read: {error}. "
                f"Fix or delete the file by hand."
            ) from error
        seen = data.get("seen") if isinstance(data, dict) else None
        return cls(path, {str(key): str(day) for key, day in (seen or {}).items()})

    def __contains__(self, key: str) -> bool:
        return key in self._seen

    def __len__(self) -> int:
        return len(self._seen)

    def add(self, key: str, today: date | None = None) -> None:
        self._seen[key] = (today or date.today()).isoformat()

    def prune(self, today: date | None = None) -> None:
        cutoff = ((today or date.today()) - timedelta(days=RETENTION_DAYS)).isoformat()
        self._seen = {key: day for key, day in self._seen.items() if day >= cutoff}

    def save(self) -> None:
        """Written to a temporary file first, so a crash never leaves half a file."""
        temporary = self._path.with_name(self._path.name + ".tmp")
        temporary.write_text(
            json.dumps({"seen": self._seen}, indent=1, ensure_ascii=False, sort_keys=True),
            encoding="utf-8",
        )
        os.replace(temporary, self._path)
