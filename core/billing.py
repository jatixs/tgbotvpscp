"""Shared billing calculations, formatting, and provider resolution for Telegram and WebUI."""
from __future__ import annotations

import calendar
import datetime
import html
import logging
import math
from typing import Any

import aiohttp

from . import shared_state
from .i18n import get_text as _
from network_validation import parse_public_ip

DAYS_PER_MONTH: float = 30.0
FORECAST_MONTHS: tuple[int, ...] = (1, 3, 6, 12)
VALID_PERIOD_MONTHS: tuple[int, ...] = (1, 3, 6, 12)


def normalize_billing_period(value: Any) -> int:
    """Return a valid billing period in months (1, 3, 6, or 12), defaulting to 1."""
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return 1
    return parsed if parsed in VALID_PERIOD_MONTHS else 1


def _normalize_utc_datetime(value: Any) -> datetime.datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime.datetime):
        dt = value
    elif isinstance(value, datetime.date):
        dt = datetime.datetime(value.year, value.month, value.day, tzinfo=datetime.timezone.utc)
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            dt = datetime.datetime.fromisoformat(text)
        except ValueError:
            return None
    else:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc)


def add_months(dt: datetime.datetime, months: int) -> datetime.datetime:
    """Advance a datetime by calendar months, clamping to the target month's last day."""
    total_months = (dt.year * 12 + (dt.month - 1)) + months
    year, month_zero = divmod(total_months, 12)
    month = month_zero + 1
    day = min(dt.day, calendar.monthrange(year, month)[1])
    return dt.replace(year=year, month=month, day=day)


def calculate_days_left(
    next_payment_date: Any,
    now: datetime.datetime | None = None,
) -> int | None:
    """Return whole UTC calendar days remaining until next_payment_date."""
    target = _normalize_utc_datetime(next_payment_date)
    if target is None:
        return None
    current = _normalize_utc_datetime(now) if now is not None else datetime.datetime.now(datetime.timezone.utc)
    return (target.date() - current.date()).days


def calculate_billing_metrics(
    amount: Any,
    next_payment_date: Any,
    period_months: Any = 1,
    now: datetime.datetime | None = None,
) -> dict[str, Any]:
    """Compute remaining days, monthly/daily rates, current budget, and 1/3/6/12-month forecast."""
    current = _normalize_utc_datetime(now) if now is not None else datetime.datetime.now(datetime.timezone.utc)
    target = _normalize_utc_datetime(next_payment_date)
    days_left = (target.date() - current.date()).days if target is not None else None
    period = normalize_billing_period(period_months)

    numeric_amount: float | None = None
    if amount is not None:
        try:
            parsed = float(amount)
            if math.isfinite(parsed) and parsed >= 0:
                numeric_amount = parsed
        except (TypeError, ValueError):
            numeric_amount = None

    monthly_rate: float | None = None
    daily_rate: float | None = None
    current_budget: float | None = None
    forecast: list[dict[str, Any]] = []

    if numeric_amount is not None and numeric_amount > 0:
        monthly_rate = numeric_amount / period
        daily_rate = monthly_rate / DAYS_PER_MONTH
        if days_left is not None:
            current_budget = daily_rate * max(0, days_left)
        anchor = target if (target is not None and target.date() >= current.date()) else (
            current if target is not None else None
        )
        for months in FORECAST_MONTHS:
            forecast_cost = numeric_amount if months == period else monthly_rate * months
            forecast.append({
                "months": months,
                "amount": forecast_cost,
                "until": add_months(anchor, months) if anchor is not None else None,
            })

    return {
        "amount": numeric_amount,
        "period_months": period,
        "monthly_rate": monthly_rate,
        "target_date": target,
        "days_left": days_left,
        "daily_rate": daily_rate,
        "current_budget": current_budget,
        "forecast": forecast,
    }


def format_number(value: float, *, decimals: int = 2, trim_zeros: bool = True) -> str:
    """Format a number with space thousands separators and optional trailing-zero trimming."""
    rounded = round(float(value), decimals)
    if rounded == 0:
        rounded = 0.0
    if decimals <= 0:
        formatted = f"{int(round(rounded)):,}".replace(",", " ")
    else:
        formatted = f"{rounded:,.{decimals}f}".replace(",", " ")
        if trim_zeros and "." in formatted:
            formatted = formatted.rstrip("0").rstrip(".")
    return formatted


def format_money(value: float, currency: str, *, round_large: bool = False) -> str:
    """Format a monetary amount with currency symbol."""
    if round_large and abs(value) >= 100:
        num = format_number(value, decimals=0)
    else:
        num = format_number(value, decimals=2, trim_zeros=True)
    return f"{num} {currency}"


def format_period_suffix(period_months: Any, lang: str) -> str:
    """Format short period suffix like '/мес', '/3 мес', '/6 мес', '/год'."""
    period = normalize_billing_period(period_months)
    return _(f"billing_period_suffix_{period}", lang)


def format_billing_amount(amount: Any, currency: str, lang: str, period_months: Any = 1) -> str:
    """Format billing amount: None -> not-set, 0 -> free, else '{amount} {currency}{suffix}'."""
    if amount is None:
        return _("billing_date_not_set", lang)
    try:
        numeric = float(amount)
    except (TypeError, ValueError):
        return f"{amount} {currency}"
    if numeric == 0:
        return _("billing_free", lang)
    return f"{format_money(numeric, currency)}{format_period_suffix(period_months, lang)}"


def format_days_left_label(days_left: int, lang: str) -> str:
    """Format remaining/overdue days hint for Telegram billing cards."""
    if days_left > 0:
        return _("billing_days_remaining", lang, days=days_left)
    if days_left == 0:
        return _("billing_days_today", lang)
    return _("billing_days_overdue", lang, days=abs(days_left))


def build_billing_card_text(
    *,
    name: str,
    provider: str | None,
    amount: Any,
    currency: str,
    next_payment_date: Any,
    lang: str,
    period_months: Any = 1,
    now: datetime.datetime | None = None,
) -> str:
    """Build the unified HTML billing card used for both the master server and nodes in Telegram."""
    metrics = calculate_billing_metrics(amount, next_payment_date, period_months=period_months, now=now)
    safe_name = html.escape(name or "Unknown")
    provider_text = html.escape(provider) if provider else _("billing_provider_unknown", lang)
    amount_str = format_billing_amount(metrics["amount"], currency, lang, period_months=metrics["period_months"])

    target = metrics["target_date"]
    days_left = metrics["days_left"]
    if target is not None and days_left is not None:
        date_str = f"{target.strftime('%d.%m.%Y')} ({format_days_left_label(days_left, lang)})"
    else:
        date_str = _("billing_date_not_set", lang)

    lines = [
        f"💳 <b>{safe_name}</b>",
        _("billing_line_provider", lang, provider=provider_text),
        _("billing_line_amount", lang, amount=amount_str),
        _("billing_line_date", lang, date=date_str),
    ]

    daily_rate = metrics["daily_rate"]
    current_budget = metrics["current_budget"]
    if daily_rate is not None:
        daily_str = format_money(daily_rate, currency)
        if current_budget is not None:
            budget_prefix = "~" if current_budget > 0 else ""
            budget_str = f"{budget_prefix}{format_money(current_budget, currency, round_large=True)}"
        else:
            budget_str = "—"
        lines.append(_("billing_line_budget", lang, budget=budget_str, daily=daily_str))

    return "\n".join(lines)


def build_billing_forecast_alert(
    *,
    amount: Any,
    currency: str,
    next_payment_date: Any,
    lang: str,
    period_months: Any = 1,
    now: datetime.datetime | None = None,
) -> str:
    """Build a compact plain-text forecast (<=200 chars) for Telegram show_alert popups."""
    metrics = calculate_billing_metrics(amount, next_payment_date, period_months=period_months, now=now)
    numeric_amount = metrics["amount"]
    if numeric_amount is None:
        return _("billing_forecast_no_amount", lang)
    if numeric_amount == 0:
        return _("billing_forecast_free", lang)

    daily_str = format_money(metrics["daily_rate"], currency)
    rate_str = format_billing_amount(numeric_amount, currency, lang, period_months=metrics["period_months"])
    header = _("billing_forecast_popup_header", lang, amount=rate_str, daily=daily_str)

    rows = []
    for entry in metrics["forecast"]:
        cost_str = format_money(entry["amount"], currency)
        until = entry["until"]
        if until is not None:
            rows.append(
                _(
                    "billing_forecast_popup_row_dated",
                    lang,
                    months=entry["months"],
                    amount=cost_str,
                    date=until.strftime("%d.%m.%y"),
                )
            )
        else:
            rows.append(
                _(
                    "billing_forecast_popup_row",
                    lang,
                    months=entry["months"],
                    amount=cost_str,
                )
            )

    text = f"{header}\n\n" + "\n".join(rows)
    if len(text) > 200:
        text = text[:197] + "..."
    return text


async def detect_provider_by_ip(ip: str | None) -> str | None:
    """Detect ISP/hosting provider name for a validated public IP address."""
    if not ip:
        return None
    validated = parse_public_ip(str(ip).strip())
    if validated is None:
        return None
    try:
        timeout = aiohttp.ClientTimeout(total=3)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(f"http://ip-api.com/json/{validated}?fields=status,isp,org") as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if data.get("status") == "success":
                        isp = (data.get("isp") or data.get("org") or "").strip()
                        if isp:
                            return isp[:100]
    except Exception as exc:
        logging.debug("Unable to detect provider for %s: %s", validated, exc)
    return None


async def resolve_master_provider(master_billing: dict[str, Any] | None = None) -> str | None:
    """Return cached or freshly detected hosting provider for the master server."""
    if isinstance(master_billing, dict):
        saved = (master_billing.get("provider_name") or "").strip()
        if saved:
            shared_state.AGENT_PROVIDER_CACHE = saved
            return saved

    cached = (getattr(shared_state, "AGENT_PROVIDER_CACHE", "") or "").strip()
    if cached:
        if isinstance(master_billing, dict) and not master_billing.get("provider_name"):
            from .config import set_bot_config

            master_billing["provider_name"] = cached
            await set_bot_config("master_billing", master_billing)
        return cached

    detected = await detect_provider_by_ip(getattr(shared_state, "AGENT_IP_CACHE", None))
    if detected:
        shared_state.AGENT_PROVIDER_CACHE = detected
        if isinstance(master_billing, dict):
            from .config import set_bot_config

            master_billing["provider_name"] = detected
            await set_bot_config("master_billing", master_billing)
    return detected


def get_master_brand_name(lang: str | None = None) -> str:
    """Return the agent's WebUI brand name (TG_BOT_NAME, then WEB_METADATA title), stripping cloud icons."""
    from . import config as current_config

    raw = str(getattr(current_config, "TG_BOT_NAME", "") or "")
    if not raw.strip():
        web_meta = getattr(current_config, "WEB_METADATA", None) or {}
        raw = str(web_meta.get("title", "") or "") if isinstance(web_meta, dict) else ""
    cleaned = raw.replace("☁️", "").replace("☁", "").replace("⛅", "").strip()
    if cleaned:
        return cleaned
    if lang:
        return _("master_server_name", lang)
    return ""


def format_master_display_name(lang: str) -> str:
    """Return master server title prefixed with its detected country flag when available."""
    base = get_master_brand_name(lang)
    flag = (getattr(shared_state, "AGENT_FLAG", "") or "").strip()
    if flag and flag != "🏳️" and not base.startswith(flag):
        return f"{flag} {base}"
    return base
