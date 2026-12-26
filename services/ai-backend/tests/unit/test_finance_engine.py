"""Unit tests for the deterministic Finance Engine (zero float, Decimal/kuruş, edge cases)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from app.core.errors import AppError, ValidationAppError
from app.finance.currency import (
    assert_single_currency,
    get_currency_exponent,
    normalize_currency,
)
from app.finance.metrics import compute_finance_metrics
from app.finance.money import (
    decimal_to_minor,
    format_money_tr,
    minor_to_decimal,
    safe_percentage_str,
    safe_ratio_str,
)
from app.finance.parsing import parse_turkish_amount_minor


def _assert_no_floats(obj: Any, path: str = "root") -> None:
    """Recursively verify that no binary float appears anywhere in Finance Engine outputs."""
    assert not isinstance(obj, float), f"Unexpected float at {path}: {obj!r}"
    if isinstance(obj, dict):
        for key, val in obj.items():
            _assert_no_floats(val, f"{path}.{key}")
    elif isinstance(obj, list | tuple):
        for idx, item in enumerate(obj):
            _assert_no_floats(item, f"{path}[{idx}]")


class TestTurkishParsing:
    """Tests for app.finance.parsing.parse_turkish_amount_minor."""

    @pytest.mark.parametrize(
        ("raw", "currency", "expected"),
        [
            ("1.250,50 TL", "TRY", 125_050),
            ("52.000", "TRY", 5_200_000),
            ("52.000 TL", "TRY", 5_200_000),
            ("48 bin", "TRY", 4_800_000),
            ("48,5 bin TL", "TRY", 4_850_000),
            ("2,5 milyon", "TRY", 250_000_000),
            ("250₺", "TRY", 25_000),
            ("14.500", "TRY", 1_450_000),
            ("1250.50", "TRY", 125_050),
            ("1,250.50 USD", "USD", 125_050),
            ("1500 JPY", "JPY", 1_500),
            ("12,345 BHD", "BHD", 12_345),
        ],
    )
    def test_valid_turkish_and_iso_amounts(
        self, raw: str, currency: str, expected: int
    ) -> None:
        assert parse_turkish_amount_minor(raw, currency) == expected

    def test_negative_rejected_by_default_and_allowed_with_flag(self) -> None:
        with pytest.raises(ValidationAppError) as exc:
            parse_turkish_amount_minor("-1.250,50 TL", "TRY")
        assert exc.value.code == "INVALID_AMOUNT"
        assert parse_turkish_amount_minor("-1.250,50 TL", "TRY", allow_negative=True) == -125_050

    @pytest.mark.parametrize("bad", ["", "   ", "abc", "12,345", "12.3456", "0", "0,00 TL"])
    def test_invalid_or_ambiguous_amounts_rejected(self, bad: str) -> None:
        with pytest.raises(ValidationAppError):
            parse_turkish_amount_minor(bad, "TRY")


class TestMoneyAndCurrency:
    """Tests for app.finance.money and app.finance.currency."""

    def test_decimal_and_minor_conversions_and_rounding(self) -> None:
        assert minor_to_decimal(125_050, "TRY") == Decimal("1250.50")
        assert decimal_to_minor(Decimal("1250.505"), "TRY") == 125_051  # ROUND_HALF_UP
        assert decimal_to_minor("450", "TRY") == 45_000
        assert minor_to_decimal(1500, "JPY") == Decimal("1500")
        assert decimal_to_minor("12.345", "BHD") == 12_345

    def test_binary_float_and_bool_rejected(self) -> None:
        with pytest.raises(ValidationAppError):
            decimal_to_minor(12.34, "TRY")  # type: ignore[arg-type]
        with pytest.raises(ValidationAppError):
            decimal_to_minor(True, "TRY")  # type: ignore[arg-type]
        with pytest.raises(ValidationAppError):
            minor_to_decimal(True, "TRY")  # type: ignore[arg-type]
        with pytest.raises(ValidationAppError):
            decimal_to_minor(Decimal("NaN"), "TRY")

    def test_format_money_tr(self) -> None:
        assert format_money_tr(5_200_000, "TRY") == "52.000,00 TL"
        assert format_money_tr(-125_050, "TRY") == "-1.250,50 TL"
        assert format_money_tr(1500, "JPY") == "1.500 JPY"
        assert format_money_tr(12_345, "BHD") == "12,345 BHD"

    def test_safe_ratios_zero_denominator_returns_none(self) -> None:
        assert safe_ratio_str(100, 0) is None
        assert safe_percentage_str(100, 0) is None
        assert safe_ratio_str(1, 3, decimals=4) == "0.3333"
        assert safe_ratio_str(2, 3, decimals=4) == "0.6667"
        assert safe_percentage_str(50, 200, decimals=2) == "25.00"

    def test_currency_normalization_and_mismatch_422(self) -> None:
        assert normalize_currency(" try ") == "TRY"
        assert get_currency_exponent("JPY") == 0
        assert get_currency_exponent("BHD") == 3
        assert assert_single_currency(["TRY", "try"]) == "TRY"

        with pytest.raises(AppError) as exc:
            assert_single_currency(["TRY", "USD"])
        assert exc.value.status_code == 422
        assert exc.value.code == "CURRENCY_MISMATCH"

        with pytest.raises(AppError) as exc_exp:
            assert_single_currency(["EUR"], expected="TRY")
        assert exc_exp.value.status_code == 422
        assert exc_exp.value.code == "CURRENCY_MISMATCH"


class TestComputeFinanceMetrics:
    """Tests for app.finance.metrics.compute_finance_metrics."""

    def test_project_plan_section_1_2_scenario_exact_and_no_floats(self) -> None:
        items = [
            {"id": "1", "type": "income", "amount_minor": 5_200_000, "category_slug": "diger"},
            {
                "id": "2",
                "type": "expense",
                "amount_minor": 1_500_000,
                "category_slug": "konut_kira",
                "category_name_tr": "Konut & Kira",
                "is_essential": True,
            },
            {
                "id": "3",
                "type": "expense",
                "amount_minor": 650_000,
                "category_slug": "market_gida",
                "category_name_tr": "Market & Gıda",
                "is_essential": True,
            },
            {
                "id": "4",
                "type": "expense",
                "amount_minor": 200_000,
                "category_slug": "ulasim",
                "category_name_tr": "Ulaşım",
                "is_essential": True,
            },
            {
                "id": "5",
                "type": "expense",
                "amount_minor": 300_000,
                "category_slug": "restoran_yemek",
                "category_name_tr": "Restoran & Yemek",
                "is_essential": False,
            },
            {
                "id": "6",
                "type": "debt_payment",
                "amount_minor": 500_000,
                "category_slug": "borc_kredi",
                "category_name_tr": "Borç & Kredi",
                "is_essential": True,
            },
            {
                "id": "7",
                "type": "expense",
                "amount_minor": 45_000,
                "category_slug": "abonelikler",
                "category_name_tr": "Abonelikler",
                "is_essential": False,
            },
        ]
        result = compute_finance_metrics(
            items,
            currency="TRY",
            period_start=date(2026, 12, 1),
            period_end=date(2026, 12, 31),
        )
        _assert_no_floats(result)

        assert result["total_income_minor"] == 5_200_000
        assert result["total_expense_minor"] == 2_695_000
        assert result["total_debt_payment_minor"] == 500_000
        assert result["total_outflow_minor"] == 3_195_000
        assert result["net_cashflow_minor"] == 2_005_000
        assert result["total_saving_minor"] == 0
        assert result["essential_expense_minor"] == 2_350_000
        assert result["discretionary_expense_minor"] == 345_000
        assert result["has_previous_period"] is False
        assert result["period_comparison"] is None
        assert result["debt_burden_severity"] == "low"

    def test_saving_not_double_counted_as_expense(self) -> None:
        items = [
            {"id": "inc", "type": "income", "amount_minor": 5_000_000, "category_slug": "diger"},
            {
                "id": "exp",
                "type": "expense",
                "amount_minor": 2_000_000,
                "category_slug": "konut_kira",
                "is_essential": True,
            },
            {
                "id": "sav",
                "type": "saving",
                "amount_minor": 500_000,
                "category_slug": "tasarruf",
            },
        ]
        res = compute_finance_metrics(items, currency="TRY")
        _assert_no_floats(res)
        assert res["total_expense_minor"] == 2_000_000
        assert res["total_outflow_minor"] == 2_000_000
        assert res["total_saving_minor"] == 500_000
        assert res["net_cashflow_minor"] == 3_000_000
        assert res["savings_rate"] == "0.1000"

    def test_empty_period_and_zero_income_divide_by_zero_safety(self) -> None:
        empty = compute_finance_metrics([], currency="TRY")
        _assert_no_floats(empty)
        assert empty["transaction_count"] == 0
        assert empty["total_income_minor"] == 0
        assert empty["total_outflow_minor"] == 0
        assert empty["net_cashflow_minor"] == 0
        assert empty["savings_rate"] is None
        assert empty["debt_burden_ratio"] is None
        assert empty["debt_burden_severity"] == "none"
        assert empty["has_previous_period"] is False

        no_income = compute_finance_metrics(
            [
                {
                    "id": "d1",
                    "type": "debt_payment",
                    "amount_minor": 100_000,
                    "category_slug": "borc_kredi",
                }
            ],
            currency="TRY",
        )
        _assert_no_floats(no_income)
        assert no_income["debt_burden_ratio"] is None
        assert no_income["debt_burden_severity"] == "no_income"
        assert no_income["net_cashflow_minor"] == -100_000

    def test_mixed_currency_raises_422_currency_mismatch(self) -> None:
        with pytest.raises(AppError) as exc:
            compute_finance_metrics(
                [
                    {"id": "1", "type": "income", "amount_minor": 100_000, "currency": "TRY"},
                    {"id": "2", "type": "expense", "amount_minor": 10_000, "currency": "USD"},
                ],
                currency="TRY",
            )
        assert exc.value.status_code == 422
        assert exc.value.code == "CURRENCY_MISMATCH"

    def test_budget_variances_statuses_and_overall_ratio(self) -> None:
        items = [
            {
                "id": "e1",
                "type": "expense",
                "amount_minor": 500_000,
                "category_slug": "market_gida",
            },
            {
                "id": "e2",
                "type": "expense",
                "amount_minor": 85_000,
                "category_slug": "ulasim",
            },
            {
                "id": "e3",
                "type": "expense",
                "amount_minor": 150_000,
                "category_slug": "restoran_yemek",
            },
        ]
        budgets = [
            {
                "id": "b1",
                "category_slug": "market_gida",
                "category_name_tr": "Market & Gıda",
                "limit_minor": 1_000_000,
                "alert_threshold_pct": 80,
                "currency": "TRY",
            },
            {
                "id": "b2",
                "category_slug": "ulasim",
                "category_name_tr": "Ulaşım",
                "limit_minor": 100_000,
                "alert_threshold_pct": 80,
                "currency": "TRY",
            },
            {
                "id": "b3",
                "category_slug": "restoran_yemek",
                "category_name_tr": "Restoran & Yemek",
                "limit_minor": 100_000,
                "alert_threshold_pct": 80,
                "currency": "TRY",
            },
        ]
        res = compute_finance_metrics(items, currency="TRY", budgets=budgets)
        _assert_no_floats(res)
        by_slug = {v["category_slug"]: v for v in res["budget_variances"]}
        assert by_slug["market_gida"]["status"] == "ok"
        assert by_slug["ulasim"]["status"] == "warning"
        assert by_slug["restoran_yemek"]["status"] == "exceeded"
        assert by_slug["restoran_yemek"]["variance_minor"] == -50_000
        assert res["budget_utilization_ratio"] == "0.6125"

    def test_goal_projections_completed_on_track_and_stalled(self) -> None:
        goals = [
            {
                "id": "g_done",
                "name": "Tamamlanan",
                "target_minor": 100_000,
                "current_minor": 100_000,
                "currency": "TRY",
            },
            {
                "id": "g_track",
                "name": "Acil Fon",
                "target_minor": 2_000_000,
                "current_minor": 500_000,
                "monthly_contribution_minor": 600_000,
                "currency": "TRY",
            },
            {
                "id": "g_stalled",
                "name": "Durgun",
                "target_minor": 500_000,
                "current_minor": 0,
                "currency": "TRY",
            },
        ]
        res = compute_finance_metrics([], currency="TRY", goals=goals)
        _assert_no_floats(res)
        by_id = {g["goal_id"]: g for g in res["goal_projections"]}
        assert by_id["g_done"]["projection_status"] == "completed"
        assert by_id["g_done"]["estimated_months_to_goal"] == 0
        assert by_id["g_track"]["projection_status"] == "on_track"
        assert by_id["g_track"]["estimated_months_to_goal"] == 3  # ceil(1_500_000 / 600_000)
        assert by_id["g_stalled"]["projection_status"] == "stalled"
        assert by_id["g_stalled"]["estimated_months_to_goal"] is None

    def test_period_over_period_comparison_flag(self) -> None:
        items = [
            {"id": "1", "type": "income", "amount_minor": 5_200_000, "category_slug": "diger"},
            {
                "id": "2",
                "type": "expense",
                "amount_minor": 2_000_000,
                "category_slug": "konut_kira",
            },
        ]
        no_prev = compute_finance_metrics(items, currency="TRY", previous_metrics=None)
        assert no_prev["has_previous_period"] is False
        assert no_prev["period_comparison"] is None

        prev = {
            "currency": "TRY",
            "total_income_minor": 5_000_000,
            "total_expense_minor": 2_500_000,
            "total_debt_payment_minor": 0,
            "total_saving_minor": 0,
            "total_outflow_minor": 2_500_000,
            "net_cashflow_minor": 2_500_000,
        }
        with_prev = compute_finance_metrics(items, currency="TRY", previous_metrics=prev)
        _assert_no_floats(with_prev)
        assert with_prev["has_previous_period"] is True
        comp = with_prev["period_comparison"]
        assert comp is not None
        assert comp["income"]["delta_minor"] == 200_000
        assert comp["income"]["change_ratio"] == "0.0400"
        assert comp["expense"]["delta_minor"] == -500_000
        assert comp["net_cashflow"]["delta_minor"] == 700_000
