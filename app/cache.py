from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any


def _now() -> float:
    return time.time()


def _hash_payload(payload: dict[str, Any]) -> str:
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def get_cached(cache_dir: Path, cache_ttl_seconds: int, payload: dict[str, Any]) -> dict[str, Any] | None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = _hash_payload(payload)
    path = cache_dir / f"{key}.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    created_at = float(data.get("created_at", 0))
    if cache_ttl_seconds > 0 and (_now() - created_at) > cache_ttl_seconds:
        return None
    return data.get("value")


def set_cached(cache_dir: Path, payload: dict[str, Any], value: dict[str, Any]) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = _hash_payload(payload)
    path = cache_dir / f"{key}.json"
    wrapper = {"created_at": _now(), "value": value}
    path.write_text(json.dumps(wrapper, indent=2), encoding="utf-8")
