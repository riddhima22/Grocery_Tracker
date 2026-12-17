import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../providers/auth_provider.dart';
import '../../onboarding/providers/onboarding_provider.dart';
import '../../../core/theme/app_colors.dart';
import '../../../config/app_colors.dart';
import '../../../config/app_spacing.dart';
import '../../../config/app_text_styles.dart';
import '../../../config/app_routes.dart';
import '../../../config/app_pages.dart';
import '../../../core/extensions/responsive_context_extension.dart';

class SplashView extends StatefulWidget {
  const SplashView({super.key});

  @override
  State<SplashView> createState() => _SplashViewState();
}

class _SplashViewState extends State<SplashView> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      _initAndNavigate();
    });
  }

  bool _navigated = false;

  Future<void> _initAndNavigate() async {
    if (_navigated) return;
    final auth = context.read<AuthProvider>();
    final onboarding = context.read<OnboardingProvider>();

    try {
      await Future.wait([
        auth.checkAuthStatus(),
        onboarding.checkOnboardingStatus(),
      ]).timeout(const Duration(seconds: 6));
    } catch (_) {
      // Never freeze splash screen if initialization times out or fails
    }

    if (!mounted || _navigated) return;
    _navigated = true;

    String targetRoute;
    if (!onboarding.onboardingComplete) {
      targetRoute = AppRoutes.onboarding;
    } else if (auth.isAuthenticated) {
      if (auth.state == AuthState.unverified) {
        targetRoute = AppRoutes.verifyEmail;
      } else {
        targetRoute = AppRoutes.home;
      }
    } else {
      targetRoute = AppRoutes.login;
    }

    // Use a fast, smooth fade transition for instant navigation
    Navigator.pushReplacement(
      context,
      PageRouteBuilder(
        pageBuilder: (context, animation, secondaryAnimation) {
          // Build the target page from the route map
          final builder = _getRouteBuilder(targetRoute);
          return builder(context);
        },
        transitionDuration: const Duration(milliseconds: 200),
        transitionsBuilder: (context, animation, secondaryAnimation, child) {
          return FadeTransition(opacity: animation, child: child);
        },
        settings: RouteSettings(name: targetRoute),
      ),
    );
  }

  /// Resolve a route name to its builder to enable custom page transitions
  WidgetBuilder _getRouteBuilder(String route) {
    final routes = AppPages.routes;
    if (routes.containsKey(route)) {
      return routes[route]!;
    }
    // Fallback: just push named (shouldn't happen)
    return (context) => const SizedBox.shrink();
  }

  @override
  Widget build(BuildContext context) {
    final isDark = FreshTrackColors.isDark(context);
    final double logoSize = context.scaleWidth(150.0);

    return Scaffold(
      backgroundColor: FreshTrackColors.background(context),
      body: SafeArea(
        child: Center(
          child: Padding(
            padding: EdgeInsets.symmetric(horizontal: AppSpacing.lg(context)),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Image.asset(
                  'assets/branding/freshtrack_basket.png',
                  width: logoSize,
                  height: logoSize,
                  fit: BoxFit.contain,
                ),
                AppGap.md(context),
                RichText(
                  textAlign: TextAlign.center,
                  text: TextSpan(
                    children: [
                      TextSpan(
                        text: 'Fresh',
                        style: AppTextStyles.displayLarge(context).copyWith(
                          color: isDark
                              ? Colors.white
                              : FreshTrackColors.lightTextPrimary,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                      TextSpan(
                        text: 'Track',
                        style: AppTextStyles.displayLarge(context).copyWith(
                          color: FreshTrackColors.primary(context),
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                    ],
                  ),
                ),
                AppGap.xs(context),
                Text(
                  'Track Fresh. Waste Less.',
                  style: AppTextStyles.bodyLarge(context).copyWith(
                    color: FreshTrackColors.textSecondary(context),
                    fontWeight: FontWeight.w500,
                    letterSpacing: 0.4,
                  ),
                  textAlign: TextAlign.center,
                ),
                AppGap.xl(context),
                const _LoadingDots(),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _LoadingDots extends StatefulWidget {
  const _LoadingDots();

  @override
  State<_LoadingDots> createState() => _LoadingDotsState();
}

class _LoadingDotsState extends State<_LoadingDots>
    with SingleTickerProviderStateMixin {
  late AnimationController _controller;
  late List<Animation<double>> _animations;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1200),
    )..repeat();

    _animations = List.generate(3, (index) {
      final start = index * 0.2;
      final end = start + 0.6;
      return TweenSequence([
        TweenSequenceItem(
          tween: Tween<double>(
            begin: 0.0,
            end: -8.0,
          ).chain(CurveTween(curve: Curves.easeOut)),
          weight: 50,
        ),
        TweenSequenceItem(
          tween: Tween<double>(
            begin: -8.0,
            end: 0.0,
          ).chain(CurveTween(curve: Curves.easeIn)),
          weight: 50,
        ),
      ]).animate(
        CurvedAnimation(
          parent: _controller,
          curve: Interval(start, end.clamp(0.0, 1.0), curve: Curves.linear),
        ),
      );
    });
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.center,
      children: List.generate(3, (index) {
        return AnimatedBuilder(
          animation: _animations[index],
          builder: (context, child) {
            return Transform.translate(
              offset: Offset(0, _animations[index].value),
              child: Container(
                margin: EdgeInsets.symmetric(
                  horizontal: AppSpacing.xxs(context),
                ),
                width: 7.0,
                height: 7.0,
                decoration: const BoxDecoration(
                  color: AppColors.primary,
                  shape: BoxShape.circle,
                ),
              ),
            );
          },
        );
      }),
    );
  }
}
