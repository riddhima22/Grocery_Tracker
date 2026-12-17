# FreshTrack — Security Audit (`SECURITY_AUDIT.md`)

**Date:** December 17, 2026

---

## Security Controls Verified & Hardened

1. **Authentication & JWT Lifecycle:**
   - Access tokens expire in 15 minutes; refresh tokens expire in 7 days with `ROTATE_REFRESH_TOKENS=True` and `BLACKLIST_AFTER_ROTATION=True`.
   - Password reset (`ResetPasswordView`) and account deletion (`MeView.delete`, `DeleteAccountView.delete`) now blacklist all outstanding refresh tokens for the user (`_revoke_user_refresh_tokens`).
   - `UserRegisterSerializer` and `PasswordResetConfirmSerializer` enforce Django's `AUTH_PASSWORD_VALIDATORS` (`validate_password`).
2. **OAuth & Pre-Account Takeover Protection:**
   - `GoogleLoginView` and `AppleLoginView` fail closed when `GOOGLE_CLIENT_ID` / `APPLE_CLIENT_ID` are unset in production (`settings.DEBUG == False`).
   - `GoogleLoginView` enforces `id_info.get('email_verified') is True` and invalidates any unverified password-based pre-account (`user.set_unusable_password()`).
   - `AuthRateThrottle` (`10/minute`) applied to `ForgotPasswordView`, `ResetPasswordView`, `GoogleLoginView`, and `AppleLoginView`.
3. **Cross-Account Data Isolation:**
   - `AuthProvider._clearAllUserLocalState()` and `ApiClient._handlePermanentSessionExpiry()` clear `FlutterSecureStorage` tokens, `LocalStorageService` user cache, `CacheManager` groceries/AI insights, `OfflineSyncService` queue, and all in-memory `MultiProvider` lists (`KitchenProvider`, `RecipeProvider`, `GroceryListProvider`, `MealProvider`, `ScanProvider`).
   - `KitchenProvider` uses `_sessionEpoch` to discard stale in-flight network responses after logout/account switch.
4. **Network & Android Release Hardening:**
   - `android/app/src/main/res/xml/network_security_config.xml` restricts cleartext HTTP to `localhost`, `127.0.0.1`, and `10.0.2.2` (`cleartextTrafficPermitted="false"` globally).
   - `android/app/build.gradle.kts` no longer falls back to debug signing on release builds.
   - `backend/apps/meals/views.py` and `backend/apps/scans/views.py` no longer expose raw `str(e)` exception details in 500/503 JSON responses.
5. **Allergen & Dietary Fail-Closed Guard:**
   - `RecipeViewSet.generate` fails closed with HTTP `400` if all available ingredients match user allergies instead of bypassing allergen exclusions.
