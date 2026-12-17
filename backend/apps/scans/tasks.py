import datetime
import logging

from celery import shared_task
from celery.exceptions import Retry, SoftTimeLimitExceeded
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from integrations.ai.gemini_client import AIContentBlockedError
from integrations.ai.model_router import ModelRouter
from integrations.ai.openai_client import OpenAIAuthenticationError, OpenAIModelAccessError

from .models import ScanCandidate, ScanImage, ScanSession

logger = logging.getLogger('freshtrack.scans.tasks')


def is_transient_error(exc: Exception) -> bool:
    """
    Distinguishes transient/retryable errors (rate limits, 429, 5xx, network timeouts,
    retryable google.api_core exceptions) from permanent errors (bad image, schema violation,
    safety block, authentication/configuration failure).
    """
    if isinstance(exc, (AIContentBlockedError, OpenAIAuthenticationError, OpenAIModelAccessError)):
        return False

    # Check for google-api-core retryable exceptions
    try:
        from google.api_core import exceptions as google_exceptions
        retryable_google = (
            google_exceptions.ResourceExhausted,      # 429
            google_exceptions.ServiceUnavailable,     # 503
            google_exceptions.DeadlineExceeded,       # 504 / timeout
            google_exceptions.InternalServerError,    # 500
            google_exceptions.BadGateway,             # 502
            google_exceptions.GatewayTimeout,
        )
        if isinstance(exc, retryable_google):
            return True
        non_retryable_google = (
            google_exceptions.InvalidArgument,        # 400
            google_exceptions.PermissionDenied,       # 403
            google_exceptions.Unauthenticated,        # 401
            google_exceptions.NotFound,               # 404
        )
        if isinstance(exc, non_retryable_google):
            return False
    except ImportError:
        pass

    # Built-in network / timeout exceptions
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True

    status_code = getattr(exc, 'status_code', None) or getattr(exc, 'code', None)
    if status_code in (400, 401, 403, 404):
        return False
    if status_code in (429, 500, 502, 503, 504):
        return True

    msg = str(exc).lower()

    # Permanent authentication & configuration failures (never retry)
    auth_config_indicators = [
        'authenticationerror', 'openaiauthenticationerror', 'openaimodelaccesserror',
        'does not have access to model', 'model_not_found', 'incorrect api key',
        'invalid api key', 'api_key_invalid', 'unauthenticated', 'invalid_api_key',
        'unauthorized', 'permissiondenied', 'configuration error', '401', '403'
    ]
    if any(ind in msg for ind in auth_config_indicators):
        return False

    # Permanent failure indicators (do not retry)
    permanent_indicators = [
        'blocked by safety', 'blocked by content', 'content filters',
        'corrupted', 'unreadable', 'resolution is too low', 'exceeds size limit',
        'duplicate image', 'no valid images', 'image file does not exist',
        'invalid argument', 'schema validation', 'jsondecodeerror'
    ]
    if any(ind in msg for ind in permanent_indicators):
        return False

    transient_indicators = [
        '429', 'rate limit', 'quota', 'resource_exhausted', 'resource exhausted',
        'timeout', 'timed out', 'deadline exceeded', '503', '502', '500',
        'service unavailable', 'temporarily unavailable', 'connection error',
        'connection reset', 'try again', 'server error'
    ]
    if any(ind in msg for ind in transient_indicators):
        return True

    return False


@shared_task(bind=True, max_retries=1, default_retry_delay=5)
def process_scan_session_task(self, session_id=None, correlation_id=None, **kwargs):
    # Support both task.delay(session_id) and direct thread execution
    if session_id is None and isinstance(self, (str, int)):
        session_id = str(self)

    import uuid
    if not correlation_id:
        correlation_id = kwargs.get('correlation_id') or str(uuid.uuid4())

    task_id = getattr(getattr(self, 'request', None), 'id', 'direct_thread')

    import time

    from django.db import connection

    # Ensure clean database connection in thread context
    connection.close_if_unusable_or_obsolete()

    start_time = time.time()
    logger.info(
        f"[celery_task_started] CorrelationID={correlation_id} session_id={session_id} task_id={task_id}"
    )
    try:
        session = ScanSession.objects.get(id=session_id)
    except ScanSession.DoesNotExist:
        logger.error(f"[scan_failed] CorrelationID={correlation_id} Scan session {session_id} does not exist.")
        return False

    images = session.images.filter(status=ScanImage.Statuses.PENDING)
    if not images.exists():
        logger.info(
            f"[idempotency_skip] CorrelationID={correlation_id} session_id={session_id} has no pending images. Skipping duplicate execution."
        )
        if session.status != ScanSession.Statuses.COMPLETED:
            session.status = ScanSession.Statuses.COMPLETED
            session.completed_at = timezone.now()
            session.save(update_fields=['status', 'completed_at'])
        return True

    session.status = ScanSession.Statuses.PROCESSING
    session.save(update_fields=['status'])

    # 1. Instantiate the AI / OCR pipeline orchestrator (supports both local and remote storage)
    import contextlib
    from common.storage_utils import materialize_field_file

    router = ModelRouter()
    image_list = list(images)

    successful_count = 0
    failed_count = 0
    candidate_count = 0
    last_error_message = ""

    try:
        # 2. Process all images through the router pipeline
        with contextlib.ExitStack() as stack:
            image_paths = [stack.enter_context(materialize_field_file(img.image)) for img in image_list]
            image_paths = [p for p in image_paths if p]

            t_ai_start = time.time()
            logger.info(f"[ai_started] CorrelationID={correlation_id} session_id={session_id} image_count={len(image_paths)}")
            result = router.process_scan(image_paths, correlation_id=correlation_id, session_id=session_id)
            t_ai = time.time() - t_ai_start

        if not result.get("success"):
            raise Exception(result.get("error", "Scan processing failed."))

        items = result.get("items", [])
        logger.info(f"[ai_completed] CorrelationID={correlation_id} session_id={session_id} elapsed_ms={int(t_ai * 1000)} items={len(items)}")

        # 3. Create ScanCandidate objects inside a transaction
        db_start = time.time()
        with transaction.atomic():
            def safe_str(val, default=''):
                if val is None:
                    return default
                return str(val).strip()

            def parse_date_str(d_str):
                if not d_str:
                    return None
                d_str = str(d_str).strip()
                for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y', '%m/%d/%Y', '%Y/%m/%d'):
                    try:
                        return datetime.datetime.strptime(d_str[:10], fmt).date()
                    except (ValueError, TypeError):
                        pass
                try:
                    from dateutil import parser as date_parser
                    return date_parser.parse(d_str).date()
                except Exception:
                    return None

            # Map items to source images. The AI may return a 'source_image_index'
            # field per item. If not present, distribute items evenly across images.
            image_list = list(images)  # Materialize queryset for index access
            existing_candidates_map = {
                (
                    c.name.strip().lower(),
                    (c.brand or '').strip().lower(),
                    (c.unit or '').strip().lower(),
                ): c
                for c in session.candidates.all()
            }
            new_candidates = []
            updated_candidates_map = {}
            for idx, item_data in enumerate(items):
                # Use AI-provided source_image_index if available, else distribute evenly
                source_idx = item_data.get('source_image_index')
                if source_idx is not None and isinstance(source_idx, int) and 0 <= source_idx < len(image_list):
                    source_image = image_list[source_idx]
                elif len(image_list) == 1:
                    source_image = image_list[0]
                else:
                    # Distribute items across images proportionally
                    source_image = image_list[min(idx, len(image_list) - 1)]

                # Normalize enums and bounds
                quantity = 1.0
                try:
                    quantity = float(item_data.get('quantity', 1.0))
                    if quantity <= 0:
                        quantity = 1.0
                except (ValueError, TypeError):
                    pass

                item_name = safe_str(item_data.get('name'), 'Unknown Item')[:150]
                item_category = safe_str(item_data.get('category'), 'Vegetables')[:100]

                zone = safe_str(item_data.get('storage_zone'), 'pantry').lower()
                allowed_zones = ['fridge', 'freezer', 'pantry', 'counter', 'cabinet', 'basket', 'spice']
                if zone not in allowed_zones:
                    zone = 'pantry'

                raw_icon = safe_str(item_data.get('icon_key'), 'grocery').lower()
                allowed_icons = ['vegetables', 'fruits', 'dairy', 'grains', 'beverage', 'spices', 'grocery']
                icon_key = raw_icon if raw_icon in allowed_icons else 'grocery'

                warnings_list = item_data.get('warnings')
                if not isinstance(warnings_list, list):
                    warnings_list = []

                # Intelligent storage zone placement: Carbonated drinks & beverages MUST be in fridge
                is_beverage_or_carbonated = (
                    item_category.lower() in ['beverages', 'beverage'] or
                    any(k in item_name.lower() for k in [
                        'carbonated', 'soda', 'coke', 'coca-cola', 'pepsi', 'sprite',
                        'fanta', 'thums up', 'limca', 'mountain dew', '7up', 'dr pepper',
                        'cold drink', 'soft drink', 'sparkling water', 'tonic water',
                        'energy drink', 'red bull', 'sting', 'monster', 'beer'
                    ])
                )
                if is_beverage_or_carbonated:
                    if item_category.lower() not in ['beverages', 'beverage']:
                        item_category = 'Beverages'
                    zone = 'fridge'
                    icon_key = 'beverage'

                # Smart Unit Classification Service:
                # Determines correct unit based on metadata, package size, category, and product name.
                from apps.groceries.unit_classifier import classify_product_unit
                ai_unit_raw = safe_str(item_data.get('unit'), '').lower()
                ai_conf_raw = safe_str(item_data.get('confidence'), 'High')
                unit_classification = classify_product_unit(
                    product_name=item_name,
                    category=item_category,
                    explicit_quantity_str=safe_str(item_data.get('quantity_str'), ''),
                    ai_predicted_unit=ai_unit_raw,
                    ai_confidence=ai_conf_raw,
                    source='camera_ai'
                )

                final_unit = unit_classification['unit']
                final_unit_category = unit_classification['unit_category']
                final_package_type = unit_classification['package_type']
                final_net_value = unit_classification['net_content_value']
                final_net_unit = unit_classification['net_content_unit']
                final_package_count = unit_classification['package_count']
                final_unit_conf = unit_classification['unit_confidence']

                # Use parsed quantity or default from classification
                if quantity <= 1.0 and unit_classification['quantity'] > 1.0:
                    quantity = unit_classification['quantity']
                elif quantity > 1.0 and unit_classification['unit_category'] == 'package':
                    final_package_count = int(quantity)

                # Resolve expiry date semantics: distinguish printed date from estimated consumption
                expiry_dt = parse_date_str(item_data.get('expiry_date'))
                estimated_dt = parse_date_str(item_data.get('estimated_consumption_date'))
                raw_is_estimated = item_data.get('is_expiry_estimated')
                date_type_val = safe_str(item_data.get('date_type'), 'unknown')[:30]
                date_src_val = safe_str(item_data.get('date_source'), 'unknown')[:30]
                raw_date_val = safe_str(item_data.get('raw_date_text'), '')
                date_conf_val = safe_str(item_data.get('date_confidence'), 'Low')[:20]
                shelf_guidance_val = safe_str(item_data.get('shelf_life_guidance'), '')

                is_flagged_estimated = (
                    date_type_val == 'estimated' or
                    date_src_val == 'calculated_shelf_life' or
                    raw_is_estimated is True
                )

                if is_flagged_estimated:
                    is_estimated = True
                    if estimated_dt is None and expiry_dt is not None:
                        estimated_dt = expiry_dt
                        expiry_dt = None
                    date_type_val = 'estimated'
                    date_src_val = 'calculated_shelf_life'
                    if estimated_dt is None:
                        from apps.groceries.prediction_engine import (
                            calculate_item_shelf_life,
                        )
                        real_shelf_days = calculate_item_shelf_life(item_name, item_category, zone)
                        if real_shelf_days:
                            estimated_dt = timezone.now().date() + datetime.timedelta(days=real_shelf_days)
                            raw_date_val = raw_date_val or f"Estimated ~{real_shelf_days} days shelf life ({zone})"
                            if not shelf_guidance_val:
                                shelf_guidance_val = f"Estimated {real_shelf_days} days shelf life based on optimal {zone} storage."
                        else:
                            estimated_dt = None
                            is_estimated = False
                elif expiry_dt is not None:
                    # Packaging has a printed expiry date
                    is_estimated = False
                    estimated_dt = None
                    if date_src_val == 'unknown':
                        date_src_val = 'ocr_verified'
                else:
                    # No printed packaging date exists -> compute estimated shelf life
                    from apps.groceries.prediction_engine import (
                        calculate_item_shelf_life,
                    )
                    real_shelf_days = calculate_item_shelf_life(item_name, item_category, zone)
                    if real_shelf_days:
                        is_estimated = True
                        expiry_dt = None
                        estimated_dt = timezone.now().date() + datetime.timedelta(days=real_shelf_days)
                        date_type_val = 'estimated'
                        date_src_val = 'calculated_shelf_life'
                        date_conf_val = 'Medium'
                        raw_date_val = raw_date_val or f"Estimated ~{real_shelf_days} days shelf life ({zone})"
                        if not shelf_guidance_val:
                            shelf_guidance_val = f"Estimated {real_shelf_days} days shelf life based on optimal {zone} storage."
                    else:
                        is_estimated = False
                        expiry_dt = None
                        estimated_dt = None

                is_estimated = bool(is_estimated)

                # In-memory candidate lookup and deduplication
                lookup_key = (
                    item_name.strip().lower(),
                    safe_str(item_data.get('brand'), '')[:100].strip().lower(),
                    final_unit.strip().lower(),
                )
                existing = existing_candidates_map.get(lookup_key)

                if existing:
                    existing.quantity = float(existing.quantity) + float(quantity)
                    if final_package_count and existing.package_count:
                        existing.package_count += final_package_count
                    if getattr(existing, 'pk', None):
                        updated_candidates_map[existing.pk] = existing
                else:
                    new_cand = ScanCandidate(
                        scan_session=session,
                        source_image=source_image,
                        name=item_name,
                        brand=safe_str(item_data.get('brand'), '')[:100],
                        description=safe_str(item_data.get('description'), '') or f"Fresh {item_name} stored in {zone}.",
                        icon_key=icon_key[:50],
                        category=item_category,
                        quantity=quantity,
                        unit=final_unit[:20],
                        unit_category=final_unit_category,
                        package_type=final_package_type,
                        net_content_value=final_net_value,
                        net_content_unit=final_net_unit,
                        package_count=final_package_count,
                        identification_source='camera_ai',
                        unit_confidence=final_unit_conf,
                        storage_zone=zone[:20],
                        expiry_date=expiry_dt,
                        estimated_consumption_date=estimated_dt,
                        is_expiry_estimated=is_estimated,
                        manufacturing_date=parse_date_str(item_data.get('manufacturing_date')),
                        packed_date=parse_date_str(item_data.get('packed_date')),
                        best_before_date=parse_date_str(item_data.get('best_before_date')),
                        date_type=date_type_val,
                        date_source=date_src_val,
                        date_confidence=date_conf_val,
                        raw_date_text=raw_date_val,
                        storage_reason=safe_str(item_data.get('storage_reason'), '') or (
                            "Keep chilled in refrigerator to preserve carbonation and refreshing fizz."
                            if is_beverage_or_carbonated else ""
                        ),
                        shelf_life_guidance=shelf_guidance_val or (
                            "Store upright in refrigerator at 2-5°C. Never freeze carbonated cans or glass bottles."
                            if is_beverage_or_carbonated else ""
                        ),
                        confidence=safe_str(item_data.get('confidence'), 'High')[:20],
                    )
                    new_candidates.append(new_cand)
                    existing_candidates_map[lookup_key] = new_cand
                    candidate_count += 1

            if updated_candidates_map:
                ScanCandidate.objects.bulk_update(
                    list(updated_candidates_map.values()),
                    ['quantity', 'package_count']
                )

            if new_candidates:
                ScanCandidate.objects.bulk_create(new_candidates)

            # Mark all processed images as completed in a single query
            successful_count = images.update(status=ScanImage.Statuses.COMPLETED)

        db_duration = time.time() - db_start
        logger.info(
            f"[scan_result_saved] CorrelationID={correlation_id} session_id={session_id} "
            f"candidates={candidate_count} deduplicated={len(existing_candidates_map) - candidate_count} "
            f"db_elapsed_ms={int(db_duration * 1000)}"
        )

    except SoftTimeLimitExceeded:
        soft_limit = getattr(settings, 'CELERY_TASK_SOFT_TIME_LIMIT', 60)
        logger.error(f"[scan_failed] CorrelationID={correlation_id} session_id={session_id} exceeded soft time limit ({soft_limit}s).")
        last_error_message = "Scan processing exceeded the time limit. Please try again with a single clear photo."
        failed_count = images.update(status=ScanImage.Statuses.FAILED, error_message=last_error_message)

    except Exception as e:
        retries = getattr(getattr(self, 'request', None), 'retries', 0)
        max_retries = getattr(self, 'max_retries', 3)
        if is_transient_error(e) and retries < max_retries and hasattr(self, 'retry'):
            countdown = (2 ** retries) * 10
            logger.warning(
                f"[transient_retry] CorrelationID={correlation_id} session_id={session_id} (attempt {retries + 1}/{max_retries}): {e}. "
                f"Retrying in {countdown}s with exponential backoff..."
            )
            connection.close_if_unusable_or_obsolete()
            raise self.retry(exc=e, countdown=countdown)

        logger.error(
            f"[scan_failed] CorrelationID={correlation_id} Permanent error or max retries exceeded for session {session_id}: {e!s}",
            exc_info=True
        )
        last_error_message = str(e)
        failed_count = images.update(status=ScanImage.Statuses.FAILED, error_message=str(e)[:500])

    finally:
        # If task is retrying, don't finalize the session as failed
        import sys
        exc_type, _, _ = sys.exc_info()
        if exc_type is not None and issubclass(exc_type, Retry):
            logger.info(f"Task for session {session_id} scheduled for retry. Preserving status {session.status}.")
            connection.close_if_unusable_or_obsolete()
        else:
            # Update session status
            session.successful_image_count = successful_count
            session.failed_image_count = failed_count
            session.candidate_count = candidate_count

            if failed_count == 0 and successful_count > 0:
                session.status = ScanSession.Statuses.COMPLETED
                session.error_message = ''
            elif successful_count > 0 and failed_count > 0:
                session.status = ScanSession.Statuses.PARTIAL
                session.error_message = last_error_message
            else:
                session.status = ScanSession.Statuses.FAILED
                session.error_message = last_error_message or 'Scan processing failed.'

            session.completed_at = timezone.now()
            session.save(update_fields=['status', 'error_message', 'successful_image_count', 'failed_image_count', 'candidate_count', 'completed_at'])

            elapsed = time.time() - start_time
            if session.status in (ScanSession.Statuses.COMPLETED, ScanSession.Statuses.PARTIAL):
                logger.info(
                    f"[scan_completed] CorrelationID={correlation_id} session_id={session_id} elapsed_ms={int(elapsed * 1000)} "
                    f"status={session.status} candidates={candidate_count} failed_images={failed_count}"
                )
            else:
                logger.error(
                    f"[scan_failed] CorrelationID={correlation_id} session_id={session_id} elapsed_ms={int(elapsed * 1000)} "
                    f"status={session.status} error={session.error_message}"
                )
            connection.close_if_unusable_or_obsolete()

    return True
