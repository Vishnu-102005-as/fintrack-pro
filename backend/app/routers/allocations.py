import calendar
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import verify_workspace_access
from ..database import get_db

router = APIRouter(prefix="/api/v1/vault/{workspace_id}/allocations", tags=["Allocations"])


def _month_bounds(month_str: str) -> tuple[date, date]:
    year, month = map(int, month_str.split("-"))
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def _build_budget_item(budget: models.Budget, spent: float) -> schemas.BudgetItemResponse:
    limit = float(budget.monthly_limit)
    remaining = round(limit - spent, 2)
    utilization_pct = round((spent / limit) * 100.0, 1) if limit > 0 else 0.0

    if utilization_pct > 100.0:
        budget_status = "exceeded"
    elif utilization_pct >= 80.0:
        budget_status = "approaching"
    else:
        budget_status = "on_track"

    return schemas.BudgetItemResponse(
        id=budget.id,
        category=budget.category,
        month=budget.month,
        monthly_limit=round(limit, 2),
        spent=round(spent, 2),
        remaining=remaining,
        utilization_pct=utilization_pct,
        status=budget_status,
    )


@router.get("", response_model=schemas.BudgetSummaryResponse)
def list_allocations(
    month: Optional[str] = Query(None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    current_user: models.User = Depends(verify_workspace_access),
    db: Session = Depends(get_db),
):
    active_month = month or date.today().strftime("%Y-%m")
    start_date, end_date = _month_bounds(active_month)

    budgets = (
        db.query(models.Budget)
        .filter(
            models.Budget.user_id == current_user.id,
            models.Budget.month == active_month,
        )
        .order_by(models.Budget.category.asc())
        .all()
    )

    spent_rows = (
        db.query(
            models.Transaction.category,
            func.coalesce(func.sum(models.Transaction.amount), 0),
        )
        .filter(
            models.Transaction.user_id == current_user.id,
            models.Transaction.type == "expense",
            models.Transaction.date >= start_date,
            models.Transaction.date <= end_date,
        )
        .group_by(models.Transaction.category)
        .all()
    )
    spent_map = {cat: float(total or 0) for cat, total in spent_rows}

    items = [_build_budget_item(b, spent_map.get(b.category, 0.0)) for b in budgets]
    total_limit = round(sum(item.monthly_limit for item in items), 2)
    total_spent = round(sum(item.spent for item in items), 2)
    total_remaining = round(total_limit - total_spent, 2)
    overall_pct = round((total_spent / total_limit) * 100.0, 1) if total_limit > 0 else 0.0
    has_exceeded = any(item.status == "exceeded" for item in items)

    return schemas.BudgetSummaryResponse(
        month=active_month,
        total_limit=total_limit,
        total_spent=total_spent,
        total_remaining=total_remaining,
        overall_utilization_pct=overall_pct,
        has_exceeded=has_exceeded,
        items=items,
    )


@router.put("", response_model=schemas.BudgetItemResponse)
def upsert_allocation(
    payload: schemas.BudgetUpsert,
    current_user: models.User = Depends(verify_workspace_access),
    db: Session = Depends(get_db),
):
    category = payload.category.strip()
    budget = (
        db.query(models.Budget)
        .filter(
            models.Budget.user_id == current_user.id,
            models.Budget.category == category,
            models.Budget.month == payload.month,
        )
        .first()
    )

    if budget:
        budget.monthly_limit = payload.monthly_limit
    else:
        budget = models.Budget(
            user_id=current_user.id,
            category=category,
            monthly_limit=payload.monthly_limit,
            month=payload.month,
        )
        db.add(budget)

    db.commit()
    db.refresh(budget)

    start_date, end_date = _month_bounds(budget.month)
    spent_raw = (
        db.query(func.coalesce(func.sum(models.Transaction.amount), 0))
        .filter(
            models.Transaction.user_id == current_user.id,
            models.Transaction.type == "expense",
            models.Transaction.category == budget.category,
            models.Transaction.date >= start_date,
            models.Transaction.date <= end_date,
        )
        .scalar()
    )
    return _build_budget_item(budget, float(spent_raw or 0))


@router.delete("/{allocation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_allocation(
    allocation_id: int,
    current_user: models.User = Depends(verify_workspace_access),
    db: Session = Depends(get_db),
):
    budget = (
        db.query(models.Budget)
        .filter(
            models.Budget.id == allocation_id,
            models.Budget.user_id == current_user.id,
        )
        .first()
    )
    if not budget:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Budget allocation not found",
        )

    db.delete(budget)
    db.commit()
    return None
