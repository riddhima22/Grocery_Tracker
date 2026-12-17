import 'package:flutter/material.dart';
import 'app_colors.dart';
import 'app_typography.dart';

class FreshTrackTheme {
  FreshTrackTheme._();

  static ThemeData get light => _buildTheme(
        brightness: Brightness.light,
        primary: FreshTrackColors.lightPrimary,
        secondary: FreshTrackColors.lightSecondary,
        background: FreshTrackColors.lightBackground,
        surface: FreshTrackColors.lightSurface,
        elevatedSurface: FreshTrackColors.lightElevatedSurface,
        textPrimary: FreshTrackColors.lightTextPrimary,
        textSecondary: FreshTrackColors.lightTextSecondary,
        border: FreshTrackColors.lightBorder,
        error: FreshTrackColors.lightError,
        onPrimary: Colors.white,
      );

  static ThemeData get dark => _buildTheme(
        brightness: Brightness.dark,
        primary: FreshTrackColors.darkPrimary,
        secondary: FreshTrackColors.darkSecondary,
        background: FreshTrackColors.darkBackground,
        surface: FreshTrackColors.darkSurface,
        elevatedSurface: FreshTrackColors.darkElevatedSurface,
        textPrimary: FreshTrackColors.darkTextPrimary,
        textSecondary: FreshTrackColors.darkTextSecondary,
        border: FreshTrackColors.darkBorder,
        error: FreshTrackColors.darkError,
        onPrimary: const Color(0xFF0A140D),
      );

  static ThemeData _buildTheme({
    required Brightness brightness,
    required Color primary,
    required Color secondary,
    required Color background,
    required Color surface,
    required Color elevatedSurface,
    required Color textPrimary,
    required Color textSecondary,
    required Color border,
    required Color error,
    required Color onPrimary,
  }) {
    final colorScheme = ColorScheme(
      brightness: brightness,
      primary: primary,
      onPrimary: onPrimary,
      secondary: secondary,
      onSecondary: onPrimary,
      error: error,
      onError: brightness == Brightness.dark ? const Color(0xFF1A0000) : Colors.white,
      surface: surface,
      onSurface: textPrimary,
      surfaceContainerHighest: elevatedSurface,
      outline: border,
    );

    return ThemeData(
      useMaterial3: true,
      brightness: brightness,
      scaffoldBackgroundColor: background,
      primaryColor: primary,
      colorScheme: colorScheme,
      textTheme: FreshTrackTypography.textTheme(
        primary: textPrimary,
        secondary: textSecondary,
      ),
      appBarTheme: AppBarTheme(
        backgroundColor: background,
        foregroundColor: textPrimary,
        elevation: 0,
        iconTheme: IconThemeData(color: textPrimary),
        titleTextStyle: TextStyle(
          fontFamily: 'Outfit',
          fontSize: 18,
          fontWeight: FontWeight.w600,
          color: textPrimary,
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: surface,
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: BorderSide(color: border),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: BorderSide(color: border),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: BorderSide(color: primary, width: 1.5),
        ),
        errorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: BorderSide(color: error),
        ),
        labelStyle: TextStyle(color: textSecondary, fontFamily: 'Outfit'),
        hintStyle: TextStyle(
          color: textSecondary.withValues(alpha: 0.65),
          fontFamily: 'Outfit',
        ),
      ),
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          backgroundColor: primary,
          foregroundColor: onPrimary,
          minimumSize: const Size(0, 52),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
          textStyle: const TextStyle(
            fontFamily: 'Outfit',
            fontSize: 15,
            fontWeight: FontWeight.w600,
          ),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: textPrimary,
          side: BorderSide(color: border),
          minimumSize: const Size(0, 52),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
          textStyle: const TextStyle(
            fontFamily: 'Outfit',
            fontSize: 14,
            fontWeight: FontWeight.w500,
          ),
        ),
      ),
      dividerTheme: DividerThemeData(color: border, thickness: 0.7),
      cardTheme: CardThemeData(
        color: surface,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: BorderSide(color: border, width: 0.8),
        ),
        elevation: 0,
      ),
      dialogTheme: DialogThemeData(
        backgroundColor: surface,
        titleTextStyle: TextStyle(
          fontFamily: 'Outfit',
          fontSize: 18,
          fontWeight: FontWeight.w600,
          color: textPrimary,
        ),
        contentTextStyle: TextStyle(
          fontFamily: 'Outfit',
          fontSize: 14,
          color: textSecondary,
        ),
      ),
      bottomSheetTheme: BottomSheetThemeData(
        backgroundColor: surface,
        modalBackgroundColor: surface,
        shape: const RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
        ),
      ),
      snackBarTheme: SnackBarThemeData(
        backgroundColor: elevatedSurface,
        contentTextStyle: TextStyle(
          color: textPrimary,
          fontFamily: 'Outfit',
          fontSize: 13,
        ),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: surface,
        indicatorColor: primary.withValues(alpha: 0.16),
      ),
    );
  }
}
