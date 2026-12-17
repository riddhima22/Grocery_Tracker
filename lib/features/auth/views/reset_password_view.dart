import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../providers/auth_provider.dart';
import '../../../core/theme/app_colors.dart';
import '../../../config/app_spacing.dart';
import '../../../config/app_constraints.dart';
import '../../../config/app_text_styles.dart';
import '../../../config/app_routes.dart';
import '../../../core/widgets/app_scaffold.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_text_field.dart';
import '../../../core/widgets/app_error_banner.dart';

class ResetPasswordView extends StatefulWidget {
  final String? initialToken;
  const ResetPasswordView({super.key, this.initialToken});

  @override
  State<ResetPasswordView> createState() => _ResetPasswordViewState();
}

class _ResetPasswordViewState extends State<ResetPasswordView> {
  final _formKey = GlobalKey<FormState>();
  late final TextEditingController _tokenController;
  final _passwordController = TextEditingController();
  final _confirmController = TextEditingController();

  @override
  void initState() {
    super.initState();
    _tokenController = TextEditingController(text: widget.initialToken ?? '');
  }

  @override
  void dispose() {
    _tokenController.dispose();
    _passwordController.dispose();
    _confirmController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    final auth = context.read<AuthProvider>();
    final success = await auth.resetPassword(
      token: _tokenController.text.trim(),
      newPassword: _passwordController.text,
    );
    if (success && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Password reset successfully. Please sign in.'),
        ),
      );
      Navigator.pushNamedAndRemoveUntil(
        context,
        AppRoutes.login,
        (route) => false,
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();
    return AppScaffold(
      isLoading: auth.isLoading,
      appBar: AppBar(title: const Text('Set New Password')),
      body: Center(
        child: SingleChildScrollView(
          padding: EdgeInsets.symmetric(
            horizontal: AppSpacing.pageHorizontal(context),
            vertical: AppSpacing.pageVertical(context),
          ),
          child: Container(
            constraints: BoxConstraints(maxWidth: AppConstraints.formMaxWidth),
            child: Form(
              key: _formKey,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Create New Password',
                    style: AppTextStyles.displayMedium(context),
                  ),
                  AppGap.xs(context),
                  Text(
                    'Enter the reset token from your email and choose a strong new password.',
                    style: AppTextStyles.bodyMedium(context).copyWith(
                      color: FreshTrackColors.textSecondary(context),
                    ),
                  ),
                  AppGap.lg(context),
                  AppErrorBanner(
                    errorMessage: auth.errorMessage,
                    onClose: auth.clearErrors,
                  ),
                  AppTextField(
                    controller: _tokenController,
                    label: 'Reset Token',
                    hint: 'Paste token from email',
                    validator: (v) =>
                        (v == null || v.trim().isEmpty) ? 'Token is required' : null,
                  ),
                  AppGap.md(context),
                  AppTextField(
                    controller: _passwordController,
                    label: 'New Password',
                    isPassword: true,
                    validator: (v) => (v == null || v.length < 8)
                        ? 'Password must be at least 8 characters'
                        : null,
                  ),
                  AppGap.md(context),
                  AppTextField(
                    controller: _confirmController,
                    label: 'Confirm Password',
                    isPassword: true,
                    validator: (v) => v != _passwordController.text
                        ? 'Passwords do not match'
                        : null,
                  ),
                  AppGap.lg(context),
                  AppButton(text: 'Reset Password', onPressed: _submit),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
