import 'package:flutter/material.dart';

/// Centralized Light & Dark color tokens for FreshTrack.
class FreshTrackColors {
  FreshTrackColors._();

  // Light Mode Palette
  static const Color lightPrimary = Color(0xFF2E7D32);
  static const Color lightSecondary = Color(0xFF81C784);
  static const Color lightBackground = Color(0xFFF5FBF4);
  static const Color lightSurface = Color(0xFFFFFFFF);
  static const Color lightElevatedSurface = Color(0xFFEDF5EE);
  static const Color lightTextPrimary = Color(0xFF17251B);
  static const Color lightTextSecondary = Color(0xFF526358);
  static const Color lightBorder = Color(0xFFDCE7DE);
  static const Color lightError = Color(0xFFC62828);
  static const Color lightWarning = Color(0xFFB45309);

  // Dark Mode Palette
  static const Color darkPrimary = Color(0xFF81C784);
  static const Color darkSecondary = Color(0xFFA5D6A7);
  static const Color darkBackground = Color(0xFF101A14);
  static const Color darkSurface = Color(0xFF1B2920);
  static const Color darkElevatedSurface = Color(0xFF25352A);
  static const Color darkTextPrimary = Color(0xFFF1F8F2);
  static const Color darkTextSecondary = Color(0xFFB3C5B7);
  static const Color darkBorder = Color(0xFF384B3D);
  static const Color darkError = Color(0xFFFF8A80);
  static const Color darkWarning = Color(0xFFFFB74D);

  static bool isDark(BuildContext context) =>
      Theme.of(context).brightness == Brightness.dark;

  static Color primary(BuildContext context) =>
      isDark(context) ? darkPrimary : lightPrimary;
  static Color background(BuildContext context) =>
      isDark(context) ? darkBackground : lightBackground;
  static Color surface(BuildContext context) =>
      isDark(context) ? darkSurface : lightSurface;
  static Color elevatedSurface(BuildContext context) =>
      isDark(context) ? darkElevatedSurface : lightElevatedSurface;
  static Color textPrimary(BuildContext context) =>
      isDark(context) ? darkTextPrimary : lightTextPrimary;
  static Color textSecondary(BuildContext context) =>
      isDark(context) ? darkTextSecondary : lightTextSecondary;
  static Color border(BuildContext context) =>
      isDark(context) ? darkBorder : lightBorder;
  static Color error(BuildContext context) =>
      isDark(context) ? darkError : lightError;
  static Color warning(BuildContext context) =>
      isDark(context) ? darkWarning : lightWarning;
}
