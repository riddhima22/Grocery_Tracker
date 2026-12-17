import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

class FreshTrackTypography {
  FreshTrackTypography._();

  @visibleForTesting
  static bool useSystemFontInTests = false;

  static TextStyle _ts(double size, FontWeight weight) => useSystemFontInTests
      ? TextStyle(fontSize: size, fontWeight: weight)
      : GoogleFonts.outfit(fontSize: size, fontWeight: weight);

  static TextTheme textTheme({required Color primary, required Color secondary}) {
    final base = useSystemFontInTests
        ? Typography.material2021().englishLike
        : GoogleFonts.outfitTextTheme();
    return base
        .copyWith(
          displayLarge: _ts(32, FontWeight.w800),
          displayMedium: _ts(28, FontWeight.w700),
          displaySmall: _ts(24, FontWeight.w700),
          headlineLarge: _ts(22, FontWeight.w700),
          headlineMedium: _ts(20, FontWeight.w600),
          headlineSmall: _ts(18, FontWeight.w600),
          titleLarge: _ts(16, FontWeight.w600),
          titleMedium: _ts(15, FontWeight.w500),
          titleSmall: _ts(14, FontWeight.w500),
          bodyLarge: _ts(16, FontWeight.w400),
          bodyMedium: _ts(14, FontWeight.w400),
          bodySmall: _ts(12, FontWeight.w400).copyWith(color: secondary),
          labelLarge: _ts(13, FontWeight.w600),
          labelMedium: _ts(12, FontWeight.w500),
          labelSmall: _ts(11, FontWeight.w500).copyWith(color: secondary),
        )
        .apply(bodyColor: primary, displayColor: primary);
  }
}
