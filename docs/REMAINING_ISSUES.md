# FreshTrack — Remaining Issues & Manual Configuration (`REMAINING_ISSUES.md`)

## Items Requiring Manual Configuration
1. **Android Release Keystore (`REQUIRES MANUAL CONFIGURATION`):**
   - `android/app/build.gradle.kts` no longer falls back to debug signing for `release` builds. Before running `flutter build apk --release`, provide `android/key.properties` or set `KEYSTORE_PATH`, `KEYSTORE_PASSWORD`, `KEY_ALIAS`, and `KEY_PASSWORD`.
2. **Backend Production Credentials (`REQUIRES MANUAL CONFIGURATION`):**
   - `OPENAI_API_KEY`, `GEMINI_API_KEY`, `GOOGLE_APPLICATION_CREDENTIALS`, `GOOGLE_CLIENT_ID`, `APPLE_CLIENT_ID`, `REDIS_URL`, and SMTP email credentials must be configured in Render / `.env`.
3. **Incremental Light-Mode Polish on Legacy Feature Widgets (`LOW`):**
   - `FreshTrackTheme.light`, `FreshTrackTheme.dark`, `ThemeProvider`, `ProfileView` Appearance settings, `SplashView`, `LoginView`, `ResetPasswordView`, and `LegalView` are fully theme-aware. Some older feature screens still reference `AppColors.*` constants from `lib/config/app_colors.dart` directly and can be progressively migrated to `FreshTrackColors.*(context)` / `Theme.of(context).colorScheme`.
4. **Live Physical Device Smoke Run:**
   - Connected Android device `eb3bce3b` was detected via `adb devices`; live `flutter run` verification is ready once the debug APK build completes.
