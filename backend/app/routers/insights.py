import calendar
from collections import defaultdict
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import verify_workspace_access
from ..database import get_db

router = APIRouter(prefix="/api/v1/vault/{workspace_id}/insights", tags=["Insights"])


def _month_bounds(month_str: str) -> tuple[date, date]:
    year, month = map(int, month_str.split("-"))
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    total_months = year * 12 + (month - 1) + delta
    return divmod(total_months, 12)[0], divmod(total_months, 12)[1] + 1


def _month_keys_between(start_d: date, end_d: date) -> list[tuple[int, int]]:
    months = []
    y, m = start_d.year, start_d.month
    while (y, m) <= (end_d.year, end_d.month):
        months.append((y, m))
        y, m = _shift_month(y, m, 1)
    return months


def _pct_delta(current: float, previous: float) -> float:
    if previous > 0:
        return round(((current - previous) / previous) * 100.0, 1)
    return 100.0 if current > 0 else 0.0


def _build_monthly_series(
    month_tuples: list[tuple[int, int]],
    transactions: list[models.Transaction],
) -> list[schemas.MonthlySeriesPoint]:
    buckets: dict[str, dict[str, float]] = defaultdict(lambda: {"income": 0.0, "expenses": 0.0})
    for tx in transactions:
        key = tx.date.strftime("%Y-%m")
        if tx.type == "income":
            buckets[key]["income"] += float(tx.amount)
        else:
            buckets[key]["expenses"] += float(tx.amount)

    series: list[schemas.MonthlySeriesPoint] = []
    for y, m in month_tuples:
        key = f"{y:04d}-{m:02d}"
        abbr = calendar.month_abbr[m]
        inc = round(buckets[key]["income"], 2)
        exp = round(buckets[key]["expenses"], 2)
        series.append(
            schemas.MonthlySeriesPoint(
                month=key,
                label=f"{abbr} {y}",
                short=abbr,
                income=inc,
                expenses=exp,
                savings=round(inc - exp, 2),
            )
        )
    return series


def _build_category_shares(transactions: list[models.Transaction]) -> list[schemas.CategoryShare]:
    cat_totals: dict[str, float] = defaultdict(float)
    for tx in transactions:
        if tx.type == "expense":
            cat_totals[tx.category] += float(tx.amount)

    total_exp = sum(cat_totals.values())
    sorted_cats = sorted(cat_totals.items(), key=lambda x: x[1], reverse=True)
    return [
        schemas.CategoryShare(
            category=cat,
            amount=round(amount, 2),
            percentage=round((amount / total_exp) * 100.0, 1) if total_exp > 0 else 0.0,
        )
        for cat, amount in sorted_cats
    ]


@router.get("/overview", response_model=schemas.DashboardOverviewResponse)
def get_dashboard_overview(
    month: Optional[str] = Query(None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    current_user: models.User = Depends(verify_workspace_access),
    db: Session = Depends(get_db),
):
    active_month = month or date.today().strftime("%Y-%m")
    ref_year, ref_month = map(int, active_month.split("-"))

    # Cumulative balance across all recorded entries
    balance_raw = (
        db.query(
            func.coalesce(
                func.sum(
                    case(
                        (models.Transaction.type == "income", models.Transaction.amount),
                        else_=-models.Transaction.amount,
                    )
                ),
                0,
            )
        )
        .filter(models.Transaction.user_id == current_user.id)
        .scalar()
    )
    total_balance = round(float(balance_raw or 0), 2)

    # 6-month window ending at active_month
    month_tuples = [_shift_month(ref_year, ref_month, offset) for offset in range(-5, 1)]
    window_start = date(month_tuples[0][0], month_tuples[0][1], 1)
    _, active_end = _month_bounds(active_month)

    window_txs = (
        db.query(models.Transaction)
        .filter(
            models.Transaction.user_id == current_user.id,
            models.Transaction.date >= window_start,
            models.Transaction.date <= active_end,
        )
        .all()
    )

    monthly_series = _build_monthly_series(month_tuples, window_txs)
    current_point = monthly_series[-1]
    prev_point = monthly_series[-2]

    total_income = current_point.income
    total_expenses = current_point.expenses
    monthly_savings = current_point.savings
    savings_rate = round((monthly_savings / total_income) * 100.0, 1) if total_income > 0 else 0.0

    active_start, _ = _month_bounds(active_month)
    active_txs = [tx for tx in window_txs if active_start <= tx.date <= active_end]
    expense_distribution = _build_category_shares(active_txs)

    recent_transactions = sorted(
        active_txs,
        key=lambda t: (t.date, t.id),
        reverse=True,
    )[:5]

    return schemas.DashboardOverviewResponse(
        month=active_month,
        total_balance=total_balance,
        total_income=total_income,
        total_expenses=total_expenses,
        monthly_savings=monthly_savings,
        savings_rate=savings_rate,
        income_delta_pct=_pct_delta(total_income, prev_point.income),
        expenses_delta_pct=_pct_delta(total_expenses, prev_point.expenses),
        monthly_series=monthly_series,
        expense_distribution=expense_distribution,
        recent_transactions=recent_transactions,
    )


@router.get("/analytics", response_model=schemas.AnalyticsSummaryResponse)
def get_analytics_summary(
    timeframe: Literal["1M", "3M", "6M", "1Y", "CUSTOM"] = "6M",
    month: Optional[str] = Query(None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: models.User = Depends(verify_workspace_access),
    db: Session = Depends(get_db),
):
    ref_month_str = month or date.today().strftime("%Y-%m")
    ref_year, ref_month = map(int, ref_month_str.split("-"))

    if timeframe == "CUSTOM":
        if not start_date or not end_date:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="start_date and end_date are required for CUSTOM timeframe",
            )
        if start_date > end_date:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="start_date must be on or before end_date",
            )
        range_start, range_end = start_date, end_date
        month_tuples = _month_keys_between(range_start, range_end)
    elif timeframe == "1Y":
        range_start = date(ref_year, 1, 1)
        range_end = date(ref_year, 12, 31)
        month_tuples = [(ref_year, m) for m in range(1, 13)]
    else:
        count = {"1M": 1, "3M": 3, "6M": 6}[timeframe]
        month_tuples = [_shift_month(ref_year, ref_month, offset) for offset in range(-(count - 1), 1)]
        range_start = date(month_tuples[0][0], month_tuples[0][1], 1)
        _, range_end = _month_bounds(ref_month_str)

    txs = (
        db.query(models.Transaction)
        .filter(
            models.Transaction.user_id == current_user.id,
            models.Transaction.date >= range_start,
            models.Transaction.date <= range_end,
        )
        .all()
    )

    monthly_series = _build_monthly_series(month_tuples, txs)
    category_breakdown = _build_category_shares(txs)

    total_income = sum(p.income for p in monthly_series)
    total_expenses = sum(p.expenses for p in monthly_series)
    avg_monthly_expense = round(total_expenses / len(monthly_series), 2) if monthly_series else 0.0
    net_savings_rate = (
        round(((total_income - total_expenses) / total_income) * 100.0, 1)
        if total_income > 0
        else 0.0
    )

    top_category = category_breakdown[0].category if category_breakdown else None
    top_category_amount = category_breakdown[0].amount if category_breakdown else 0.0

    best_month = None
    worst_month = None
    if monthly_series:
        sorted_by_exp = sorted(monthly_series, key=lambda p: p.expenses)
        best = sorted_by_exp[0]
        worst = sorted_by_exp[-1]
        best_month = schemas.MonthHighlight(month=best.month, label=best.label, expenses=best.expenses)
        worst_month = schemas.MonthHighlight(month=worst.month, label=worst.label, expenses=worst.expenses)

    return schemas.AnalyticsSummaryResponse(
        timeframe=timeframe,
        start_date=range_start,
        end_date=range_end,
        avg_monthly_expense=avg_monthly_expense,
        net_savings_rate=net_savings_rate,
        top_category=top_category,
        top_category_amount=top_category_amount,
        best_month=best_month,
        worst_month=worst_month,
        monthly_series=monthly_series,
        category_breakdown=category_breakdown,
    )
