# FreshTrack (Grocery Track) — Smart Pantry & Grocery Expiry Tracker

FreshTrack (repository: `grocery_track`) is an AI-powered smart kitchen management platform consisting of a **Flutter** mobile application and a **Django REST Framework + Celery + Redis** backend. It tracks pantry inventory, predicts shelf life, scans multi-item grocery photos and barcodes, infers meal ingredients, generates zero-waste recipes, and dispatches expiry push notifications via Firebase Cloud Messaging (FCM).

---

## Key Features

1. **Asynchronous Multi-Item Vision Scanning (`apps.scans` & `features/scan`)**
   - Upload 1–10 grocery or receipt photos (`POST /api/v1/scans/sessions/` → `HTTP 202 Accepted`).
   - Background Celery worker preprocesses images (EXIF auto-orientation, 1280px downscaling, CLAHE dark enhancement, overlapping detail crops for high-res images), runs single-pass Google Cloud Vision OCR/object localization, and invokes multimodal AI (`OpenAI` primary, `Gemini` fallback).
   - Smart unit classification, printed vs. estimated expiry separation, and deduplication across crops.
2. **Closed-Loop Meal Logging & Pantry Deduction (`apps.meals` & `features/meals`)**
   - Log a meal by photo or text; AI infers ingredients and matches them to pantry stock.
   - Row-locked (`select_for_update`), idempotent pantry deduction upon confirmation.
3. **Barcode Product Lookup (`apps.groceries` & `BarcodeScannerView`)**
   - Live barcode scanning via `mobile_scanner`, backed by user pantry history + Open Food Facts API v2.
4. **Smart Expiry Tracking & Shelf-Life Prediction (`apps.groceries` & `features/kitchen`)**
   - Storage-zone-aware (`fridge`, `freezer`, `pantry`, `counter`, `cabinet`, `basket`, `spice`) shelf-life engine.
   - Daily Celery Beat alerts (`send_expiry_alerts_task`) at 3 days and 1 day before expiry via FCM.
5. **AI Zero-Waste Recipe Generator (`apps.recipes` & `features/recipes`)**
   - Prioritizes near-expiry items, respects diet/allergies/fitness goals, and deducts ingredients on "Mark Cooked".
6. **Smart Replenishment Grocery Lists (`apps.grocery_lists` & `features/grocery_list`)**
   - Auto-suggests finished, low-stock, and frequently consumed items; "Mark Purchased" atomically moves items into kitchen inventory.

---

## Project Structure

```text
grocery_track/
├── lib/                          # Flutter Mobile Application (Provider + Dio)
│   ├── config/                   # Theme, colors, spacing, routes (AppRoutes/AppPages)
│   ├── core/                     # ApiClient, TokenRefreshManager, services, shared widgets
│   ├── data/                     # Barrel exports (models/repositories) & CacheManager
│   └── features/                 # Feature-first modules (auth, dashboard, kitchen, scan, recipes, meals, grocery_list, onboarding, profile, home)
├── test/                         # Flutter unit & widget tests (59 tests)
├── backend/                      # Django REST Framework + Celery API
│   ├── apps/                     # accounts, groceries, grocery_lists, meals, notifications, recipes, scans
│   ├── integrations/             # AI facade (openai_client, gemini_client, model_router) & OCR (google_vision_client, text_parser)
│   ├── common/                   # WrappedJSONRenderer, custom_exception_handler, IsOwner permission
│   ├── config/                   # Settings (base, development, production), Celery app, startup checks
│   └── requirements/             # base.txt, development.txt, production.txt
└── docs/                         # Complete technical, API, DB, audit, and viva documentation
```

---

## Environment Variables (Backend)

| Variable | Default / Example | Description |
| :--- | :--- | :--- |
| `DJANGO_SETTINGS_MODULE` | `config.settings.production` | Settings module (`development` locally, `production` on Render) |
| `SECRET_KEY` | *(required in prod)* | Django cryptographic signing key |
| `DATABASE_URL` | `postgres://...` | PostgreSQL connection string (SSL required in production) |
| `REDIS_URL` / `CELERY_BROKER_URL` | `redis://localhost:6379/0` | Redis broker & cache URL |
| `AI_PROVIDER_ORDER` | `openai,gemini` | Comma-separated AI provider priority |
| `OPENAI_API_KEY` | `""` | OpenAI API key (must be set on Web Service & Celery Worker) |
| `OPENAI_MODEL` | `gpt-4.1-mini` | OpenAI multimodal vision model |
| `GEMINI_API_KEY` | `""` | Google Gemini API key |
| `GEMINI_MODEL_NAME` | `gemini-3.5-flash-lite` | Primary Gemini model |
| `AI_REQUEST_TIMEOUT_SECONDS` | `35` | Per-provider AI timeout budget (seconds) |

---

## Quick Start (Local Development)

### Backend (Django + Celery)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements/development.txt
python manage.py migrate
python manage.py runserver 0.0.0.0:8000
```
Run Celery worker (in a separate terminal with Redis running):
```powershell
cd backend
celery -A config worker --loglevel=info
```
Run all backend tests:
```powershell
python backend/manage.py test apps
```

### Frontend (Flutter)
```powershell
flutter pub get
flutter analyze
flutter test
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000/api/v1
```
To build an APK:
```powershell
flutter build apk --release
```

---

## Documentation Index

- [APPLICATION_FLOW.md](docs/APPLICATION_FLOW.md) — End-to-end execution flows for every feature
- [ARCHITECTURE.md](docs/ARCHITECTURE.md) — System architecture, modules, and design patterns
- [ROOT_CAUSE_ANALYSIS.md](docs/ROOT_CAUSE_ANALYSIS.md) — Audited issues, root causes, and implemented fixes
- [FEATURE_TEST_MATRIX.md](docs/FEATURE_TEST_MATRIX.md) — Feature-by-feature verification matrix
- [API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) — REST API endpoints, payloads, and envelopes
- [DATABASE_DOCUMENTATION.md](docs/DATABASE_DOCUMENTATION.md) — Schema, models, and data integrity rules
- [CHANGELOG.md](docs/CHANGELOG.md) — History of audit fixes and optimizations
- [PROJECT_VIVA_GUIDE.md](docs/PROJECT_VIVA_GUIDE.md) — Beginner-friendly explanation & viva Q&A
- [FINAL_AUDIT_REPORT.md](docs/FINAL_AUDIT_REPORT.md) — Final engineering & security assessment
