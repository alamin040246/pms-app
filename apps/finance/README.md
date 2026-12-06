# Finance (`apps.finance`)

## Profit & loss (M13)

Route: `/pnl/`

Accrual statement: folio income by charge date, expenses by bill date, stock cost when used (not when purchased). Compared with the prior period (`resolve_period`). Permissions: **`can_report`** (same as Analytics).

| Piece | Location |
|-------|----------|
| Service | [`services/pnl.py`](services/pnl.py) |
| Views / URLs | [`pnl_views.py`](pnl_views.py), [`pnl_urls.py`](pnl_urls.py) |
| UI | [`templates/finance/pnl/`](../../templates/finance/pnl/) |

---

## Expenses (M12)

Route: `/expenses/`

**Light ledger** for money out that is not stock: utilities, staff costs, maintenance parts, and other bills. List + summary tabs; record, pay, void; receipts on `Expense.attachment`. Maintenance ticket close (M11) can create a linked `maint` expense.

| Piece | Location |
|-------|----------|
| Models | [`models.py`](models.py) — `Expense`, `ExpenseHistory` |
| Services | [`services/expenses.py`](services/expenses.py) |
| Views / URLs | [`expense_views.py`](expense_views.py), [`expense_urls.py`](expense_urls.py) |
| UI | [`templates/finance/expenses/`](../../templates/finance/expenses/) |

Permissions: **`can_spend`** on the property membership (DEBUG treats unauthenticated like full access, same as stock purchases).

Voided expenses set `is_voided=True` and drop off lists; cash ledger ignores voided paid lines.

---

## Cash (M18)

Route: `/cash/` · `apps.finance`

Front-desk **cash drawer** shifts: open with a counted float, track cash in/out during the shift, record drops, and close with a blind count (expected balance appears only after count entry).

## Shift lifecycle

1. **Open shift** — User counts the drawer; that amount becomes `opening_float` (`SHF-###` number assigned per property).
2. **During shift** — Ledger lines aggregate:
   - Folio **Cash** payments (linked via `FolioLine.cash_shift` when a shift is open)
   - Cash **purchase** payments (`Purchase.paid_at` + `pay_method=cash`)
   - Cash **expenses** (`Expense.paid_at` + cash pay method)
   - **Cash drops** (`CashDrop` on the shift)
3. **Close shift** — Blind count → expected = float + cash in − cash out; variance requires a reason (audit event). Optional handover opens the next shift with the counted amount as float.

## Code map

| Piece | Location |
|-------|----------|
| Models | [`models.py`](models.py) — `CashShift`, `CashDrop` |
| Aggregation | [`services/cash.py`](services/cash.py) |
| Views / URLs | [`views.py`](views.py), [`urls.py`](urls.py) |
| UI | [`templates/finance/cash/`](../../templates/finance/cash/) |

## Permissions

Users with `can_refund` on their property membership (or staff/superuser) see **expected** drawer balance during an open shift; others see it only at close (prototype manager rule).