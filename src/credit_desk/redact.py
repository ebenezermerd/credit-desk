"""Keeps credentials out of logs, recordings and traces."""

from __future__ import annotations

import logging
import re
from typing import Any

_KEYS = re.compile(r"token|secret|authorization|password|api_?key|relay_key|credential", re.I)
_COUNTS = re.compile(r"^(prompt|completion|total|input|output|max)_tokens$", re.I)
_SHAPES = re.compile(r"swrelay\.v1\.[\w.\-]+|whsec_[\w+/=\-]+|Bearer\s+[\w.\-~+/=]+|sk-[\w\-]{12,}")
_known: set[str] = set()


def remember_secret(value: str | None) -> None:
    if value and len(value) >= 8:
        _known.add(value)


def scrub_text(text: str) -> str:
    for s in _known:
        text = text.replace(s, "[redacted]")
    return _SHAPES.sub("[redacted]", text)


def redact(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: "[redacted]" if _KEYS.search(str(k)) and not _COUNTS.match(str(k)) and isinstance(v, str)
                else redact(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [redact(v) for v in obj]
    return scrub_text(obj) if isinstance(obj, str) else obj


class RedactingFormatter(logging.Formatter):
    """Scrubs the finished line, so tracebacks are covered as well."""

    def format(self, record: logging.LogRecord) -> str:
        return scrub_text(super().format(record))
