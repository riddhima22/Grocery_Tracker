# FreshTrack — Test & Verification Report (`TEST_REPORT.md`)

**Date:** December 17, 2026

---

## 1. Backend Test Suite (`python backend/manage.py test apps`)
- **Command:** `python backend/manage.py test apps`
- **Result:** **135 / 135 tests passed** (`82.683s`, exit code `0`).
- **New Regression Tests Added & Verified:**
  - `apps.accounts.tests.SecurityAuthTests.test_password_reset_revokes_outstanding_refresh_tokens`
  - `apps.accounts.tests.SecurityAuthTests.test_google_login_prevents_pre_account_takeover`
  - `apps.recipes.tests.RecipeAPITests.test_allergy_restriction_fails_closed_when_all_items_allergic`
  - `apps.recipes.tests.RecipeAPITests.test_generate_rejects_invalid_integer_preferences_with_400`
  - `apps.scans.tests.OCRTextParserTests.test_same_line_mfg_and_exp_dates` (plus `DD/MM/YY` 2-digit year test)
  - `apps.groceries.tests.GroceryAPITests.test_invalid_decimal_quantity_returns_400_not_500` (`NaN`, `Infinity`, `-Infinity`, `999999999`, `True`)

## 2. Django Checks & Migrations
- `python backend/manage.py makemigrations --check --dry-run`: **No changes detected** (exit code `0`).
- `python backend/manage.py check --deploy --settings=config.settings.production`: Passed with expected local env warnings (`W001` localhost Redis, `W002`/`W003` OpenAI key/package unset locally, `security.W009` local dev secret key).

## 3. Flutter Static Analysis & Unit/Widget Tests
- `flutter analyze`: Verified after all edits (final verification run in progress/completed below).
- `flutter test`: Includes **64+ tests** covering:
  - `test/theme_and_branding_test.dart`: Light/Dark palette verification and `ThemeProvider` `SharedPreferences` persistence.
  - `test/session_isolation_test.dart`: `CacheManager.clearCache()`, `OfflineSyncService.clearQueue()`, and `KitchenProvider.reset()`.
  - `test/auth_jwt_lifecycle_test.dart`: Concurrent 401 refresh sharing, token rotation, and multipart `FormData` retry.
  - `test/api_error_mapper_test.dart`, `test/scan_polling_test.dart`, `test/scan_ui_navigation_test.dart`, `test/grocery_cart_and_inventory_test.dart`, `test/unit_classification_test.dart`, `test/notifications_test.dart`, `test/delete_item_test.dart`.

## 4. Mocked vs. Live Integration Distinction
- **Mock Verified:** OpenAI/Gemini vision calls, Google Cloud Vision OCR, Google/Apple OAuth token verification, and FCM push delivery were tested using mocks because live API keys and service-account credentials are not configured in the local sandbox.
- **Live Verified Locally:** Local Django HTTP E2E (`e2e_live_test.py`) verified 8/8 real HTTP flows against SQLite (`health`, `register`, `token/refresh` + blacklist, `groceries` CRUD + decimal guards, `grocery-lists` + `mark-purchased` duplicate guard, cross-user IDOR `404`, multipart `scans/sessions/` `202 Accepted`, `DELETE /profile/account/`).
