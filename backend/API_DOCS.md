# FinTrack Pro — API Documentation

Base URL (local development): `http://127.0.0.1:8000`  
Interactive Swagger UI: `http://127.0.0.1:8000/docs`

---

## Authentication & Workspace Scoping

FinTrack Pro uses **JWT Bearer authentication** with **workspace-scoped URLs**:

1. Register an account via `POST /api/v1/identity/register`.
2. Obtain a token via `POST /api/v1/identity/token` — the response includes both `access_token` and `workspace_id`.
3. Send the token on every protected request:
   ```http
   Authorization: Bearer <access_token>
   ```
4. Pass your `workspace_id` in all `/api/v1/vault/{workspace_id}/...` paths.  
   If `{workspace_id}` does not match the user encoded in the JWT, the API rejects the request with **`403 Forbidden`**.

---

## Quick Start Flow

```bash
# 1. Register
curl -X POST http://127.0.0.1:8000/api/v1/identity/register \
  -H "Content-Type: application/json" \
  -d '{"full_name":"Alexander Vance","email":"alex@example.com","password":"Password123!"}'

# 2. Login (form-encoded: username = email)
curl -X POST http://127.0.0.1:8000/api/v1/identity/token \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=alex@example.com&password=Password123!"

# 3. Call any vault endpoint using workspace_id and access_token from Step 2
curl http://127.0.0.1:8000/api/v1/vault/1/insights/overview?month=2026-12 \
  -H "Authorization: Bearer <YOUR_TOKEN>"
```

---

## 1. System

### `GET /api/v1/system/health`
Checks API availability and PostgreSQL connectivity. *(Public — no auth required.)*

**Response `200 OK`**
```json
{
  "status": "ok",
  "database": "connected"
}
```

---

## 2. Identity (Authentication)

### `POST /api/v1/identity/register`
Creates a new user account. *(Public)*

**Request Body (`application/json`)**
```json
{
  "full_name": "Alexander Vance",
  "email": "alex@privatewealth.ch",
  "password": "StrongPassword123!"
}
```
- `full_name`: required, 1–150 chars
- `email`: valid email, stored lowercase, must be unique
- `password`: required, min 8 chars

**Response `201 Created`**
```json
{
  "id": 1,
  "full_name": "Alexander Vance",
  "email": "alex@privatewealth.ch",
  "currency": "INR",
  "default_period": "monthly",
  "alert_budget_exceeded": true,
  "alert_approaching_limit": true,
  "created_at": "2026-12-10T10:00:00Z"
}
```

---

### `POST /api/v1/identity/token`
Authenticates a user and returns a 24-hour JWT access token. *(Public)*

**Request Body (`application/x-www-form-urlencoded`)**
- `username`: user's email address
- `password`: user's password

**Response `200 OK`**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "workspace_id": 1
}
```

---

### `GET /api/v1/identity/session`
Returns the currently authenticated user's profile and preferences. *(Auth required)*

**Response `200 OK`** — Same shape as `POST /api/v1/identity/register`.

---

## 3. Profile & Security

All endpoints below require `Authorization: Bearer <token>` and `workspace_id == current_user.id`.

### `PATCH /api/v1/vault/{workspace_id}/profile`
Partially updates the user's profile and preferences. Include only the fields you want to change.

**Request Body (`application/json`)**
```json
{
  "full_name": "Alexander Vance",
  "email": "alex@privatewealth.ch",
  "currency": "USD",
  "default_period": "monthly",
  "alert_budget_exceeded": true,
  "alert_approaching_limit": true
}
```
- `currency`: `"USD"` | `"EUR"` | `"GBP"` | `"CHF"` | `"INR"`
- `default_period`: `"monthly"` | `"quarterly"` | `"annual"`

**Response `200 OK`** — Updated `UserResponse`.

---

### `PATCH /api/v1/vault/{workspace_id}/security/password`
Changes the user's password after verifying `current_password`.

**Request Body (`application/json`)**
```json
{
  "current_password": "StrongPassword123!",
  "new_password": "NewStrongPassword456!"
}
```

**Response `200 OK`**
```json
{
  "detail": "Password updated successfully"
}
```

---

## 4. Ledger (Transactions)

Base path: `/api/v1/vault/{workspace_id}/ledger`

### `GET /api/v1/vault/{workspace_id}/ledger`
Lists transactions with search, filtering, sorting, and pagination.

**Query Parameters**
| Parameter | Type | Default | Description |
|---|---|---|---|
| `search` | string | `null` | Case-insensitive match on `title`, `category`, `note`, or `account` |
| `category` | string | `null` | Exact category filter (e.g., `Food`, `Shopping`) |
| `type` | string | `null` | `"income"` or `"expense"` |
| `month` | string | `null` | Filter by month (`YYYY-MM`, e.g., `2026-12`) |
| `date_from` | date | `null` | Start date (`YYYY-MM-DD`) |
| `date_to` | date | `null` | End date (`YYYY-MM-DD`) |
| `sort` | string | `date_desc` | `date_desc`, `date_asc`, `amount_desc`, `amount_asc` |
| `page` | int | `1` | Page number (`>= 1`) |
| `page_size` | int | `10` | Items per page (`1–100`) |

**Response `200 OK`**
```json
{
  "items": [
    {
      "id": 12,
      "user_id": 1,
      "title": "L'Atelier Dining",
      "amount": 640.0,
      "type": "expense",
      "category": "Food",
      "date": "2026-12-06",
      "account": "Platinum Card ••1109",
      "note": "Client dinner"
    }
  ],
  "total": 1,
  "page": 1,
  "page_size": 10,
  "total_pages": 1
}
```

---

### `POST /api/v1/vault/{workspace_id}/ledger`
Creates a new transaction.

> **Automatic Budget Alerts:** When `type` is `"expense"` and a budget exists for that `(category, YYYY-MM)`, the server checks monthly utilization and automatically creates an alert if enabled in the user's preferences:
> - `>= 80%` and `<= 100%` → `warning` alert (`Approaching Limit`)
> - `> 100%` → `danger` alert (`Budget Exceeded`)

**Request Body (`application/json`)**
```json
{
  "title": "Maison Atelier Tailoring",
  "amount": 2890.00,
  "type": "expense",
  "category": "Shopping",
  "date": "2026-12-05",
  "account": "Platinum Card ••1109",
  "note": "Bespoke winter overcoat"
}
```
- `amount`: must be `> 0` (up to 10 digits, 2 decimals)
- `type`: `"income"` or `"expense"`
- `account` and `note` are optional

**Response `201 Created`** — Created `TransactionResponse`.

---

### `PUT /api/v1/vault/{workspace_id}/ledger/{entry_id}`
Updates an existing transaction (all fields optional; only supplied fields are updated).

**Request Body (`application/json`)**
```json
{
  "title": "Maison Atelier — Tailoring",
  "amount": 2950.00
}
```

**Response `200 OK`** — Updated `TransactionResponse`.

---

### `DELETE /api/v1/vault/{workspace_id}/ledger/{entry_id}`
Deletes a transaction.

**Response `204 No Content`**

---

## 5. Allocations (Budgets)

Base path: `/api/v1/vault/{workspace_id}/allocations`

### `GET /api/v1/vault/{workspace_id}/allocations`
Returns all category budgets for a given month along with computed spending, remaining balance, utilization %, and status.

**Query Parameters**
| Parameter | Type | Default | Description |
|---|---|---|---|
| `month` | string | current month | `YYYY-MM` (e.g., `2026-12`) |

**Status Thresholds**
- `on_track`: `< 80%`
- `approaching`: `80% – 100%`
- `exceeded`: `> 100%`

**Response `200 OK`**
```json
{
  "month": "2026-12",
  "total_limit": 2600.0,
  "total_spent": 2890.0,
  "total_remaining": -290.0,
  "overall_utilization_pct": 111.2,
  "has_exceeded": true,
  "items": [
    {
      "id": 3,
      "category": "Shopping",
      "month": "2026-12",
      "monthly_limit": 2600.0,
      "spent": 2890.0,
      "remaining": -290.0,
      "utilization_pct": 111.2,
      "status": "exceeded"
    }
  ]
}
```

---

### `PUT /api/v1/vault/{workspace_id}/allocations`
Creates a budget for `(category, month)` or updates `monthly_limit` if one already exists (upsert).

**Request Body (`application/json`)**
```json
{
  "category": "Shopping",
  "monthly_limit": 2600.00,
  "month": "2026-12"
}
```

**Response `200 OK`** — Upserted `BudgetItemResponse` with live `spent` and `status`.

---

### `DELETE /api/v1/vault/{workspace_id}/allocations/{allocation_id}`
Deletes a budget allocation by ID.

**Response `204 No Content`**

---

## 6. Insights (Dashboard & Analytics)

Base path: `/api/v1/vault/{workspace_id}/insights`

### `GET /api/v1/vault/{workspace_id}/insights/overview`
Powers the main Dashboard screen (KPI cards, month-over-month deltas, 6-month income/expense chart, expense donut, and 5 most recent transactions).

**Query Parameters**
| Parameter | Type | Default | Description |
|---|---|---|---|
| `month` | string | current month | Active reporting month (`YYYY-MM`) |

**Response `200 OK`**
```json
{
  "month": "2026-12",
  "total_balance": 12610.0,
  "total_income": 22450.0,
  "total_expenses": 9840.0,
  "monthly_savings": 12610.0,
  "savings_rate": 56.2,
  "income_delta_pct": 6.2,
  "expenses_delta_pct": 2.1,
  "monthly_series": [
    {
      "month": "2026-07",
      "label": "Jul 2026",
      "short": "Jul",
      "income": 0.0,
      "expenses": 0.0,
      "savings": 0.0
    }
  ],
  "expense_distribution": [
    {
      "category": "Shopping",
      "amount": 2890.0,
      "percentage": 29.4
    }
  ],
  "recent_transactions": []
}
```

---

### `GET /api/v1/vault/{workspace_id}/insights/analytics`
Powers the Financial Analytics screen across selectable timeframes.

**Query Parameters**
| Parameter | Type | Default | Description |
|---|---|---|---|
| `timeframe` | string | `6M` | `1M`, `3M`, `6M`, `1Y`, or `CUSTOM` |
| `month` | string | current month | Reference month (`YYYY-MM`) for `1M`/`3M`/`6M`/`1Y` |
| `start_date` | date | `null` | Required when `timeframe=CUSTOM` (`YYYY-MM-DD`) |
| `end_date` | date | `null` | Required when `timeframe=CUSTOM` (`YYYY-MM-DD`) |

**Response `200 OK`**
```json
{
  "timeframe": "6M",
  "start_date": "2026-07-01",
  "end_date": "2026-12-31",
  "avg_monthly_expense": 1640.0,
  "net_savings_rate": 56.2,
  "top_category": "Shopping",
  "top_category_amount": 2890.0,
  "best_month": {
    "month": "2026-07",
    "label": "Jul 2026",
    "expenses": 0.0
  },
  "worst_month": {
    "month": "2026-12",
    "label": "Dec 2026",
    "expenses": 9840.0
  },
  "monthly_series": [],
  "category_breakdown": []
}
```

---

## 7. Alerts (Notifications)

Base path: `/api/v1/vault/{workspace_id}/alerts`

### `GET /api/v1/vault/{workspace_id}/alerts`
Lists all notifications (newest first) along with `unread_count`.

**Response `200 OK`**
```json
{
  "unread_count": 1,
  "items": [
    {
      "id": 5,
      "title": "Budget Exceeded: Shopping",
      "message": "Shopping spending (2,890.00) exceeded your 2,600.00 monthly allocation (111.2%).",
      "type": "danger",
      "is_read": false,
      "created_at": "2026-12-10T10:15:00Z"
    }
  ]
}
```

---

### `PATCH /api/v1/vault/{workspace_id}/alerts/{alert_id}/read`
Marks a single notification as read.

**Response `200 OK`** — Updated `NotificationResponse`.

---

### `PATCH /api/v1/vault/{workspace_id}/alerts/read-all`
Marks all unread notifications for the workspace as read.

**Response `200 OK`**
```json
{
  "detail": "All alerts marked as read"
}
```

---

### `DELETE /api/v1/vault/{workspace_id}/alerts/{alert_id}`
Dismisses (deletes) a single notification.

**Response `204 No Content`**

---

### `DELETE /api/v1/vault/{workspace_id}/alerts`
Clears all notifications for the workspace.

**Response `204 No Content`**

---

## Common HTTP Error Codes

| Status | Meaning | Common Cause |
|---|---|---|
| `400` | Bad Request | Duplicate email, wrong current password, or invalid `CUSTOM` date range |
| `401` | Unauthorized | Missing, expired, or invalid JWT Bearer token / wrong login credentials |
| `403` | Forbidden | `{workspace_id}` in URL does not match the authenticated user's ID |
| `404` | Not Found | Transaction, allocation, or alert ID does not exist in this workspace |
| `422` | Validation Error | Invalid field format (e.g., bad email, negative amount, invalid `YYYY-MM`) |
| `500` | Server Error | Database connectivity or unexpected server failure |
