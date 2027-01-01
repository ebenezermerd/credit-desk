"""Paths and settings. Secrets come from the environment and are never written to code, logs or traces."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


@dataclass(frozen=True)
class Settings:
    host: str
    relay_key: str | None
    name: str
    data: Path
    recordings: Path

    @property
    def relay_url(self) -> str:
        return f"{self.host}/api/mcp/relay"


def settings() -> Settings:
    load_dotenv(ROOT / ".env")
    env = os.environ.get
    return Settings(
        host=env("SIMHOURS_HOST") or "https://simhours.10academy.org",
        relay_key=env("SIMHOURS_RELAY_KEY") or None,
        name=env("DESK_NAME") or "debre-selam-desk",
        data=Path(env("DESK_DATA") or ROOT / "data"),
        recordings=Path(env("DESK_RECORDS") or ROOT / "records"),
    )
