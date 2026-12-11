import calendar
import math
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import verify_workspace_access
from ..database import get_db

router = APIRouter(prefix="/api/v1/vault/{workspace_id}/ledger", tags=["Ledger"])


def _month_bounds(month_str: str) -> tuple[date, date]:
    year, month = map(int, month_str.split("-"))
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def _maybe_create_budget_alert(
    db: Session,
    user: models.User,
    category: str,
    tx_date: date,
) -> None:
    month_key = tx_date.strftime("%Y-%m")
    budget = (
        db.query(models.Budget)
        .filter(
            models.Budget.user_id == user.id,
            models.Budget.category == category,
            models.Budget.month == month_key,
        )
        .first()
    )
    if not budget:
        return

    start_date, end_date = _month_bounds(month_key)
    spent_raw = (
        db.query(func.coalesce(func.sum(models.Transaction.amount), 0))
        .filter(
            models.Transaction.user_id == user.id,
            models.Transaction.type == "expense",
            models.Transaction.category == category,
            models.Transaction.date >= start_date,
            models.Transaction.date <= end_date,
        )
        .scalar()
    )

    spent = float(spent_raw or 0)
    limit = float(budget.monthly_limit)
    if limit <= 0:
        return

    pct = (spent / limit) * 100.0
    if pct > 100.0 and user.alert_budget_exceeded:
        db.add(
            models.Notification(
                user_id=user.id,
                title=f"Budget Exceeded: {category}",
                message=(
                    f"{category} spending ({spent:,.2f}) exceeded your "
                    f"{limit:,.2f} monthly allocation ({pct:.1f}%)."
                ),
                type="danger",
            )
        )
    elif pct >= 80.0 and user.alert_approaching_limit:
        db.add(
            models.Notification(
                user_id=user.id,
                title=f"Approaching Limit: {category}",
                message=(
                    f"{category} spending reached {pct:.1f}% "
                    f"({spent:,.2f} of {limit:,.2f}) for {month_key}."
                ),
                type="warning",
            )
        )


@router.get("", response_model=schemas.TransactionListResponse)
def list_ledger_entries(
    search: Optional[str] = Query(None, max_length=150),
    category: Optional[str] = Query(None, max_length=100),
    tx_type: Optional[Literal["income", "expense"]] = Query(None, alias="type"),
    month: Optional[str] = Query(None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    sort: Literal["date_desc", "date_asc", "amount_desc", "amount_asc"] = "date_desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    current_user: models.User = Depends(verify_workspace_access),
    db: Session = Depends(get_db),
):
    query = db.query(models.Transaction).filter(models.Transaction.user_id == current_user.id)

    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                models.Transaction.title.ilike(pattern),
                models.Transaction.category.ilike(pattern),
                models.Transaction.note.ilike(pattern),
                models.Transaction.account.ilike(pattern),
            )
        )

    if category:
        query = query.filter(models.Transaction.category == category)

    if tx_type:
        query = query.filter(models.Transaction.type == tx_type)

    if month:
        start_d, end_d = _month_bounds(month)
        query = query.filter(
            models.Transaction.date >= start_d,
            models.Transaction.date <= end_d,
        )

    if date_from:
        query = query.filter(models.Transaction.date >= date_from)

    if date_to:
        query = query.filter(models.Transaction.date <= date_to)

    total = query.count()
    total_pages = max(1, math.ceil(total / page_size))

    sort_map = {
        "date_desc": (models.Transaction.date.desc(), models.Transaction.id.desc()),
        "date_asc": (models.Transaction.date.asc(), models.Transaction.id.asc()),
        "amount_desc": (models.Transaction.amount.desc(), models.Transaction.id.desc()),
        "amount_asc": (models.Transaction.amount.asc(), models.Transaction.id.asc()),
    }
    items = (
        query.order_by(*sort_map[sort])
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


@router.post("", status_code=status.HTTP_201_CREATED, response_model=schemas.TransactionResponse)
def create_ledger_entry(
    payload: schemas.TransactionCreate,
    current_user: models.User = Depends(verify_workspace_access),
    db: Session = Depends(get_db),
):
    tx = models.Transaction(
        user_id=current_user.id,
        title=payload.title.strip(),
        amount=payload.amount,
        type=payload.type,
        category=payload.category.strip(),
        date=payload.date,
        account=payload.account.strip() if payload.account else None,
        note=payload.note.strip() if payload.note else None,
    )
    db.add(tx)
    db.flush()

    if tx.type == "expense":
        _maybe_create_budget_alert(db, current_user, tx.category, tx.date)

    db.commit()
    db.refresh(tx)
    return tx


@router.put("/{entry_id}", response_model=schemas.TransactionResponse)
def update_ledger_entry(
    entry_id: int,
    payload: schemas.TransactionUpdate,
    current_user: models.User = Depends(verify_workspace_access),
    db: Session = Depends(get_db),
):
    tx = (
        db.query(models.Transaction)
        .filter(
            models.Transaction.id == entry_id,
            models.Transaction.user_id == current_user.id,
        )
        .first()
    )
    if not tx:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found",
        )

    update_data = payload.model_dump(exclude_unset=True)
    for field in ("title", "category", "account", "note"):
        if field in update_data and isinstance(update_data[field], str):
            update_data[field] = update_data[field].strip()

    for field, value in update_data.items():
        setattr(tx, field, value)

    db.commit()
    db.refresh(tx)
    return tx


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_ledger_entry(
    entry_id: int,
    current_user: models.User = Depends(verify_workspace_access),
    db: Session = Depends(get_db),
):
    tx = (
        db.query(models.Transaction)
        .filter(
            models.Transaction.id == entry_id,
            models.Transaction.user_id == current_user.id,
        )
        .first()
    )
    if not tx:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found",
        )

    db.delete(tx)
    db.commit()
    return None
