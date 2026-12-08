# Architecture & Design Decisions

## (a) Questions & Assumptions

- **Single screen per theatre:** Each `Theatre` represents one physical hall with a rectangular grid (`total_rows` rows labeled `A`–`Z`, `seats_per_row` seats numbered `1`–`N`). Multi-screen multiplexes can be modeled as separate `Theatre` records (e.g., "Cinema Hall - Screen 1") without extra schema complexity.
- **Seat label format:** Seat labels follow `<RowLetter><SeatNumber>` (e.g., `A1`, `B10`). Input is trimmed and uppercased on the server (`"b3"` -> `"B3"`), and validated against the theatre's `total_rows` (capped at 26 for `A`–`Z`) and `seats_per_row`.
- **No overlapping showtimes at the same start slot:** A `UniqueConstraint` on `(theatre, show_date, start_time)` prevents scheduling two shows at the exact same theatre, date, and start time. Because movie durations are not modeled, duration-based overlap windows are out of scope.
- **Phone number lookup without auth:** Customers look up and cancel bookings using the exact `phone_number` string they entered when booking (`GET /api/bookings/?phone=...`). No login, OTP, or payment flow is included.
- **Open Admin view:** The Admin show-creation screen is intentionally open without authentication for ease of evaluation.

## (b) Database Schema & Rationale

Four relational tables in PostgreSQL (`booking/models.py`):

1. **`Theatre`** (`name`, `location`, `total_rows`, `seats_per_row`)
   - Stores layout dimensions so the backend can validate bounds and the frontend can render any rectangular seat grid dynamically.
2. **`Show`** (`theatre` FK, `movie_name`, `show_date`, `start_time`, `created_at`)
   - `UniqueConstraint(fields=['theatre', 'show_date', 'start_time'], name='unique_show_slot')` enforces slot uniqueness at the database level.
3. **`Booking`** (`show` FK, `customer_name`, `phone_number`, `status`, `expires_at`, `created_at`)
   - `phone_number` has `db_index=True` for fast `GET /api/bookings/?phone=...` lookups.
   - `status` uses `HELD`, `CONFIRMED`, or `CANCELLED`.
   - `expires_at` (`DateTimeField`, nullable) stores the 5-minute checkout hold deadline while `status='HELD'` and is cleared to `None` when confirmed or cancelled.
4. **`BookingSeat`** (`booking` FK, `show` FK, `row_label`, `seat_number`, `status`)
   - **Partial Unique Constraint:**
     ```python
     models.UniqueConstraint(
         fields=['show', 'row_label', 'seat_number'],
         condition=Q(status__in=['HELD', 'CONFIRMED']),
         name='unique_active_seat_per_show',
     )
     ```
   - **Why keep cancelled `BookingSeat` rows with a partial unique index instead of deleting them?** Keeping the rows with `status='CANCELLED'` preserves the full seat list on cancelled bookings in `My Bookings` history, while PostgreSQL's partial unique index (`WHERE status IN ('HELD', 'CONFIRMED')`) frees those seats immediately on cancel/expiry and physically rejects any duplicate active hold or confirmed booking at the database level.

## (c) Edge Cases & Concurrency Handling

- **5-Minute Temporary Seat Holds (Lazy Expiration vs. Cron Jobs):**
  - Instead of running a background Celery/Redis/cron job to sweep expired holds, stale `HELD` bookings (`expires_at <= timezone.now()`) are expired lazily inside the locked `transaction.atomic()` + `Show.objects.select_for_update()` block right before checking seat availability, and ignored on `GET /api/shows/<id>/seats/` reads.
  - **Why lazy expiration?** A background cron job always has a race window (e.g., a seat's 5-minute hold expires 1 second before the cron ticks, and a new user tries to book it). Expiring stale holds inside the same `Show` row lock guarantees 100% real-time accuracy with zero extra infrastructure, while `unique_active_seat_per_show` enforces physical uniqueness in PostgreSQL.
  - On `POST /api/bookings/<id>/confirm/`, if `expires_at <= timezone.now()`, the booking and its seats are marked `CANCELLED` and the endpoint returns `410 Gone` so the frontend immediately releases the checkout form and refreshes the seat map.
- **Concurrent booking protection:**
  - `POST /api/shows/<id>/hold/` and `POST /api/shows/<id>/book/` wrap the entire operation in `transaction.atomic()` and acquire a row-level lock on the target `Show` via `Show.objects.select_for_update().get(pk=show_id)` *before* querying `BookingSeat` for availability.
  - Concurrent requests for the same show serialize on that `Show` lock, so the second request sees the first request's committed seats and returns HTTP `409 Conflict` listing the exact taken seats.
  - As a defense-in-depth fallback, `IntegrityError` from `unique_active_seat_per_show` is also caught and mapped to HTTP `409 Conflict`.
- **Input & state edge cases:**
  - Empty seat list, non-list `seats`, duplicate seat codes in the same request (e.g., `["A1", "a1"]`), invalid seat formats (e.g., `"1A"`), out-of-bounds seats (e.g., `"Z99"`), and blank `customer_name` / `phone_number` all return HTTP `400 Bad Request` with `{"error": "..."}`.
  - Missing `Theatre`, `Show`, or `Booking` IDs return HTTP `404 Not Found`.
  - Cancelling an already-`CANCELLED` booking returns HTTP `400 Bad Request`, and `cancel_booking` uses `Booking.objects.select_for_update()` inside `transaction.atomic()` to prevent concurrent double-cancellations.
  - On the frontend, if a booking request fails (such as a `409` race condition), the UI displays the server error message and automatically re-fetches `/api/shows/<id>/seats/` to deselect taken seats.

## (d) Known Gaps / What I Would Do With More Time

- **Phone number normalization:** Normalize phone numbers to E.164 (e.g., stripping spaces, dashes, and country-code formatting) before saving and querying so `(555) 123-4567` matches `5551234567`.
- **Pagination & filtering:** Add pagination to `/api/theatres/<id>/shows/` and `/api/bookings/`, plus date filtering for upcoming shows.
- **Show duration overlap checks:** Add `duration_minutes` to `Show` and validate that a new show does not overlap an existing screening at the same theatre.
- **Rate limiting & authentication:** Add DRF throttling on booking/lookup endpoints and protect the Admin screen behind staff authentication for production use.

## (e) How I Used AI Tools

- **Scaffolding & implementation:** Used Antigravity to scaffold the Django project, DRF serializers/views, PostgreSQL constraints, React + Vite components, and Docker configuration, then reviewed every file line by line and ran automated tests and production builds to verify behavior.
- **Specific AI mistake caught & fixed during testing:**
  - In `POST /api/shows/`, the initial view relied on catching `IntegrityError` to return HTTP `409 Conflict` when a duplicate `(theatre, show_date, start_time)` slot was submitted.
  - Running `test_create_show_and_prevent_duplicate_slot` against PostgreSQL caught that DRF's `ModelSerializer` automatically generates a `UniqueTogetherValidator` from `Show.Meta.constraints`, which failed `serializer.is_valid()` with HTTP `400 Bad Request` before `serializer.save()` was ever reached.
  - **Fix:** Updated `create_show` in `backend/booking/views.py` to inspect `serializer.errors['non_field_errors']` for `err.code == 'unique'` and return HTTP `409 Conflict` consistently (while keeping `IntegrityError` as the race-condition fallback), then re-ran the full test suite (`9/9` passing).
