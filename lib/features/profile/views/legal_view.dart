import 'package:flutter/material.dart';
import '../../../core/theme/app_colors.dart';
import '../../../config/app_spacing.dart';
import '../../../config/app_text_styles.dart';
import '../../../core/widgets/app_scaffold.dart';

class LegalView extends StatelessWidget {
  final String title;
  final bool isPrivacyPolicy;

  const LegalView({
    super.key,
    required this.title,
    required this.isPrivacyPolicy,
  });

  @override
  Widget build(BuildContext context) {
    final sections = isPrivacyPolicy
        ? const [
            (
              'Data We Collect',
              'FreshTrack stores your account email, display name, dietary preferences, pantry inventory, grocery lists, and uploaded scan images solely to provide kitchen tracking and expiry alerts.'
            ),
            (
              'AI & OCR Processing',
              'Uploaded grocery and meal images are processed securely on the backend via configured OCR and AI vision providers. API keys remain strictly server-side.'
            ),
            (
              'Security & Deletion',
              'Authentication uses short-lived JWT access tokens and rotated refresh tokens stored in encrypted device storage. You may permanently delete your account and associated media at any time from Profile.'
            ),
          ]
        : const [
            (
              'Acceptable Use',
              'FreshTrack provides AI-assisted expiry estimates and recipe suggestions for convenience. Always inspect food visually and verify printed packaging dates before consumption.'
            ),
            (
              'Allergen Disclaimer',
              'Allergen filtering is a safety aid based on your profile and product labels. When ingredient information is incomplete or uncertain, verify packaging directly.'
            ),
            (
              'Account Responsibility',
              'You are responsible for maintaining the confidentiality of your account credentials and device security.'
            ),
          ];

    return AppScaffold(
      appBar: AppBar(title: Text(title)),
      body: ListView.separated(
        padding: EdgeInsets.all(AppSpacing.md(context)),
        itemCount: sections.length,
        separatorBuilder: (_, __) => AppGap.md(context),
        itemBuilder: (context, index) {
          final (heading, body) = sections[index];
          return Card(
            child: Padding(
              padding: EdgeInsets.all(AppSpacing.md(context)),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(heading, style: AppTextStyles.headingMedium(context)),
                  AppGap.xs(context),
                  Text(
                    body,
                    style: AppTextStyles.bodyMedium(context).copyWith(
                      color: FreshTrackColors.textSecondary(context),
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}
