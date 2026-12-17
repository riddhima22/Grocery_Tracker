# Changelog (`CHANGELOG.md`)

All notable audit fixes, optimizations, and structural cleanups in **FreshTrack (Grocery Track)**.

---

## [Second Independent Audit Pass] — 2026-12-09
### Fixed & Verified
- **Decimal `NaN`/`Infinity`/Magnitude Guard (`backend/apps/groceries/views.py`):** Added `_parse_finite_decimal()` to reject `NaN`, `Infinity`, `-Infinity`, booleans, and values exceeding `9999999.999` with HTTP 400 across `adjust_quantity`, `consume`, and `waste`.
- **Complete Session & In-Memory State Isolation (`auth_provider.dart`, `api_client.dart`, `kitchen_provider.dart`, `recipe_provider.dart`, `grocery_list_provider.dart`, `offline_sync_service.dart`, `main.dart`):** Added `reset()` to all root user providers, `_sessionEpoch` invalidation for in-flight kitchen fetches, `OfflineSyncService.clearQueue()`, and `AppNavigation.onResetUserProviders` invoked on logout, account deletion, and permanent 401 session expiry.
- **Firebase/Notification Initialization Guard (`lib/core/notifications/notification_service.dart`):** Guarded `FirebaseMessaging.instance` with `Firebase.apps.isNotEmpty` and guarded `cancelAllNotifications()` / `scheduleExpiryAlertsForItems()` with `if (!_initialized) return;`.
- **Android Network Security Config (`android/app/src/main/res/xml/network_security_config.xml`):** Restricted cleartext HTTP traffic to `localhost`, `127.0.0.1`, and `10.0.2.2`, enforcing HTTPS everywhere else.

## [Audit & Stabilization Pass] — 2026-12-09
### Fixed
- **Cross-User Cache Isolation (`lib/features/auth/providers/auth_provider.dart`):** Cleared `CacheManager` (`cached_groceries_list_v1`, `cached_ai_insights_v1`) on `logout()`, `deleteAccount()`, and failed token refresh in `checkAuthStatus()`.
- **Decimal Parsing 500 Crashes (`backend/apps/groceries/views.py`):** Added `decimal.InvalidOperation` to exception handlers in `adjust_quantity`, `consume`, and `waste` so malformed numeric inputs return HTTP 400 instead of HTTP 500.
- **Double-Tap Race Condition (`backend/apps/grocery_lists/views.py`):** Added `select_for_update()` inside `transaction.atomic()` in `GroceryListViewSet.mark_purchased` to prevent duplicate pantry items.
- **Recipe Preference Validation (`backend/apps/recipes/views.py`):** Guarded `int()` casts on `household_size` and `max_prep_time_mins` with HTTP 400 validation errors.
- **Exception Info Leak (`backend/apps/meals/views.py`, `backend/apps/scans/views.py`):** Removed raw `str(e)` details from 500/503 API error responses.
- **Flutter Lifecycle & Disposal (`verify_email_view.dart`, `scan_view.dart`, `quantity_stepper.dart`, `item_detail_panel.dart`):** Added `mounted` guard to `Timer.periodic`, wrapped `VerifyEmailView` in `SingleChildScrollView` to prevent viewport overflow, and disposed dialog `TextEditingController`s post-frame.
- **Test Baseline Restoration (`backend/apps/scans/tests.py`):** Restored `MultiItemScanOptimizationTests` fixtures and added regression tests in `apps/groceries/tests.py` and `apps/recipes/tests.py`.

### Removed
- Deleted 4 empty 2-byte dead Flutter files (`lib/core/widgets/bottom_nav.dart`, `lib/core/widgets/grocery_card.dart`, `lib/core/widgets/loading_overlay.dart`, `lib/data/local/hive_service.dart`).
- Deleted obsolete `backend/integrations/gemini/` directory (`client.py`, `prompts.py`).
- Removed unregistered `privacyPolicy` and `terms` dead route constants from `lib/config/app_routes.dart`.

---

## [0e0470a] — Multi-Item Image Scanning Optimization
- Restricted Google Cloud Vision OCR & object localization to the primary full-scene overview image (`model_router.py`), eliminating 6x sequential OCR latency.
- Increased `AI_REQUEST_TIMEOUT_SECONDS` to `35s`, `CELERY_TASK_SOFT_TIME_LIMIT` to `90s`, `CELERY_TASK_TIME_LIMIT` to `110s`, and Flutter polling budget to `45` attempts (`90s`).
- Replaced per-row `.save()` in `process_scan_session_task` with `ScanCandidate.objects.bulk_update()`.

## [b42ff69 & 89d85aa] — Scan UI & Multi-Item Vision Improvements
- Synchronized `HomeShell` tab state with `TabNotifier` so `ScanView` back arrow returns cleanly to the previous tab.
- Renamed `"AI Detected"` to `"Items Detected"` and added overlapping high-resolution image tiling/cropping with deduplication.

## [dfe6102 & 0e53908] — AI Provider Fallback & Pipeline Profiling
- Added `OPENAI_MODEL` env configuration, fast-fail handling for OpenAI 403/401, and immediate fallback to Gemini with bounded 429/503 retries.

