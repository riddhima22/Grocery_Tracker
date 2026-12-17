# Feature Test Matrix (`FEATURE_TEST_MATRIX.md`)

Verification status of every discovered feature across **Grocery Track (FreshTrack)** (`lib/` + `backend/`).

| Feature Area | Implementation Files | Test Coverage | Status | Notes |
| :--- | :--- | :--- | :---: | :--- |
| **Email/Password Auth & JWT Rotation** | `apps/accounts/views.py`, `auth_provider.dart`, `token_refresh_manager.dart` | `apps.accounts.tests`, `test/auth_jwt_lifecycle_test.dart` | **Pass** | Concurrent 401 refresh sharing, blacklisting, multipart retry verified |
| **Google & Apple OAuth Sign-In** | `apps/accounts/views.py`, `login_view.dart` | `apps.accounts.tests` (token verification paths) | **Pass (Unit)** | Live provider UI flow requires real device credentials |
| **Email Verification & Password Reset** | `apps/accounts/views.py`, `verify_email_view.dart`, `forgot_password_view.dart` | `apps.accounts.tests` | **Fixed & Pass** | Added `mounted` guard to `Timer.periodic` & scroll overflow fix |
| **Cross-User Local Cache Isolation** | `auth_provider.dart`, `cache_manager.dart` | Static audit + `auth_jwt_lifecycle_test.dart` | **Fixed** | Cleared `CacheManager` on logout, delete account, and refresh failure |
| **Multi-Item Async Image Scanning** | `apps/scans/{views,tasks,tests}.py`, `model_router.py`, `scan_provider.dart`, `scan_view.dart` | `apps.scans.tests` (54 tests), `test/scan_polling_test.dart`, `test/scan_ui_navigation_test.dart` | **Fixed & Pass** | Single-pass OCR, 90s Celery/polling budget, bulk updates, controller disposal |
| **AI Provider Failover (OpenAI ↔ Gemini)** | `integrations/ai/{ai_service,openai_client,gemini_client}.py` | `apps.scans.tests` (mocked 401/403/429/503/timeout) | **Pass (Mocked)** | Live OpenAI/Gemini API calls require Render env keys |
| **Kitchen Inventory & Unit Classification** | `apps/groceries/{views,models,unit_classifier,prediction_engine}.py`, `kitchen_provider.dart`, `kitchen_view.dart` | `apps.groceries.tests`, `test/grocery_cart_and_inventory_test.dart`, `test/unit_classification_test.dart`, `test/delete_item_test.dart` | **Fixed & Pass** | Fixed `decimal.InvalidOperation` 500 crash & `stats` total alignment |
| **Barcode Lookup (Pantry + Open Food Facts)** | `apps/groceries/barcode_lookup.py`, `barcode_scanner_view.dart` | `apps.groceries.tests` | **Pass (Fallback)** | Live Open Food Facts lookup requires network access |
| **Zero-Waste AI Recipe Generation & Cooking** | `apps/recipes/{views,models}.py`, `recipe_provider.dart`, `recipes_view.dart` | `apps.recipes.tests` | **Fixed & Pass** | Added 400 validation for `household_size`/`max_prep_time_mins` |
| **Closed-Loop Meal Logging & Deduction** | `apps/meals/{views,models}.py`, `meal_provider.dart`, `meal_log_view.dart`, `meal_confirm_view.dart` | `apps.meals.tests` | **Fixed & Pass** | Removed N+1 query in `create()` & stripped raw exception details from 500 |
| **Smart Replenishment Grocery Lists** | `apps/grocery_lists/{views,models}.py`, `grocery_list_provider.dart`, `grocery_list_view.dart` | `apps.grocery_lists.tests` | **Fixed & Pass** | Added `select_for_update()` lock on `mark_purchased` |
| **FCM Push & Expiry Notifications** | `apps/notifications/{views,tasks,services}.py`, `core/notifications/` | `apps.notifications.tests`, `test/notifications_test.dart` | **Pass (Unit)** | Live FCM delivery requires Firebase credentials |
| **API Error Mapping & TLS Handling** | `lib/core/api/api_error_mapper.dart`, `backend/common/exception_handler.py` | `test/api_error_mapper_test.dart` | **Pass** | Verified TLS handshake, timeout, cancel, 429 mapping |

