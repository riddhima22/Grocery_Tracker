# Database Documentation (`DATABASE_DOCUMENTATION.md`)

FreshTrack uses **PostgreSQL** in production (with `sslmode=require`) and SQLite for local development/testing. All primary keys are **UUIDv4** to prevent sequential ID enumeration.

---

## Entity-Relationship Overview

```mermaid
erDiagram
    User ||--o{ GroceryItem : owns
    User ||--o{ GroceryActivity : logs
    User ||--o{ ScanSession : initiates
    User ||--o{ Recipe : generates
    User ||--o{ MealLog : records
    User ||--o{ GroceryList : maintains
    User ||--o{ DeviceToken : registers

    ScanSession ||--o{ ScanImage : contains
    ScanSession ||--o{ ScanCandidate : extracts
    ScanSession ||--o{ GroceryItem : produces

    GroceryList ||--o{ GroceryListItem : contains
    MealLog ||--o{ MealIngredientCandidate : infers
    MealIngredientCandidate }o--o| GroceryItem : matches
    Recipe ||--o{ CookEvent : tracks
```

---

## Core Models & Data Integrity Rules

### 1. `accounts.User`
- Email-based authentication (`USERNAME_FIELD = 'email'`).
- Stores preferences (`diet_type`, `cuisine_pref`, `allergies` JSON list, `household_size`, notification toggles) and engagement metrics (`total_tracked`, `saved_from_waste`, `recipes_cooked`).
- Related verification/reset models: `EmailVerificationToken`, `PasswordResetToken` (time-bounded, single-use `is_used`).

### 2. `groceries.GroceryItem` & `GroceryActivity`
- Tracks quantity (`DecimalField(max_digits=10, decimal_places=3)`), smart unit metadata (`unit`, `unit_category`, `package_type`, `net_content_value`, `net_content_unit`, `package_count`), `storage_zone`, and dual-date expiry semantics:
  - `expiry_date` (printed on packaging)
  - `estimated_consumption_date` (calculated via `ShelfLifePredictionEngine` when `is_expiry_estimated=True`)
- **Concurrency & Integrity:** All quantity mutations (`consume`, `waste`, `adjust_quantity`, `deduct_pantry_items_bulk`) run inside `transaction.atomic()` with `select_for_update()` row locking and reject negative balances. Every mutation writes an immutable `GroceryActivity` audit record.

### 3. `scans.ScanSession`, `ScanImage`, `ScanCandidate`
- `ScanSession`: tracks async pipeline state (`pending`, `processing`, `completed`, `partial`, `failed`), image/candidate counts, and `idempotency_key`.
- `ScanImage`: stores uploaded file reference, per-image status, and error message.
- `ScanCandidate`: temporary staging table holding 23 extracted attributes until user confirmation moves them into `GroceryItem`.

### 4. `grocery_lists.GroceryList` & `GroceryListItem`
- Tracks replenishment suggestions with `source_signal` (`finished_pantry_item`, `low_stock_pantry_item`, `frequent_usage`, `kitchen_essential`, `item_finished`, `item_wasted`) and user `feedback` (`pending`, `accepted`, `edited`, `dismissed`).
- `mark_purchased` uses `select_for_update()` inside `transaction.atomic()` to guarantee idempotent pantry insertion.

### 5. `recipes.Recipe` & `CookEvent` / `meals.MealLog` & `MealIngredientCandidate`
- `CookEvent` enforces idempotency per `(user, idempotency_key)` when marking a recipe cooked.
- `MealLog` transitions `pending_confirmation` → `confirmed` under `select_for_update()` to prevent double ingredient deduction.

### 6. `notifications.DeviceToken`
- Stores unique FCM `token`, `platform` (`android`, `ios`, `web`), `device_id`, and `is_active` flag, reassigned cleanly when a device switches user accounts.

