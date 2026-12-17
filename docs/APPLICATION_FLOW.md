# Application Flow Guide (`APPLICATION_FLOW.md`)

This document explains how **FreshTrack (Grocery Track)** works from start to finish in plain, beginner-friendly language, referencing the exact files, classes, and functions in the codebase.

---

## 1. Application Startup & Initialization Flow

```mermaid
flowchart TD
    A[main.dart: main] --> B[OfflineSyncService.initialize]
    A --> C[ApiClient.warmUp - non-blocking GET /health/]
    A --> D[Firebase.initializeApp & NotificationService.initialize]
    A --> E[MultiProvider -> MyApp -> SplashView]
    E --> F[AuthProvider.checkAuthStatus]
    F -->|No valid token| G[LoginView or OnboardingView]
    F -->|Cached user + token| H[HomeShell - 5 tabs]
    F -->|Unverified email| I[VerifyEmailView]
```

1. **`lib/main.dart` (`main()`)**:
   - Calls `WidgetsFlutterBinding.ensureInitialized()`.
   - Starts `OfflineSyncService().initialize()` to listen for network connectivity changes.
   - Calls `ApiClient().warmUp()` (fires a background `GET /api/v1/health/` to wake up Render's free-tier container before the user logs in).
   - Initializes Firebase (`DefaultFirebaseOptions.currentPlatform`), Crashlytics, and `NotificationService().initialize()`.
   - Registers 7 `ChangeNotifier` providers (`AuthProvider`, `OnboardingProvider`, `KitchenProvider`, `ScanProvider`, `RecipeProvider`, `GroceryListProvider`, `MealProvider`) in `MultiProvider`.
2. **`lib/features/auth/views/splash_view.dart`**:
   - Calls `AuthProvider.checkAuthStatus()` (`lib/features/auth/providers/auth_provider.dart`).
   - Checks `SecureStorageService` for stored JWT tokens. If present, loads cached `UserModel` via `LocalStorageService` and refreshes profile in the background (`_syncProfileInBackground()`).

---

## 2. Authentication & Automatic JWT Refresh Flow

**Execution Path:**
`LoginView` → `AuthProvider.login()` → `AuthRepository.login()` → `ApiClient.post('/auth/login/')` → Django `LoginView` (`backend/apps/accounts/views.py`) → `SimpleJWT` tokens → `SecureStorageService` (access & refresh tokens) + `LocalStorageService` (user JSON).

**When an Access Token Expires (15 min lifetime):**
1. Any API call (e.g., `POST /api/v1/scans/sessions/`) returns **HTTP 401**.
2. `ApiClient._authInterceptor()` (`lib/core/api/api_client.dart`) intercepts the 401.
3. It delegates to `TokenRefreshManager.refreshAccessToken()` (`lib/core/api/token_refresh_manager.dart`).
4. Concurrent 401 requests share **one single `Completer` future** so only **1** `POST /api/v1/auth/token/refresh/` request is sent.
5. Django rotates the refresh token (`ROTATE_REFRESH_TOKENS = True`, `BLACKLIST_AFTER_ROTATION = True`).
6. Flutter saves both the new access token and rotated refresh token atomically, then retries the original request once (rebuilding `FormData` boundaries if it was a multipart image upload).
7. If refresh returns 401/403, `TokenRefreshManager` clears tokens, clears `LocalStorageService` & `CacheManager`, and redirects to `LoginView`.

---

## 3. Multi-Item Grocery Image Scanning Flow (Async 202 + Celery)

```mermaid
sequenceDiagram
    participant UI as ScanView (Flutter)
    participant SP as ScanProvider
    participant API as Django ScanSessionViewSet
    participant Redis as Redis Broker
    participant Worker as Celery process_scan_session_task
    participant AI as ModelRouter (OCR + OpenAI/Gemini)
    participant DB as PostgreSQL

    UI->>SP: startAnalysis()
    SP->>API: POST /api/v1/scans/sessions/ (multipart images)
    API->>DB: Create ScanSession (pending) + ScanImages
    API->>Redis: Enqueue process_scan_session_task.delay()
    API-->>SP: HTTP 202 Accepted {id, status: "processing"}
    SP->>SP: Start 2s polling timer (max 45 attempts / 90s)
    Redis->>Worker: Deliver task
    Worker->>AI: QC -> EXIF/Downscale/Crops -> Single-Pass OCR -> Vision AI -> Dedup
    AI-->>Worker: Normalized items (23 fields)
    Worker->>DB: bulk_create / bulk_update ScanCandidates + mark completed
    SP->>API: GET /api/v1/scans/sessions/{id}/
    API-->>SP: status = "completed"
    SP->>API: GET /api/v1/scans/sessions/{id}/candidates/
    API-->>SP: Candidate list
    SP-->>UI: ScanUIState.review ("Items Detected")
    UI->>SP: confirmScan() -> POST /api/v1/scans/sessions/{id}/confirm/
    API->>DB: Atomic insert into GroceryItem + GroceryActivity
```

1. **Image Capture & Upload**: `ScanView` (`lib/features/scan/views/scan_view.dart`) picks images via `ImagePickerService` and calls `ScanProvider.startAnalysis()` (`lib/features/scan/providers/scan_provider.dart`).
2. **Fast Acknowledgement**: Django `ScanSessionViewSet.create()` (`backend/apps/scans/views.py`) validates format/size/MD5 duplicates, saves `ScanSession` & `ScanImage`, dispatches `process_scan_session_task.delay()`, and returns `HTTP 202 Accepted`.
3. **AI Pipeline (`backend/integrations/ai/model_router.py`)**:
   - `run_image_quality_checks()`: checks corruption, dimensions, darkness, and Laplacian blur.
   - `_prepare_image_and_crops_for_ai()`: EXIF auto-orient, 1280px downscale, CLAHE dark boost, and 2 overlapping crops for $\ge 1600\text{px}$ / $\ge 1.8\text{MP}$ images.
   - Single-pass Google Cloud Vision OCR & object localization on the primary overview image only.
   - `AIService.analyze_grocery_images()` calls OpenAI (`gpt-4.1-mini` / configured `OPENAI_MODEL`) first, falling back immediately to Gemini on 403/timeout/transient errors.
   - `deduplicate_items()` & `align_item_dates()` merge crop duplicates and enforce printed vs. estimated expiry semantics.
4. **Polling & Confirmation**: `ScanProvider` polls every 2s (up to 90s), loads candidates, lets the user edit/toggle items in `ScanView`, and calls `POST /api/v1/scans/sessions/{id}/confirm/` to move them into `GroceryItem` and inject them into `KitchenProvider`.

---

## 4. Kitchen Inventory & Expiry Management Flow

**Execution Path:**
`KitchenView` (`lib/features/kitchen/views/kitchen_view.dart`) → `KitchenProvider.fetchKitchenItems()` → `CacheManager.getCachedGroceries()` (instant hydration) → `GroceryRepository.getGroceries()` → `GET /api/v1/groceries/` → `GroceryItemViewSet` (`backend/apps/groceries/views.py`).

- **Actions**: Users can tap an item to open `ItemDetailPanel` / `KitchenItemDetailView` and call:
  - `POST /api/v1/groceries/{id}/consume/` (atomic row-locked `select_for_update()` deduction; auto-adds to `GroceryList` if quantity reaches 0).
  - `POST /api/v1/groceries/{id}/waste/` (logs `WASTED` activity and auto-adds to `GroceryList` if depleted).
  - `POST /api/v1/groceries/{id}/adjust-quantity/` (delta adjustment, prevents negative stock).
  - `DELETE /api/v1/groceries/{id}/` (deletes item and logs `ITEM_DELETED`).

---

## 5. Barcode Scanning & Manual Add Flow

`BarcodeScannerView` (`lib/features/scan/views/barcode_scanner_view.dart`) uses `MobileScannerController`. On barcode detection, it pauses the camera and calls `GroceryRepository.lookupBarcode(code)` → `GET /api/v1/groceries/barcode-lookup/?barcode=<code>`. Django checks user pantry history first, then queries Open Food Facts API v2 (`backend/apps/groceries/barcode_lookup.py`), and navigates to `ManualAddView` pre-filled with product metadata.

---

## 6. AI Recipes & Meal Logging Flows

- **Recipes (`RecipesView` → `RecipeProvider` → `RecipeViewSet`)**: `POST /api/v1/recipes/generate/` filters active non-expired items, excludes user allergies, prioritizes items expiring within 7 days, calls `AIService.generate_recipes()`, and persists `Recipe` rows. Tapping **Mark Cooked** (`POST /api/v1/recipes/{id}/mark-cooked/`) uses `CookEvent` idempotency keys and `deduct_pantry_items_bulk()`.
- **Meals (`MealLogView` → `MealProvider` → `MealLogViewSet`)**: `POST /api/v1/meals/` sends a meal photo/description; `AIService.infer_meal_ingredients()` maps detected ingredients to pantry items (`MealIngredientCandidate`). In `MealConfirmView`, confirming calls `POST /api/v1/meals/{id}/confirm-deduction/` for atomic deduction.

---

## 7. Smart Grocery List & Notifications Flow

- **Grocery Lists (`GroceryListView` → `GroceryListProvider` → `GroceryListViewSet`)**: `POST /api/v1/grocery-lists/generate/` aggregates finished items, low-stock items ($\le 1$), and frequent `GroceryActivity` items. `POST .../mark-purchased/` atomically marks the item purchased (with `select_for_update()`) and creates a `GroceryItem` in `pantry`.
- **Notifications (`NotificationService` & `backend/apps/notifications`)**: App registers FCM tokens via `POST /api/v1/notifications/device-token/`. Celery Beat runs `send_expiry_alerts_task` daily at 08:00 AM to send FCM alerts for items expiring in 3 days or 1 day.

