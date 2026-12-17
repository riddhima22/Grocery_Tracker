import base64
import logging
import threading
import time

import requests
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger('freshtrack.email')

GOOGLE_OAUTH_TOKEN_URL = 'https://oauth2.googleapis.com/token'
GMAIL_SEND_URL = 'https://gmail.googleapis.com/gmail/v1/users/me/messages/send'


class GmailAPIEmailBackend(BaseEmailBackend):
    """
    Custom Django email backend that sends emails over HTTPS using the Gmail REST API
    and OAuth 2.0 refresh-token flow (no SMTP port required).
    """

    _token_lock = threading.Lock()
    _cached_access_token = None
    _token_expires_at = 0.0

    def __init__(self, fail_silently=False, **kwargs):
        super().__init__(fail_silently=fail_silently, **kwargs)
        self.client_id = (getattr(settings, 'GMAIL_CLIENT_ID', '') or '').strip()
        self.client_secret = (getattr(settings, 'GMAIL_CLIENT_SECRET', '') or '').strip()
        self.refresh_token = (getattr(settings, 'GMAIL_REFRESH_TOKEN', '') or '').strip()
        self.sender_email = (
            getattr(settings, 'GMAIL_SENDER_EMAIL', '')
            or getattr(settings, 'DEFAULT_FROM_EMAIL', '')
            or ''
        ).strip()
        self.timeout = int(getattr(settings, 'EMAIL_TIMEOUT', 15) or 15)

    def _validate_credentials(self):
        missing = []
        if not self.client_id:
            missing.append('GMAIL_CLIENT_ID')
        if not self.client_secret:
            missing.append('GMAIL_CLIENT_SECRET')
        if not self.refresh_token:
            missing.append('GMAIL_REFRESH_TOKEN')
        if missing:
            raise RuntimeError(
                f"Gmail API email backend is missing required configuration: {', '.join(missing)}"
            )

    def _get_access_token(self, force_refresh=False):
        self._validate_credentials()
        with self._token_lock:
            now = time.monotonic()
            if (
                not force_refresh
                and GmailAPIEmailBackend._cached_access_token
                and now < (GmailAPIEmailBackend._token_expires_at - 60)
            ):
                return GmailAPIEmailBackend._cached_access_token

            response = requests.post(
                GOOGLE_OAUTH_TOKEN_URL,
                data={
                    'client_id': self.client_id,
                    'client_secret': self.client_secret,
                    'refresh_token': self.refresh_token,
                    'grant_type': 'refresh_token',
                },
                timeout=self.timeout,
            )
            if response.status_code != 200:
                err_code = 'unknown_error'
                try:
                    err_code = response.json().get('error', err_code)
                except Exception:
                    pass
                raise RuntimeError(
                    f"Gmail OAuth token refresh failed with HTTP {response.status_code} ({err_code})."
                )

            payload = response.json()
            access_token = payload.get('access_token')
            if not access_token:
                raise RuntimeError("Gmail OAuth token refresh response did not include access_token.")

            expires_in = int(payload.get('expires_in', 3600) or 3600)
            GmailAPIEmailBackend._cached_access_token = access_token
            GmailAPIEmailBackend._token_expires_at = now + expires_in
            return access_token

    @classmethod
    def clear_token_cache(cls):
        """Reset cached OAuth access token (used in tests and credential rotation)."""
        with cls._token_lock:
            cls._cached_access_token = None
            cls._token_expires_at = 0.0

    def _encode_message(self, email_message):
        if not email_message.from_email and self.sender_email:
            email_message.from_email = self.sender_email
        mime_message = email_message.message()
        if self.sender_email and not mime_message.get('From'):
            mime_message['From'] = self.sender_email
        raw_bytes = mime_message.as_bytes()
        return base64.urlsafe_b64encode(raw_bytes).decode('ascii')

    def _send_single(self, email_message):
        raw_payload = {'raw': self._encode_message(email_message)}
        access_token = self._get_access_token(force_refresh=False)

        response = requests.post(
            GMAIL_SEND_URL,
            headers={
                'Authorization': f'Bearer {access_token}',
                'Content-Type': 'application/json',
            },
            json=raw_payload,
            timeout=self.timeout,
        )

        # Retry once with a freshly refreshed access token if the cached token expired early
        if response.status_code == 401:
            access_token = self._get_access_token(force_refresh=True)
            response = requests.post(
                GMAIL_SEND_URL,
                headers={
                    'Authorization': f'Bearer {access_token}',
                    'Content-Type': 'application/json',
                },
                json=raw_payload,
                timeout=self.timeout,
            )

        if response.status_code not in (200, 201, 202):
            err_reason = 'send_failed'
            try:
                err_reason = response.json().get('error', {}).get('status', err_reason)
            except Exception:
                pass
            raise RuntimeError(
                f"Gmail API send failed with HTTP {response.status_code} ({err_reason})."
            )

    def send_messages(self, email_messages):
        if not email_messages:
            return 0

        sent_count = 0
        for message in email_messages:
            if not message.recipients():
                continue
            try:
                self._send_single(message)
                sent_count += 1
            except Exception as e:
                logger.error(f"Gmail API email delivery error: {type(e).__name__}: {e}")
                if not self.fail_silently:
                    raise
        return sent_count
