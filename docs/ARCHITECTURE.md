# System Architecture (`ARCHITECTURE.md`)

## 1. High-Level Architecture

FreshTrack follows a **decoupled client-server architecture** with an **asynchronous background worker tier** for compute- and network-heavy AI vision workloads.

```mermaid
graph LR
    subgraph Client ["Flutter Mobile App (Android / iOS / Web)"]
        UI[Feature Views & Widgets]
        Prov[Provider / ChangeNotifier]
        Repo[Repositories]
        Net[ApiClient / Dio + TokenRefreshManager]
        Cache[CacheManager & SecureStorage]
        UI --> Prov --> Repo --> Net
        Prov --> Cache
    end

    subgraph Backend ["Django REST Backend (Render Web Service)"]
        DRF[DRF ViewSets & Serializers]
        Auth[SimpleJWT + Accounts]
        AI_Facade[AIService / ModelRouter]
        DB[(PostgreSQL)]
        DRF --> Auth
        DRF --> AI_Facade
        DRF --> DB
    end

    subgraph Async ["Background Processing (Render Worker)"]
        Redis[(Redis Broker & Cache)]
        Celery[Celery Worker & Beat]
        OCR[Google Cloud Vision OCR]
        LLM[OpenAI Primary / Gemini Fallback]
        Redis --> Celery
        Celery --> OCR
        Celery --> LLM
        Celery --> DB
    end

    Net -->|HTTPS JSON / Multipart| DRF
    DRF -->|task.delay| Redis
```

---

## 2. Frontend Architecture (`lib/`)

The Flutter app uses a **Feature-First Layered Architecture**:

| Layer | Directory | Responsibility |
| :--- | :--- | :--- |
| **Configuration** | `lib/config/` | Design tokens (`app_colors.dart`, `app_spacing.dart`, `app_text_styles.dart`), theme (`app_theme.dart`), route names (`app_routes.dart`), route table (`app_pages.dart`), global `navigatorKey` (`app_navigation.dart`), and icon mappers. |
| **Core** | `lib/core/` | Singleton `ApiClient` (Dio), `TokenRefreshManager` (mutex-protected JWT rotation), `ApiErrorMapper`, `SecureStorageService`, `LocalStorageService`, `OfflineSyncService`, `NotificationService`, `UnitClassificationService`, `AISearchService`, and reusable `core/widgets/`. |
| **Data** | `lib/data/` | `CacheManager` (SharedPreferences-backed stale-while-revalidate cache for groceries & AI insights) and barrel exports in `models/` and `repositories/` pointing to feature modules. |
| **Features** | `lib/features/<feature>/` | Self-contained modules (`auth`, `dashboard`, `grocery_list`, `home`, `kitchen`, `meals`, `onboarding`, `profile`, `recipes`, `scan`), each split into `model/`, `repository/`, `providers/`, `views/`, and `widgets/`. |

### Design Patterns Used (Frontend)
- **Provider (Observer Pattern)**: `ChangeNotifier` providers isolate business state from UI widgets.
- **Repository Pattern**: Abstracts Dio HTTP calls and JSON deserialization from state providers.
- **Singleton + Interceptor Chain**: `ApiClient` centralizes auth headers, correlation IDs, 401 refresh retries, and error mapping.
- **Completer Mutex**: `TokenRefreshManager` deduplicates concurrent 401 token refreshes into a single network call.
- **Stale-While-Revalidate Cache**: `KitchenProvider` renders cached items immediately (`0ms`) and refreshes in the background if stale (`> 3 mins`).

---

## 3. Backend Architecture (`backend/`)

The Django backend is organized into modular domain apps under `backend/apps/` and shared infrastructure under `backend/common/` and `backend/integrations/`:

| Module | Responsibility |
| :--- | :--- |
| `config/` | Split settings (`base.py`, `development.py`, `production.py`), `urls.py`, `celery.py`, `checks.py` (custom Django deploy/compatibility checks `freshtrack.E001–E003`, `freshtrack.W001–W003`). |
| `common/` | `WrappedJSONRenderer` (consistent `{success, data, message}` envelope), `custom_exception_handler` (maps Django `ValidationError`/`IntegrityError`/`ObjectDoesNotExist` to clean JSON 400/404/409/500 responses with correlation IDs), `IsOwner` permission. |
| `apps.accounts` | Custom email-based `User` model, `SimpleJWT` login/refresh/logout, password reset tokens, email verification tokens, Google & Apple cryptographic token verification. |
| `apps.groceries` | `GroceryItem` & `GroceryActivity` ledger, row-locked `consume`/`waste`/`adjust-quantity`, `ShelfLifePredictionEngine`, `classify_product_unit`, `lookup_open_food_facts`. |
| `apps.scans` | `ScanSession`, `ScanImage`, `ScanCandidate`, Celery task `process_scan_session_task`, and atomic `confirm` endpoint. |
| `apps.recipes` | `Recipe` & `CookEvent` models, allergy filtering, expiring-first generation, idempotent `mark-cooked`. |
| `apps.meals` | `MealLog` & `MealIngredientCandidate`, image/text ingredient inference, row-locked `confirm-deduction`. |
| `apps.grocery_lists` | `GroceryList` & `GroceryListItem`, signal-based smart replenishment generation, atomic `mark-purchased`. |
| `apps.notifications` | `DeviceToken` registry, notification preferences, daily Celery Beat `send_expiry_alerts_task` via `firebase-admin`. |
| `integrations.ai` | `AIService` multi-provider facade (`AI_PROVIDER_ORDER = ['openai', 'gemini']`), `OpenAIClient`, `GeminiClient`, `ModelRouter` (QC, tiling, OCR, deduplication, date alignment). |
| `integrations.ocr` | `GoogleVisionClient` (text & object localization) and `OCRDateParser` (regex + relative date math). |

