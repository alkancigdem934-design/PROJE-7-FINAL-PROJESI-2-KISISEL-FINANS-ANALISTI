"""Deterministic savings goal progress and timeline projections."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import ROUND_CEILING, Decimal
from typing import Any

from app.finance.currency import assert_single_currency
from app.finance.money import safe_ratio_str


def _field(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def compute_goal_projections(
    goals: Sequence[Any] | None,
    *,
    currency: str,
    net_cashflow_minor: int,
    total_saving_minor: int,
) -> list[dict[str, Any]]:
    """Compute progress ratios and estimated months to reach each savings goal."""
    if not goals:
        return []

    projections: list[dict[str, Any]] = []
    # Fallback monthly capacity uses realized saving if positive, else positive net cashflow
    fallback_monthly = total_saving_minor if total_saving_minor > 0 else max(0, net_cashflow_minor)

    for goal in goals:
        g_currency = str(_field(goal, "currency", currency))
        assert_single_currency([g_currency], expected=currency)

        target_minor = int(_field(goal, "target_minor", 0))
        current_minor = max(0, int(_field(goal, "current_minor", 0)))
        if target_minor <= 0:
            continue

        configured_monthly = _field(goal, "monthly_contribution_minor")
        effective_monthly = (
            int(configured_monthly)
            if configured_monthly is not None and int(configured_monthly) > 0
            else fallback_monthly
        )
        remaining_minor = max(0, target_minor - current_minor)
        progress_ratio = safe_ratio_str(min(current_minor, target_minor), target_minor, decimals=4)

        estimated_months: int | None
        if remaining_minor == 0:
            estimated_months = 0
            status = "completed"
        elif effective_monthly > 0:
            months_dec = (Decimal(remaining_minor) / Decimal(effective_monthly)).to_integral_value(
                rounding=ROUND_CEILING
            )
            estimated_months = int(months_dec)
            status = "on_track"
        else:
            estimated_months = None
            status = "stalled"

        projections.append(
            {
                "goal_id": str(_field(goal, "id", "")) or None,
                "name": str(_field(goal, "name", "")),
                "currency": currency,
                "target_minor": target_minor,
                "current_minor": current_minor,
                "remaining_minor": remaining_minor,
                "progress_ratio": progress_ratio,
                "monthly_contribution_minor": effective_monthly,
                "estimated_months_to_goal": estimated_months,
                "is_achievable": remaining_minor == 0 or effective_monthly > 0,
                "projection_status": status,
                "target_date": str(_field(goal, "target_date", "")) or None,
            }
        )

    return projections
