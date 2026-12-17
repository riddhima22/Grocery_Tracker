# FreshTrack — Complete Fix Report (`FIX_REPORT.md`)

**Date:** December 17, 2026  
**Scope:** Full-stack Android/Flutter + Django REST/Celery stabilization, security hardening, branding, native splash screen, and Light/Dark Material 3 theme implementation.

---

## Issue Classification Summary

| ID | Issue | Severity | Affected Files | Status |
| :--- | :--- | :---: | :--- | :---: |
| **FIX-01** | Android Gradle / AGP 9.1.1 / Kotlin `kotlinOptions` & `firebase_analytics` build failure | **Critical** | `android/build.gradle.kts`, `android/app/build.gradle.kts`, `android/gradle.properties` | **FIXED AND VERIFIED** |
| **FIX-02** | Silent debug-signing fallback in Android `release` buildType | **High** | `android/app/build.gradle.kts` | **FIXED AND VERIFIED** |
| **FIX-03** | Weak password validation, OAuth fail-open, pre-account takeover, & stale refresh tokens after password reset | **Critical** | `backend/apps/accounts/serializers.py`, `backend/apps/accounts/views.py` | **FIXED AND VERIFIED** |
| **FIX-04** | Account deletion leaving uploaded avatars/scan/meal media & active refresh tokens | **High** | `backend/apps/accounts/views.py` (`_cleanup_user_media`, `_revoke_user_refresh_tokens`) | **FIXED AND VERIFIED** |
| **FIX-05** | Local filesystem `.path` assumptions in Celery scan tasks & meal inference (breaks S3/R2 remote storage) | **High** | `backend/common/storage_utils.py`, `backend/apps/scans/tasks.py`, `backend/apps/meals/views.py` | **FIXED AND VERIFIED** |
| **FIX-06** | Allergen bypass fallback when all pantry items match allergies & missing allergen synonyms | **Critical** | `backend/apps/recipes/views.py`, `backend/apps/grocery_lists/views.py` | **FIXED AND VERIFIED** |
| **FIX-07** | OCR date parser failing on same-line `MFG:`/`EXP:` and 2-digit years (`DD/MM/YY`) | **High** | `backend/integrations/ocr/text_parser.py` | **FIXED AND VERIFIED** |
| **FIX-08** | Cross-account data leakage (`CacheManager`, `OfflineSyncService`, `KitchenProvider`, `RecipeProvider`, `GroceryListProvider`) | **Critical** | `lib/features/auth/providers/auth_provider.dart`, `lib/core/api/api_client.dart`, `lib/main.dart`, `lib/features/*/providers/` | **FIXED AND VERIFIED** |
| **FIX-09** | Decimal `NaN`/`Infinity`/oversized magnitude 500 crashes & `mark_purchased` race condition | **High** | `backend/apps/groceries/views.py`, `backend/apps/grocery_lists/views.py` | **FIXED AND VERIFIED** |
| **FIX-10** | Missing FreshTrack branding assets, launcher icons, and Light/Dark native + Flutter splash screens | **Medium** | `assets/branding/*`, `pubspec.yaml`, `lib/features/auth/views/splash_view.dart`, `login_view.dart`, `AndroidManifest.xml`, `Info.plist` | **FIXED AND VERIFIED** |
| **FIX-11** | Dark-only theme & missing Light/Dark Material 3 theme switcher + `ResetPasswordView` & `LegalView` routes | **Medium** | `lib/core/theme/*`, `lib/config/app_theme.dart`, `app_routes.dart`, `app_pages.dart`, `profile_view.dart`, `reset_password_view.dart`, `legal_view.dart` | **FIXED AND VERIFIED** |
| **FIX-12** | Production deployment secrets (`OPENAI_API_KEY`, `GEMINI_API_KEY`, `GOOGLE_CLIENT_ID`, `KEYSTORE_PATH`) | **High** | Render / CI / `android/key.properties` | **REQUIRES MANUAL CONFIGURATION** |

---

## Detailed Fix Notes

1. **Android Build & Gradle (`FIX-01`, `FIX-02`):**
   - Removed deprecated `kotlinOptions { jvmTarget = ... }` and `android.builtInKotlin=false` / `android.newDsl=false` overrides.
   - Migrated `android/app/build.gradle.kts` to top-level `kotlin { compilerOptions { jvmTarget.set(JvmTarget.JVM_17) } }` and removed `kotlin.jvm.target.validation.mode = IGNORE`.
   - Added targeted `org.jetbrains.kotlin.android` + `JVM_17` alignment for `:firebase_analytics` under AGP 9.1.1 in `android/build.gradle.kts`.
   - Removed silent `signingConfigs.getByName("debug")` fallback from `release` buildType.

2. **Authentication, Security & Media Cleanup (`FIX-03`, `FIX-04`):**
   - Enforced Django `validate_password()` on registration (`UserRegisterSerializer`) and password reset (`PasswordResetConfirmSerializer`).
   - Added `AuthRateThrottle` (`10/minute`) to `ForgotPasswordView`, `ResetPasswordView`, `GoogleLoginView`, and `AppleLoginView`.
   - Enforced fail-closed `GOOGLE_CLIENT_ID` / `APPLE_CLIENT_ID` checks in production, strict `email_verified is True` checks, and `user.set_unusable_password()` on social login to prevent pre-account takeover.
   - Added `_revoke_user_refresh_tokens(user)` on password reset and account deletion, plus `_cleanup_user_media(user)` on account deletion.

3. **Storage, OCR, Allergens & Dietary Safety (`FIX-05`, `FIX-06`, `FIX-07`):**
   - Created `backend/common/storage_utils.py` (`materialize_field_file`) so scan tasks and meal inference stream remote storage files into temp files when `.path` is unavailable.
   - Updated `RecipeViewSet.generate` to expand allergen synonyms (`dairy`, `gluten`, `nuts`, `peanuts`, `egg`, `soy`, `seafood`) and fail closed with HTTP `400` if no allergy-safe ingredients remain.
   - Updated `GroceryListViewSet.generate` essentials fallback to respect `user.diet_type` and `user.allergies`.
   - Updated `OCRDateParser` and `parse_absolute_date` to slice per-label segments on the same line (`MFG: ... EXP: ...`) and parse `DD/MM/YY` dates.
