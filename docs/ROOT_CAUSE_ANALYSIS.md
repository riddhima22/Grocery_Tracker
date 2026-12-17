# Root Cause Analysis (`ROOT_CAUSE_ANALYSIS.md`)

> **Note on Project Scope:** The accessible workspace (`d:\flutter project\grocery_track`) contains the **Grocery Track (FreshTrack)** monorepo (`lib/` Flutter + `backend/` Django). No **Openy** source files exist in the accessible workspace; therefore, this audit covers the complete Grocery Track codebase.

---

## Summary of Issues Identified & Resolved

| ID | Severity | Component | Summary | Status |
| :--- | :---: | :--- | :--- | :--- |
| **BUG-01** | **High** | `backend/apps/scans/tests.py` | Uncommitted test reversion broke 3 tests (`Statuses.PROCESSING`, `process_scan_task`) | **Fixed** |
| **BUG-02** | **High** | `lib/features/auth/providers/auth_provider.dart` | `CacheManager.clearCache()` not called on logout/delete/session expiry (cross-user data leak) | **Fixed** |
| **BUG-03** | **High** | `backend/apps/groceries/views.py` | Missing `decimal.InvalidOperation` catch in `adjust_quantity`, `consume`, `waste` (500 crash) | **Fixed** |
| **BUG-04** | **High** | `backend/apps/grocery_lists/views.py` | Missing `select_for_update()` in `mark_purchased` allowed duplicate pantry items on double-tap | **Fixed** |
| **BUG-05** | **Medium** | `backend/apps/meals/views.py`, `scans/views.py` | Raw exception `str(e)` exposed in 500/503 API JSON responses | **Fixed** |
| **BUG-06** | **Medium** | `backend/apps/recipes/views.py` | Unchecked `int()` cast on `household_size` / `max_prep_time_mins` caused 500 on bad input | **Fixed** |
| **BUG-07** | **Medium** | `backend/apps/meals/views.py`, `groceries/views.py` | N+1 `GroceryItem.objects.get` in meal creation loop; extra `self.get_object()` in `perform_update`; `stats` total mismatch | **Fixed** |
| **BUG-08** | **Medium** | `verify_email_view.dart`, `scan_view.dart`, `quantity_stepper.dart`, `item_detail_panel.dart` | Missing `mounted` check in `Timer.periodic`; undisposed dialog `TextEditingController`s; `Spacer` overflow risk | **Fixed** |
| **BUG-09** | **Medium** | `lib/core/widgets/`, `lib/data/local/`, `app_routes.dart`, `backend/integrations/gemini/` | 4 empty 2-byte dead files, 2 unused legacy files, 2 unregistered dead route constants | **Fixed** |
| **BUG-10** | **Low** | `backend/config/celery.py` | `print()` used in `debug_task` (acceptable boilerplate; noted) | **Reviewed** |

---

## Detailed Issue Records

### BUG-01 — Uncommitted Reversion Breaking `MultiItemScanOptimizationTests`
- **Severity:** High
- **Affected File:** `backend/apps/scans/tests.py` (lines 1262–1359)
- **Current Behavior:** Running `python backend/manage.py test apps` failed with 3 errors (`AttributeError: type object 'Statuses' has no attribute 'PROCESSING'`, `ImportError: cannot import name 'process_scan_task'`).
- **Expected Behavior:** All 129+ backend tests pass cleanly.
- **Exact Root Cause:** Uncommitted local edits in the working tree had reverted field/method names (`scan_session` → `session`, `PENDING` → `PROCESSING`, `process_scan_session_task` → `process_scan_task`, and `Vegetables` → `Dairy` triggering 200g unit conversion).
- **Impact:** Blocked CI and masked real regressions in the scan suite.
- **Implemented Fix:** Restored the correct model fields, task symbol `process_scan_session_task`, and unit-neutral test fixture.
- **Verification:** `python backend/manage.py test apps` passes all tests.

### BUG-02 — Cross-User Cache Leak on Logout / Account Deletion (`CacheManager`)
- **Severity:** High (Security / Data Integrity)
- **Affected File:** `lib/features/auth/providers/auth_provider.dart` (lines 84, 228, 298)
- **Current Behavior:** `AuthProvider` cleared `LocalStorageService().clearCachedUser()` during `logout()`, `deleteAccount()`, and failed token refresh, but never cleared `CacheManager` (`cached_groceries_list_v1`, `cached_ai_insights_v1`).
- **Expected Behavior:** All user-scoped cached inventory and AI insights must be wiped when a user signs out or deletes their account.
- **Exact Root Cause:** `CacheManager` was introduced for `KitchenProvider` and `DashboardView` without hooking `CacheManager().clearCache()` into `AuthProvider`'s session teardown paths.
- **Impact:** User B logging in on the same device briefly saw User A's cached pantry items and AI insights before network refresh completed.
- **Implemented Fix:** Imported `CacheManager` in `auth_provider.dart` and invoked `await CacheManager().clearCache()` in `checkAuthStatus()` failure cleanup, `logout()`, and `deleteAccount()`.
- **Verification:** `flutter analyze` and `flutter test` pass (59/59 tests).

### BUG-03 — Unhandled `decimal.InvalidOperation` (HTTP 500) in Grocery Quantity Endpoints
- **Severity:** High
- **Affected File:** `backend/apps/groceries/views.py` (lines 86, 133, 195)
- **Current Behavior:** Sending a non-numeric string (e.g., `"not-a-decimal"`) to `/adjust-quantity/`, `/consume/`, or `/waste/` raised `decimal.InvalidOperation` and returned HTTP 500.
- **Expected Behavior:** Invalid numeric input must return HTTP `400 Bad Request` with a clear validation message.
- **Exact Root Cause:** The `except (ValueError, TypeError):` blocks omitted `decimal.InvalidOperation`, which inherits from `decimal.DecimalException` / `ArithmeticError`, not `ValueError`.
- **Impact:** Malformed client input or edge-case strings caused server 500 errors and unnecessary error logs.
- **Implemented Fix:** Updated all three handlers to catch `(ValueError, TypeError, decimal.InvalidOperation)`.
- **Verification:** Added regression test `test_invalid_decimal_quantity_returns_400_not_500` in `backend/apps/groceries/tests.py`; verified 400 responses on all three endpoints.

### BUG-04 — Race Condition in `GroceryListViewSet.mark_purchased`
- **Severity:** High (Data Integrity)
- **Affected File:** `backend/apps/grocery_lists/views.py` (lines 251–265)
- **Current Behavior:** `list_obj.items.get(id=item_pk)` was queried outside `transaction.atomic()` without a row lock.
- **Expected Behavior:** Concurrent or double-tap `mark-purchased` requests must be serialized so only one pantry `GroceryItem` is created.
- **Exact Root Cause:** Absence of `select_for_update()` inside `transaction.atomic()` allowed two parallel requests to read `item.purchased == False`.
- **Impact:** Duplicate `GroceryItem` rows and inflated `user.total_tracked` counters.
- **Implemented Fix:** Moved the lookup inside `with transaction.atomic():` using `list_obj.items.select_for_update().get(id=item_pk)`.
- **Verification:** Verified via `apps.grocery_lists` test suite.

### BUG-05 — Raw Exception Details Exposed in 500/503 Responses
- **Severity:** Medium (Security)
- **Affected Files:** `backend/apps/meals/views.py` (line 79), `backend/apps/scans/views.py` (line 150)
- **Current Behavior:** Internal exception messages (`'details': str(e)`) were returned in HTTP 500/503 JSON responses.
- **Expected Behavior:** Log full tracebacks server-side; return only safe, generic user-facing messages to clients.
- **Implemented Fix:** Removed `'details': str(e)` / `'details': str(queue_err)` from client responses while preserving server-side `logger.error(..., exc_info=True)`.

### BUG-06 — Unvalidated Integer Casting in `RecipeViewSet.generate`
- **Severity:** Medium
- **Affected File:** `backend/apps/recipes/views.py` (lines 120–121)
- **Current Behavior:** `int(request.data.get('household_size', ...))` crashed with HTTP 500 if a non-integer string or null was passed.
- **Implemented Fix:** Wrapped integer parsing in `try/except (ValueError, TypeError)` returning HTTP 400.
- **Verification:** Added regression test `test_generate_rejects_invalid_integer_preferences_with_400` in `backend/apps/recipes/tests.py`.

### BUG-07 — N+1 Query in `MealLogViewSet.create` & Redundant Query in `GroceryItemViewSet`
- **Severity:** Medium (Performance / Consistency)
- **Affected Files:** `backend/apps/meals/views.py` (lines 47, 95), `backend/apps/groceries/views.py` (lines 45, 290)
- **Current Behavior:** `MealLogViewSet.create` executed `GroceryItem.objects.get(id=p_item_id, user=user)` inside the ingredient loop despite already fetching all active user groceries. `GroceryItemViewSet.perform_update` executed an extra `self.get_object()`. `stats` returned `queryset.count()` as `total` even when `consumed`/`wasted` items were skipped in `fresh`/`expiring`/`expired`.
- **Implemented Fix:** Built an in-memory `grocery_map` by ID in `MealLogViewSet.create`, used `serializer.instance.quantity` in `perform_update`, and set `total = fresh + expiring + expired` in `stats`.

### BUG-08 — Flutter Widget Lifecycle, Controller Disposal & Overflow Risk
- **Severity:** Medium
- **Affected Files:** `lib/features/auth/views/verify_email_view.dart` (lines 42, 88), `lib/features/scan/views/scan_view.dart` (line 582), `lib/core/widgets/quantity_stepper.dart` (line 161), `lib/features/kitchen/widgets/item_detail_panel.dart` (line 115)
- **Current Behavior:** `VerifyEmailView`'s `Timer.periodic` lacked `if (!mounted) return;`, and its `Column` with `Spacer()` could overflow on small viewports. Dialog `TextEditingController`s in `scan_view.dart`, `quantity_stepper.dart`, and `item_detail_panel.dart` were never disposed.
- **Implemented Fix:** Added `mounted` guard and `SingleChildScrollView` in `VerifyEmailView`; added post-frame `.whenComplete(...)` controller disposal on all three dialogs.

### BUG-09 — Dead Files & Unregistered Routes Cleanup
- **Severity:** Medium (Maintainability)
- **Affected Files:** `lib/core/widgets/{bottom_nav.dart,grocery_card.dart,loading_overlay.dart}`, `lib/data/local/hive_service.dart`, `backend/integrations/gemini/{client.py,prompts.py}`, `lib/config/app_routes.dart`
- **Implemented Fix:** Removed all 4 empty 2-byte Flutter files, removed the obsolete `backend/integrations/gemini/` directory, and removed unused `privacyPolicy` / `terms` constants from `AppRoutes`.

