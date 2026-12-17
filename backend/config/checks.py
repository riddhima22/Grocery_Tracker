from django.conf import settings
from django.core.checks import Error, Tags, Warning, register

INSECURE_SECRET_KEY = 'django-insecure-freshtrack-secret'

@register(Tags.security, deploy=True)
def check_secret_key_not_insecure(app_configs, **kwargs):
    errors = []
    if not settings.DEBUG and settings.SECRET_KEY == INSECURE_SECRET_KEY:
        errors.append(
            Error(
                'SECRET_KEY is set to the insecure default value.',
                hint='Set a strong, unique SECRET_KEY environment variable for production.',
                id='freshtrack.E001',
            )
        )
    if not settings.DEBUG and settings.SECRET_KEY == '':
        errors.append(
            Error(
                'SECRET_KEY is empty.',
                hint='Set a strong, unique SECRET_KEY environment variable.',
                id='freshtrack.E002',
            )
        )
    return errors

@register(Tags.compatibility, deploy=True)
def check_celery_broker_in_production(app_configs, **kwargs):
    warnings = []
    if not settings.DEBUG and not getattr(settings, 'CELERY_TASK_ALWAYS_EAGER', True):
        broker = getattr(settings, 'CELERY_BROKER_URL', '')
        if 'localhost' in broker or '127.0.0.1' in broker:
            warnings.append(
                Warning(
                    f'CELERY_BROKER_URL is configured to localhost ({broker}) in production.',
                    hint='Ensure REDIS_URL or CELERY_BROKER_URL points to your production Redis instance (e.g. Render internal Redis URL).',
                    id='freshtrack.W001',
                )
            )
    return warnings

@register(Tags.compatibility, deploy=True)
def check_packaging_installed_for_kombu(app_configs, **kwargs):
    errors = []
    try:
        import packaging  # noqa: F401
    except ImportError:
        errors.append(
            Error(
                'The "packaging" package is not installed. Celery Kombu Redis transport requires "packaging".',
                hint='Ensure packaging>=23.2 is installed in your production environment.',
                id='freshtrack.E003',
            )
        )
    return errors


@register(Tags.compatibility)
def check_openai_configuration(app_configs, **kwargs):
    """
    Safe startup configuration check for OpenAI API credentials.
    Reports whether the key is configured without ever logging, printing,
    or exposing any part or character of the key.
    """
    messages = []
    import os
    raw_key = os.environ.get('OPENAI_API_KEY') or getattr(settings, 'OPENAI_API_KEY', '')
    is_key_present = bool(isinstance(raw_key, str) and raw_key.strip().strip('\'"'))

    provider_order = [p.lower().strip() for p in getattr(settings, 'AI_PROVIDER_ORDER', ['gemini', 'openai'])]

    if 'openai' in provider_order:
        try:
            import openai  # noqa: F401
        except ImportError:
            messages.append(
                Warning(
                    'The "openai" package is not installed, but "openai" is listed in AI_PROVIDER_ORDER.',
                    hint='Ensure openai>=1.0.0 is installed in your environment.',
                    id='freshtrack.W002',
                )
            )

        if not is_key_present:
            messages.append(
                Warning(
                    'OPENAI_API_KEY is not configured or is empty.',
                    hint=(
                        'Set OPENAI_API_KEY in Render environment variables for both the '
                        'Web Service and the Celery Background Worker to enable OpenAI fallback.'
                    ),
                    id='freshtrack.W003',
                )
            )

    return messages


@register(Tags.security, deploy=True)
def check_auth_and_email_configuration(app_configs, **kwargs):
    """Verify OAuth client ID and SMTP email settings in production without exposing secrets."""
    warnings = []
    if not settings.DEBUG:
        if not getattr(settings, 'GOOGLE_CLIENT_ID', '') and not getattr(settings, 'GOOGLE_ALLOWED_CLIENT_IDS', []):
            warnings.append(
                Warning(
                    'GOOGLE_CLIENT_ID is not configured in production; Google Sign-In will fail closed.',
                    hint='Set GOOGLE_CLIENT_ID to your Firebase Web OAuth Client ID in Render environment variables.',
                    id='freshtrack.W004',
                )
            )
        email_backend = getattr(settings, 'EMAIL_BACKEND', '')
        if email_backend == 'common.email_backends.GmailAPIEmailBackend' or getattr(settings, 'EMAIL_PROVIDER', '') == 'gmail_api':
            missing_gmail = [
                key
                for key in ('GMAIL_CLIENT_ID', 'GMAIL_CLIENT_SECRET', 'GMAIL_REFRESH_TOKEN')
                if not getattr(settings, key, '')
            ]
            if missing_gmail:
                warnings.append(
                    Warning(
                        f"Gmail API email backend is missing credentials: {', '.join(missing_gmail)}.",
                        hint='Set GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET, GMAIL_REFRESH_TOKEN, GMAIL_SENDER_EMAIL, and DEFAULT_FROM_EMAIL.',
                        id='freshtrack.W005',
                    )
                )
        elif 'smtp' in email_backend and not getattr(settings, 'EMAIL_HOST', ''):
            warnings.append(
                Warning(
                    'EMAIL_HOST is not configured in production; verification and password-reset emails will fail.',
                    hint='Configure EMAIL_PROVIDER=gmail_api with Gmail OAuth credentials or set EMAIL_HOST.',
                    id='freshtrack.W005',
                )
            )
    return warnings
