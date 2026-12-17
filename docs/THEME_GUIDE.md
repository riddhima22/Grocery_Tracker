# FreshTrack — Light & Dark Theme Guide (`THEME_GUIDE.md`)

## 1. Architecture
Theme files live in `lib/core/theme/` and are bridged via `lib/config/app_theme.dart`:
- `lib/core/theme/app_colors.dart` (`FreshTrackColors`) — Light & Dark color tokens + context helpers (`FreshTrackColors.background(context)`, `.surface(context)`, `.textPrimary(context)`, etc.).
- `lib/core/theme/app_typography.dart` (`FreshTrackTypography`) — Outfit Google Font scale applied to light and dark text colors.
- `lib/core/theme/app_theme.dart` (`FreshTrackTheme`) — Complete Material 3 `ThemeData.light` and `ThemeData.dark` definitions (AppBar, Inputs, Cards, Buttons, Dialogs, BottomSheets, SnackBars, NavigationBar).
- `lib/core/theme/theme_provider.dart` (`ThemeProvider`) — Persists `ThemeMode.light`, `ThemeMode.dark`, or `ThemeMode.system` in `SharedPreferences` (`app_theme_mode`) and applies changes immediately without restarting or logging out.

## 2. Colour Palettes
| Token | Light Mode | Dark Mode |
| :--- | :---: | :---: |
| **Primary** | `#2E7D32` | `#81C784` |
| **Secondary** | `#81C784` | `#A5D6A7` |
| **Background** | `#F5FBF4` | `#101A14` |
| **Surface** | `#FFFFFF` | `#1B2920` |
| **Elevated Surface** | `#EDF5EE` | `#25352A` |
| **Primary Text** | `#17251B` | `#F1F8F2` |
| **Secondary Text** | `#526358` | `#B3C5B7` |
| **Border** | `#DCE7DE` | `#384B3D` |
| **Error** | `#C62828` | `#FF8A80` |
| **Warning** | `#B45309` | `#FFB74D` |

## 3. Appearance Settings UI
Located in `ProfileView` (`lib/features/profile/views/profile_view.dart`) with three selectable options:
- **Light Mode** (sun icon)
- **Dark Mode** (moon icon)
- **System Default** (device icon)
