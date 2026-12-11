from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# =====================================================================
# IDENTITY & PROFILE SCHEMAS
# =====================================================================
class UserRegister(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=150)
    email: EmailStr
    password: str = Field(..., min_length=8)


class UserResponse(BaseModel):
    id: int
    full_name: str
    email: EmailStr
    currency: str
    default_period: str
    alert_budget_exceeded: bool
    alert_approaching_limit: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    workspace_id: int


class UserProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=1, max_length=150)
    email: Optional[EmailStr] = None
    currency: Optional[Literal["USD", "EUR", "GBP", "CHF", "INR"]] = None
    default_period: Optional[Literal["monthly", "quarterly", "annual"]] = None
    alert_budget_exceeded: Optional[bool] = None
    alert_approaching_limit: Optional[bool] = None


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8)


class MessageResponse(BaseModel):
    detail: str


# =====================================================================
# LEDGER (TRANSACTIONS) SCHEMAS
# =====================================================================
class TransactionBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=150)
    amount: Decimal = Field(..., gt=0, max_digits=10, decimal_places=2)
    type: Literal["income", "expense"]
    category: str = Field(..., min_length=1, max_length=100)
    date: date
    account: Optional[str] = Field(None, max_length=150)
    note: Optional[str] = Field(None, max_length=500)


class TransactionCreate(TransactionBase):
    pass


class TransactionUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=150)
    amount: Optional[Decimal] = Field(None, gt=0, max_digits=10, decimal_places=2)
    type: Optional[Literal["income", "expense"]] = None
    category: Optional[str] = Field(None, min_length=1, max_length=100)
    date: Optional[date] = None
    account: Optional[str] = Field(None, max_length=150)
    note: Optional[str] = Field(None, max_length=500)


class TransactionResponse(BaseModel):
    id: int
    user_id: int
    title: str
    amount: float
    type: str
    category: str
    date: date
    account: Optional[str] = None
    note: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class TransactionListResponse(BaseModel):
    items: list[TransactionResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


# =====================================================================
# ALLOCATIONS (BUDGETS) SCHEMAS
# =====================================================================
class BudgetUpsert(BaseModel):
    category: str = Field(..., min_length=1, max_length=100)
    monthly_limit: Decimal = Field(..., gt=0, max_digits=10, decimal_places=2)
    month: str = Field(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$")


class BudgetItemResponse(BaseModel):
    id: int
    category: str
    month: str
    monthly_limit: float
    spent: float
    remaining: float
    utilization_pct: float
    status: Literal["on_track", "approaching", "exceeded"]


class BudgetSummaryResponse(BaseModel):
    month: str
    total_limit: float
    total_spent: float
    total_remaining: float
    overall_utilization_pct: float
    has_exceeded: bool
    items: list[BudgetItemResponse]


# =====================================================================
# INSIGHTS (DASHBOARD & ANALYTICS) SCHEMAS
# =====================================================================
class MonthlySeriesPoint(BaseModel):
    month: str
    label: str
    short: str
    income: float
    expenses: float
    savings: float


class CategoryShare(BaseModel):
    category: str
    amount: float
    percentage: float


class DashboardOverviewResponse(BaseModel):
    month: str
    total_balance: float
    total_income: float
    total_expenses: float
    monthly_savings: float
    savings_rate: float
    income_delta_pct: float
    expenses_delta_pct: float
    monthly_series: list[MonthlySeriesPoint]
    expense_distribution: list[CategoryShare]
    recent_transactions: list[TransactionResponse]


class MonthHighlight(BaseModel):
    month: str
    label: str
    expenses: float


class AnalyticsSummaryResponse(BaseModel):
    timeframe: str
    start_date: date
    end_date: date
    avg_monthly_expense: float
    net_savings_rate: float
    top_category: Optional[str] = None
    top_category_amount: float
    best_month: Optional[MonthHighlight] = None
    worst_month: Optional[MonthHighlight] = None
    monthly_series: list[MonthlySeriesPoint]
    category_breakdown: list[CategoryShare]


# =====================================================================
# ALERTS (NOTIFICATIONS) SCHEMAS
# =====================================================================
class NotificationResponse(BaseModel):
    id: int
    title: str
    message: str
    type: str
    is_read: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class NotificationListResponse(BaseModel):
    unread_count: int
    items: list[NotificationResponse]
