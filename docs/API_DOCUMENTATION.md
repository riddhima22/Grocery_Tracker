# REST API Documentation (`API_DOCUMENTATION.md`)

**Base URL (Production):** `https://grocery-tracker-backend-rcwl.onrender.com/api/v1`  
**Authentication:** `Authorization: Bearer <access_token>` (SimpleJWT, 15m access / 7d rotated refresh)  
**Standard Response Envelope (`WrappedJSONRenderer`):**
```json
{
  "success": true,
  "data": { ... },
  "message": "Optional status message"
}
```
Error responses (`custom_exception_handler`):
```json
{
  "success": false,
  "message": "Human-readable error summary",
  "error": {
    "code": "VALIDATION_ERROR | UNAUTHORIZED | NOT_FOUND | CONFLICT | INTERNAL_SERVER_ERROR",
    "message": "Detailed message",
    "fields": {},
    "correlation_id": "uuid"
  }
}
```

---

## 1. Health & System
| Method | Endpoint | Auth | Description |
| :--- | :--- | :---: | :--- |
| `GET` | `/api/v1/health/` | No | Executes `SELECT 1;` on PostgreSQL; returns `200` (`healthy`) or `503` (`unhealthy`). |

---

## 2. Authentication & Profile (`/auth/` & `/profile/`)
| Method | Endpoint | Auth | Description |
| :--- | :--- | :---: | :--- |
| `POST` | `/auth/register/` | No | Registers user with email, password, display name; returns user + JWT pair. |
| `POST` | `/auth/login/` | No | Authenticates email/password; returns `{user, tokens: {access, refresh}}`. |
| `POST` | `/auth/token/refresh/` | No | Rotates refresh token, blacklists old token, returns `{access, refresh}`. |
| `POST` | `/auth/logout/` | Yes | Blacklists submitted refresh token. |
| `POST` | `/auth/google/` | No | Verifies Google ID token cryptographically and issues JWT pair. |
| `POST` | `/auth/apple/` | No | Verifies Apple identity token cryptographically and issues JWT pair. |
| `POST` | `/auth/forgot-password/` | No | Generates 1-hour `PasswordResetToken` and dispatches email. |
| `POST` | `/auth/reset-password/` | No | Validates reset token and updates password. |
| `POST` | `/auth/verify-email/` | No/Opt | Verifies email via token or checks authenticated user's verified flag. |
| `POST` | `/auth/resend-verification/` | Yes | Resends email verification token. |
| `GET/PATCH` | `/auth/me/` or `/profile/` | Yes | Reads or updates user profile, diet, allergies, household size, avatar. |
| `DELETE` | `/profile/account/` | Yes | Permanently deletes user account and cascading data. |

---

## 3. Kitchen Inventory (`/groceries/`)
| Method | Endpoint | Auth | Description |
| :--- | :--- | :---: | :--- |
| `GET` | `/groceries/` | Yes | Lists active (`quantity > 0`) items scoped to user. Supports `search`, `ordering`. |
| `POST` | `/groceries/` | Yes | Manually creates a `GroceryItem` and logs `ITEM_ADDED` activity. |
| `GET/PATCH/DELETE` | `/groceries/{id}/` | Yes | Retrieves, updates (logs quantity delta), or deletes item. |
| `POST` | `/groceries/{id}/adjust-quantity/` | Yes | Body: `{"adjustment": -1.5}`. Row-locked delta update; rejects negative stock (`400`). |
| `POST` | `/groceries/{id}/consume/` | Yes | Body: `{"quantity": 1.0}` (optional; defaults to all). Auto-adds to grocery list if `0`. |
| `POST` | `/groceries/{id}/waste/` | Yes | Body: `{"quantity": 1.0}`. Logs `WASTED` activity and auto-adds to grocery list if `0`. |
| `GET` | `/groceries/use-first/` | Yes | Top 5 non-expired items sorted by earliest effective expiry. |
| `GET` | `/groceries/stats/` | Yes | Returns `{fresh, expiring, expired, total}`. |
| `GET` | `/groceries/zones/` | Yes | Item counts grouped by storage zone. |
| `POST` | `/groceries/predict-shelf-life/` | Yes | Computes predicted expiry from category, zone, temperature, humidity, ripeness. |
| `GET` | `/groceries/barcode-lookup/?barcode=` | Yes | Looks up 6–18 digit barcode in user history, then Open Food Facts v2. |
| `GET` | `/groceries/ai-insights/` | Yes | Returns personalized waste risk (`₹`), freshness score, and storage tips. |

---

## 4. AI Grocery Scanning (`/scans/`)
| Method | Endpoint | Auth | Description |
| :--- | :--- | :---: | :--- |
| `POST` | `/scans/sessions/` | Yes | Multipart `images` (1–10 files, max 5MB each, 20MB total). Returns **202 Accepted** and queues Celery task. |
| `GET` | `/scans/sessions/{id}/` | Yes | Polls session status (`pending`, `processing`, `completed`, `partial`, `failed`). |
| `GET` | `/scans/sessions/{id}/candidates/` | Yes | Lists extracted `ScanCandidate` items for review. |
| `PATCH/DELETE` | `/scans/candidates/{id}/` | Yes | Edits or removes a candidate before confirmation. |
| `POST` | `/scans/sessions/{id}/confirm/` | Yes | Atomically moves selected candidates into `GroceryItem` and deletes temp images. |

---

## 5. Recipes, Meals, Grocery Lists & Notifications
| Method | Endpoint | Auth | Description |
| :--- | :--- | :---: | :--- |
| `GET` | `/recipes/` | Yes | Lists generated recipes. |
| `POST` | `/recipes/generate/` | Yes | Generates zero-waste recipes prioritizing near-expiry items and excluding allergies. |
| `POST` | `/recipes/{id}/mark-cooked/` | Yes | Idempotent (`idempotency_key`) bulk pantry deduction and `recipes_cooked` increment. |
| `POST` | `/meals/` | Yes | Multipart `image` or JSON `description`; infers ingredients & creates `MealLog`. |
| `POST` | `/meals/{id}/confirm-deduction/` | Yes | Row-locked atomic deduction for confirmed `MealIngredientCandidate`s. |
| `GET` | `/grocery-lists/current/` | Yes | Gets or initializes active `GroceryList`. |
| `POST` | `/grocery-lists/generate/` | Yes | Populates replenishment suggestions from finished, low-stock, and frequent items. |
| `POST` | `/grocery-lists/{id}/items/` | Yes | Adds manual item to list. |
| `PATCH/DELETE` | `/grocery-lists/{id}/items/{item_id}/` | Yes | Updates quantity/status or deletes list item. |
| `POST` | `/grocery-lists/{id}/items/{item_id}/mark-purchased/` | Yes | Row-locked (`select_for_update`) purchase completion + inserts `GroceryItem` into pantry. |
| `POST/DELETE` | `/notifications/device-token/` | Yes | Registers or removes FCM device token. |
| `GET/PATCH` | `/notifications/preferences/` | Yes | Reads/updates `notify_3_days`, `notify_1_day`, `notify_daily_recipe`. |

