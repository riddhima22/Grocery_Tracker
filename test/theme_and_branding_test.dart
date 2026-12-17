import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:grocery_track/config/app_routes.dart';
import 'package:grocery_track/core/theme/app_colors.dart';
import 'package:grocery_track/core/theme/app_theme.dart';
import 'package:grocery_track/core/theme/app_typography.dart';
import 'package:grocery_track/core/theme/theme_provider.dart';
import 'package:grocery_track/features/auth/providers/auth_provider.dart';
import 'package:grocery_track/features/auth/views/splash_view.dart';
import 'package:grocery_track/features/onboarding/providers/onboarding_provider.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  FreshTrackTypography.useSystemFontInTests = true;

  group('FreshTrack Theme & Persistence Tests', () {
    setUp(() {
      SharedPreferences.setMockInitialValues({});
    });

    test('ThemeProvider defaults to system and persists light/dark/system', () async {
      final provider = ThemeProvider();
      await provider.loadThemeMode();
      expect(provider.isLoaded, isTrue);
      expect(provider.themeMode, ThemeMode.system);

      await provider.setThemeMode(ThemeMode.light);
      expect(provider.themeMode, ThemeMode.light);

      // Re-create provider to verify persistence across restarts
      final reloaded = ThemeProvider();
      await reloaded.loadThemeMode();
      expect(reloaded.themeMode, ThemeMode.light);

      await reloaded.setThemeMode(ThemeMode.dark);
      final reloadedDark = ThemeProvider();
      await reloadedDark.loadThemeMode();
      expect(reloadedDark.themeMode, ThemeMode.dark);
    });

    test('FreshTrackTheme light and dark palettes match specification', () {
      final light = FreshTrackTheme.light;
      final dark = FreshTrackTheme.dark;

      expect(light.brightness, Brightness.light);
      expect(light.scaffoldBackgroundColor, FreshTrackColors.lightBackground);
      expect(light.colorScheme.primary, FreshTrackColors.lightPrimary);
      expect(light.colorScheme.surface, FreshTrackColors.lightSurface);
      expect(light.colorScheme.error, FreshTrackColors.lightError);

      expect(dark.brightness, Brightness.dark);
      expect(dark.scaffoldBackgroundColor, FreshTrackColors.darkBackground);
      expect(dark.colorScheme.primary, FreshTrackColors.darkPrimary);
      expect(dark.colorScheme.surface, FreshTrackColors.darkSurface);
      expect(dark.colorScheme.error, FreshTrackColors.darkError);
    });

    testWidgets('SplashView renders FreshTrack basket logo and tagline in light & dark mode', (tester) async {
      for (final mode in [ThemeMode.light, ThemeMode.dark]) {
        await tester.pumpWidget(
          MultiProvider(
            providers: [
              ChangeNotifierProvider(create: (_) => ThemeProvider()),
              ChangeNotifierProvider(create: (_) => AuthProvider()),
              ChangeNotifierProvider(create: (_) => OnboardingProvider()),
            ],
            child: MaterialApp(
              theme: FreshTrackTheme.light,
              darkTheme: FreshTrackTheme.dark,
              themeMode: mode,
              routes: {
                AppRoutes.onboarding: (_) => const SizedBox.shrink(),
                AppRoutes.login: (_) => const SizedBox.shrink(),
                AppRoutes.home: (_) => const SizedBox.shrink(),
                AppRoutes.verifyEmail: (_) => const SizedBox.shrink(),
              },
              home: const SplashView(),
            ),
          ),
        );
        expect(find.byType(Image), findsOneWidget);
        expect(find.text('Track Fresh. Waste Less.'), findsOneWidget);
        await tester.pump(const Duration(seconds: 7));
      }
    });
  });
}
