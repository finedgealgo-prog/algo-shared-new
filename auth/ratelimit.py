"""
ratelimit.py
────────────
Small Mongo-backed rate limiter / failure counter for the auth endpoints.

Why Mongo and not an in-process dict: uvicorn may run several workers (and
--reload restarts them), so a per-process counter would let an attacker
multiply their allowance by the worker count. Counters live in the
`auth_rate_limits` collection; a TTL index on `expires_at` removes them.

Fixed-window counters: key + window bucket -> count. Cheap (one atomic
upsert per check) and good enough for brute-force / abuse throttling.
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException, Request

COLLECTION = "auth_rate_limits"
_index_ready = False


def _col(db):
    global _index_ready
    col = db[COLLECTION]
    if not _index_ready:
        try:
            col.create_index("expires_at", expireAfterSeconds=0)
        except Exception:
            pass
        _index_ready = True
    return col


def client_ip(request: Request) -> str:
    """Real client IP. X-Forwarded-For is attacker-controlled unless it was
    appended by OUR proxy, so it is only honoured when TRUSTED_PROXY_COUNT>0,
    and then the entry that many hops from the right is used (the part the
    attacker cannot forge)."""
    peer = request.client.host if request.client else "unknown"
    try:
        hops = int(os.getenv("TRUSTED_PROXY_COUNT", "0"))
    except ValueError:
        hops = 0
    if hops > 0:
        parts = [p.strip() for p in (request.headers.get("x-forwarded-for") or "").split(",") if p.strip()]
        if len(parts) >= hops:
            return parts[-hops][:64]
    return peer[:64]


def _bucket(window_s: int) -> int:
    return int(time.time() // window_s)


def hit(db, key: str, window_s: int) -> int:
    """Count one event for `key` in the current window; returns the new count."""
    b = _bucket(window_s)
    expires = datetime.now(timezone.utc) + timedelta(seconds=window_s * 2)
    doc = _col(db).find_one_and_update(
        {"_id": f"{key}|{b}"},
        {"$inc": {"count": 1}, "$setOnInsert": {"expires_at": expires}},
        upsert=True,
        return_document=True,
    )
    return int((doc or {}).get("count") or 0)


def count(db, key: str, window_s: int) -> int:
    doc = _col(db).find_one({"_id": f"{key}|{_bucket(window_s)}"}, {"count": 1})
    return int((doc or {}).get("count") or 0)


def reset(db, key: str, window_s: int) -> None:
    _col(db).delete_one({"_id": f"{key}|{_bucket(window_s)}"})


def _too_many(window_s: int) -> HTTPException:
    retry = max(1, window_s - int(time.time() % window_s))
    mins = max(1, round(retry / 60))
    return HTTPException(
        status_code=429,
        detail=f"Too many attempts. Please try again in {mins} minute{'s' if mins != 1 else ''}.",
        headers={"Retry-After": str(retry)},
    )


def enforce(db, key: str, limit: int, window_s: int) -> None:
    """Count a request and raise 429 once it exceeds `limit` per window."""
    if hit(db, key, window_s) > limit:
        raise _too_many(window_s)


def blocked(db, key: str, limit: int, window_s: int) -> Optional[HTTPException]:
    """429 exception if `key` already has >= `limit` recorded failures (does not count)."""
    if count(db, key, window_s) >= limit:
        return _too_many(window_s)
    return None
