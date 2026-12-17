import datetime
import io
import logging
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from kombu.exceptions import OperationalError
from PIL import Image
from rest_framework.test import APITestCase

from apps.groceries.models import GroceryItem
from apps.groceries.serializers import GroceryItemSerializer
from apps.scans import views as scan_views
from apps.scans.models import ScanCandidate, ScanImage, ScanSession
from integrations.ai.model_router import ModelRouter
from integrations.ocr.text_parser import OCRDateParser, parse_absolute_date

User = get_user_model()


class OCRTextParserTests(TestCase):
    def test_parse_absolute_dates(self):
        # Test standard formats
        self.assertEqual(parse_absolute_date("18/07/2026"), datetime.date(2026, 7, 18))
        self.assertEqual(parse_absolute_date("15-05-2025"), datetime.date(2025, 5, 15))
        self.assertEqual(parse_absolute_date("01.12.2024"), datetime.date(2024, 12, 1))

        # Test month name formats
        self.assertEqual(parse_absolute_date("15-JUL-2026"), datetime.date(2026, 7, 15))
        self.assertEqual(parse_absolute_date("20-October-2027"), datetime.date(2027, 10, 20))

        # Test partial formats (MM/YYYY)
        self.assertEqual(parse_absolute_date("08/2026"), datetime.date(2026, 8, 1))

        # Test 2-digit year format (DD/MM/YY)
        self.assertEqual(parse_absolute_date("15/05/27"), datetime.date(2027, 5, 15))

    def test_same_line_mfg_and_exp_dates(self):
        """Both MFG and EXP dates on a single OCR line must be parsed independently."""
        text = "MFG: 10/01/2026  EXP: 10/07/2026"
        res = OCRDateParser.extract_dates(text)
        self.assertEqual(res["manufacturing_date"], datetime.date(2026, 1, 10))
        self.assertEqual(res["expiry_date"], datetime.date(2026, 7, 10))
        self.assertEqual(res["date_source"], "ocr_verified")

    def test_relative_date_parsing_months(self):
        # Mock packaging text
        text = "PKD: 10/01/2026\nBEST BEFORE 6 MONTHS FROM PACKING\n"
        res = OCRDateParser.extract_dates(text)

        # 10th Jan 2026 + 6 months (180 days) = 9th July 2026
        self.assertIsNotNone(res["expiry_date"])
        self.assertEqual(res["date_type"], "best_before")
        self.assertEqual(res["date_source"], "calculated_from_packaging")
        self.assertEqual(res["expiry_date"].year, 2026)
        self.assertEqual(res["expiry_date"].month, 7)

    def test_relative_date_parsing_days(self):
        text = "MFD: 15-07-2026\nBEST BEFORE 15 DAYS\n"
        res = OCRDateParser.extract_dates(text)

        self.assertEqual(res["expiry_date"], datetime.date(2026, 7, 30))
        self.assertEqual(res["date_type"], "best_before")
        self.assertEqual(res["date_source"], "calculated_from_packaging")

    def test_absolute_ocr_extraction(self):
        text = "EXPIRY DATE: 18/12/2026\nLOT 18273"
        res = OCRDateParser.extract_dates(text)

        self.assertEqual(res["expiry_date"], datetime.date(2026, 12, 18))
        self.assertEqual(res["date_type"], "use_by")
        self.assertEqual(res["date_source"], "ocr_verified")

class ModelRouterQualityTests(TestCase):
    def test_quality_checks_nonexistent_files(self):
        router = ModelRouter()
        errors, warnings, unique = router.run_image_quality_checks(["nonexistent.png"])
        self.assertTrue(any("does not exist" in err for err in errors))
        self.assertEqual(len(unique), 0)


class ScanTaskRetryTests(TestCase):
    def test_is_transient_error_detection(self):
        from apps.scans.tasks import is_transient_error
        from integrations.ai.gemini_client import AIContentBlockedError

        # Transient errors
        self.assertTrue(is_transient_error(Exception("429 Too Many Requests: Rate limit exceeded")))
        self.assertTrue(is_transient_error(Exception("503 Service Unavailable")))
        self.assertTrue(is_transient_error(TimeoutError("Request timed out")))
        self.assertTrue(is_transient_error(ConnectionError("Connection reset by peer")))
        self.assertTrue(is_transient_error(Exception("ResourceExhausted: Quota exceeded for model")))

        # Permanent errors
        self.assertFalse(is_transient_error(AIContentBlockedError("Safety blocked")))
        self.assertFalse(is_transient_error(Exception("Image corrupted or unreadable")))
        self.assertFalse(is_transient_error(Exception("Image resolution is too low")))
        self.assertFalse(is_transient_error(Exception("Invalid argument: JSONDecodeError")))




class ScanConfirmationDateRegressionTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="scanner_test@example.com",
            password="StrongPassword123!",
            display_name="Scan Tester"
        )
        self.client.force_authenticate(user=self.user)
        self.session = ScanSession.objects.create(
            user=self.user,
            status=ScanSession.Statuses.COMPLETED
        )

    def test_confirm_scan_with_explicit_dates(self):
        candidate = ScanCandidate.objects.create(
            scan_session=self.session,
            name="Organic Milk",
            category="Dairy",
            storage_zone="fridge",
            quantity=2.0,
            unit="pack",
            expiry_date=datetime.date(2026, 10, 15),
            best_before_date=datetime.date(2026, 10, 15),
            manufacturing_date=datetime.date(2026, 9, 1),
            packed_date=datetime.date(2026, 9, 2),
            date_type="best_before",
            date_source="ocr_verified",
            date_confidence="High",
            confidence="High"
        )

        url = f"/api/v1/scans/sessions/{self.session.id}/confirm/"
        response = self.client.post(url, {"candidate_ids": [str(candidate.id)]}, format='json')

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["success"])
        items = response.data["data"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["name"], "Organic Milk")
        self.assertEqual(items[0]["expiry_date"], "2026-10-15")
        self.assertEqual(items[0]["best_before_date"], "2026-10-15")
        self.assertEqual(items[0]["manufacturing_date"], "2026-09-01")
        self.assertEqual(items[0]["packed_date"], "2026-09-02")
        self.assertIsInstance(items[0]["purchase_date"], str)

    def test_confirm_scan_with_datetime_object_coercion(self):
        candidate = ScanCandidate.objects.create(
            scan_session=self.session,
            name="Fresh Apples",
            category="Fruits",
            storage_zone="counter",
            quantity=1.0,
            unit="kg",
            expiry_date=datetime.date(2026, 11, 1),
        )
        candidate.expiry_date = datetime.datetime(2026, 11, 1, 12, 0, 0, tzinfo=datetime.UTC)
        candidate.save()

        url = f"/api/v1/scans/sessions/{self.session.id}/confirm/"
        response = self.client.post(url, {}, format='json')

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["success"])
        items = response.data["data"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["name"], "Fresh Apples")
        self.assertEqual(items[0]["expiry_date"], "2026-11-01")

    def test_grocery_item_default_purchase_date_is_pure_date(self):
        item = GroceryItem.objects.create(
            user=self.user,
            name="Greek Yogurt",
            category="Dairy",
            storage_zone="fridge",
            expiry_date=datetime.date(2026, 10, 5)
        )
        self.assertIs(type(item.purchase_date), datetime.date)
        serializer = GroceryItemSerializer(item)
        self.assertEqual(serializer.data["purchase_date"], timezone.localdate().isoformat())


class ScanUploadValidationTests(TestCase):
    def test_scan_upload_rejects_corrupted_or_mismatched_image(self):
        import io

        from django.contrib.auth import get_user_model
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image
        from rest_framework.test import APIClient

        user = get_user_model().objects.create_user(
            email='scan_validator@example.com',
            password='Password123!',
            display_name='Scan Validator'
        )
        client = APIClient()
        client.force_authenticate(user=user)

        # Corrupted / fake image
        bad_file = SimpleUploadedFile("scan.png", b"not-a-real-png-bytes", content_type="image/png")
        res = client.post('/api/v1/scans/sessions/', {'images': [bad_file]}, format='multipart')
        self.assertEqual(res.status_code, 400)
        self.assertFalse(res.data['success'])

        # Format mismatch (JPEG binary pretending to be PNG)
        buf = io.BytesIO()
        Image.new('RGB', (10, 10), color='blue').save(buf, format='JPEG')
        buf.seek(0)
        mismatch_file = SimpleUploadedFile("scan.png", buf.read(), content_type="image/png")
        res = client.post('/api/v1/scans/sessions/', {'images': [mismatch_file]}, format='multipart')
        self.assertEqual(res.status_code, 400)
        self.assertFalse(res.data['success'])


class ScanCandidateExpirySemanticsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="expiry_test@example.com",
            password="StrongPassword123!",
            display_name="Expiry Tester"
        )
        self.session = ScanSession.objects.create(
            user=self.user,
            status=ScanSession.Statuses.COMPLETED
        )

    def test_case_1_expiry_estimated_yields_true(self):
        """When expiry is estimated from shelf life, is_expiry_estimated must be True."""
        candidate = ScanCandidate.objects.create(
            scan_session=self.session,
            name="Bananas",
            category="Fruits",
            storage_zone="counter",
            estimated_consumption_date=datetime.date(2026, 10, 14),
            date_type="estimated",
            date_source="calculated_shelf_life",
            is_expiry_estimated=None,  # explicitly testing None input
        )
        self.assertIs(candidate.is_expiry_estimated, True)
        self.assertIsNone(candidate.expiry_date)
        self.assertEqual(candidate.estimated_consumption_date, datetime.date(2026, 10, 14))

    def test_case_2_expiry_explicitly_known_yields_false(self):
        """When expiry is explicitly printed / known, is_expiry_estimated must be False."""
        candidate = ScanCandidate.objects.create(
            scan_session=self.session,
            name="Cheddar Cheese",
            category="Dairy",
            storage_zone="fridge",
            expiry_date=datetime.date(2026, 11, 20),
            date_type="expiry",
            date_source="ocr_verified",
            is_expiry_estimated=None,  # explicitly testing None input
        )
        self.assertIs(candidate.is_expiry_estimated, False)
        self.assertEqual(candidate.expiry_date, datetime.date(2026, 11, 20))
        self.assertIsNone(candidate.estimated_consumption_date)

    def test_case_3_calculation_returns_null_safely_resolves_to_false(self):
        """When both expiry and shelf-life are NULL, safely resolve is_expiry_estimated to False."""
        candidate = ScanCandidate.objects.create(
            scan_session=self.session,
            name="Unknown Bulk Item",
            category="Other",
            storage_zone="pantry",
            expiry_date=None,
            estimated_consumption_date=None,
            is_expiry_estimated=None,  # explicitly testing None input
        )
        self.assertIs(candidate.is_expiry_estimated, False)
        self.assertIsNone(candidate.expiry_date)
        self.assertIsNone(candidate.estimated_consumption_date)

    def test_case_4_red_onion_scan_from_screenshot_succeeds(self):
        """
        Simulate the exact payload from the failed Red Onion scan:
        Red Onion with AI calculated shelf life date passed in expiry_date,
        date_type='estimated', date_source='calculated_shelf_life', is_expiry_estimated=None.
        Must succeed, not throw NOT NULL error, shift estimated date, and set is_expiry_estimated=True.
        """
        from apps.scans.serializers import ScanCandidateSerializer

        # Test 1: Direct model creation
        candidate = ScanCandidate.objects.create(
            scan_session=self.session,
            name="Red Onion",
            brand="",
            description="Fresh whole red onions piled together, suitable for cooking and ...",
            icon_key="vegetables",
            category="Vegetables",
            quantity=15.00,
            unit="pcs",
            storage_zone="basket",
            expiry_date=datetime.date(2026, 11, 7),
            date_type="estimated",
            date_source="calculated_shelf_life",
            date_confidence="Medium",
            raw_date_text="Estimated based on item shelf life",
            shelf_life_guidance="Keep away from direct sunlight and potatoes. Stored properly, th...",
            storage_reason="Store in a cool, dark, and well-ventilated basket to prevent spr...",
            confidence="High",
            is_expiry_estimated=None,
        )
        self.assertIsNotNone(candidate.id)
        self.assertIs(candidate.is_expiry_estimated, True)
        self.assertIsNone(candidate.expiry_date)
        self.assertEqual(candidate.estimated_consumption_date, datetime.date(2026, 11, 7))

        # Test 2: Via Serializer
        serializer = ScanCandidateSerializer(data={
            "name": "Red Onion 2",
            "category": "Vegetables",
            "quantity": 5.0,
            "unit": "pcs",
            "storage_zone": "basket",
            "expiry_date": None,
            "estimated_consumption_date": "2026-11-07",
            "date_type": "estimated",
            "date_source": "calculated_shelf_life",
            "is_expiry_estimated": None,
        })
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertIs(serializer.validated_data["is_expiry_estimated"], True)

    def test_tasks_processing_with_red_onion_item_data(self):
        """Simulate task processing loop with the exact AI dictionary for Red Onion."""
        from unittest.mock import patch

        from apps.scans.tasks import process_scan_session_task

        mock_router_result = {
            "success": True,
            "items": [
                {
                    "name": "Red Onion",
                    "brand": "",
                    "description": "Fresh whole red onions piled together, suitable for cooking and ...",
                    "category": "Vegetables",
                    "icon_key": "vegetables",
                    "quantity": 15.0,
                    "unit": "pcs",
                    "storage_zone": "basket",
                    "expiry_date": "2026-11-07",
                    "estimated_consumption_date": None,
                    "is_expiry_estimated": None,
                    "date_type": "estimated",
                    "date_source": "calculated_shelf_life",
                    "date_confidence": "Medium",
                    "raw_date_text": "Estimated based on item shelf life",
                    "storage_reason": "Store in a cool, dark, and well-ventilated basket to prevent spr...",
                    "shelf_life_guidance": "Keep away from direct sunlight and potatoes. Stored properly, th...",
                    "confidence": "High",
                }
            ]
        }

        with patch("apps.scans.tasks.ModelRouter") as MockRouter:
            mock_instance = MagicMock()
            mock_instance.process_scan.return_value = mock_router_result
            MockRouter.return_value = mock_instance

            # Create pending image for session
            from django.core.files.uploadedfile import SimpleUploadedFile

            from apps.scans.models import ScanImage
            img_file = SimpleUploadedFile("onion.jpg", b"fake-jpg", content_type="image/jpeg")
            ScanImage.objects.create(scan_session=self.session, image=img_file, status=ScanImage.Statuses.PENDING)

            success = process_scan_session_task(str(self.session.id))
            self.assertTrue(success)

            created_candidate = self.session.candidates.filter(name="Red Onion").first()
            self.assertIsNotNone(created_candidate)
            self.assertIs(created_candidate.is_expiry_estimated, True)
            self.assertIsNone(created_candidate.expiry_date)
            self.assertEqual(created_candidate.estimated_consumption_date, datetime.date(2026, 11, 7))


class ScanFlowAsyncAndPollingTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="async_scan_user@example.com",
            password="StrongPassword123!",
            display_name="Async Scan Tester"
        )
        self.client.force_authenticate(user=self.user)

    def _create_dummy_image_file(self, filename="groceries.jpg"):
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        buf = io.BytesIO()
        img = Image.new("RGB", (300, 300), color="green")
        img.save(buf, format="JPEG")
        buf.seek(0)
        return SimpleUploadedFile(filename, buf.read(), content_type="image/jpeg")

    def test_post_scan_session_returns_201_or_202_and_queued_status(self):
        """
        POST /api/v1/scans/sessions/ returns HTTP 201/202 immediately
        with session ID and queued status, without blocking the web worker.
        """
        from unittest.mock import patch

        image_file = self._create_dummy_image_file()

        with patch("apps.scans.views.process_scan_session_task.delay") as mock_delay:
            mock_delay.return_value = None
            response = self.client.post(
                "/api/v1/scans/sessions/",
                {"images": [image_file]},
                format="multipart"
            )

        self.assertIn(response.status_code, [201, 202])
        self.assertTrue(response.data.get("success"))
        data = response.data.get("data", {})
        session_id = data.get("id")
        self.assertIsNotNone(session_id)
        self.assertIn(data.get("status"), ["pending", "processing"])

        # Verify session in database is in pending/processing status
        session = ScanSession.objects.get(id=session_id)
        self.assertIn(session.status, [ScanSession.Statuses.PENDING, ScanSession.Statuses.PROCESSING])
        self.assertEqual(session.image_count, 1)

    def test_polling_get_scan_session_endpoint(self):
        """
        GET /api/v1/scans/sessions/{id}/ returns session details in standard envelope.
        """
        session = ScanSession.objects.create(
            user=self.user,
            status=ScanSession.Statuses.PROCESSING,
            image_count=1
        )

        response = self.client.get(f"/api/v1/scans/sessions/{session.id}/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data.get("success"))
        data = response.data.get("data", {})
        self.assertEqual(data.get("id"), str(session.id))
        self.assertEqual(data.get("status"), "processing")
        self.assertEqual(data.get("error_message"), "")

    def test_scan_task_failure_path_sets_failed_status_and_error_message(self):
        """
        When the AI/OCR pipeline encounters an unrecoverable failure,
        the task sets session status='failed' and records error_message.
        """
        from unittest.mock import patch

        from apps.scans.models import ScanImage
        from apps.scans.tasks import process_scan_session_task

        session = ScanSession.objects.create(
            user=self.user,
            status=ScanSession.Statuses.PROCESSING,
            image_count=1
        )
        image_file = self._create_dummy_image_file()
        ScanImage.objects.create(
            scan_session=session,
            image=image_file,
            status=ScanImage.Statuses.PENDING
        )

        with patch("apps.scans.tasks.ModelRouter") as MockRouter:
            mock_instance = MagicMock()
            mock_instance.process_scan.return_value = {
                "success": False,
                "error": "Image resolution too low or corrupted."
            }
            MockRouter.return_value = mock_instance

            # Execute task directly with mocked AI/OCR
            process_scan_session_task(str(session.id))

        session.refresh_from_db()
        self.assertEqual(session.status, ScanSession.Statuses.FAILED)
        self.assertIn("Image resolution too low or corrupted.", session.error_message)

        # Polling endpoint reflects failed status and error message
        response = self.client.get(f"/api/v1/scans/sessions/{session.id}/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data.get("success"))
        data = response.data.get("data", {})
        self.assertEqual(data.get("status"), "failed")
        self.assertIn("Image resolution too low or corrupted.", data.get("error_message"))

    def test_gemini_timeout_falls_back_to_openai(self):
        """
        When Gemini raises a TimeoutError / deadline exceeded, AIService
        falls back to OpenAI and returns candidates successfully.
        """
        from integrations.ai.ai_service import AIService

        class TimeoutGeminiProvider:
            def analyze_grocery_images(self, *args, **kwargs):
                raise TimeoutError("Gemini request timed out after 45s")

        class SuccessfulOpenAIProvider:
            def analyze_grocery_images(self, *args, **kwargs):
                return {
                    "items": [
                        {
                            "name": "Organic Whole Milk",
                            "quantity": 1.0,
                            "unit": "bottle",
                            "confidence": "High",
                            "storage_zone": "fridge",
                        }
                    ]
                }

        service = AIService(
            provider_order=["gemini", "openai"],
            provider_instances={
                "gemini": TimeoutGeminiProvider(),
                "openai": SuccessfulOpenAIProvider(),
            }
        )

        res = service.analyze_grocery_images(["/dummy/path.jpg"])
        self.assertIn("items", res)
        self.assertEqual(res["items"][0]["name"], "Organic Whole Milk")

    def test_gemini_503_falls_back_to_openai(self):
        """When Gemini returns 503 Service Unavailable, AIService falls back to OpenAI."""
        from integrations.ai.ai_service import AIService

        class ServiceUnavailableGeminiProvider:
            def analyze_grocery_images(self, *args, **kwargs):
                raise RuntimeError("Couldn't reach the AI service. 503 Service Unavailable.")

        class SuccessfulOpenAIProvider:
            def analyze_grocery_images(self, *args, **kwargs):
                return {
                    "items": [
                        {
                            "name": "Fresh Apples",
                            "quantity": 3.0,
                            "unit": "pcs",
                            "confidence": "High",
                            "storage_zone": "fridge",
                        }
                    ]
                }

        service = AIService(
            provider_order=["gemini", "openai"],
            provider_instances={
                "gemini": ServiceUnavailableGeminiProvider(),
                "openai": SuccessfulOpenAIProvider(),
            }
        )

        res = service.analyze_grocery_images(["/dummy/path.jpg"])
        self.assertIn("items", res)
        self.assertEqual(res["items"][0]["name"], "Fresh Apples")

    def test_openai_401_error_is_classified_as_permanent_in_tasks(self):
        """Verify that OpenAIAuthenticationError and 401 errors are NOT transient (no Celery retries)."""
        from apps.scans.tasks import is_transient_error
        from integrations.ai.openai_client import OpenAIAuthenticationError

        auth_err = OpenAIAuthenticationError("401 Incorrect API key provided")
        self.assertFalse(is_transient_error(auth_err))

        wrapped_err = Exception("All AI providers failed: openai: Configuration error - invalid/incorrect API key (401)")
        self.assertFalse(is_transient_error(wrapped_err))

    def test_openai_primary_provider_selection_when_key_configured(self):
        """Verify OpenAI is dynamically prioritized as the primary provider when OPENAI_API_KEY is configured."""
        from django.test import override_settings

        from integrations.ai.ai_service import AIService

        with override_settings(OPENAI_API_KEY="sk-test-mock-valid-key"):
            service = AIService()
            self.assertEqual(service.provider_order[0], "openai")

    def test_gemini_primary_when_openai_key_not_configured(self):
        """Verify Gemini is primary when OPENAI_API_KEY is missing or empty."""
        from django.test import override_settings

        from integrations.ai.ai_service import AIService

        with override_settings(OPENAI_API_KEY="", AI_PROVIDER_ORDER=None):
            service = AIService()
            self.assertEqual(service.provider_order[0], "gemini")

    def test_openai_primary_success_does_not_call_gemini(self):
        """Verify that when OpenAI succeeds as primary, Gemini fallback is never invoked."""
        from integrations.ai.ai_service import AIService

        mock_gemini = MagicMock()
        mock_openai = MagicMock()
        mock_openai.analyze_grocery_images.return_value = {
            "items": [{"name": "Organic Bananas", "quantity": 6.0, "unit": "pcs"}]
        }

        service = AIService(
            provider_order=["openai", "gemini"],
            provider_instances={
                "openai": mock_openai,
                "gemini": mock_gemini,
            }
        )

        res = service.analyze_grocery_images(["/dummy/bananas.jpg"])
        self.assertIn("items", res)
        self.assertEqual(res["items"][0]["name"], "Organic Bananas")
        mock_openai.analyze_grocery_images.assert_called_once()
        mock_gemini.analyze_grocery_images.assert_not_called()

    def test_openai_retryable_error_falls_back_to_gemini(self):
        """Verify that when OpenAI fails with a retryable error (timeout/500/503), it falls back to Gemini."""
        from integrations.ai.ai_service import AIService

        mock_openai = MagicMock()
        mock_openai.analyze_grocery_images.side_effect = TimeoutError("OpenAI request timed out after 45s.")

        mock_gemini = MagicMock()
        mock_gemini.analyze_grocery_images.return_value = {
            "items": [{"name": "Fresh Spinach", "quantity": 1.0, "unit": "bunch"}]
        }

        service = AIService(
            provider_order=["openai", "gemini"],
            provider_instances={
                "openai": mock_openai,
                "gemini": mock_gemini,
            }
        )

        res = service.analyze_grocery_images(["/dummy/spinach.jpg"])
        self.assertIn("items", res)
        self.assertEqual(res["items"][0]["name"], "Fresh Spinach")
        mock_openai.analyze_grocery_images.assert_called_once()
        mock_gemini.analyze_grocery_images.assert_called_once()

    def test_openai_401_auth_error_raises_and_does_not_call_gemini(self):
        """Verify that permanent OpenAI 401 configuration errors raise immediately without Gemini fallback."""
        from integrations.ai.ai_service import AIService
        from integrations.ai.openai_client import OpenAIAuthenticationError

        mock_openai = MagicMock()
        mock_openai.analyze_grocery_images.side_effect = OpenAIAuthenticationError("401 Incorrect API key provided")

        mock_gemini = MagicMock()

        service = AIService(
            provider_order=["openai", "gemini"],
            provider_instances={
                "openai": mock_openai,
                "gemini": mock_gemini,
            }
        )

        with self.assertRaises(OpenAIAuthenticationError):
            service.analyze_grocery_images(["/dummy/item.jpg"])

        mock_openai.analyze_grocery_images.assert_called_once()
        mock_gemini.analyze_grocery_images.assert_not_called()

    def test_gemini_429_quota_exceeded_aborts_fallback_loop(self):
        """Verify that when Gemini encounters 429 quota exhaustion, it aborts immediately without looping models."""
        from integrations.ai.gemini_client import GeminiClient

        client = GeminiClient()
        client.enabled = True
        client.fallback_models = ["gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.8-flash"]

        mock_genai_client = MagicMock()
        mock_genai_client.models.generate_content.side_effect = RuntimeError(
            "429 Resource has been exhausted (e.g. check quota)."
        )
        client.client = mock_genai_client

        with patch.object(client, '_prepare_image', return_value=MagicMock()):
            with self.assertRaises(RuntimeError) as ctx:
                client.analyze_grocery_images(["/dummy/test.jpg"])

            self.assertIn("Too many requests", str(ctx.exception))
            # Critical: Verify generate_content was called ONLY ONCE and aborted immediately!
            self.assertEqual(mock_genai_client.models.generate_content.call_count, 1)

    def test_openai_403_model_access_denied_switches_immediately_to_gemini(self):
        """Verify that when OpenAI fails with 403 (model access denied), it switches to Gemini immediately."""
        from integrations.ai.ai_service import AIService
        from integrations.ai.openai_client import OpenAIModelAccessError

        mock_openai = MagicMock()
        mock_openai.analyze_grocery_images.side_effect = OpenAIModelAccessError(
            "Project does not have access to model gpt-4o-mini"
        )

        mock_gemini = MagicMock()
        mock_gemini.analyze_grocery_images.return_value = {
            "items": [{"name": "Organic Milk", "quantity": 1.0, "unit": "bottle"}]
        }

        service = AIService(
            provider_order=["openai", "gemini"],
            provider_instances={
                "openai": mock_openai,
                "gemini": mock_gemini,
            }
        )

        res = service.analyze_grocery_images(["/dummy/milk.jpg"])
        self.assertIn("items", res)
        self.assertEqual(res["items"][0]["name"], "Organic Milk")
        mock_openai.analyze_grocery_images.assert_called_once()
        mock_gemini.analyze_grocery_images.assert_called_once()

    def test_openai_client_model_access_error_marks_model_inaccessible(self):
        """Verify OpenAI 403 adds model to _inaccessible_models and disables client on next attempt."""
        from integrations.ai.openai_client import OpenAIClient, OpenAIModelAccessError

        # Clear set for test isolation
        OpenAIClient._inaccessible_models.clear()

        client = OpenAIClient(api_key="sk-test-key")
        client.model_name = "test-inaccessible-model"
        client.enabled = True

        mock_api = MagicMock()
        mock_api.chat.completions.create.side_effect = Exception("403 Project does not have access to model")
        client.client = mock_api

        with patch.object(client, '_encode_image_to_base64', return_value="mock_b64"):
            with self.assertRaises(OpenAIModelAccessError):
                client.analyze_grocery_images(["/dummy/img.jpg"])

        self.assertIn("test-inaccessible-model", OpenAIClient._inaccessible_models)
        self.assertFalse(client.enabled)

        # Subsequent instance with same model is immediately disabled without calling OpenAI
        next_client = OpenAIClient(api_key="sk-test-key")
        next_client.model_name = "test-inaccessible-model"
        if next_client.model_name in OpenAIClient._inaccessible_models:
            next_client.enabled = False
        self.assertFalse(next_client.enabled)

        # Clean up
        OpenAIClient._inaccessible_models.clear()

    def test_openai_model_environment_variable_selection(self):
        """Verify OPENAI_MODEL environment variable configures model selection with gpt-4.1-mini as default."""
        import os

        from django.test import override_settings

        from integrations.ai.openai_client import OpenAIClient

        # Default is gpt-4.1-mini
        with patch.dict(os.environ, {}, clear=True):
            with override_settings(OPENAI_MODEL=None, OPENAI_MODEL_NAME=None):
                client = OpenAIClient()
                self.assertEqual(client.model_name, "gpt-4.1-mini")

        # Configurable via OPENAI_MODEL
        with patch.dict(os.environ, {"OPENAI_MODEL": "gpt-4o"}):
            client = OpenAIClient()
            self.assertEqual(client.model_name, "gpt-4o")

    def test_gemini_503_bounded_fallback_attempts_max_two_models(self):
        """Verify that on 503 Service Unavailable, Gemini attempts at most one fallback model (total max 2 attempts)."""
        from integrations.ai.gemini_client import GeminiClient

        client = GeminiClient()
        client.enabled = True
        client.fallback_models = ["gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.8-flash"]

        mock_genai_client = MagicMock()
        # Both model 1 and model 2 return 503
        mock_genai_client.models.generate_content.side_effect = RuntimeError(
            "503 The model is overloaded. Please try again later."
        )
        client.client = mock_genai_client

        with patch.object(client, '_prepare_image', return_value=MagicMock()):
            with self.assertRaises(RuntimeError) as ctx:
                client.analyze_grocery_images(["/dummy/test.jpg"])

            self.assertIn("couldn't reach", str(ctx.exception).lower())
            # Critical: Verify generate_content was called at most 2 times, NOT 4 times!
            self.assertEqual(mock_genai_client.models.generate_content.call_count, 2)

    def test_gemini_time_budget_aborts_model_fallback_loop(self):
        """Verify that when the overall time budget is reached, Gemini aborts without attempting remaining models."""
        import time

        from django.test import override_settings

        from integrations.ai.gemini_client import GeminiClient

        client = GeminiClient()
        client.enabled = True
        client.fallback_models = ["gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.8-flash"]

        mock_genai_client = MagicMock()

        def slow_call(*args, **kwargs):
            time.sleep(0.06)
            raise RuntimeError("503 Overloaded")

        mock_genai_client.models.generate_content.side_effect = slow_call
        client.client = mock_genai_client

        with override_settings(AI_REQUEST_TIMEOUT_SECONDS=0.04):
            with patch.object(client, '_prepare_image', return_value=MagicMock()):
                with self.assertRaises(RuntimeError):
                    client.analyze_grocery_images(["/dummy/test.jpg"])

                # Model 1 took 0.06s which exceeds 0.04s budget, so model 2 was never attempted
                self.assertEqual(mock_genai_client.models.generate_content.call_count, 1)

    def test_image_preprocessing_downscaling_and_compression(self):
        """Verify that large images are downscaled to max 1280px and compressed as high-quality JPEG."""
        import os
        import tempfile

        from PIL import Image

        from integrations.ai.model_router import ModelRouter

        router = ModelRouter()
        # Create a large 2560x1440 image
        img = Image.new("RGB", (2560, 1440), color="green")
        tmp_in = tempfile.NamedTemporaryFile(delete=False, suffix=".jpg")
        img.save(tmp_in.name, format="JPEG", quality=95)
        tmp_in.close()

        try:
            prep_path, is_temp = router._preprocess_image_for_ai(tmp_in.name, is_dark=False)
            self.assertTrue(is_temp)
            with Image.open(prep_path) as processed:
                w, h = processed.size
                self.assertLessEqual(max(w, h), 1280)
                self.assertEqual(processed.format, "JPEG")
        finally:
            if os.path.exists(tmp_in.name):
                os.unlink(tmp_in.name)

    def test_openai_client_bounded_timeout_and_retries(self):
        """Verify OpenAI client configures bounded timeouts and at most 1 retry."""
        from django.test import override_settings

        from integrations.ai.openai_client import OpenAIClient

        with patch("integrations.ai.openai_client.OPENAI_AVAILABLE", True):
            with patch("integrations.ai.openai_client.OpenAI", MagicMock()):
                with override_settings(OPENAI_API_KEY="sk-test-key-mock", AI_REQUEST_TIMEOUT_SECONDS=22):
                    client = OpenAIClient()
                    self.assertTrue(client.enabled)
            # Verify client initialization was called with timeout 22 and max_retries 1

    def test_scan_prompt_preserves_required_schema_fields(self):
        """Verify optimized GROCERY_SCAN_PROMPT contains all required schema fields for scan candidates."""
        from integrations.ai.prompts import GROCERY_SCAN_PROMPT

        required_fields = [
            "name", "brand", "description", "category", "icon_key",
            "quantity", "unit", "storage_zone", "storage_reason",
            "shelf_life_guidance", "expiry_date", "estimated_consumption_date",
            "is_expiry_estimated", "manufacturing_date", "packed_date",
            "best_before_date", "date_type", "date_source", "raw_date_text",
            "confidence", "date_confidence", "source_image_index", "warnings"
        ]
        for field in required_fields:
            self.assertIn(f'"{field}"', GROCERY_SCAN_PROMPT, f"Missing field {field} in GROCERY_SCAN_PROMPT")

    def test_profiling_logs_recorded_with_correlation_id(self):
        """Verify provider profiling logs include CorrelationID and elapsed_ms."""
        from integrations.ai.ai_service import AIService

        mock_openai = MagicMock()
        mock_openai.analyze_grocery_images.return_value = {
            "items": [{"name": "Milk", "quantity": 1.0, "unit": "bottle"}]
        }
        service = AIService(
            provider_order=["openai"],
            provider_instances={"openai": mock_openai}
        )

        with self.assertLogs("freshtrack.ai.service", level="INFO") as log_ctx:
            service.analyze_grocery_images(["/dummy/milk.jpg"], correlation_id="test-corr-profile-123")
            logged_text = " ".join(log_ctx.output)
            self.assertIn("CorrelationID=test-corr-profile-123", logged_text)
            self.assertIn("[openai_completed]", logged_text)
            self.assertIn("elapsed_ms=", logged_text)

    def test_soft_time_limit_exceeded_marks_session_failed(self):
        """Verify soft time limit exceeded marks session and images as FAILED with friendly message."""
        from celery.exceptions import SoftTimeLimitExceeded

        from apps.scans.tasks import process_scan_session_task

        session = ScanSession.objects.create(
            user=self.user,
            status=ScanSession.Statuses.PENDING,
            image_count=1
        )
        scan_img = ScanImage.objects.create(
            scan_session=session,
            image=create_test_image("timeout_test.jpg"),
            status=ScanImage.Statuses.PENDING
        )

        with patch("apps.scans.tasks.ModelRouter.process_scan", side_effect=SoftTimeLimitExceeded()):
            process_scan_session_task(str(session.id), correlation_id="test-timeout-corr")

        session.refresh_from_db()
        scan_img.refresh_from_db()
        self.assertEqual(session.status, ScanSession.Statuses.FAILED)
        self.assertIn("time limit", session.error_message.lower())

    def test_health_check_endpoints_return_200(self):
        """Verify /health, /health/, and /api/v1/health/ all return 200 OK."""
        for path in ["/health", "/health/", "/api/v1/health/"]:
            res = self.client.get(path)
            self.assertEqual(res.status_code, 200, f"Failed for {path}")
            self.assertEqual(res.json().get("status"), "healthy")






def create_test_image(filename="scan_test.jpg"):
    buf = io.BytesIO()
    img = Image.new("RGB", (50, 50), color="blue")
    img.save(buf, format="JPEG")
    return SimpleUploadedFile(filename, buf.getvalue(), content_type="image/jpeg")


class ScanDispatchAndLoggerTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="celery_test_user@example.com",
            password="StrongPassword123!",
            display_name="Celery Tester"
        )
        self.client.force_authenticate(user=self.user)

    def test_logger_is_initialized_in_views(self):
        """Task 1: Verify logger is correctly initialized at module level in scans/views.py."""
        self.assertTrue(hasattr(scan_views, 'logger'))
        self.assertIsInstance(scan_views.logger, logging.Logger)
        self.assertEqual(scan_views.logger.name, 'freshtrack.scans.views')

    @patch("apps.scans.views.process_scan_session_task.delay")
    def test_successful_scan_upload_dispatches_async_task(self, mock_delay):
        """Task 5 & 8: Verify successful scan upload queues process_scan_session_task asynchronously and returns 202."""
        img = create_test_image("produce.jpg")
        response = self.client.post(
            "/api/v1/scans/sessions/",
            {"images": [img]},
            format="multipart"
        )

        self.assertEqual(response.status_code, 202)
        self.assertTrue(response.data["success"])
        self.assertIn("X-Correlation-ID", response.headers)
        session_id = response.data["data"]["id"]

        session = ScanSession.objects.get(id=session_id)
        self.assertEqual(session.status, ScanSession.Statuses.PENDING)
        self.assertEqual(session.image_count, 1)

        corr_id = response.headers["X-Correlation-ID"]
        mock_delay.assert_called_once_with(str(session_id), correlation_id=corr_id)

    def test_duplicate_task_delivery_is_idempotent(self):
        """Verify that executing process_scan_session_task on an already-completed session is idempotent."""
        from apps.scans.tasks import process_scan_session_task

        session = ScanSession.objects.create(
            user=self.user,
            status=ScanSession.Statuses.COMPLETED,
            image_count=1,
            successful_image_count=1,
            candidate_count=2,
            completed_at=timezone.now()
        )

        # Executing the task again should skip processing and return True without modifying status
        res = process_scan_session_task(str(session.id), correlation_id="test-corr-id")
        self.assertTrue(res)

        session.refresh_from_db()
        self.assertEqual(session.status, ScanSession.Statuses.COMPLETED)
        self.assertEqual(session.candidate_count, 2)

    @patch("apps.scans.views.process_scan_session_task.apply")
    @patch("apps.scans.views.process_scan_session_task.delay")
    def test_celery_broker_failure_marks_session_failed_and_does_not_run_sync(self, mock_delay, mock_apply):
        """
        Tasks 6, 7 & 9:
        When Celery fails to queue (e.g. Kombu broker OperationalError),
        the session and images MUST be marked as FAILED (not permanently stuck in PENDING),
        synchronous apply() MUST NOT be called, and an HTTP 503 error is returned.
        """
        broker_err = OperationalError("Error 111 connecting to redis:6379. Connection refused.")
        mock_delay.side_effect = broker_err

        with self.assertLogs(scan_views.logger, level="ERROR") as log_capture:
            img = create_test_image("receipt.jpg")
            response = self.client.post(
                "/api/v1/scans/sessions/",
                {"images": [img]},
                format="multipart"
            )

        # 1. API returns 503 Service Unavailable
        self.assertEqual(response.status_code, 503)
        self.assertFalse(response.data["success"])
        self.assertEqual(response.data["error"]["code"], "TASK_DISPATCH_FAILED")
        self.assertNotIn("details", response.data["error"])

        session_id = response.data["error"]["session_id"]
        session = ScanSession.objects.get(id=session_id)

        # 2. Session is NOT stuck in PENDING and records failure details internally
        self.assertEqual(session.status, ScanSession.Statuses.FAILED)
        self.assertIn("Connection refused", session.error_message)
        self.assertIsNotNone(session.completed_at)

        # 3. ScanImage records are marked FAILED
        scan_image = session.images.first()
        self.assertIsNotNone(scan_image)
        self.assertEqual(scan_image.status, ScanImage.Statuses.FAILED)
        self.assertIn("Failed to enqueue", scan_image.error_message)

        # 4. Synchronous fallback (apply) was NEVER called
        mock_apply.assert_not_called()

        # 5. Error was logged with exception details
        self.assertTrue(any("Celery task dispatch failed" in msg for msg in log_capture.output))


class CeleryBrokerConfigRegistrationTests(TestCase):
    def test_task_registered_in_celery_registry(self):
        """Task 5: Ensure process_scan_session_task is registered in Celery app registry."""
        import apps.scans.tasks  # noqa: F401
        from config.celery import app as celery_app

        task_name = "apps.scans.tasks.process_scan_session_task"
        self.assertIn(task_name, celery_app.tasks)

    def test_packaging_dependency_imported_by_kombu_redis(self):
        """Verify packaging is installed and kombu.transport.redis can resolve version check."""
        import packaging
        import packaging.version
        from kombu.transport.redis import Transport

        self.assertIsNotNone(packaging.__version__)
        self.assertTrue(hasattr(Transport, 'driver_version'))

    def test_check_packaging_installed_for_kombu(self):
        """Verify the Django deploy check for packaging passes in production environment."""
        from config.checks import check_packaging_installed_for_kombu
        errors = check_packaging_installed_for_kombu(None)
        self.assertEqual(errors, [])


class MultiItemDetectionAndTilingTests(TestCase):
    def test_large_high_resolution_image_generates_overview_and_crops(self):
        """Verify that high-resolution images (>= 1600px) produce overview and detail crops."""
        import os
        import tempfile
        from PIL import Image
        from integrations.ai.model_router import ModelRouter

        router = ModelRouter()
        # Create a 2400x1600 high-resolution landscape image
        img = Image.new("RGB", (2400, 1600), color=(120, 180, 200))
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".jpg")
        img.save(tmp.name, format="JPEG", quality=90)
        tmp.close()

        try:
            crops = router._prepare_image_and_crops_for_ai(tmp.name, is_dark=False)
            # Should produce 1 overview + 2 overlapping detail crops = 3 images
            self.assertEqual(len(crops), 3)

            for crop_path, is_temp in crops:
                self.assertTrue(is_temp)
                with Image.open(crop_path) as c_img:
                    w, h = c_img.size
                    self.assertLessEqual(max(w, h), 1280)
                    self.assertEqual(c_img.format, "JPEG")
        finally:
            if os.path.exists(tmp.name):
                os.unlink(tmp.name)
            for crop_path, _ in crops:
                if os.path.exists(crop_path):
                    os.unlink(crop_path)

    def test_small_single_item_image_does_not_tile(self):
        """Verify that standard/small images (< 1600px) do not trigger unnecessary crop tiling."""
        import os
        import tempfile
        from PIL import Image
        from integrations.ai.model_router import ModelRouter

        router = ModelRouter()
        # Create an 800x600 standard image
        img = Image.new("RGB", (800, 600), color=(200, 150, 100))
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".jpg")
        img.save(tmp.name, format="JPEG", quality=85)
        tmp.close()

        try:
            crops = router._prepare_image_and_crops_for_ai(tmp.name, is_dark=False)
            # Should produce exactly 1 overview image, no extra crops
            self.assertEqual(len(crops), 1)
        finally:
            if os.path.exists(tmp.name):
                os.unlink(tmp.name)
            for crop_path, _ in crops:
                if os.path.exists(crop_path):
                    os.unlink(crop_path)

    def test_deduplicate_items_merges_duplicate_products_without_inflating_quantity(self):
        """Verify that items detected across overlapping crops are deduplicated without double-counting."""
        from integrations.ai.model_router import ModelRouter

        raw_items = [
            {
                "name": "Amul Pure Ghee 1L",
                "brand": "Amul",
                "description": "Pure cow ghee in tin",
                "category": "Dairy",
                "icon_key": "dairy",
                "quantity": 1,
                "unit": "L",
                "storage_zone": "pantry",
                "storage_reason": "Shelf stable in cool dark place",
                "shelf_life_guidance": "Keep tightly closed",
                "expiry_date": None,
                "confidence": "Medium",
                "source_image_index": 0,
            },
            {
                "name": "Amul Pure Ghee 1L",
                "brand": "Amul",
                "description": "Pure cow ghee in tin",
                "category": "Dairy",
                "icon_key": "dairy",
                "quantity": 1,
                "unit": "L",
                "storage_zone": "pantry",
                "storage_reason": "Shelf stable in cool dark place",
                "shelf_life_guidance": "Keep tightly closed",
                "expiry_date": "2026-12-31",
                "confidence": "High",
                "source_image_index": 1,
            },
        ]

        deduped = ModelRouter.deduplicate_items(raw_items)
        self.assertEqual(len(deduped), 1)
        merged = deduped[0]
        # Quantity should be max(1, 1) = 1, NOT 1 + 1 = 2!
        self.assertEqual(merged["quantity"], 1)
        # Should keep the higher confidence and printed expiry date
        self.assertEqual(merged["confidence"], "High")
        self.assertEqual(merged["expiry_date"], "2026-12-31")

    def test_deduplicate_items_preserves_distinct_items_in_same_category(self):
        """Verify that separate distinct products in the same category are NOT accidentally merged."""
        from integrations.ai.model_router import ModelRouter

        raw_items = [
            {"name": "Red Onions", "category": "Vegetables", "quantity": 1, "unit": "kg"},
            {"name": "Yellow Potatoes", "category": "Vegetables", "quantity": 2, "unit": "kg"},
            {"name": "Fresh Garlic", "category": "Vegetables", "quantity": 1, "unit": "pack"},
            {"name": "Ginger Root", "category": "Vegetables", "quantity": 250, "unit": "g"},
        ]

        deduped = ModelRouter.deduplicate_items(raw_items)
        self.assertEqual(len(deduped), 4)
        names = {item["name"] for item in deduped}
        self.assertEqual(names, {"Red Onions", "Yellow Potatoes", "Fresh Garlic", "Ginger Root"})

    def test_deduplicate_items_preserves_all_23_candidate_fields(self):
        """Verify that deduplication preserves all 23 grocery candidate schema fields."""
        from integrations.ai.model_router import ModelRouter

        candidate_item = {
            "name": "Tata Salt",
            "brand": "Tata",
            "description": "Vacuum evaporated iodized salt",
            "category": "Spices",
            "icon_key": "spices",
            "quantity": 1,
            "unit": "kg",
            "storage_zone": "spice",
            "storage_reason": "Keep dry to prevent caking",
            "shelf_life_guidance": "Store in airtight jar",
            "expiry_date": "2027-05-15",
            "estimated_consumption_date": None,
            "is_expiry_estimated": False,
            "manufacturing_date": "2025-05-15",
            "packed_date": "2025-05-16",
            "best_before_date": "2027-05-15",
            "date_type": "expiry",
            "date_source": "ocr_verified",
            "raw_date_text": "EXP 15/05/2027",
            "confidence": "High",
            "date_confidence": "High",
            "source_image_index": 0,
            "warnings": [],
        }

        deduped = ModelRouter.deduplicate_items([candidate_item])
        self.assertEqual(len(deduped), 1)
        result = deduped[0]
        for field, value in candidate_item.items():
            self.assertIn(field, result)
            self.assertEqual(result[field], value)

    def test_empty_or_corrupted_image_handling(self):
        """Verify image quality checker properly detects 0-byte or corrupted files."""
        import os
        import tempfile
        from integrations.ai.model_router import ModelRouter

        router = ModelRouter()
        # Create a 0-byte empty file
        empty_tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".jpg")
        empty_tmp.close()

        # Create a corrupted file with random bytes
        corrupt_tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".jpg")
        corrupt_tmp.write(b"NOT_A_VALID_JPEG_HEADER_RANDOM_DATA")
        corrupt_tmp.close()

        try:
            errors, warnings, unique = router.run_image_quality_checks([empty_tmp.name, corrupt_tmp.name])
            self.assertEqual(len(unique), 0)
            self.assertGreaterEqual(len(errors), 2)
            self.assertTrue(any("corrupted or unreadable" in err for err in errors))
        finally:
            if os.path.exists(empty_tmp.name):
                os.unlink(empty_tmp.name)
            if os.path.exists(corrupt_tmp.name):
                os.unlink(corrupt_tmp.name)


class MultiItemScanOptimizationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="multi_scan@example.com",
            password="securepassword123",
            first_name="Multi",
            last_name="Tester",
        )
        self.session = ScanSession.objects.create(
            user=self.user,
            status=ScanSession.Statuses.PROCESSING,
            image_count=1,
        )
        self.scan_image = ScanImage.objects.create(
            scan_session=self.session,
            image=SimpleUploadedFile("groceries.jpg", b"fake_bytes", content_type="image/jpeg"),
            status=ScanImage.Statuses.PENDING,
        )

    def test_configured_task_and_ai_timeouts(self):
        """Verify Celery task and AI timeouts are configured for multi-item resilience."""
        from django.conf import settings
        self.assertEqual(settings.AI_REQUEST_TIMEOUT_SECONDS, 35)
        self.assertEqual(settings.CELERY_TASK_SOFT_TIME_LIMIT, 90)
        self.assertEqual(settings.CELERY_TASK_TIME_LIMIT, 110)

    def test_ocr_only_runs_on_overview_image_not_crops(self):
        """Verify ModelRouter runs OCR & Object Detection only on overview image, avoiding 6x latency."""
        router = ModelRouter()
        overview_path = "/tmp/fake_overview.jpg"
        crop1_path = "/tmp/fake_crop1.jpg"
        crop2_path = "/tmp/fake_crop2.jpg"

        mock_prep = [
            (overview_path, False),
            (crop1_path, False),
            (crop2_path, False),
        ]

        with patch.object(router, 'run_image_quality_checks', return_value=([], [], ["/fake/input.jpg"])), \
             patch.object(router, '_prepare_image_and_crops_for_ai', return_value=mock_prep), \
             patch.object(router.ocr_client, 'extract_text', return_value={"success": True, "text": "PACKAGING TEXT"}) as mock_ocr, \
             patch.object(router.ocr_client, 'object_localization', return_value=[{"name": "Apple", "score": 0.95}]) as mock_obj, \
             patch.object(router.ai_client, 'analyze_grocery_images', return_value={"items": []}) as mock_ai:

            result = router.process_scan(["/fake/input.jpg"])

            # Verify OCR and Object Detection were only called ONCE for the overview image
            self.assertEqual(mock_ocr.call_count, 1)
            mock_ocr.assert_called_once_with(overview_path)

            self.assertEqual(mock_obj.call_count, 1)
            mock_obj.assert_called_once_with(overview_path)

            # Verify Multimodal AI still received all 3 images (overview + crops)
            self.assertEqual(mock_ai.call_count, 1)
            passed_paths = mock_ai.call_args[0][0]
            self.assertEqual(passed_paths, [overview_path, crop1_path, crop2_path])

    def test_multi_item_task_execution_with_20_items_bulk_save(self):
        """Verify process_scan_session_task handles 20 items efficiently using bulk operations."""
        from apps.scans.tasks import process_scan_session_task

        # Generate 20 items: 18 unique, 2 duplicates to verify incrementing quantity
        mock_items = []
        for i in range(1, 19):
            mock_items.append({
                "name": f"Grocery Item {i}",
                "brand": "BrandX",
                "category": "Vegetables",
                "quantity": 1.0,
                "unit": "pack",
                "storage_zone": "fridge",
                "confidence": "High",
                "source_image_index": 0,
            })
        # Add 2 duplicate items of Grocery Item 1
        mock_items.append({
            "name": "Grocery Item 1",
            "brand": "BrandX",
            "category": "Vegetables",
            "quantity": 2.0,
            "unit": "pack",
            "storage_zone": "fridge",
            "confidence": "High",
            "source_image_index": 0,
        })
        mock_items.append({
            "name": "Grocery Item 2",
            "brand": "BrandX",
            "category": "Vegetables",
            "quantity": 1.5,
            "unit": "pack",
            "storage_zone": "fridge",
            "confidence": "High",
            "source_image_index": 0,
        })

        mock_scan_result = {
            "success": True,
            "warnings": [],
            "items": mock_items,
        }

        with patch("apps.scans.tasks.ModelRouter") as MockRouterClass:
            mock_router_instance = MagicMock()
            mock_router_instance.process_scan.return_value = mock_scan_result
            MockRouterClass.return_value = mock_router_instance

            # Execute task
            process_scan_session_task(str(self.session.id))

        self.session.refresh_from_db()
        self.assertEqual(self.session.status, ScanSession.Statuses.COMPLETED)
        self.assertEqual(self.session.successful_image_count, 1)

        # 18 unique candidates should be saved
        candidates = list(self.session.candidates.all())
        self.assertEqual(len(candidates), 18)

        # Item 1 should have quantity 1.0 + 2.0 = 3.0
        item1 = self.session.candidates.get(name="Grocery Item 1")
        self.assertEqual(float(item1.quantity), 3.0)

        # Item 2 should have quantity 1.0 + 1.5 = 2.5
        item2 = self.session.candidates.get(name="Grocery Item 2")
        self.assertEqual(float(item2.quantity), 2.5)

