"""
service.py
──────────
Logic behind the subscription-plan endpoints — plan resolution (my-plan), the public plan catalogue and
the admin plan editor — lifted from algo.simulator/api.py so algo.simulator, algo.scanner (and any other
service) serve the SAME code. Change plan behaviour here, not in a service folder.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Optional

from bson import ObjectId
from pydantic import BaseModel

from features.mongo_data import MongoData

from .defaults import _CRYPTO_DEFAULT_PLANS, _SCANNER_DEFAULT_PLANS, _SIM_DEFAULT_PLANS, _SIM_PLAN_FIELD_RENAMES, SCANNER_PLAN_DEFAULTS

_shared_mongo = MongoData()

def _sim_user_or_filter(user_id: Any) -> dict:
    """
    Matches user_id whether it's stored as the plain string simulator_strategy/
    simulator_portfolio use (see _resolve_sim_user_id) or as a raw ObjectId, which is
    still how the older sim_user_subscriptions collection stores it.
    """
    ids: list[Any] = [user_id]
    try:
        ids.append(ObjectId(user_id))
    except Exception:
        pass
    return {"user_id": {"$in": ids}}


# ── product scoping (NSE "simulator" vs Delta Exchange "crypto") ───────────
# Both sim_subscription_plans and sim_user_subscriptions predate the `product`
# field entirely — every doc that existed before this change has none.
# _seed_sim_subscription_plans_if_empty backfills product="simulator" onto
# every such doc lazily (once per process, see that function), but every
# query here ALSO treats a missing product as "simulator" directly, as
# defense-in-depth in case that backfill hasn't run yet in some environment
# (e.g. a read that races the lazy migration, or a process that never calls
# a subscription endpoint at all). A missing product must never be treated
# as "crypto" — crypto rows are only ever written with the field set
# explicitly (see simulator_admin_grant_sim_plan / _CRYPTO_DEFAULT_PLANS), so
# there's nothing legacy to fall back for on that side.
SIM_PRODUCT_SIMULATOR = "simulator"
SIM_PRODUCT_CRYPTO = "crypto"
SIM_PRODUCT_SCANNER = "scanner"  # finEdge Scanner plans (Free + 1/3/6 month + 1 year)

# Which plan slug is "the Free plan" for a given product — used everywhere a
# resolver falls back to Free because the user has no active subscription
# row for that product. Distinct slugs (see _CRYPTO_DEFAULT_PLANS) so the two
# products' Free plans never collide inside _sim_find_plan's slug lookup.
_SIM_FREE_SLUG_BY_PRODUCT: dict[str, str] = {
    SIM_PRODUCT_SIMULATOR: "free",
    SIM_PRODUCT_CRYPTO: "crypto_free",
    SIM_PRODUCT_SCANNER: "scanner_free",
}


def _sim_product_query_filter(product: str) -> dict:
    """
    Mongo filter fragment scoping a sim_user_subscriptions/sim_subscription_plans
    query to one product. See the module note above for why a missing field
    counts as "simulator" but never as "crypto".
    """
    if product == SIM_PRODUCT_SIMULATOR:
        return {"$or": [{"product": SIM_PRODUCT_SIMULATOR}, {"product": {"$exists": False}}]}
    return {"product": product}


# ── sim_user_subscriptions.status codes ─────────────────────────────────────
# Stored as an int (0/1/2/3), not the old "active"/"expired"/"cancelled"
# strings — every place that reads/writes this field goes through the
# constants/helpers below so the numeric code and its human label never drift
# apart. API responses still return the string label (SIM_SUB_STATUS_LABELS)
# so nothing on the frontend needs to change.
SIM_SUB_STATUS_INACTIVE  = 0
SIM_SUB_STATUS_ACTIVE    = 1
SIM_SUB_STATUS_EXPIRED   = 2
SIM_SUB_STATUS_CANCELLED = 3

SIM_SUB_STATUS_LABELS: dict[int, str] = {
    SIM_SUB_STATUS_INACTIVE: "inactive",
    SIM_SUB_STATUS_ACTIVE: "active",
    SIM_SUB_STATUS_EXPIRED: "expired",
    SIM_SUB_STATUS_CANCELLED: "cancelled",
}


def _sim_sub_effective_status(sub_doc: Optional[dict]) -> int:
    """
    Resolves the CURRENT status code for a sim_user_subscriptions doc.
    Cancelled always wins — once cancelled, it stays cancelled regardless of
    expires_at — otherwise falls back to comparing expires_at against now.

    Fixes a real bug: every caller of this used to compute
    "expired if expires_at has passed else active" straight from expires_at,
    completely ignoring a stored "cancelled" status — so a user whose plan an
    admin had just cancelled (Remove button) would keep showing as "Active"
    right up until natural expiry, both in the UI and in the strategy-limit
    checks that gate creating new strategies.
    """
    if not sub_doc:
        return SIM_SUB_STATUS_INACTIVE
    if sub_doc.get("status") == SIM_SUB_STATUS_CANCELLED:
        return SIM_SUB_STATUS_CANCELLED
    expires_at = sub_doc.get("expires_at")
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if expires_at and expires_at < now_str:
        return SIM_SUB_STATUS_EXPIRED
    return SIM_SUB_STATUS_ACTIVE



def _looks_like_object_id(value: Any) -> bool:
    try:
        ObjectId(str(value))
        return True
    except Exception:
        return False


def _sim_plan_public(doc: dict) -> dict:
    """
    Serializes a sim_subscription_plans Mongo doc for API responses.
    plan_id is the plan's real Mongo _id (as a string) — replacing the old
    scheme where plan_id was a hand-picked human-readable slug. `slug` (e.g.
    "free") is still exposed where present, purely for readability/debugging;
    nothing outside _sim_find_plan's fallback-to-free path should match on it.
    """
    out = {k: v for k, v in doc.items() if k != "_id"}
    out["plan_id"] = str(doc["_id"])
    out.setdefault("slug", None)
    return out


def _sim_find_plan(value: Optional[str]) -> Optional[dict]:
    """
    Resolves a plan reference to its raw Mongo doc — accepts either the
    plan's real _id (as a string, the normal case for anything read back out
    of sim_user_subscriptions.plan_id) or a slug like "free" (the literal
    fallback string used throughout this file when a user has no active
    subscription). Tries _id first since that's the common path.
    """
    if not value:
        return None
    plans_col = _shared_mongo._db["sim_subscription_plans"]
    if _looks_like_object_id(value):
        doc = plans_col.find_one({"_id": ObjectId(value)})
        if doc:
            return doc
    return plans_col.find_one({"slug": value})


_sim_subscription_plans_seeded = False


def _seed_sim_subscription_plans_if_empty() -> None:
    # This does a full migration scan + per-doc update_one() over
    # sim_user_subscriptions/sim_subscription_plans — fine as a one-time
    # self-heal, but it used to run on every single call to any of the 7
    # subscription endpoints that invoke this function, re-scanning both
    # collections per request. With Mongo on a separate box (cross-AZ
    # latency) and N individual update_one() round-trips, that turned every
    # subscription-plans/my-plan page load into a ~28s hang. A process-level
    # guard makes it actually run once per process instead.
    global _sim_subscription_plans_seeded
    if _sim_subscription_plans_seeded:
        return

    col = _shared_mongo._db["sim_subscription_plans"]
    subs_col = _shared_mongo._db["sim_user_subscriptions"]
    if col.count_documents({}) == 0:
        col.insert_many([dict(p) for p in _SIM_DEFAULT_PLANS] + [dict(p) for p in _CRYPTO_DEFAULT_PLANS] + [dict(p) for p in _SCANNER_DEFAULT_PLANS])
        _sim_subscription_plans_seeded = True
        return

    # ── One-time migration: backfill the `product` field ────────────────────
    # Every doc in both collections that existed before crypto plans were
    # added has no `product` field at all — all of it predates the NSE vs
    # crypto distinction, so it's unambiguously "simulator". Runs every call
    # until _sim_subscription_plans_seeded flips true (once per process, see
    # the guard above), same lazy self-heal pattern as the migrations below.
    # Every read site also treats a missing product as "simulator" directly
    # (_sim_product_query_filter) as defense-in-depth in case this hasn't run
    # yet in some environment — this backfill alone is not relied upon.
    col.update_many({"product": {"$exists": False}}, {"$set": {"product": SIM_PRODUCT_SIMULATOR}})
    subs_col.update_many({"product": {"$exists": False}}, {"$set": {"product": SIM_PRODUCT_SIMULATOR}})

    # ── One-time seed: crypto plan tiers ────────────────────────────────────
    # Older environments seeded sim_subscription_plans before crypto plans
    # existed at all — top up with _CRYPTO_DEFAULT_PLANS the same way the
    # empty-collection branch above does for a brand-new DB, but only if no
    # crypto plan has been inserted yet (never re-seeds over an admin's edits
    # to those plans afterward).
    if col.count_documents({"product": SIM_PRODUCT_CRYPTO}) == 0:
        col.insert_many([dict(p) for p in _CRYPTO_DEFAULT_PLANS])

    # ── One-time seed: finEdge Scanner plans (Free + paid durations) ────────
    if col.count_documents({"product": SIM_PRODUCT_SCANNER}) == 0:
        col.insert_many([dict(p) for p in _SCANNER_DEFAULT_PLANS])

    # ── One-time migration: plan_id (string slug) -> real Mongo _id ────────
    # This collection used to store its own hand-picked "plan_id" field
    # ("free"/"oneday"/...) as the primary reference. Every plan doc still
    # carrying that old field gets it renamed to `slug` (the _id was always
    # there, just unused as a reference) — self-healing, runs on every
    # request via this function, so it fixes itself in any environment.
    for doc in col.find({"plan_id": {"$exists": True}}):
        col.update_one(
            {"_id": doc["_id"]},
            {"$set": {"slug": doc.get("slug") or doc["plan_id"]}, "$unset": {"plan_id": ""}},
        )

    # sim_user_subscriptions.plan_id used to store that same old slug — any
    # doc still holding a non-ObjectId value there gets remapped to the real
    # plan _id (looked up by slug, now that the rename above has run), so an
    # already-granted subscription doesn't get silently orphaned by the
    # reference-scheme change.
    for sub_doc in subs_col.find({"plan_id": {"$exists": True, "$ne": None}}):
        stored = sub_doc.get("plan_id")
        if _looks_like_object_id(stored):
            continue
        plan = col.find_one({"slug": stored})
        if plan:
            subs_col.update_one({"_id": sub_doc["_id"]}, {"$set": {"plan_id": str(plan["_id"])}})

    # sim_user_subscriptions.status used to store "active"/"expired"/
    # "cancelled" strings — migrate any doc still holding a string to the
    # matching numeric code (SIM_SUB_STATUS_*).
    _status_str_to_code = {v: k for k, v in SIM_SUB_STATUS_LABELS.items()}
    for sub_doc in subs_col.find({"status": {"$type": "string"}}):
        code = _status_str_to_code.get(sub_doc["status"])
        if code is not None:
            subs_col.update_one({"_id": sub_doc["_id"]}, {"$set": {"status": code}})

    # Backfill fields added to _SIM_DEFAULT_PLANS after this collection was
    # first seeded (e.g. the Subscription Plan Configuration fields) — only
    # fills keys that are missing entirely, so it never clobbers values an
    # admin has already edited via the Subscription Plans screen. Matched by
    # slug now (plan_id is never stored, always derived from _id).
    for default in _SIM_DEFAULT_PLANS:
        existing = col.find_one({"slug": default["slug"]})
        if existing is None:
            continue
        missing = {k: v for k, v in default.items() if k not in existing}
        # Migrate renamed fields: carry the old bool value over as the new
        # mode string (rather than the schema's default) so an admin's prior
        # enabled/disabled choice survives the rename, then drop the old key.
        unset = {}
        for old_key, (new_key, value_map) in _SIM_PLAN_FIELD_RENAMES.items():
            if old_key in existing:
                if new_key not in existing:
                    missing[new_key] = value_map.get(existing[old_key], default.get(new_key))
                unset[old_key] = ""
        update: dict[str, dict] = {}
        if missing:
            update["$set"] = missing
        if unset:
            update["$unset"] = unset
        if update:
            col.update_one({"_id": existing["_id"]}, update)

    _sim_subscription_plans_seeded = True


def _sim_plans_list_response(product: str = SIM_PRODUCT_SIMULATOR) -> list[dict[str, Any]]:
    """
    Shared by GET /simulator/subscription/plans (NSE, product="simulator" by
    default — every existing caller's URL is unchanged) and the crypto mirror
    at GET /simulator/crypto-paper-trade/subscription/plans (always passes
    product="crypto"). Scoped via _sim_product_query_filter so a missing
    `product` on a legacy doc still counts as "simulator" (see that helper).
    """
    _seed_sim_subscription_plans_if_empty()
    col = _shared_mongo._db["sim_subscription_plans"]
    return [_sim_plan_public(d) for d in col.find(_sim_product_query_filter(product)).sort("sort_order", 1)]


def _sim_my_plan_response(user_id: Any, product: str = SIM_PRODUCT_SIMULATOR) -> dict[str, Any]:
    """
    Shared by GET /simulator/subscription/my-plan (NSE, product="simulator"
    by default — every existing caller's URL/response is unchanged) and the
    crypto mirror at GET /simulator/crypto-paper-trade/subscription/my-plan
    (always passes product="crypto"). Resolution logic is otherwise identical
    to before this change — only which sim_user_subscriptions row counts as
    "the" active one, and which slug Free falls back to, now depend on
    `product` (_sim_product_query_filter / _SIM_FREE_SLUG_BY_PRODUCT).
    """
    _seed_sim_subscription_plans_if_empty()
    subs_col = _shared_mongo._db["sim_user_subscriptions"]

    free_slug = _SIM_FREE_SLUG_BY_PRODUCT.get(product, "free")
    sub_doc = subs_col.find_one(
        {**_sim_user_or_filter(user_id), **_sim_product_query_filter(product)},
        sort=[("_id", -1)],
    ) if user_id else None

    sub_status = _sim_sub_effective_status(sub_doc)
    is_active_sub = sub_status == SIM_SUB_STATUS_ACTIVE

    plan_id = sub_doc["plan_id"] if (sub_doc and is_active_sub) else free_slug
    plan = _sim_find_plan(plan_id) or _sim_find_plan(free_slug) or {}

    # Once a paid sub_doc expires/cancels, plan_id (and so plan/limits) falls
    # back to Free above — expires_at/starts_at must follow that same fallback,
    # else the response reports "Free" but still carries the old paid plan's
    # dates (e.g. "Free — expires tomorrow"), which is just the previous
    # plan's stale expiry, not anything to do with the Free tier itself.
    expires_at = sub_doc.get("expires_at") if (sub_doc and is_active_sub) else None
    starts_at  = sub_doc.get("starts_at")  if (sub_doc and is_active_sub) else None

    advanced_slots_purchased = int((sub_doc or {}).get("advanced_slots_purchased") or 0) if is_active_sub else 0
    # "free"/"expired"/"active" here describes which tier is in effect (used
    # by the frontend's isFreePlan checks), not the raw subscription-row
    # status — a cancelled sub_doc already resolves plan_id back to the
    # product's free slug above, so it naturally lands in the "free" branch
    # here too. Checked via plan["slug"] rather than plan_id == free_slug
    # directly — a persisted free sub_doc (see the admin user-sim-plan
    # backfill) has its plan_id self-healing-migrated from the slug to the
    # plan's real _id by _seed_sim_subscription_plans_if_empty, so the
    # literal string won't always match even though the plan itself is still
    # Free.
    status = "free" if plan.get("slug") == free_slug else ("expired" if sub_status == SIM_SUB_STATUS_EXPIRED else "active")

    return {
        "plan_id": str(plan.get("_id", "")),
        "plan_name": plan["plan_name"],
        "active_strategy_limit": plan["active_strategy_limit"],
        "advanced_slots_included": plan["advanced_slots"],
        "advanced_slots_purchased": advanced_slots_purchased,
        "advanced_slots_total": plan["advanced_slots"] + advanced_slots_purchased,
        "paper_trading": plan["paper_trading"],
        "live_trading": plan["live_trading"],
        "live_mtm": plan["live_mtm"],
        "stop_loss_target": plan["stop_loss_target"],
        "upper_lower_adjustment": plan["upper_lower_adjustment"],
        "telegram_email_alerts": plan["telegram_email_alerts"],
        "buy_extra_slots": plan["buy_extra_slots"],
        "tradingview_integration": plan["tradingview_integration"],
        "priority_queue": plan["priority_queue"],
        "execution_log_days": plan["execution_log_days"],
        "api_priority": plan["api_priority"],
        "status": status,
        "expires_at": expires_at,
        "starts_at": starts_at,
        # Granular fields added for the Subscription Plan Configuration
        # screen — previously only exposed on the admin-facing plan catalog
        # (GET /simulator/admin/subscription-plans), never on this
        # resolved-per-user endpoint, so no Simulator page could actually
        # gate anything on them.
        "sl_target_individual_leg_sl": plan["sl_target_individual_leg_sl"],
        "sl_target_individual_leg_target": plan["sl_target_individual_leg_target"],
        "sl_target_overall_sl": plan["sl_target_overall_sl"],
        "sl_target_overall_target": plan["sl_target_overall_target"],
        "webhook_url_limit": plan["webhook_url_limit"],
        # New, so any custom plan saved before this change won't have them yet
        # — same .get()-with-default pattern as tv_price_alerts below.
        "create_strategy_webhook_mode": plan.get("create_strategy_webhook_mode", "disabled"),
        "create_strategy_webhook_limit": plan.get("create_strategy_webhook_limit", 0),
        "tv_bar_replay": plan["tv_bar_replay"],
        "tv_alerts_enabled": plan["tv_alerts_enabled"],
        # .get() with a default here, unlike the plain [] access on the older
        # fields above — these two are new, so any custom (non-built-in-slug)
        # plan saved before this change won't have them yet, and only the
        # built-in free/oneday/standard/pro plans get auto-backfilled (see
        # _seed_sim_subscription_plans_if_empty's slug-matched backfill).
        "tv_price_alerts": plan.get("tv_price_alerts", False),
        "tv_price_alerts_count": plan.get("tv_price_alerts_count", 0),
        "tv_trendline_alerts": plan["tv_trendline_alerts"],
        "tv_trendline_alerts_count": plan.get("tv_trendline_alerts_count", 0),
        "tv_indicator_alerts": plan["tv_indicator_alerts"],
        "tv_max_alerts_per_strategy": plan["tv_max_alerts_per_strategy"],
        "tv_max_indicator_conditions": plan["tv_max_indicator_conditions"],
        "manual_position_closing": plan["manual_position_closing"],
        "auto_position_management": plan["auto_position_management"],
        "position_telegram_notifications": plan["position_telegram_notifications"],
        "trade_button_mode": plan["trade_button_mode"],
        "trade_generate_webhook_mode": plan["trade_generate_webhook_mode"],
        "trade_add_alert_mode": plan["trade_add_alert_mode"],
        "trade_payoff_graph_sl_mode": plan["trade_payoff_graph_sl_mode"],
        "upgrade_popup_enabled": plan["upgrade_popup_enabled"],
        # finEdge Scanner settings of the plan (missing on a plan saved before they existed -> defaults)
        **{k: plan.get(k, v) for k, v in SCANNER_PLAN_DEFAULTS.items()},
    }


class AdminPlanIn(BaseModel):
    # plan_id is NOT settable here — it's always the plan's real Mongo _id
    # (auto-generated on create, immutable after). slug is an optional,
    # purely internal/cosmetic tag (only "free" is actually load-bearing —
    # see _sim_find_plan's fallback-to-free-plan resolution).
    slug: Optional[str] = None
    # "simulator" (NSE) or "crypto" (Delta Exchange). Defaults to "simulator"
    # so the existing admin Subscription Plans screen — which doesn't yet
    # send this field — keeps creating/editing NSE plans exactly as before;
    # a product selector there is a separate, later frontend change.
    product: str = SIM_PRODUCT_SIMULATOR
    plan_name: str
    plan_description: str = ""
    billing_type: str = "monthly"  # monthly | yearly | lifetime | oneday
    most_popular: bool = False
    is_active: bool = True
    has_billing_toggle: bool = False
    sort_order: int = 0
    # Pricing
    price_oneday: Optional[float] = None
    price_monthly: Optional[float] = None
    price_yearly: Optional[float] = None
    original_yearly: Optional[float] = None
    per_day_monthly: Optional[float] = None
    per_day_yearly: Optional[float] = None
    # Strategy config
    active_strategy_limit: int = -1  # -1 = unlimited
    advanced_slots: int = 0
    extra_slot_price: Optional[float] = None
    buy_extra_slots: bool = False
    # Stop Loss & Target
    stop_loss_target: bool = False
    sl_target_individual_leg_sl: bool = False
    sl_target_individual_leg_target: bool = False
    sl_target_overall_sl: bool = False
    sl_target_overall_target: bool = False
    # Webhook — trade_generate_webhook_mode is the sole on/off/locked control now
    # (webhook_enabled used to duplicate it as a separate boolean; removed since
    # the two always moved together and having both was confusing to configure).
    # Gates webhooks on an *existing* strategy only (per-side SL webhook,
    # "update strategy" webhook) — see create_strategy_webhook_mode below for
    # the separate "create a brand-new strategy via webhook" feature.
    webhook_url_limit: int = 0  # -1 = unlimited
    # Distinct from trade_generate_webhook_mode/webhook_url_limit above: gates
    # only the "Generate Webhook URL" flow that creates a brand-new strategy
    # (blank/not-yet-saved builder) once the webhook fires. Never applies to
    # webhooks on an existing strategy. create_strategy_webhook_limit caps how
    # many currently-active (not exited/closed) strategies created this way a
    # user can have at once — strategies created any other way never count
    # against it.
    create_strategy_webhook_mode: Literal["enabled", "disabled", "locked"] = "disabled"
    create_strategy_webhook_limit: int = 0  # -1 = unlimited
    # TradingView
    tradingview_integration: bool = False
    tv_bar_replay: bool = False
    tv_alerts_enabled: bool = False
    tv_price_alerts: bool = False
    tv_price_alerts_count: int = 0  # -1 = unlimited
    tv_trendline_alerts: bool = False
    tv_trendline_alerts_count: int = 0  # -1 = unlimited
    tv_indicator_alerts: bool = False
    tv_max_alerts_per_strategy: int = 0  # -1 = unlimited
    tv_max_indicator_conditions: int = 0
    # Position management
    manual_position_closing: bool = True
    auto_position_management: bool = False
    position_telegram_notifications: bool = False
    # Trade features — 3-state per button: "enabled" (works normally), "disabled"
    # (hidden), "locked" (visible but shows a plan-comparison prompt on click —
    # actual click-time wiring into the live Simulator pages is a follow-up;
    # this only stores the admin's chosen mode for now).
    trade_button_mode: Literal["enabled", "disabled", "locked"] = "enabled"
    trade_generate_webhook_mode: Literal["enabled", "disabled", "locked"] = "disabled"
    trade_add_alert_mode: Literal["enabled", "disabled", "locked"] = "disabled"
    trade_payoff_graph_sl_mode: Literal["enabled", "disabled", "locked"] = "disabled"
    # Upgrade configuration
    upgrade_popup_enabled: bool = True
    credit_purchase_enabled: bool = False
    credit_purchase_amount: Optional[float] = None
    # Misc existing flags
    paper_trading: bool = True
    live_trading: bool = False
    live_mtm: bool = True
    upper_lower_adjustment: bool = False
    telegram_email_alerts: bool = False
    priority_queue: bool = False
    custom_strategies: bool = False
    reentry: bool = False
    premium_support: bool = False
    execution_log_days: int = 7
    api_priority: str = "none"
    card_features: list[str] = []
    card_inherit_label: Optional[str] = None
    # finEdge Scanner — read by algo.scanner (scanner/credits.py) for plain users on this plan
    scanner_enabled: bool = True
    scanner_backtest_enabled: bool = True
    scanner_credit_mode: Literal["daily", "one_time"] = "daily"
    scanner_daily_credits: int = 20  # backtest credits per day (or in total for one_time)
    scanner_reset_time: str = "00:00"  # IST HH:MM — when daily credits reset
    scanner_all_formulas: bool = False  # False = only scanner_allowed_formulas
    scanner_allowed_formulas: list[str] = ["6 Month Performance", "1 Year Performance", "1 Month Volatility"]
    scanner_eod_enabled: bool = True
    scanner_portfolio_menu_enabled: bool = True  # Portfolio access
    scanner_portfolio_limit: int = -1  # saved portfolios allowed, -1 = unlimited
    # free trial of THIS plan for users who are not on a paid scanner plan (one trial per user per plan).
    # While the trial runs the user gets these limits instead of Scanner Free's.
    scanner_trial_enabled: bool = False
    scanner_trial_days: int = 7
    scanner_trial_backtest_enabled: bool = True
    scanner_trial_daily_credits: int = 10
    scanner_trial_all_formulas: bool = False
    scanner_trial_allowed_formulas: list[str] = ["6 Month Performance", "1 Year Performance", "1 Month Volatility"]
    scanner_trial_eod_enabled: bool = True
    scanner_trial_portfolio_limit: int = 1  # portfolios during the trial; 0 = no portfolio access, -1 = unlimited
    # extra billing durations (1 month = price_monthly, 1 year = price_yearly)
    price_quarterly: Optional[float] = None   # 3 months
    price_half_yearly: Optional[float] = None  # 6 months
    # "actual" (strike-through) price per duration; the price_* fields above are the discounted selling price.
    # original_yearly (declared with the pricing fields) is the 1-year one.
    original_monthly: Optional[float] = None
    original_quarterly: Optional[float] = None
    original_half_yearly: Optional[float] = None


def _normalize_plan_cascade(doc: dict) -> dict:
    """
    Server-side backstop mirroring the admin UI's parent/child greying-out —
    zeroes out child permissions whenever their parent is disabled, so a direct
    API call can't save an inconsistent hierarchy (GitHub-style permissions:
    disabling a parent disables everything under it).
    """
    if not doc.get("stop_loss_target"):
        doc["sl_target_individual_leg_sl"] = False
        doc["sl_target_individual_leg_target"] = False
        doc["sl_target_overall_sl"] = False
        doc["sl_target_overall_target"] = False
    if doc.get("advanced_slots", 0) <= 0:
        doc["advanced_slots"] = 0
    if not doc.get("tradingview_integration"):
        doc["tv_bar_replay"] = False
        doc["tv_alerts_enabled"] = False
        doc["tv_price_alerts"] = False
        doc["tv_price_alerts_count"] = 0
        doc["tv_trendline_alerts"] = False
        doc["tv_trendline_alerts_count"] = 0
        doc["tv_indicator_alerts"] = False
        doc["tv_max_alerts_per_strategy"] = 0
        doc["tv_max_indicator_conditions"] = 0
    if not doc.get("tv_alerts_enabled"):
        doc["tv_price_alerts"] = False
        doc["tv_price_alerts_count"] = 0
        doc["tv_trendline_alerts"] = False
        doc["tv_trendline_alerts_count"] = 0
        doc["tv_indicator_alerts"] = False
        doc["tv_max_alerts_per_strategy"] = 0
    if not doc.get("tv_price_alerts"):
        doc["tv_price_alerts_count"] = 0
    if not doc.get("tv_trendline_alerts"):
        doc["tv_trendline_alerts_count"] = 0
    if not doc.get("tv_indicator_alerts"):
        doc["tv_max_indicator_conditions"] = 0
    if doc.get("trade_generate_webhook_mode") == "disabled":
        doc["webhook_url_limit"] = 0
    if doc.get("create_strategy_webhook_mode") == "disabled":
        doc["create_strategy_webhook_limit"] = 0
    if not doc.get("credit_purchase_enabled"):
        doc["credit_purchase_amount"] = None
    # scanner: reset time must be a valid HH:MM; credits/limits never below their minimum
    try:
        h, m = str(doc.get("scanner_reset_time") or "00:00").split(":")
        assert 0 <= int(h) <= 23 and 0 <= int(m) <= 59
        doc["scanner_reset_time"] = f"{int(h):02d}:{int(m):02d}"
    except Exception:
        doc["scanner_reset_time"] = "00:00"
    doc["scanner_daily_credits"] = max(0, int(doc.get("scanner_daily_credits") or 0))
    if doc.get("scanner_portfolio_limit", -1) < -1:
        doc["scanner_portfolio_limit"] = -1
    doc["scanner_trial_days"] = min(90, max(1, int(doc.get("scanner_trial_days") or 7)))
    doc["scanner_trial_daily_credits"] = max(0, int(doc.get("scanner_trial_daily_credits") or 0))
    if doc.get("scanner_trial_portfolio_limit", 1) < -1:
        doc["scanner_trial_portfolio_limit"] = -1
    return doc



# ── Admin plan catalogue ─────────────────────────────────────────────────────

def admin_list_plans() -> list[dict[str, Any]]:
    """Full plan catalogue including inactive plans, all fields — plus active_subscribers, a live count from
    sim_user_subscriptions (the only thing tying a user to a plan; there is no real foreign key)."""
    _seed_sim_subscription_plans_if_empty()
    col = _shared_mongo._db["sim_subscription_plans"]
    plans = [_sim_plan_public(d) for d in col.find({}).sort("sort_order", 1)]
    counts_by_plan: dict[str, int] = {}
    for row in _shared_mongo._db["sim_user_subscriptions"].aggregate([
        {"$match": {"status": SIM_SUB_STATUS_ACTIVE}},
        {"$group": {"_id": "$plan_id", "count": {"$sum": 1}}},
    ]):
        counts_by_plan[row["_id"]] = row["count"]
    for plan in plans:
        plan["active_subscribers"] = counts_by_plan.get(plan["plan_id"], 0)
    return plans


def admin_create_plan(body: AdminPlanIn) -> dict:
    """plan_id is never accepted from the client — Mongo assigns the real _id on insert."""
    doc = _normalize_plan_cascade(body.dict())
    result = _shared_mongo._db["sim_subscription_plans"].insert_one(doc)
    return {"ok": True, "plan_id": str(result.inserted_id)}


def admin_update_plan(plan_id: str, body: AdminPlanIn) -> dict:
    """Full replace of the editable fields. Raises ValueError (bad id) / LookupError (no such plan)."""
    try:
        oid = ObjectId(plan_id)
    except Exception:
        raise ValueError(f"Invalid plan_id '{plan_id}'")
    doc = _normalize_plan_cascade(body.dict())
    result = _shared_mongo._db["sim_subscription_plans"].update_one({"_id": oid}, {"$set": doc}, upsert=False)
    if result.matched_count == 0:
        raise LookupError(f"Plan '{plan_id}' not found")
    return {"ok": True}


def admin_delete_plan(plan_id: str) -> dict:
    """The "free" slug is protected (system fallback); a plan with active subscribers cannot be deleted.
    Raises ValueError (400) / LookupError (404) / PermissionError (409)."""
    try:
        oid = ObjectId(plan_id)
    except Exception:
        raise ValueError(f"Invalid plan_id '{plan_id}'")
    col = _shared_mongo._db["sim_subscription_plans"]
    target = col.find_one({"_id": oid})
    if target and target.get("slug") == "free":
        raise ValueError("Cannot delete the Free plan — it's the system fallback for expired/no subscriptions.")
    active = _shared_mongo._db["sim_user_subscriptions"].count_documents({"plan_id": plan_id, "status": SIM_SUB_STATUS_ACTIVE})
    if active > 0:
        raise PermissionError(f"Cannot delete '{plan_id}' — {active} user(s) are currently active on this plan. Move them to another plan first.")
    if col.delete_one({"_id": oid}).deleted_count == 0:
        raise LookupError(f"Plan '{plan_id}' not found")
    return {"ok": True}


def resolve_user_plan_for(user_id: Any, product: str) -> dict:
    """The user's effective plan doc for one product: their active subscription's plan, else that product's
    Free plan. {} when even the Free plan is missing. Used by algo.scanner for product="scanner"."""
    _seed_sim_subscription_plans_if_empty()
    free_slug = _SIM_FREE_SLUG_BY_PRODUCT.get(product, "free")
    sub_doc = _shared_mongo._db["sim_user_subscriptions"].find_one(
        {**_sim_user_or_filter(user_id), **_sim_product_query_filter(product)}, sort=[("_id", -1)],
    ) if user_id else None
    active = _sim_sub_effective_status(sub_doc) == SIM_SUB_STATUS_ACTIVE
    return _sim_find_plan(sub_doc["plan_id"] if (sub_doc and active) else free_slug) or _sim_find_plan(free_slug) or {}


def start_signup_trial(user_id: str) -> None:
    """New user -> start the free trial automatically. The trial is the one configured on the first active
    finEdge Scanner plan (lowest sort order) that has scanner_trial_enabled; its limits apply for
    scanner_trial_days (see algo.scanner scanner/credits.py). Never raises: a trial problem must not break sign-up."""
    try:
        db = _shared_mongo._db
        plan = db["sim_subscription_plans"].find_one(
            {"product": SIM_PRODUCT_SCANNER, "is_active": True, "scanner_trial_enabled": True},
            sort=[("sort_order", 1)],
        )
        if not plan or not user_id:
            return
        now = datetime.now(timezone.utc)
        col = db["scanner_trials"]
        try:
            col.create_index([("user_id", 1), ("plan_id", 1)], unique=True)
        except Exception:
            pass
        col.update_one(
            {"user_id": str(user_id), "plan_id": str(plan["_id"])},
            {"$setOnInsert": {"plan_name": plan.get("plan_name"), "started_at": now.isoformat(),
                              "expires_at": (now + timedelta(days=max(1, int(plan.get("scanner_trial_days") or 7)))).isoformat()}},
            upsert=True,
        )
    except Exception:
        pass
