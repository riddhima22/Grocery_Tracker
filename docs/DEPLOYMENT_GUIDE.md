# FreshTrack — Deployment Guide (`DEPLOYMENT_GUIDE.md`)

## 1. Backend Deployment (Render Web Service + Celery Worker)
Required environment variables on **both** Web Service and Celery Background Worker:
- `DJANGO_SETTINGS_MODULE=config.settings.production`
- `SECRET_KEY=<strong-50+-char-random-secret>`
- `DATABASE_URL=<postgres-ssl-url>`
- `REDIS_URL=<render-redis-url>`
- `AI_PROVIDER_ORDER=openai,gemini`
- `OPENAI_API_KEY=<key>` & `OPENAI_MODEL=gpt-4.1-mini`
- `GEMINI_API_KEY=<key>`
- `GOOGLE_CLIENT_ID=<oauth-web-client-id>` (required in production for Google Sign-In)
- `APPLE_CLIENT_ID=<bundle-id>` (required in production for Apple Sign-In)
- `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` (for verification & password reset emails)

Start commands:
- **Web:** `gunicorn config.wsgi:application --config gunicorn.conf.py`
- **Worker:** `celery -A config worker --loglevel=info --concurrency=1`
- **Beat:** `celery -A config beat --loglevel=info`

## 2. Flutter Android Build
- **Debug APK:** `flutter build apk --debug`
- **Release APK:** Requires `android/key.properties` or `KEYSTORE_PATH`, `KEYSTORE_PASSWORD`, `KEY_ALIAS`, `KEY_PASSWORD` environment variables (release signing no longer falls back to debug keys).
- **Custom Backend URL:**
  ```powershell
  flutter build apk --release --dart-define=API_BASE_URL=https://your-backend.onrender.com/api/v1
  ```
