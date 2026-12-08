# CineReserve — Theatre Seat Booking

A full-stack theatre seat booking application built with **Django**, **Django REST Framework**, **PostgreSQL**, and **React + Vite**.

## Quick Start (Docker)

1. *(Optional)* Copy the example environment file if you want to customize settings (the defaults in `docker-compose.yml` work out of the box):
   ```bash
   cp .env.example .env
   ```

2. Build and start all services (`db`, `backend`, `frontend`):
   ```bash
   docker compose up --build
   ```

3. Once the containers are healthy, open:
   - **Web App (Frontend):** http://localhost:5173
   - **REST API (Backend):** http://localhost:8000/api/

The backend entrypoint automatically waits for PostgreSQL, runs migrations (`python manage.py migrate --noinput`), and seeds sample theatres and shows idempotently (`python manage.py seed_data`).

## Using the App

- **Book Seats:** On the default **Book Seats** tab, select a theatre and a showtime, click one or more available seats on the seat map, enter your name and phone number, and click **Confirm Booking**.
- **My Bookings & Cancellation:** Click **My Bookings** in the top navigation bar, enter the phone number used during booking, and click **Look Up Bookings**. Any `CONFIRMED` booking can be cancelled with the **Cancel Booking** button, which immediately releases its seats back to the seat map.
- **Admin (Add Shows):** Click **Admin** in the top navigation bar (no login required), choose a theatre, enter the movie name, date, and start time, and click **Create Show**.

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/theatres/` | List all theatres and row/seat layout metadata |
| `GET` | `/api/theatres/<id>/shows/` | List shows for a theatre |
| `POST` | `/api/shows/` | Create a new show slot |
| `GET` | `/api/shows/<id>/seats/` | Get show details, theatre layout, and `booked_seats` |
| `POST` | `/api/shows/<id>/book/` | Book one or more seats atomically |
| `GET` | `/api/bookings/?phone=<phone>` | List bookings matching a phone number |
| `POST` | `/api/bookings/<id>/cancel/` | Cancel a `CONFIRMED` booking and release its seats |

## Running Backend Tests

With Docker Compose running:
```bash
docker compose exec backend python manage.py test --verbosity=2
```

Or locally with the Python virtual environment in `backend/`:
```bash
cd backend
.venv/bin/python manage.py test --verbosity=2
```
