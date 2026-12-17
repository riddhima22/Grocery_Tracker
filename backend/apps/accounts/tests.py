from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import EmailVerificationToken, PasswordResetToken

User = get_user_model()


class AuthTests(APITestCase):
    def setUp(self):
        self.register_url = reverse('register')
        from django.core.cache import cache
        cache.clear()
        self.login_url = reverse('token_obtain_pair')
        self.me_url = reverse('user_profile')
        self.google_url = reverse('google_login')
        self.apple_url = reverse('apple_login')
        self.verify_email_url = reverse('verify_email')
        self.resend_verify_url = reverse('resend_verification')
        self.forgot_pw_url = reverse('forgot_password')
        self.reset_pw_url = reverse('reset_password')
        self.profile_account_url = reverse('profile_account_delete')

        self.user_data = {
            'email': 'test@example.com',
            'password': 'testPassword123!',
            'display_name': 'Test User'
        }

    def test_user_registration(self):
        """Ensure we can register a new user, get tokens, and create verification token."""
        response = self.client.post(self.register_url, self.user_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data['success'])
        self.assertIn('tokens', response.data['data'])
        self.assertIn('access', response.data['data']['tokens'])

        user = User.objects.get(email='test@example.com')
        self.assertFalse(user.email_verified)
        token_obj = EmailVerificationToken.objects.filter(user=user, is_used=False).first()
        self.assertIsNotNone(token_obj)

    def test_user_login(self):
        """Ensure we can login with registered credentials."""
        User.objects.create_user(
            email='login@example.com',
            password='loginPassword123!',
            display_name='Login User'
        )
        data = {
            'email': 'login@example.com',
            'password': 'loginPassword123!'
        }
        response = self.client.post(self.login_url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)

    def test_get_profile_requires_auth(self):
        """Ensure unauthenticated users cannot access profile data."""
        response = self.client.get(self.me_url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_avatar_upload_validation(self):
        """Ensure fake images or mismatched image extensions are rejected with 400."""
        user = User.objects.create_user(
            email='avatar_test@example.com',
            password='Password123!',
            display_name='Avatar Tester'
        )
        self.client.force_authenticate(user=user)
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        fake_file = SimpleUploadedFile("avatar.png", b"not-a-valid-png-stream", content_type="image/png")
        res = self.client.patch(self.me_url, {'avatar': fake_file}, format='multipart')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(res.data['success'])

        buf = io.BytesIO()
        Image.new('RGB', (10, 10), color='green').save(buf, format='PNG')
        buf.seek(0)
        mismatch_file = SimpleUploadedFile("avatar.jpg", buf.read(), content_type="image/jpeg")
        res = self.client.patch(self.me_url, {'avatar': mismatch_file}, format='multipart')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(res.data['success'])

        buf2 = io.BytesIO()
        Image.new('RGB', (10, 10), color='green').save(buf2, format='JPEG')
        buf2.seek(0)
        valid_file = SimpleUploadedFile("avatar.jpg", buf2.read(), content_type="image/jpeg")
        res = self.client.patch(self.me_url, {'avatar': valid_file}, format='multipart')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertTrue(res.data['success'])


class SecurityAuthTests(APITestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.google_url = reverse('google_login')
        self.apple_url = reverse('apple_login')
        self.verify_email_url = reverse('verify_email')
        self.resend_verify_url = reverse('resend_verification')
        self.forgot_pw_url = reverse('forgot_password')
        self.reset_pw_url = reverse('reset_password')
        self.me_url = reverse('user_profile')
        self.profile_account_url = reverse('profile_account_delete')

    # --- GOOGLE AUTH TESTS ---
    def test_google_login_rejects_email_only(self):
        """Email-only login without verified ID token must be rejected."""
        res = self.client.post(self.google_url, {'email': 'victim@example.com'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(res.data['success'])

    def test_google_login_rejects_fake_token(self):
        """Unverified/fake Google token must be rejected with 401."""
        res = self.client.post(self.google_url, {'token': 'fake.unverified.token'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(res.data['success'])

    @patch('apps.accounts.views._verify_google_id_token')
    def test_google_login_succeeds_with_verified_token(self, mock_verify):
        """Cryptographically verified Google token creates/authenticates user."""
        mock_verify.return_value = {
            'email': 'google_verified@example.com',
            'name': 'Google Verified User',
            'sub': '1234567890',
            'email_verified': True,
        }
        res = self.client.post(self.google_url, {'token': 'valid.google.jwt'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertTrue(res.data['success'])
        self.assertIn('tokens', res.data['data'])
        self.assertTrue(User.objects.filter(email='google_verified@example.com').exists())

    # --- APPLE AUTH TESTS ---
    def test_apple_login_rejects_email_only(self):
        """Email-only login without verified ID token must be rejected."""
        res = self.client.post(self.apple_url, {'email': 'victim@example.com'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(res.data['success'])

    def test_apple_login_rejects_fake_token(self):
        """Unverified/fake Apple token must be rejected with 401."""
        res = self.client.post(self.apple_url, {'token': 'fake.apple.token'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(res.data['success'])

    @patch('apps.accounts.views._verify_apple_identity_token')
    def test_apple_login_succeeds_with_verified_token(self, mock_verify):
        """Cryptographically verified Apple token creates/authenticates user."""
        mock_verify.return_value = {
            'email': 'apple_verified@example.com',
            'sub': 'apple.sub.123',
            'email_verified': True,
        }
        res = self.client.post(self.apple_url, {'token': 'valid.apple.jwt'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertTrue(res.data['success'])
        self.assertIn('tokens', res.data['data'])
        self.assertTrue(User.objects.filter(email='apple_verified@example.com').exists())

    # --- EMAIL VERIFICATION TESTS ---
    def test_verify_email_without_token_rejects_unverified_user(self):
        """Calling /verify-email/ without token must NOT verify an unverified user."""
        user = User.objects.create_user(
            email='unverified@example.com',
            password='Password123!',
            email_verified=False
        )
        self.client.force_authenticate(user=user)
        res = self.client.post(self.verify_email_url, {}, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        user.refresh_from_db()
        self.assertFalse(user.email_verified)

    def test_verify_email_with_valid_token_succeeds(self):
        """Valid token marks email_verified=True and invalidates token."""
        user = User.objects.create_user(
            email='verify_me@example.com',
            password='Password123!',
            email_verified=False
        )
        token_obj = EmailVerificationToken.create_for_user(user)
        res = self.client.post(self.verify_email_url, {'token': token_obj.token}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        user.refresh_from_db()
        self.assertTrue(user.email_verified)
        token_obj.refresh_from_db()
        self.assertTrue(token_obj.is_used)

        # Re-using the same token must fail
        res2 = self.client.post(self.verify_email_url, {'token': token_obj.token}, format='json')
        self.assertEqual(res2.status_code, status.HTTP_400_BAD_REQUEST)

    def test_verify_email_with_expired_token_fails(self):
        """Expired verification token must be rejected."""
        user = User.objects.create_user(
            email='expired@example.com',
            password='Password123!',
            email_verified=False
        )
        token_obj = EmailVerificationToken.objects.create(
            user=user,
            token='expired_token_123',
            expires_at=timezone.now() - timedelta(minutes=10)
        )
        res = self.client.post(self.verify_email_url, {'token': token_obj.token}, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        user.refresh_from_db()
        self.assertFalse(user.email_verified)

    def test_resend_verification_generates_new_token(self):
        """Resend generates a new token and invalidates old one."""
        user = User.objects.create_user(
            email='resend@example.com',
            password='Password123!',
            email_verified=False
        )
        old_token = EmailVerificationToken.create_for_user(user)
        self.client.force_authenticate(user=user)
        res = self.client.post(self.resend_verify_url, {}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        old_token.refresh_from_db()
        self.assertTrue(old_token.is_used)
        new_token = EmailVerificationToken.objects.filter(user=user, is_used=False).first()
        self.assertIsNotNone(new_token)
        self.assertNotEqual(old_token.token, new_token.token)

    # --- PASSWORD RESET TESTS ---
    def test_forgot_password_generic_safe_response(self):
        """Forgot password always returns generic response for registered and unregistered emails."""
        res_nonexistent = self.client.post(self.forgot_pw_url, {'email': 'nobody@example.com'}, format='json')
        self.assertEqual(res_nonexistent.status_code, status.HTTP_200_OK)
        self.assertTrue(res_nonexistent.data['success'])

        user = User.objects.create_user(email='existing@example.com', password='OldPassword123!')
        res_existing = self.client.post(self.forgot_pw_url, {'email': 'existing@example.com'}, format='json')
        self.assertEqual(res_existing.status_code, status.HTTP_200_OK)
        self.assertTrue(res_existing.data['success'])
        self.assertTrue(PasswordResetToken.objects.filter(user=user, is_used=False).exists())

    def test_reset_password_with_valid_token_updates_password(self):
        """Reset password updates user password and marks token used."""
        user = User.objects.create_user(email='reset_target@example.com', password='OldPassword123!')
        token_obj = PasswordResetToken.create_for_user(user)

        res = self.client.post(self.reset_pw_url, {
            'token': token_obj.token,
            'password': 'NewSecurePassword456!'
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        user.refresh_from_db()
        self.assertTrue(user.check_password('NewSecurePassword456!'))
        token_obj.refresh_from_db()
        self.assertTrue(token_obj.is_used)

        # Repeated use of token must be rejected
        res2 = self.client.post(self.reset_pw_url, {
            'token': token_obj.token,
            'password': 'AnotherPassword789!'
        }, format='json')
        self.assertEqual(res2.status_code, status.HTTP_400_BAD_REQUEST)

    # --- ACCOUNT DELETION TESTS ---
    def test_delete_account_via_me_endpoint(self):
        """User can delete their account via DELETE /auth/me/."""
        user = User.objects.create_user(email='delete_me@example.com', password='Password123!')
        self.client.force_authenticate(user=user)
        res = self.client.delete(self.me_url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertFalse(User.objects.filter(email='delete_me@example.com').exists())

    def test_delete_account_via_profile_account_endpoint(self):
        """User can delete their account via DELETE /profile/account/ (Flutter contract)."""
        user = User.objects.create_user(email='delete_profile@example.com', password='Password123!')
        self.client.force_authenticate(user=user)
        res = self.client.delete(self.profile_account_url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertFalse(User.objects.filter(email='delete_profile@example.com').exists())


class JWTTokenLifecycleTests(APITestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.login_url = reverse('token_obtain_pair')
        self.refresh_url = reverse('token_refresh')
        self.logout_url = reverse('token_blacklist')
        self.me_url = reverse('user_profile')
        self.user = User.objects.create_user(
            email='jwt_user@example.com',
            password='Password123!',
            display_name='JWT User'
        )

    def test_complete_jwt_lifecycle_rotation_and_expiry(self):
        """Verify complete token lifecycle: obtain, valid access, expired access, rotation, blacklist."""
        from rest_framework_simplejwt.tokens import AccessToken

        # 1. Obtain token pair via login
        login_res = self.client.post(self.login_url, {
            'email': 'jwt_user@example.com',
            'password': 'Password123!'
        }, format='json')
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        access_token_1 = login_res.data['access']
        refresh_token_1 = login_res.data['refresh']

        # 2. Access protected endpoint with valid access token
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access_token_1}')
        profile_res = self.client.get(self.me_url)
        self.assertEqual(profile_res.status_code, status.HTTP_200_OK)

        # 3. Access with expired access token is rejected with 401
        expired_access = AccessToken.for_user(self.user)
        expired_access.set_exp(lifetime=-timedelta(minutes=10))
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {expired_access}')
        expired_res = self.client.get(self.me_url)
        self.assertEqual(expired_res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn('token_not_valid', str(expired_res.data))

        # 4. Refresh token rotates and issues new access token + new refresh token
        self.client.credentials()  # Clear auth header for refresh endpoint
        refresh_res = self.client.post(self.refresh_url, {'refresh': refresh_token_1}, format='json')
        self.assertEqual(refresh_res.status_code, status.HTTP_200_OK)
        refresh_data = refresh_res.data.get('data', refresh_res.data)
        access_token_2 = refresh_data['access']
        refresh_token_2 = refresh_data['refresh']
        self.assertNotEqual(access_token_1, access_token_2)
        self.assertNotEqual(refresh_token_1, refresh_token_2)

        # 5. Old refresh token is blacklisted and cannot be reused
        reuse_res = self.client.post(self.refresh_url, {'refresh': refresh_token_1}, format='json')
        self.assertEqual(reuse_res.status_code, status.HTTP_401_UNAUTHORIZED)

        # 6. New access token succeeds on protected endpoint
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access_token_2}')
        profile_res_2 = self.client.get(self.me_url)
        self.assertEqual(profile_res_2.status_code, status.HTTP_200_OK)

        # 7. Logout blacklists active refresh token
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access_token_2}')
        logout_res = self.client.post(self.logout_url, {'refresh': refresh_token_2}, format='json')
        self.assertEqual(logout_res.status_code, status.HTTP_200_OK)

        # 8. Refreshing with blacklisted token fails
        self.client.credentials()
        blacklisted_refresh_res = self.client.post(self.refresh_url, {'refresh': refresh_token_2}, format='json')
        self.assertEqual(blacklisted_refresh_res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_password_reset_revokes_outstanding_refresh_tokens(self):
        """Resetting password must blacklist all existing refresh tokens for the user."""
        user = User.objects.create_user(
            email='pw_revoke@example.com',
            password='OldPassword123!',
            display_name='Revoke Tester'
        )
        login_res = self.client.post(self.login_url, {'email': 'pw_revoke@example.com', 'password': 'OldPassword123!'}, format='json')
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        old_refresh = login_res.data.get('data', login_res.data)['refresh']

        reset_token = PasswordResetToken.create_for_user(user)
        reset_res = self.client.post(
            reverse('reset_password'),
            {'token': reset_token.token, 'password': 'NewStrongPassword123!'},
            format='json'
        )
        self.assertEqual(reset_res.status_code, status.HTTP_200_OK)

        # Old refresh token must now be rejected
        reuse_res = self.client.post(self.refresh_url, {'refresh': old_refresh}, format='json')
        self.assertEqual(reuse_res.status_code, status.HTTP_401_UNAUTHORIZED)

    @patch('apps.accounts.views._verify_google_id_token')
    def test_google_login_prevents_pre_account_takeover(self, mock_verify):
        """Unverified password signup must have its password invalidated when claimed by verified Google OAuth."""
        victim = User.objects.create_user(
            email='pre_takeover@example.com',
            password='AttackerKnownPassword123!',
            display_name='Pre Account'
        )
        self.assertFalse(victim.email_verified)
        mock_verify.return_value = {
            'email': 'pre_takeover@example.com',
            'email_verified': True,
            'name': 'Real Owner'
        }
        res = self.client.post(reverse('google_login'), {'token': 'valid-google-id-token'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        victim.refresh_from_db()
        self.assertTrue(victim.email_verified)
        self.assertFalse(victim.has_usable_password())

    @patch('apps.accounts.views.google_id_token.verify_oauth2_token')
    def test_google_login_verifies_oauth_token_with_configured_client_id(self, mock_oauth_verify):
        """Production Google OAuth token with matching audience returns application JWT tokens."""
        from django.test import override_settings

        web_client_id = '956872126739-4pj0hinm116vfet5f5d3ft5pukdtm12p.apps.googleusercontent.com'
        mock_oauth_verify.return_value = {
            'iss': 'https://accounts.google.com',
            'aud': web_client_id,
            'email': 'prod_google@example.com',
            'email_verified': True,
            'name': 'Prod Google User',
            'sub': 'google-sub-123',
        }
        with override_settings(DEBUG=False, GOOGLE_CLIENT_ID=web_client_id, GOOGLE_ALLOWED_CLIENT_IDS=[web_client_id]):
            res = self.client.post(reverse('google_login'), {'token': 'hdr.payload.sig'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertTrue(res.data['success'])
        self.assertIn('access', res.data['data']['tokens'])
        self.assertIn('refresh', res.data['data']['tokens'])

    @patch('apps.accounts.views.google_id_token.verify_oauth2_token')
    def test_google_login_rejects_audience_mismatch_in_production(self, mock_oauth_verify):
        """Google OAuth token for a different client ID must fail closed with 401."""
        from django.test import override_settings

        web_client_id = '956872126739-4pj0hinm116vfet5f5d3ft5pukdtm12p.apps.googleusercontent.com'
        mock_oauth_verify.return_value = {
            'iss': 'https://accounts.google.com',
            'aud': 'different-client-id.apps.googleusercontent.com',
            'email': 'wrong_aud@example.com',
            'email_verified': True,
        }
        with override_settings(DEBUG=False, GOOGLE_CLIENT_ID=web_client_id, GOOGLE_ALLOWED_CLIENT_IDS=[web_client_id]):
            res = self.client.post(reverse('google_login'), {'token': 'hdr.payload.sig'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(res.data['error'], 'Invalid, expired, or unverified Google identity token.')

    @patch('apps.notifications.services.get_or_initialize_firebase', return_value=True)
    @patch('firebase_admin.auth.verify_id_token')
    @patch('apps.accounts.views.google_id_token.verify_oauth2_token', side_effect=ValueError('Wrong issuer'))
    def test_google_login_accepts_valid_firebase_id_token_fallback(self, _mock_oauth, mock_fb_verify, _mock_fb_init):
        """If a Firebase ID token is sent instead of a Google OAuth ID token, Firebase Admin verifies it."""
        from django.test import override_settings

        mock_fb_verify.return_value = {
            'iss': 'https://securetoken.google.com/grocerytracker-9ae8c',
            'aud': 'grocerytracker-9ae8c',
            'email': 'fb_user@example.com',
            'email_verified': True,
            'name': 'Firebase User',
        }
        with override_settings(DEBUG=False, GOOGLE_CLIENT_ID='web-id', GOOGLE_ALLOWED_CLIENT_IDS=['web-id']):
            res = self.client.post(reverse('google_login'), {'token': 'hdr.fbpayload.sig'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn('access', res.data['data']['tokens'])

    def test_registration_and_resend_dispatch_verification_email(self):
        """Register and resend-verification send non-empty verification tokens via Django mail backend."""
        from django.core import mail
        from django.test import override_settings

        with override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend'):
            res = self.client.post(
                reverse('register'),
                {
                    'email': 'mailtest@example.com',
                    'password': 'StrongPassword123!',
                    'display_name': 'Mail Tester',
                },
                format='json',
            )
            self.assertEqual(res.status_code, status.HTTP_201_CREATED)
            self.assertEqual(len(mail.outbox), 1)
            self.assertIn('Verify your FreshTrack account', mail.outbox[0].subject)

            user = User.objects.get(email='mailtest@example.com')
            self.client.force_authenticate(user=user)
            res2 = self.client.post(reverse('resend_verification'), {}, format='json')
            self.assertEqual(res2.status_code, status.HTTP_200_OK)
            self.assertEqual(len(mail.outbox), 2)

            token_obj = EmailVerificationToken.objects.filter(user=user, is_used=False).first()
            self.assertIn(token_obj.token, mail.outbox[1].body)

            verify_res = self.client.post(reverse('verify_email'), {'token': f"  {token_obj.token}  "}, format='json')
            self.assertEqual(verify_res.status_code, status.HTTP_200_OK)
            user.refresh_from_db()
            self.assertTrue(user.email_verified)

    @patch('common.email_backends.requests.post')
    def test_gmail_api_email_backend_refreshes_token_and_sends_https(self, mock_post):
        """GmailAPIEmailBackend exchanges refresh token for access token and sends MIME via Gmail REST API."""
        from unittest.mock import MagicMock
        from django.core.mail import send_mail
        from django.test import override_settings
        from common.email_backends import GmailAPIEmailBackend, GOOGLE_OAUTH_TOKEN_URL, GMAIL_SEND_URL

        GmailAPIEmailBackend.clear_token_cache()

        oauth_resp = MagicMock(status_code=200)
        oauth_resp.json.return_value = {'access_token': 'fresh-access-token', 'expires_in': 3600}
        gmail_resp = MagicMock(status_code=200)
        gmail_resp.json.return_value = {'id': 'msg-123'}
        mock_post.side_effect = [oauth_resp, gmail_resp]

        with override_settings(
            EMAIL_BACKEND='common.email_backends.GmailAPIEmailBackend',
            GMAIL_CLIENT_ID='client-id',
            GMAIL_CLIENT_SECRET='client-secret',
            GMAIL_REFRESH_TOKEN='refresh-token',
            GMAIL_SENDER_EMAIL='sender@freshtrack.app',
            DEFAULT_FROM_EMAIL='sender@freshtrack.app',
        ):
            sent = send_mail(
                'Verify your FreshTrack account',
                'Code: abc123',
                'sender@freshtrack.app',
                ['recipient@example.com'],
                fail_silently=False,
            )

        self.assertEqual(sent, 1)
        self.assertEqual(mock_post.call_count, 2)
        self.assertEqual(mock_post.call_args_list[0].args[0], GOOGLE_OAUTH_TOKEN_URL)
        self.assertEqual(mock_post.call_args_list[1].args[0], GMAIL_SEND_URL)
        self.assertIn('Bearer fresh-access-token', mock_post.call_args_list[1].kwargs['headers']['Authorization'])
        self.assertIn('raw', mock_post.call_args_list[1].kwargs['json'])

    @patch('common.email_backends.requests.post')
    def test_gmail_api_email_backend_retries_once_on_401_expired_access_token(self, mock_post):
        """If Gmail API returns 401 on cached token, backend refreshes OAuth token and retries once."""
        from unittest.mock import MagicMock
        from django.core.mail import send_mail
        from django.test import override_settings
        from common.email_backends import GmailAPIEmailBackend

        GmailAPIEmailBackend.clear_token_cache()

        oauth_1 = MagicMock(status_code=200)
        oauth_1.json.return_value = {'access_token': 'stale-token', 'expires_in': 3600}
        gmail_401 = MagicMock(status_code=401)
        oauth_2 = MagicMock(status_code=200)
        oauth_2.json.return_value = {'access_token': 'refreshed-token', 'expires_in': 3600}
        gmail_200 = MagicMock(status_code=200)
        gmail_200.json.return_value = {'id': 'msg-456'}
        mock_post.side_effect = [oauth_1, gmail_401, oauth_2, gmail_200]

        with override_settings(
            EMAIL_BACKEND='common.email_backends.GmailAPIEmailBackend',
            GMAIL_CLIENT_ID='client-id',
            GMAIL_CLIENT_SECRET='client-secret',
            GMAIL_REFRESH_TOKEN='refresh-token',
            GMAIL_SENDER_EMAIL='sender@freshtrack.app',
            DEFAULT_FROM_EMAIL='sender@freshtrack.app',
        ):
            sent = send_mail('Subject', 'Body', 'sender@freshtrack.app', ['user@example.com'], fail_silently=False)

        self.assertEqual(sent, 1)
        self.assertEqual(mock_post.call_count, 4)

    def test_resend_verification_returns_503_when_email_delivery_fails(self):
        """Resend verification returns 503 if the email backend fails instead of falsely reporting success."""
        from django.test import override_settings

        user = User.objects.create_user(email='failmail@example.com', password='Password123!', email_verified=False)
        self.client.force_authenticate(user=user)
        with override_settings(
            EMAIL_BACKEND='common.email_backends.GmailAPIEmailBackend',
            GMAIL_CLIENT_ID='',
            GMAIL_CLIENT_SECRET='',
            GMAIL_REFRESH_TOKEN='',
        ):
            res = self.client.post(reverse('resend_verification'), {}, format='json')
        self.assertEqual(res.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertFalse(res.data['success'])
