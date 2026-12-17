# FreshTrack — Branding & Asset Guide (`BRANDING_GUIDE.md`)

## 1. Official Logo & Assets
Generated from the official FreshTrack logo into `assets/branding/`:

| Asset Path | Dimensions | Purpose |
| :--- | :---: | :--- |
| `assets/branding/freshtrack_logo.png` | `1024×1024` | Full-color transparent logo (basket, vegetables, barcode, FreshTrack wordmark) for Auth/Onboarding |
| `assets/branding/app_icon.png` | `1024×1024` | Simplified icon-only crop (basket + vegetables + barcode) on `#F5FBF4` background |
| `assets/branding/adaptive_icon_foreground.png` | `1024×1024` | Transparent icon-only foreground with 20% safe-zone padding for Android Adaptive Icons |
| `assets/branding/splash_logo_light.png` | `1024×1024` | Full logo optimized for Light Mode (`#F5FBF4` background) |
| `assets/branding/splash_logo_dark.png` | `1024×1024` | Full logo with brightened mint wordmark (`#81C784`) for Dark Mode (`#101A14` background) |

## 2. Launcher Icons & Native Splash Configuration (`pubspec.yaml`)
- **App Display Name:** `FreshTrack` (`android:label="FreshTrack"` in `AndroidManifest.xml`, `CFBundleDisplayName` in `ios/Runner/Info.plist`).
- **Launcher Icons:** Generated via `dart run flutter_launcher_icons` (`android: true`, `ios: true`, adaptive background `#F5FBF4`).
- **Native Splash Screen:** Generated via `dart run flutter_native_splash:create` supporting Android, Android 12+ (`values-v31` & `values-night-v31`), iOS, and Web in both Light (`#F5FBF4`) and Dark (`#101A14`) modes.
- **Flutter Startup Screen (`lib/features/auth/views/splash_view.dart`):** Displays the theme-matched FreshTrack logo, tagline `"Track Fresh. Waste Less."`, 6-second initialization timeout safeguard, and single-navigation lock (`_navigated`).
