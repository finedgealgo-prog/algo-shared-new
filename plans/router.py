"""
router.py
─────────
Subscription-plan endpoints, mounted by algo.simulator (8001) and algo.scanner (8002) — same paths, same code:

  GET    /simulator/subscription/my-plan?product=simulator|crypto   (login)  the caller's resolved plan
  GET    /simulator/subscription/plans?product=...                  (public) plan catalogue
  GET    /simulator/admin/subscription-plans                                 admin: every plan (+ active users)
  POST   /simulator/admin/subscription-plans                                 admin: create
  PUT    /simulator/admin/subscription-plans/{plan_id}                       admin: update
  DELETE /simulator/admin/subscription-plans/{plan_id}                       admin: delete
  GET    /simulator/admin/subscriptions?plan_id=&product=                    admin: who is on which plan
  GET    /simulator/admin/user-sim-plan/{user_id}                            admin: one user's plan
  DELETE /simulator/admin/user-sim-plan/{user_id}                            admin: cancel a user's plan
  POST   /simulator/admin/grant-sim-plan                                     admin: give a user a plan
  GET    /simulator/crypto-paper-trade/subscription/plans | my-plan          crypto mirrors

Mount with:  from shared.plans.router import router as plans_router; app.include_router(plans_router)
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException

from features import auth as app_auth

from . import service as plans
from .service import (
    SIM_PRODUCT_SIMULATOR, SIM_SUB_STATUS_ACTIVE, SIM_SUB_STATUS_CANCELLED, SIM_SUB_STATUS_LABELS,
    _SIM_FREE_SLUG_BY_PRODUCT, _seed_sim_subscription_plans_if_empty, _shared_mongo, _sim_find_plan,
    _sim_product_query_filter, _sim_sub_effective_status, _sim_user_or_filter,
)

router = APIRouter()


@router.get("/simulator/subscription/plans")
def subscription_plans(product: str = plans.SIM_PRODUCT_SIMULATOR) -> list[dict[str, Any]]:
    return plans._sim_plans_list_response(product)


@router.get("/simulator/subscription/my-plan")
def subscription_my_plan(
    product: str = plans.SIM_PRODUCT_SIMULATOR,
    current_user: dict = Depends(app_auth.require_current_user),
) -> dict[str, Any]:
    raw = current_user.get("_id")
    user_id = str(raw) if raw else "6a3917c7e0e323bfd2a398e7"  # same fallback algo.simulator uses
    return plans._sim_my_plan_response(user_id, product)


@router.get("/simulator/admin/subscription-plans")
def admin_list_plans() -> list[dict[str, Any]]:
    return plans.admin_list_plans()


@router.post("/simulator/admin/subscription-plans")
def admin_create_plan(body: plans.AdminPlanIn) -> dict:
    return plans.admin_create_plan(body)


def _http(exc: Exception) -> HTTPException:
    code = {ValueError: 400, LookupError: 404, PermissionError: 409}.get(type(exc), 500)
    return HTTPException(status_code=code, detail=str(exc).strip("'\""))


@router.put("/simulator/admin/subscription-plans/{plan_id}")
def admin_update_plan(plan_id: str, body: plans.AdminPlanIn) -> dict:
    try:
        return plans.admin_update_plan(plan_id, body)
    except (ValueError, LookupError) as exc:
        raise _http(exc)


class _ActiveIn(plans.BaseModel):
    is_active: bool


@router.put("/simulator/admin/subscription-plans/{plan_id}/active")
def admin_set_plan_active(plan_id: str, body: _ActiveIn, user: dict = Depends(app_auth.require_current_user)) -> dict:
    """Switch one plan on/off from the plans list. Touches ONLY is_active (the full PUT above replaces
    every field). Admin login required — checked here, whatever AUTH_ENFORCEMENT_ENABLED says."""
    if not user.get("is_admin"):
        raise HTTPException(status_code=403, detail="Only an admin can change a plan")
    try:
        oid = ObjectId(plan_id)
    except Exception:
        raise HTTPException(status_code=400, detail=f"Invalid plan_id '{plan_id}'")
    res = _shared_mongo._db["sim_subscription_plans"].update_one({"_id": oid}, {"$set": {"is_active": body.is_active}})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Plan not found")
    return {"ok": True, "is_active": body.is_active}


@router.delete("/simulator/admin/subscription-plans/{plan_id}")
def admin_delete_plan(plan_id: str) -> dict:
    try:
        return plans.admin_delete_plan(plan_id)
    except (ValueError, LookupError, PermissionError) as exc:
        raise _http(exc)


@router.get("/simulator/admin/user-sim-plan/{user_id}")
async def simulator_admin_get_user_sim_plan(user_id: str, product: str = SIM_PRODUCT_SIMULATOR) -> dict:
    """Admin: get the current sim plan for a given user_id. A user with no
    subscription history at all has never had a row in sim_user_subscriptions
    — the Free tier was purely synthesized on the fly and so had nothing for
    the admin Subscriptions table to show. Backfill one real "free" row here
    (plan_id stays the literal free-slug sentinel for `product`, same one
    every other resolver — my-plan, resolve_user_plan, etc. — already falls
    back to when there's no sub_doc, so this changes nothing about how those
    resolve; it just makes the Free tier a persisted, admin-visible record
    too). ?product defaults to "simulator" so the existing admin Subscriptions
    table (NSE) is unaffected; pass product=crypto for the crypto tab."""
    _seed_sim_subscription_plans_if_empty()
    subs_col  = _shared_mongo._db["sim_user_subscriptions"]
    free_slug = _SIM_FREE_SLUG_BY_PRODUCT.get(product, "free")

    sub_doc = subs_col.find_one(
        {**_sim_user_or_filter(user_id), **_sim_product_query_filter(product)},
        sort=[("_id", -1)],
    )
    if not sub_doc:
        free_plan = _sim_find_plan(free_slug)
        free_name = free_plan.get("plan_name", "Free") if free_plan else "Free"
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            user_ref: Any = ObjectId(user_id)
        except Exception:
            user_ref = user_id
        subs_col.insert_one({
            "user_id":      user_ref,
            "plan_id":      free_slug,
            "plan_name":    free_name,
            "product":      product,
            "status":       SIM_SUB_STATUS_ACTIVE,
            "starts_at":    now_str,
            "expires_at":   None,
            "billing":      None,
            "reference_by": "system_free",
            "advanced_slots_purchased": 0,
            "updated_at":   now_str,
        })
        return {"plan_id": free_slug, "plan_name": free_name, "product": product, "status": "free", "expires_at": None, "reference_by": "system_free"}

    expires_at = sub_doc.get("expires_at")
    status     = SIM_SUB_STATUS_LABELS[_sim_sub_effective_status(sub_doc)]
    plan_id    = sub_doc.get("plan_id", free_slug)
    plan_doc   = _sim_find_plan(plan_id) or {}
    # Checked via plan_doc["slug"] rather than plan_id == free_slug — see the
    # matching note in simulator_subscription_my_plan above.
    if plan_doc.get("slug") == free_slug and status == "active":
        status = "free"

    return {
        "plan_id":      plan_id,
        "plan_name":    plan_doc.get("plan_name") or sub_doc.get("plan_name") or plan_id,
        "product":      sub_doc.get("product") or SIM_PRODUCT_SIMULATOR,
        "status":       status,
        "expires_at":   expires_at,
        "starts_at":    sub_doc.get("starts_at"),
        "billing":      sub_doc.get("billing"),
        "reference_by": sub_doc.get("reference_by"),
    }


@router.delete("/simulator/admin/user-sim-plan/{user_id}")
async def simulator_admin_cancel_user_sim_plan(user_id: str, product: str = SIM_PRODUCT_SIMULATOR) -> dict:
    """Admin: cancel the given user's current active sim plan. Targets only
    the currently-active row (by _id) for `product` — sim_user_subscriptions
    is an append-only history now, so a blind update-by-user_id could
    otherwise hit an arbitrary past (already-cancelled/expired) row, or (now
    that crypto rows share this collection) the wrong product's row entirely,
    instead of the live one for the product actually being cancelled.
    ?product defaults to "simulator" so the existing admin Subscriptions
    table (NSE) is unaffected; pass product=crypto for the crypto tab."""
    subs_col = _shared_mongo._db["sim_user_subscriptions"]
    current = subs_col.find_one(
        {**_sim_user_or_filter(user_id), "status": SIM_SUB_STATUS_ACTIVE, **_sim_product_query_filter(product)},
        sort=[("_id", -1)],
    )
    if not current:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="No active sim plan found for this user")
    subs_col.update_one(
        {"_id": current["_id"]},
        {"$set": {"status": SIM_SUB_STATUS_CANCELLED, "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}},
    )
    return {"ok": True}


@router.post("/simulator/admin/grant-sim-plan")
async def simulator_admin_grant_sim_plan(payload: dict) -> dict:
    """
    Admin-only: instantly activate a sim plan for any user without payment.
    Body: { user_id, plan_id, plan_name, validity_days, billing, product }

    `product` ("simulator" | "crypto") is optional, defaulting to "simulator"
    — kept optional rather than required so any existing caller (e.g. an
    already-deployed admin UI build that doesn't yet send it) keeps granting
    NSE plans exactly as before, rather than 422ing. New/updated callers
    should always pass it explicitly once the admin UI gets a product
    selector (separate frontend change).
    """
    user_id_raw   = str(payload.get("user_id") or "").strip()
    plan_id_input = str(payload.get("plan_id") or "").strip()
    validity_days = int(payload.get("validity_days") or 30)
    billing       = str(payload.get("billing") or "monthly")
    product       = str(payload.get("product") or SIM_PRODUCT_SIMULATOR).strip()

    if not user_id_raw or not plan_id_input:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="user_id and plan_id are required")

    _seed_sim_subscription_plans_if_empty()
    # Accepts either the plan's real _id or a slug (e.g. "free") — always
    # normalized to the real _id below before it's stored, so
    # sim_user_subscriptions.plan_id is consistently an _id regardless of
    # which form the caller passed.
    plan_doc = _sim_find_plan(plan_id_input)
    if not plan_doc:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=f"Plan '{plan_id_input}' not found in sim_subscription_plans")
    plan_id   = str(plan_doc["_id"])
    plan_name = str(payload.get("plan_name") or plan_doc.get("plan_name") or plan_id)
    # Trust the plan doc's own product over whatever the caller passed, if
    # they disagree — a grant should never end up scoped to a different
    # product than the plan it's actually granting.
    product = plan_doc.get("product") or product

    now = datetime.now(timezone.utc)
    now_str = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    expires_at = (now + timedelta(days=validity_days)).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Support both ObjectId and string storage — try ObjectId first
    try:
        user_oid = ObjectId(user_id_raw)
    except Exception:
        user_oid = None

    subs_col = _shared_mongo._db["sim_user_subscriptions"]
    # Always insert a fresh row — sim_user_subscriptions is an append-only
    # history of every grant/cancel, not one row per user that gets
    # overwritten in place. Any row still marked active for this user FOR
    # THIS SAME PRODUCT is superseded (cancelled) first, mirroring the same
    # cancel-then-insert pattern payment.py's admin_grant_subscription/
    # verify_payment already use for the generic subscriptions collection —
    # scoped by product so granting a crypto plan can never cancel a user's
    # separate, still-active NSE plan (or vice versa).
    subs_col.update_many(
        {**_sim_user_or_filter(user_id_raw), "status": SIM_SUB_STATUS_ACTIVE, **_sim_product_query_filter(product)},
        {"$set": {"status": SIM_SUB_STATUS_CANCELLED, "updated_at": now_str}},
    )
    subs_col.insert_one({
        "user_id":     user_oid if user_oid else user_id_raw,
        "plan_id":     plan_id,
        "plan_name":   plan_name,
        "product":     product,
        "status":      SIM_SUB_STATUS_ACTIVE,
        "starts_at":   now_str,
        "expires_at":  expires_at,
        "billing":     billing,
        "payment_id":  "admin_grant",
        "reference_by": "admin",
        "advanced_slots_purchased": 0,
        "updated_at":  now_str,
    })

    return {
        "ok": True,
        "user_id": user_id_raw,
        "plan_id": plan_id,
        "plan_name": plan_name,
        "product": product,
        "validity_days": validity_days,
        "expires_at": expires_at,
    }




@router.get("/simulator/admin/subscriptions")
async def simulator_admin_list_subscriptions(plan_id: Optional[str] = None, product: Optional[str] = None) -> list[dict[str, Any]]:
    """
    Admin: every sim_user_subscriptions row, joined with the subscriber's
    name/email (from user_details) and the plan's current name (from
    sim_subscription_plans) — this is the actual "which user has which plan"
    view, since sim_user_subscriptions.plan_id is only a matching string, not
    a real foreign key into sim_subscription_plans. Optional ?plan_id= filters
    to one plan's subscribers (used by the "N active users" badge on the
    Subscription Plans list). Optional ?product=simulator|crypto filters to
    one product's rows; omitted (the default) returns both NSE and crypto
    rows together, each tagged with its own `product` field below, so the
    admin table can show/tell them apart at a glance without a filter.
    """
    _seed_sim_subscription_plans_if_empty()
    subs_col = _shared_mongo._db["sim_user_subscriptions"]
    query: dict[str, Any] = {"plan_id": plan_id} if plan_id else {}
    if product:
        query.update(_sim_product_query_filter(product))
    docs = list(subs_col.find(query).sort("expires_at", -1))

    users_col = _shared_mongo._db[app_auth.USERS_COLLECTION]
    plans_col = _shared_mongo._db["sim_subscription_plans"]
    plan_names = {str(p["_id"]): p["plan_name"] for p in plans_col.find({}, {"plan_name": 1})}

    rows = []
    for doc in docs:
        user_id_raw = doc.get("user_id")
        user_doc = None
        try:
            user_doc = users_col.find_one({"_id": ObjectId(str(user_id_raw))}, {"name": 1, "email": 1, "mobile": 1})
        except Exception:
            pass
        rows.append({
            "user_id": str(user_id_raw),
            "user_name": (user_doc or {}).get("name"),
            "user_email": (user_doc or {}).get("email"),
            "user_mobile": (user_doc or {}).get("mobile"),
            "plan_id": doc.get("plan_id"),
            "plan_name": plan_names.get(doc.get("plan_id")) or doc.get("plan_name"),
            # Missing on pre-migration docs the lazy backfill hasn't reached
            # yet — same missing-field-means-simulator fallback as every
            # other product-aware read (_sim_product_query_filter).
            "product": doc.get("product") or SIM_PRODUCT_SIMULATOR,
            "status": SIM_SUB_STATUS_LABELS[_sim_sub_effective_status(doc)],
            "billing": doc.get("billing"),
            "starts_at": doc.get("starts_at"),
            "expires_at": doc.get("expires_at"),
            "reference_by": doc.get("reference_by"),
        })
    return rows


@router.get("/simulator/crypto-paper-trade/subscription/plans")
def crypto_subscription_plans() -> list[dict[str, Any]]:
    return plans._sim_plans_list_response(plans.SIM_PRODUCT_CRYPTO)


@router.get("/simulator/crypto-paper-trade/subscription/my-plan")
def crypto_subscription_my_plan(current_user: dict = Depends(app_auth.require_current_user)) -> dict[str, Any]:
    raw = current_user.get("_id")
    return plans._sim_my_plan_response(str(raw) if raw else "6a3917c7e0e323bfd2a398e7", plans.SIM_PRODUCT_CRYPTO)
