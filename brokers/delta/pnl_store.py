"""Mongo store for the crypto PnL page's Delta history, so a page load never re-downloads a
whole year of wallet transactions / orders from Delta.

Separate collections (nothing else reads or writes them):
  crypto_pnl_wallet_tx   one doc per wallet-ledger row   (unique: account_id + delta_id)
  crypto_pnl_orders      one doc per order               (unique: account_id + delta_id)
  crypto_pnl_sync_state  one doc per account: when each stream was last synced

Sync is incremental: only rows from (newest stored row − overlap) onwards are requested from
Delta (start_time, microseconds) and upserted, so the overlap can't create duplicates and
late / changed rows (an order going open → closed) are refreshed. A full resync (manual
button) re-downloads everything and upserts it over the stored rows.
"""
from __future__ import annotations

import hashlib
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import requests
from pymongo import ASCENDING, ReplaceOne

from features.delta_exchange_client import DELTA_REST_BASE, _signed_headers  # lives in algo-backend/shared/features (symlinked into algo.trade)
from shared.logging.logger import get_logger

log = get_logger(__name__)

WALLET_COLL = "crypto_pnl_wallet_tx"
ORDERS_COLL = "crypto_pnl_orders"
STATE_COLL = "crypto_pnl_sync_state"

# page loads sync at most this often; the Refresh button ignores it
AUTO_SYNC_EVERY_SECONDS = 60
# re-request this much before the newest stored row (late rows, orders that change state later)
WALLET_OVERLAP = timedelta(days=1)
ORDERS_OVERLAP = timedelta(days=7)

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock_for(account_id: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(account_id, threading.Lock())


def _ensure_indexes(db) -> None:
    for name in (WALLET_COLL, ORDERS_COLL):
        db[name].create_index([("account_id", ASCENDING), ("delta_id", ASCENDING)], unique=True, background=True)
    db[STATE_COLL].create_index([("account_id", ASCENDING)], unique=True, background=True)


def _parse(ts: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def _download(path: str, creds: dict, start: datetime | None) -> list[dict]:
    """All rows of a Delta list endpoint (newest first), optionally only from `start` on."""
    rows: list[dict] = []
    after: str | None = None
    for _ in range(400):  # hard cap, never loop forever on a runaway cursor
        query = "?page_size=500"
        if start is not None:
            query += f"&start_time={int(start.timestamp() * 1_000_000)}"
        if after:
            query += f"&after={after}"
        headers = _signed_headers("GET", path, query, "", creds["api_key"], creds["api_secret"])
        data = requests.get(f"{DELTA_REST_BASE}{path}{query}", headers=headers, timeout=20).json()
        if not data.get("success"):
            error = (data.get("error") or {}).get("code") or data.get("error") or "unknown error"
            raise RuntimeError(f"Delta rejected the {path} request: {error}")
        page = data.get("result") or []
        rows.extend(page)
        after = (data.get("meta") or {}).get("after")
        if not after or not page:
            break
    return rows


def _row_key(row: dict) -> str:
    """Stable id of a Delta row. Orders carry `id`; wallet-ledger rows may not, so they fall back to
    the fields that identify one ledger entry (timestamp, type, asset, amount and the running balance)."""
    for field in ("id", "transaction_id"):
        if row.get(field) not in (None, ""):
            return str(row[field])
    raw = "|".join(str(row.get(k, "")) for k in ("created_at", "transaction_type", "asset_symbol", "amount", "balance"))
    return "h:" + hashlib.sha1(raw.encode()).hexdigest()


def _upsert(db, coll: str, account_id: str, rows: list[dict]) -> int:
    ops = []
    for row in rows:
        rid = _row_key(row)
        doc = {**row, "account_id": account_id, "delta_id": str(rid)}
        ops.append(ReplaceOne({"account_id": account_id, "delta_id": str(rid)}, doc, upsert=True))
    if not ops:
        return 0
    result = db[coll].bulk_write(ops, ordered=False)
    return result.upserted_count + result.modified_count


def _newest(db, coll: str, account_id: str, field: str) -> datetime | None:
    doc = db[coll].find_one({"account_id": account_id}, sort=[(field, -1)], projection={field: 1})
    return _parse(doc.get(field)) if doc else None


def sync_account(db, account_id: str, creds: dict, *, full: bool = False) -> dict:
    """Pull new / changed rows from Delta into Mongo. Raises on a Delta error (stored data stays)."""
    _ensure_indexes(db)
    with _lock_for(account_id):
        started = time.time()
        wallet_start = orders_start = None
        if not full:
            w = _newest(db, WALLET_COLL, account_id, "created_at")
            o = _newest(db, ORDERS_COLL, account_id, "updated_at") or _newest(db, ORDERS_COLL, account_id, "created_at")
            wallet_start = (w - WALLET_OVERLAP) if w else None
            orders_start = (o - ORDERS_OVERLAP) if o else None
        wallet_rows = _download("/v2/wallet/transactions", creds, wallet_start)
        order_rows = _download("/v2/orders/history", creds, orders_start)
        w_changed = _upsert(db, WALLET_COLL, account_id, wallet_rows)
        o_changed = _upsert(db, ORDERS_COLL, account_id, order_rows)
        now = datetime.now(timezone.utc).isoformat()
        update = {"last_sync_at": now, "last_sync_mode": "full" if full or wallet_start is None else "incremental"}
        if full or wallet_start is None:
            update["last_full_sync_at"] = now
        db[STATE_COLL].update_one({"account_id": account_id}, {"$set": update}, upsert=True)
        log.info("[delta store] %s %s sync: wallet %d fetched / %d changed, orders %d fetched / %d changed (%.1fs)",
                 account_id, update["last_sync_mode"], len(wallet_rows), w_changed, len(order_rows), o_changed, time.time() - started)
        return {"wallet_fetched": len(wallet_rows), "orders_fetched": len(order_rows), "mode": update["last_sync_mode"]}


def load_rows(db, account_id: str) -> tuple[list[dict], list[dict]]:
    """Stored wallet rows and orders, newest first (same shape the Delta endpoints return)."""
    wallet = list(db[WALLET_COLL].find({"account_id": account_id}, {"_id": 0, "account_id": 0, "delta_id": 0}).sort("created_at", -1))
    orders = list(db[ORDERS_COLL].find({"account_id": account_id}, {"_id": 0, "account_id": 0, "delta_id": 0}).sort("created_at", -1))
    return wallet, orders


def sync_state(db, account_id: str) -> dict:
    doc = db[STATE_COLL].find_one({"account_id": account_id}, {"_id": 0}) or {}
    return {
        "last_sync_at": doc.get("last_sync_at"),
        "last_full_sync_at": doc.get("last_full_sync_at"),
        "last_sync_mode": doc.get("last_sync_mode"),
        "wallet_rows": db[WALLET_COLL].count_documents({"account_id": account_id}),
        "order_rows": db[ORDERS_COLL].count_documents({"account_id": account_id}),
    }


def ensure_synced(db, account_id: str, creds: dict, *, refresh: bool = False, full: bool = False) -> dict:
    """Bring the store up to date when needed and return {"error": str|None, **sync_state}.
    First ever call (empty store) or full=True downloads everything; otherwise only what's new.
    A Delta failure keeps serving whatever is already stored (error is reported, not raised) —
    unless nothing is stored yet, then it raises since there's nothing to show."""
    state = db[STATE_COLL].find_one({"account_id": account_id}) or {}
    last = _parse(state.get("last_sync_at"))
    fresh = last is not None and (datetime.now(timezone.utc) - last).total_seconds() < AUTO_SYNC_EVERY_SECONDS
    error: str | None = None
    if full or refresh or not fresh:
        try:
            sync_account(db, account_id, creds, full=full or last is None)
        except Exception as exc:  # noqa: BLE001
            if last is None:
                raise
            error = str(exc)
            log.warning("[delta store] %s sync failed, serving stored data: %s", account_id, exc)
    return {"error": error, **sync_state(db, account_id)}
