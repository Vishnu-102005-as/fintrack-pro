from sqlalchemy import (
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Boolean,
)

from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from .database import Base


class User(Base):
    __tablename__ = 'users'
    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(150), nullable=False)
    currency = Column(String(10), nullable=False, default='INR')
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    default_period = Column(String(20), nullable=False,default='monthly')
    alert_budget_exceeded = Column(Boolean,default=True,nullable=False)
    alert_approaching_limit = Column(Boolean,default=True,nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    transactions = relationship(
        "Transaction",
        back_populates="owner",
        cascade="all, delete-orphan"
    )

    budgets = relationship(
        "Budget",
        back_populates="owner",
        cascade="all, delete-orphan"
    )

    notifications = relationship(
        "Notification",
        back_populates="owner",
        cascade="all, delete-orphan"
    )


class Transaction(Base):
    __tablename__ = 'transactions'

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey('users.id', ondelete='CASCADE'),
        index=True,
        nullable=False
    )
    title = Column(String(150),nullable=False)
    account = Column(String(150),nullable = True)
    amount = Column(Numeric(10, 2), nullable=False)
    type = Column(String(20), nullable=False)
    category = Column(String(100), index=True, nullable=False)
    date = Column(Date, index=True, nullable=False)
    note = Column(String(500), nullable=True)

    owner = relationship(
        "User",
        back_populates="transactions"
    )


class Budget(Base):
    __tablename__ = 'budgets'

    id = Column(
        Integer, primary_key=True, index=True
    )
    user_id = Column(
        Integer,
        ForeignKey('users.id', ondelete='CASCADE'),
        index=True,
        nullable=False
    )
    category = Column(String(100), nullable=False)
    monthly_limit = Column(Numeric(10, 2), nullable=False)
    month = Column(
        String(7), nullable=False
    )
    owner = relationship(
        "User",
        back_populates="budgets"
    )
    __table_args__ = (
        UniqueConstraint(
            'user_id',
            'category',
            'month',
            name='uq_user_category-month'
        ),
    )

class Notification(Base):
    __tablename__ = 'notifications'
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey('users.id', ondelete='CASCADE'),
        nullable=False
    )
    title = Column(String(150), nullable=False)
    message = Column(String(500), nullable=False)
    type = Column(String(20),default = 'info', nullable=False)
    is_read = Column(Boolean,default=False,nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    owner = relationship(
        "User",
        back_populates="notifications"
    )