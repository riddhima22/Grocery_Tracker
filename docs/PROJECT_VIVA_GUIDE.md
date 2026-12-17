# Project Viva & Demonstration Guide (`PROJECT_VIVA_GUIDE.md`)

This guide explains **FreshTrack (Grocery Track)** in simple terms and prepares you for project demonstrations and viva voce questions.

---

## 1. Elevator Pitch (30-Second Summary)
> "FreshTrack is an AI-powered smart pantry and food-waste reduction app built with **Flutter** on the frontend and **Django REST Framework + Celery + Redis + PostgreSQL** on the backend. Users can scan multiple grocery items at once from a single photo or barcode, automatically track printed or predicted expiry dates, receive push notifications before food spoils, log meals to deduct ingredients, and generate zero-waste recipes from items about to expire."

---

## 2. How the Key Modules Work (Plain English)

1. **Authentication (`apps.accounts` + `features/auth`)**: Uses email + password or Google/Apple Sign-In. Issues short-lived **JWT access tokens (15 min)** and rotating **refresh tokens (7 days)**. If a token expires mid-request (even during a photo upload), `TokenRefreshManager` refreshes it once and replays the upload automatically.
2. **Async Multi-Item Image Scanning (`apps.scans` + `integrations.ai`)**: Uploading a photo does *not* block the phone waiting for AI. Django saves the photo, pushes a job to **Redis**, and replies immediately with **HTTP 202 Accepted**. A **Celery** background worker compresses/crops the image, runs **Google Cloud Vision OCR** once on the overview, sends the images + OCR text to **OpenAI** (with **Gemini** fallback), deduplicates items, and saves candidates for user review.
3. **Smart Kitchen Inventory (`apps.groceries` + `features/kitchen`)**: Tracks quantities in exact units (`kg`, `g`, `L`, `ml`, `pcs`, `pack`), predicts shelf life based on storage zone (`fridge`, `freezer`, `pantry`, etc.), and uses PostgreSQL row locks (`select_for_update`) so concurrent deductions never corrupt stock.
4. **Zero-Waste Recipes & Meal Logging (`apps.recipes`, `apps.meals`)**: Prioritizes items expiring within 7 days, filters out user allergies, and deducts ingredients when you cook or log a meal.
5. **Smart Grocery List & Alerts (`apps.grocery_lists`, `apps.notifications`)**: Automatically suggests restocking when an item hits `0`, and sends daily **Firebase Cloud Messaging (FCM)** alerts 3 days and 1 day before expiry.

---

## 3. Potential Viva Questions & Model Answers

**Q1: Why did you use Celery and Redis for image scanning instead of calling OpenAI/Gemini directly inside the Django view?**  
**A:** Multimodal AI vision + OCR takes 10–35 seconds. Holding an HTTP request open that long risks mobile network timeouts and blocks Gunicorn web workers. By returning `HTTP 202 Accepted` and offloading work to a Celery worker via Redis, the web server stays responsive and Flutter polls safely with progress updates.

**Q2: How do you prevent race conditions when two requests try to consume or deduct the same grocery item at once?**  
**A:** Inside `transaction.atomic()`, we lock the database row using `GroceryItem.objects.select_for_update()`. The second request waits until the first transaction commits, then reads the updated quantity so stock can never go negative or be double-deducted.

**Q3: What happens if a user's JWT access token expires right when they tap "Scan Groceries"?**  
**A:** `ApiClient`'s error interceptor catches the `401 Unauthorized`, `TokenRefreshManager` uses a `Completer` lock so concurrent requests only trigger **one** `/auth/token/refresh/` call, saves the new rotated tokens in `FlutterSecureStorage`, rebuilds the multipart `FormData` boundaries, and retries the scan upload transparently.

**Q4: How do you handle AI provider failures or rate limits?**  
**A:** `AIService` follows `AI_PROVIDER_ORDER` (`openai,gemini`). Permanent errors like HTTP 401 (bad key) or HTTP 403 (model access denied) fail fast to the secondary provider without wasting time retrying, and Gemini HTTP 429 quota errors abort the fallback loop immediately.

**Q5: How did you optimize multi-item image scanning?**  
**A:** Previously, OCR ran on both the overview image and tiled crops (6 sequential network calls). We restricted OCR to the overview image only, aligned AI timeout (`35s`), Celery soft limit (`90s`), and Flutter polling (`90s`), and switched candidate updates to `bulk_create` / `bulk_update`.

**Q6: How do you separate printed expiry dates from AI estimates?**  
**A:** `ModelRouter.align_item_dates()` checks OCR-parsed packaging dates (`OCRDateParser`). Printed dates populate `expiry_date` (`is_expiry_estimated=False`), while unprinted fresh produce leaves `expiry_date=None` and populates `estimated_consumption_date` (`is_expiry_estimated=True`) using `ShelfLifePredictionEngine`.

