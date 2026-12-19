"""
defaults.py
───────────
Built-in plan catalogue seeded into sim_subscription_plans (lifted from algo.simulator/api.py so every
service shares one copy). finEdge Scanner settings are added to every plan at the bottom of this file.
"""
from __future__ import annotations

from typing import Any

_SIM_DEFAULT_PLANS: list[dict[str, Any]] = [
    {
        "slug": "free", "plan_name": "Free", "product": "simulator", "most_popular": False, "is_active": True,
        "has_billing_toggle": False, "sort_order": 1,
        "price_oneday": None, "price_monthly": 0, "price_yearly": 0, "original_yearly": None,
        "per_day_monthly": None, "per_day_yearly": None,
        "active_strategy_limit": 2, "advanced_slots": 0,
        "paper_trading": True, "live_trading": False, "live_mtm": True, "stop_loss_target": True,
        "upper_lower_adjustment": True, "telegram_email_alerts": True, "buy_extra_slots": False,
        "tradingview_integration": False, "priority_queue": False, "custom_strategies": False,
        "reentry": True, "premium_support": False, "extra_slot_price": None,
        "execution_log_days": 7, "api_priority": "none",
        "card_features": ["Paper Trading", "2 Default Strategies", "30s Execution Engine", "Live MTM", "Telegram / Email Alerts"],
        "card_inherit_label": None,
        "plan_description": "Get started with paper trading and up to 2 strategies, free forever.",
        "billing_type": "monthly",
        "sl_target_individual_leg_sl": True, "sl_target_individual_leg_target": True,
        "sl_target_overall_sl": False, "sl_target_overall_target": False,
        "webhook_url_limit": 0,
        "create_strategy_webhook_mode": "locked", "create_strategy_webhook_limit": 0,
        "tv_bar_replay": False, "tv_alerts_enabled": False, "tv_price_alerts": False, "tv_price_alerts_count": 0,
        "tv_trendline_alerts": False, "tv_trendline_alerts_count": 0,
        "tv_indicator_alerts": False, "tv_max_alerts_per_strategy": 0, "tv_max_indicator_conditions": 0,
        "manual_position_closing": True, "auto_position_management": False,
        "position_telegram_notifications": True,
        "trade_button_mode": "enabled", "trade_generate_webhook_mode": "locked",
        "trade_add_alert_mode": "locked", "trade_payoff_graph_sl_mode": "locked",
        "upgrade_popup_enabled": True, "credit_purchase_enabled": False, "credit_purchase_amount": None,
    },
    {
        "slug": "oneday", "plan_name": "1 Day Plan", "product": "simulator", "most_popular": False, "is_active": True,
        "has_billing_toggle": False, "sort_order": 2,
        "price_oneday": 149, "price_monthly": None, "price_yearly": None, "original_yearly": None,
        "per_day_monthly": None, "per_day_yearly": None,
        "active_strategy_limit": 50, "advanced_slots": 0,
        "paper_trading": True, "live_trading": True, "live_mtm": True, "stop_loss_target": True,
        "upper_lower_adjustment": True, "telegram_email_alerts": True, "buy_extra_slots": False,
        "tradingview_integration": False, "priority_queue": False, "custom_strategies": True,
        "reentry": True, "premium_support": False, "extra_slot_price": None,
        "execution_log_days": 1, "api_priority": "normal",
        "card_features": ["Live Trading", "50 Active Strategies", "Stop Loss / Target", "Upper / Lower Adjustment", "Live MTM"],
        "card_inherit_label": None,
        "plan_description": "Full live trading access for a single day — try everything before you commit.",
        "billing_type": "oneday",
        "sl_target_individual_leg_sl": True, "sl_target_individual_leg_target": True,
        "sl_target_overall_sl": True, "sl_target_overall_target": True,
        "webhook_url_limit": 0,
        "create_strategy_webhook_mode": "locked", "create_strategy_webhook_limit": 0,
        "tv_bar_replay": False, "tv_alerts_enabled": False, "tv_price_alerts": False, "tv_price_alerts_count": 0,
        "tv_trendline_alerts": False, "tv_trendline_alerts_count": 0,
        "tv_indicator_alerts": False, "tv_max_alerts_per_strategy": 0, "tv_max_indicator_conditions": 0,
        "manual_position_closing": True, "auto_position_management": True,
        "position_telegram_notifications": True,
        "trade_button_mode": "enabled", "trade_generate_webhook_mode": "locked",
        "trade_add_alert_mode": "locked", "trade_payoff_graph_sl_mode": "locked",
        "upgrade_popup_enabled": True, "credit_purchase_enabled": False, "credit_purchase_amount": None,
    },
    {
        "slug": "standard", "plan_name": "Standard", "product": "simulator", "most_popular": True, "is_active": True,
        "has_billing_toggle": True, "sort_order": 3,
        "price_oneday": None, "price_monthly": 999, "price_yearly": 7999, "original_yearly": 11988,
        "per_day_monthly": 33, "per_day_yearly": 22,
        "active_strategy_limit": 50, "advanced_slots": 3,
        "paper_trading": True, "live_trading": True, "live_mtm": True, "stop_loss_target": True,
        "upper_lower_adjustment": True, "telegram_email_alerts": True, "buy_extra_slots": True,
        "tradingview_integration": True, "priority_queue": False, "custom_strategies": True,
        "reentry": True, "premium_support": False, "extra_slot_price": 75,
        "execution_log_days": 30, "api_priority": "normal",
        "card_features": ["3 Advanced Slots", "TradingView Integration", "Buy Extra Slots", "30 Day Execution Logs"],
        "card_inherit_label": "1 Day Plan +",
        "plan_description": "Unlimited regular strategies plus 3 Advanced slots, TradingView, and Webhooks.",
        "billing_type": "monthly",
        "sl_target_individual_leg_sl": True, "sl_target_individual_leg_target": True,
        "sl_target_overall_sl": True, "sl_target_overall_target": True,
        "webhook_url_limit": 1,
        "create_strategy_webhook_mode": "enabled", "create_strategy_webhook_limit": 1,
        "tv_bar_replay": True, "tv_alerts_enabled": True, "tv_price_alerts": True, "tv_price_alerts_count": 2,
        "tv_trendline_alerts": True, "tv_trendline_alerts_count": 2,
        "tv_indicator_alerts": True, "tv_max_alerts_per_strategy": 2, "tv_max_indicator_conditions": 2,
        "manual_position_closing": True, "auto_position_management": True,
        "position_telegram_notifications": True,
        "trade_button_mode": "enabled", "trade_generate_webhook_mode": "enabled",
        "trade_add_alert_mode": "enabled", "trade_payoff_graph_sl_mode": "enabled",
        "upgrade_popup_enabled": True, "credit_purchase_enabled": True, "credit_purchase_amount": 75,
    },
    {
        "slug": "pro", "plan_name": "Pro", "product": "simulator", "most_popular": False, "is_active": False,
        "has_billing_toggle": True, "sort_order": 4,
        "price_oneday": None, "price_monthly": 2499, "price_yearly": 17999, "original_yearly": 29988,
        "per_day_monthly": 83, "per_day_yearly": 49,
        "active_strategy_limit": -1, "advanced_slots": 20,
        "paper_trading": True, "live_trading": True, "live_mtm": True, "stop_loss_target": True,
        "upper_lower_adjustment": True, "telegram_email_alerts": True, "buy_extra_slots": True,
        "tradingview_integration": True, "priority_queue": True, "custom_strategies": True,
        "reentry": True, "premium_support": True, "extra_slot_price": 75,
        "execution_log_days": -1, "api_priority": "high",
        "card_features": ["20 Advanced Slots", "Priority Queue", "Unlimited Strategies", "Unlimited Logs", "High API Priority"],
        "card_inherit_label": "Standard Plan +",
        "plan_description": "Everything unlocked — unlimited strategies, 20 Advanced slots, unlimited Webhooks and alerts.",
        "billing_type": "monthly",
        "sl_target_individual_leg_sl": True, "sl_target_individual_leg_target": True,
        "sl_target_overall_sl": True, "sl_target_overall_target": True,
        "webhook_url_limit": -1,
        "create_strategy_webhook_mode": "enabled", "create_strategy_webhook_limit": -1,
        "tv_bar_replay": True, "tv_alerts_enabled": True, "tv_price_alerts": True, "tv_price_alerts_count": -1,
        "tv_trendline_alerts": True, "tv_trendline_alerts_count": -1,
        "tv_indicator_alerts": True, "tv_max_alerts_per_strategy": -1, "tv_max_indicator_conditions": 10,
        "manual_position_closing": True, "auto_position_management": True,
        "position_telegram_notifications": True,
        "trade_button_mode": "enabled", "trade_generate_webhook_mode": "enabled",
        "trade_add_alert_mode": "enabled", "trade_payoff_graph_sl_mode": "enabled",
        "upgrade_popup_enabled": False, "credit_purchase_enabled": False, "credit_purchase_amount": None,
    },
]

# Crypto (Delta Exchange BTC/ETH options paper/live trading, see
# simulator/crypto_paper_trade_router.py) plan tiers — same field shape as
# _SIM_DEFAULT_PLANS above (every key here must stay in lockstep with that
# list, since both the AdminPlanIn model and every my-plan response field
# assume every plan doc — regardless of product — carries the same schema).
# Distinct slugs ("crypto_free"/"crypto_standard"/"crypto_pro", not the bare
# "free"/"standard"/"pro" the NSE plans use) purely to avoid any accidental
# collision — "free" is the one slug that's actually load-bearing (see
# _sim_find_plan's fallback-to-free resolution), and it must keep resolving
# to the NSE Free plan for every existing (product-less/"simulator") caller.
# Seeded once by _seed_sim_subscription_plans_if_empty, same lazy pattern as
# _SIM_DEFAULT_PLANS — never re-seeded over admin edits after that.
_CRYPTO_DEFAULT_PLANS: list[dict[str, Any]] = [
    {
        "slug": "crypto_free", "plan_name": "Crypto Free", "product": "crypto", "most_popular": False, "is_active": True,
        "has_billing_toggle": False, "sort_order": 101,
        "price_oneday": None, "price_monthly": 0, "price_yearly": 0, "original_yearly": None,
        "per_day_monthly": None, "per_day_yearly": None,
        "active_strategy_limit": 2, "advanced_slots": 0,
        "paper_trading": True, "live_trading": False, "live_mtm": True, "stop_loss_target": True,
        "upper_lower_adjustment": True, "telegram_email_alerts": True, "buy_extra_slots": False,
        "tradingview_integration": False, "priority_queue": False, "custom_strategies": False,
        "reentry": True, "premium_support": False, "extra_slot_price": None,
        "execution_log_days": 7, "api_priority": "none",
        "card_features": ["Crypto Paper Trading", "2 Default Strategies", "BTC / ETH Options", "Live MTM", "Telegram / Email Alerts"],
        "card_inherit_label": None,
        "plan_description": "Get started paper trading BTC/ETH options on Delta Exchange, free forever.",
        "billing_type": "monthly",
        "sl_target_individual_leg_sl": True, "sl_target_individual_leg_target": True,
        "sl_target_overall_sl": False, "sl_target_overall_target": False,
        "webhook_url_limit": 0,
        "create_strategy_webhook_mode": "locked", "create_strategy_webhook_limit": 0,
        "tv_bar_replay": False, "tv_alerts_enabled": False, "tv_price_alerts": False, "tv_price_alerts_count": 0,
        "tv_trendline_alerts": False, "tv_trendline_alerts_count": 0,
        "tv_indicator_alerts": False, "tv_max_alerts_per_strategy": 0, "tv_max_indicator_conditions": 0,
        "manual_position_closing": True, "auto_position_management": False,
        "position_telegram_notifications": True,
        "trade_button_mode": "enabled", "trade_generate_webhook_mode": "locked",
        "trade_add_alert_mode": "locked", "trade_payoff_graph_sl_mode": "locked",
        "upgrade_popup_enabled": True, "credit_purchase_enabled": False, "credit_purchase_amount": None,
    },
    {
        "slug": "crypto_standard", "plan_name": "Crypto Standard", "product": "crypto", "most_popular": True, "is_active": True,
        "has_billing_toggle": True, "sort_order": 102,
        "price_oneday": None, "price_monthly": 1499, "price_yearly": 11999, "original_yearly": 17988,
        "per_day_monthly": 50, "per_day_yearly": 33,
        "active_strategy_limit": 50, "advanced_slots": 3,
        "paper_trading": True, "live_trading": True, "live_mtm": True, "stop_loss_target": True,
        "upper_lower_adjustment": True, "telegram_email_alerts": True, "buy_extra_slots": True,
        "tradingview_integration": True, "priority_queue": False, "custom_strategies": True,
        "reentry": True, "premium_support": False, "extra_slot_price": 75,
        "execution_log_days": 30, "api_priority": "normal",
        "card_features": ["3 Advanced Slots", "Live Crypto Trading", "TradingView Integration", "Buy Extra Slots", "30 Day Execution Logs"],
        "card_inherit_label": "Crypto Free +",
        "plan_description": "Unlimited regular crypto strategies plus 3 Advanced slots, live Delta Exchange trading, and Webhooks.",
        "billing_type": "monthly",
        "sl_target_individual_leg_sl": True, "sl_target_individual_leg_target": True,
        "sl_target_overall_sl": True, "sl_target_overall_target": True,
        "webhook_url_limit": 1,
        "create_strategy_webhook_mode": "enabled", "create_strategy_webhook_limit": 1,
        "tv_bar_replay": True, "tv_alerts_enabled": True, "tv_price_alerts": True, "tv_price_alerts_count": 2,
        "tv_trendline_alerts": True, "tv_trendline_alerts_count": 2,
        "tv_indicator_alerts": True, "tv_max_alerts_per_strategy": 2, "tv_max_indicator_conditions": 2,
        "manual_position_closing": True, "auto_position_management": True,
        "position_telegram_notifications": True,
        "trade_button_mode": "enabled", "trade_generate_webhook_mode": "enabled",
        "trade_add_alert_mode": "enabled", "trade_payoff_graph_sl_mode": "enabled",
        "upgrade_popup_enabled": True, "credit_purchase_enabled": True, "credit_purchase_amount": 75,
    },
    {
        "slug": "crypto_pro", "plan_name": "Crypto Pro", "product": "crypto", "most_popular": False, "is_active": True,
        "has_billing_toggle": True, "sort_order": 103,
        "price_oneday": None, "price_monthly": 3499, "price_yearly": 26999, "original_yearly": 41988,
        "per_day_monthly": 117, "per_day_yearly": 74,
        "active_strategy_limit": -1, "advanced_slots": 20,
        "paper_trading": True, "live_trading": True, "live_mtm": True, "stop_loss_target": True,
        "upper_lower_adjustment": True, "telegram_email_alerts": True, "buy_extra_slots": True,
        "tradingview_integration": True, "priority_queue": True, "custom_strategies": True,
        "reentry": True, "premium_support": True, "extra_slot_price": 75,
        "execution_log_days": -1, "api_priority": "high",
        "card_features": ["20 Advanced Slots", "Priority Queue", "Unlimited Strategies", "Unlimited Logs", "High API Priority"],
        "card_inherit_label": "Crypto Standard +",
        "plan_description": "Everything unlocked for crypto — unlimited strategies, 20 Advanced slots, unlimited Webhooks and alerts.",
        "billing_type": "monthly",
        "sl_target_individual_leg_sl": True, "sl_target_individual_leg_target": True,
        "sl_target_overall_sl": True, "sl_target_overall_target": True,
        "webhook_url_limit": -1,
        "create_strategy_webhook_mode": "enabled", "create_strategy_webhook_limit": -1,
        "tv_bar_replay": True, "tv_alerts_enabled": True, "tv_price_alerts": True, "tv_price_alerts_count": -1,
        "tv_trendline_alerts": True, "tv_trendline_alerts_count": -1,
        "tv_indicator_alerts": True, "tv_max_alerts_per_strategy": -1, "tv_max_indicator_conditions": 10,
        "manual_position_closing": True, "auto_position_management": True,
        "position_telegram_notifications": True,
        "trade_button_mode": "enabled", "trade_generate_webhook_mode": "enabled",
        "trade_add_alert_mode": "enabled", "trade_payoff_graph_sl_mode": "enabled",
        "upgrade_popup_enabled": False, "credit_purchase_enabled": False, "credit_purchase_amount": None,
    },
]

# finEdge Scanner plans (product="scanner"): a Free tier plus paid 1 / 3 / 6 month and 1 year plans. Only the
# scanner_* settings (and price/duration) matter for these. The paid ones are seeded INACTIVE with no price —
# the admin sets the price and switches them on (Admin → Subscription Plans). Seeded once, never over admin edits.
# Plan-card feature lines for the scanner plans; a leading "!" = not included (shown crossed on the card).
_SCANNER_FREE_FEATURES = [
    "Stock & ETF Ranking: Limited formulas",
    "Stock & ETF Backtest: Limited",
    "Portfolio: 1 virtual portfolio",
    "!Access all formulas",
    "!Unlimited portfolios",
    "!Add-on: purchase credits for Backtest",
]
_SCANNER_PAID_FEATURES = [
    "Stock (Fundamental) & ETF Ranking: Unlimited",
    "Stock (Fundamental) & ETF Backtest: 50 credits / month (no carry forward)",
    "Access all formulas",
    "Portfolio: Unlimited virtual portfolios",
    "Add-on: purchase credits for ETF & Stock (Fundamental) Backtest whenever you need more",
]


def _scanner_plan(slug: str, name: str, order: int, billing: str, price_key: str, days_note: str, free: bool) -> dict[str, Any]:
    plan = {k: v for k, v in _SIM_DEFAULT_PLANS[0].items()}  # same field shape as every other plan
    plan.update({
        "slug": slug, "plan_name": name, "product": "scanner", "most_popular": False,
        "is_active": free, "has_billing_toggle": False, "sort_order": order, "billing_type": billing,
        "price_oneday": None, "price_monthly": 0 if free else None, "price_quarterly": None, "price_half_yearly": None,
        "original_monthly": None, "original_quarterly": None, "original_half_yearly": None,
        "price_yearly": 0 if free else None, "original_yearly": None, "per_day_monthly": None, "per_day_yearly": None,
        "card_features": list(_SCANNER_FREE_FEATURES if free else _SCANNER_PAID_FEATURES), "card_inherit_label": None,
        "plan_description": "finEdge Scanner — limited backtests, 1 portfolio, selected formulas." if free else f"finEdge Scanner — {days_note}.",
    })
    return plan


_SCANNER_DEFAULT_PLANS: list[dict[str, Any]] = [
    _scanner_plan("scanner_free", "Scanner Free", 201, "monthly", "price_monthly", "free forever", True),
    _scanner_plan("scanner_1m", "Scanner 1 Month", 202, "monthly", "price_monthly", "1 month", False),
    _scanner_plan("scanner_3m", "Scanner 3 Months", 203, "quarterly", "price_quarterly", "3 months", False),
    _scanner_plan("scanner_6m", "Scanner 6 Months", 204, "half_yearly", "price_half_yearly", "6 months", False),
    _scanner_plan("scanner_1y", "Scanner 1 Year", 205, "yearly", "price_yearly", "1 year", False),
]


# Fields renamed since this collection was first seeded — old key -> new key.
# The old bool (True/False) becomes the equivalent string mode; anything not
# listed here defaults to the new field's seeded value from _SIM_DEFAULT_PLANS.
_SIM_PLAN_FIELD_RENAMES: dict[str, tuple[str, dict[bool, str]]] = {
    "trade_button_enabled":         ("trade_button_mode",          {True: "enabled", False: "disabled"}),
    "trade_generate_webhook_enabled": ("trade_generate_webhook_mode", {True: "enabled", False: "disabled"}),
    "trade_add_alert_enabled":      ("trade_add_alert_mode",       {True: "enabled", False: "disabled"}),
    "trade_payoff_graph_sl_enabled": ("trade_payoff_graph_sl_mode", {True: "enabled", False: "disabled"}),
}



# finEdge Scanner settings every plan carries (Admin → Subscription Plans → finEdge Scanner). Read by
# algo.scanner (scanner/credits.py). Backfilled onto existing built-in plans by the seed's missing-key fill,
# so a plan that already has a value keeps it.
DEFAULT_ALLOWED_FORMULAS = ["6 Month Performance", "1 Year Performance", "1 Month Volatility"]
SCANNER_PLAN_DEFAULTS: dict[str, Any] = {
    "scanner_enabled": True,              # finEdge Scanner menu + pages
    "scanner_backtest_enabled": True,     # may run backtests at all
    "scanner_credit_mode": "daily",       # "daily" (resets every day) | "one_time" (overall, never resets)
    "scanner_daily_credits": 20,          # backtests per day (or in total for one_time)
    "scanner_reset_time": "00:00",        # IST, HH:MM — when daily credits reset
    "scanner_all_formulas": True,         # True = every formula metric; False = only scanner_allowed_formulas
    "scanner_allowed_formulas": list(DEFAULT_ALLOWED_FORMULAS),
    "scanner_eod_enabled": True,
    "scanner_portfolio_menu_enabled": True,  # Portfolio access
    "scanner_portfolio_limit": -1,        # saved portfolios allowed, -1 = unlimited
}
# Free tiers: 5 backtests a day, 1 portfolio, only the listed formula metrics
_FREE_SCANNER = {**SCANNER_PLAN_DEFAULTS, "scanner_daily_credits": 5, "scanner_portfolio_limit": 1, "scanner_all_formulas": False}
for _plan in _SIM_DEFAULT_PLANS + _CRYPTO_DEFAULT_PLANS + _SCANNER_DEFAULT_PLANS:
    _cfg = _FREE_SCANNER if _plan.get("slug") in ("free", "crypto_free", "scanner_free") else SCANNER_PLAN_DEFAULTS
    for _k, _v in _cfg.items():
        _plan.setdefault(_k, list(_v) if isinstance(_v, list) else _v)
