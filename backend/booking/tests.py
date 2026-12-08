from concurrent.futures import ThreadPoolExecutor
from datetime import date, time, timedelta

from django.core.management import call_command
from django.db import IntegrityError, connections
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from .models import Booking, BookingSeat, Show, Theatre


class BookingAPITests(APITestCase):
    def setUp(self):
        self.theatre = Theatre.objects.create(
            name='Grand Cinema',
            location='Downtown',
            total_rows=4,
            seats_per_row=5,
        )
        self.show = Show.objects.create(
            theatre=self.theatre,
            movie_name='Interstellar',
            show_date=date(2026, 12, 10),
            start_time=time(18, 0),
        )

    def test_list_theatres_and_shows(self):
        res = self.client.get('/api/theatres/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data), 1)
        self.assertEqual(res.data[0]['total_rows'], 4)
        self.assertEqual(res.data[0]['seats_per_row'], 5)
        self.assertEqual(res.data[0]['row_labels'], ['A', 'B', 'C', 'D'])

        shows_res = self.client.get(f'/api/theatres/{self.theatre.id}/shows/')
        self.assertEqual(shows_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(shows_res.data), 1)
        self.assertEqual(shows_res.data[0]['movie_name'], 'Interstellar')

        missing_res = self.client.get('/api/theatres/99999/shows/')
        self.assertEqual(missing_res.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn('error', missing_res.data)

    def test_create_show_and_prevent_duplicate_slot(self):
        payload = {
            'theatre': self.theatre.id,
            'movie_name': 'Arrival',
            'show_date': '2026-12-11',
            'start_time': '20:30:00',
        }
        res = self.client.post('/api/shows/', payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['movie_name'], 'Arrival')

        # Duplicate slot for same theatre, date, and start_time
        dup_res = self.client.post('/api/shows/', payload, format='json')
        self.assertEqual(dup_res.status_code, status.HTTP_409_CONFLICT)
        self.assertIn('error', dup_res.data)

        # Blank movie name
        bad_res = self.client.post(
            '/api/shows/',
            {**payload, 'movie_name': '   ', 'start_time': '22:00:00'},
            format='json',
        )
        self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', bad_res.data)

    def test_multi_seat_booking_and_seat_map_updates(self):
        seats_res = self.client.get(f'/api/shows/{self.show.id}/seats/')
        self.assertEqual(seats_res.status_code, status.HTTP_200_OK)
        self.assertEqual(seats_res.data['booked_seats'], [])

        book_res = self.client.post(
            f'/api/shows/{self.show.id}/book/',
            {
                'customer_name': 'Alice',
                'phone_number': '5551234567',
                'seats': ['A1', 'A2', 'b3'],
            },
            format='json',
        )
        self.assertEqual(book_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(book_res.data['status'], Booking.Status.CONFIRMED)
        self.assertEqual(book_res.data['seats'], ['A1', 'A2', 'B3'])

        updated_seats = self.client.get(f'/api/shows/{self.show.id}/seats/')
        self.assertEqual(updated_seats.status_code, status.HTTP_200_OK)
        self.assertEqual(updated_seats.data['booked_seats'], ['A1', 'A2', 'B3'])

    def test_phone_lookup(self):
        self.client.post(
            f'/api/shows/{self.show.id}/book/',
            {
                'customer_name': 'Bob',
                'phone_number': '9998887777',
                'seats': ['C1', 'C2'],
            },
            format='json',
        )
        res = self.client.get('/api/bookings/?phone=9998887777')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data), 1)
        self.assertEqual(res.data[0]['customer_name'], 'Bob')
        self.assertEqual(res.data[0]['seats'], ['C1', 'C2'])
        self.assertEqual(res.data[0]['theatre']['name'], 'Grand Cinema')

        missing_phone = self.client.get('/api/bookings/')
        self.assertEqual(missing_phone.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', missing_phone.data)

    def test_cancel_booking_releases_seats(self):
        book_res = self.client.post(
            f'/api/shows/{self.show.id}/book/',
            {
                'customer_name': 'Carol',
                'phone_number': '1112223333',
                'seats': ['D4', 'D5'],
            },
            format='json',
        )
        booking_id = book_res.data['id']

        cancel_res = self.client.post(f'/api/bookings/{booking_id}/cancel/')
        self.assertEqual(cancel_res.status_code, status.HTTP_200_OK)
        self.assertEqual(cancel_res.data['status'], Booking.Status.CANCELLED)

        # Seats should now be available again
        seats_res = self.client.get(f'/api/shows/{self.show.id}/seats/')
        self.assertEqual(seats_res.data['booked_seats'], [])

        # Another customer can book the released seats
        rebook_res = self.client.post(
            f'/api/shows/{self.show.id}/book/',
            {
                'customer_name': 'Dave',
                'phone_number': '4445556666',
                'seats': ['D4', 'D5'],
            },
            format='json',
        )
        self.assertEqual(rebook_res.status_code, status.HTTP_201_CREATED)

        # Cancelling an already-cancelled booking fails cleanly
        double_cancel = self.client.post(f'/api/bookings/{booking_id}/cancel/')
        self.assertEqual(double_cancel.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', double_cancel.data)

        # Non-existent booking returns 404
        not_found = self.client.post('/api/bookings/99999/cancel/')
        self.assertEqual(not_found.status_code, status.HTTP_404_NOT_FOUND)

    def test_booking_validation_and_edge_cases(self):
        url = f'/api/shows/{self.show.id}/book/'

        # Empty seat list
        res = self.client.post(
            url, {'customer_name': 'Eve', 'phone_number': '123', 'seats': []}, format='json'
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

        # Duplicate seat codes in request
        res = self.client.post(
            url,
            {'customer_name': 'Eve', 'phone_number': '123', 'seats': ['A1', 'a1']},
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('A1', res.data['error'])

        # Out-of-bounds seat
        res = self.client.post(
            url,
            {'customer_name': 'Eve', 'phone_number': '123', 'seats': ['Z99']},
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

        # Missing customer name / phone
        res = self.client.post(
            url, {'customer_name': '  ', 'phone_number': '123', 'seats': ['A1']}, format='json'
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

        res = self.client.post(
            url, {'customer_name': 'Eve', 'phone_number': '', 'seats': ['A1']}, format='json'
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

        # Non-existent show
        res = self.client.post(
            '/api/shows/99999/book/',
            {'customer_name': 'Eve', 'phone_number': '123', 'seats': ['A1']},
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

        # Already booked seat reports specific taken seat
        self.client.post(
            url,
            {'customer_name': 'Eve', 'phone_number': '123', 'seats': ['A1']},
            format='json',
        )
        conflict_res = self.client.post(
            url,
            {'customer_name': 'Frank', 'phone_number': '456', 'seats': ['A1', 'A2']},
            format='json',
        )
        self.assertEqual(conflict_res.status_code, status.HTTP_409_CONFLICT)
        self.assertIn('A1', conflict_res.data['error'])

    def test_db_partial_unique_constraint_rejects_double_booking(self):
        b1 = Booking.objects.create(show=self.show, customer_name='A', phone_number='1')
        b2 = Booking.objects.create(show=self.show, customer_name='B', phone_number='2')
        BookingSeat.objects.create(
            booking=b1,
            show=self.show,
            row_label='A',
            seat_number=1,
            status=Booking.Status.CONFIRMED,
        )
        with self.assertRaises(IntegrityError):
            BookingSeat.objects.create(
                booking=b2,
                show=self.show,
                row_label='A',
                seat_number=1,
                status=Booking.Status.CONFIRMED,
            )

    def test_seed_data_command_is_idempotent(self):
        Theatre.objects.all().delete()
        call_command('seed_data')
        theatre_count = Theatre.objects.count()
        show_count = Show.objects.count()
        self.assertGreaterEqual(theatre_count, 2)
        self.assertGreaterEqual(show_count, 4)

        # Running again must not create duplicates
        call_command('seed_data')
        self.assertEqual(Theatre.objects.count(), theatre_count)
        self.assertEqual(Show.objects.count(), show_count)

    def test_hold_seats_blocks_second_user_with_409(self):
        hold_res = self.client.post(
            f'/api/shows/{self.show.id}/hold/',
            {'seats': ['A1', 'A2']},
            format='json',
        )
        self.assertEqual(hold_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(hold_res.data['status'], Booking.Status.HELD)
        self.assertEqual(hold_res.data['remaining_seconds'], 300)
        self.assertIn('expires_at', hold_res.data)

        seats_res = self.client.get(f'/api/shows/{self.show.id}/seats/')
        self.assertEqual(seats_res.data['held_seats'], ['A1', 'A2'])
        self.assertEqual(seats_res.data['booked_seats'], [])

        conflict_res = self.client.post(
            f'/api/shows/{self.show.id}/hold/',
            {'seats': ['A2', 'A3']},
            format='json',
        )
        self.assertEqual(conflict_res.status_code, status.HTTP_409_CONFLICT)

    def test_confirm_hold_within_5_minutes_succeeds(self):
        hold_res = self.client.post(
            f'/api/shows/{self.show.id}/hold/',
            {'seats': ['B1', 'B2']},
            format='json',
        )
        booking_id = hold_res.data['booking_id']

        confirm_res = self.client.post(
            f'/api/bookings/{booking_id}/confirm/',
            {'customer_name': 'Grace', 'phone_number': '5550001111'},
            format='json',
        )
        self.assertEqual(confirm_res.status_code, status.HTTP_200_OK)
        self.assertEqual(confirm_res.data['status'], Booking.Status.CONFIRMED)
        self.assertIsNone(confirm_res.data['expires_at'])

        seats_res = self.client.get(f'/api/shows/{self.show.id}/seats/')
        self.assertEqual(seats_res.data['booked_seats'], ['B1', 'B2'])
        self.assertEqual(seats_res.data['held_seats'], [])

        lookup_res = self.client.get('/api/bookings/?phone=5550001111')
        self.assertEqual(len(lookup_res.data), 1)
        self.assertEqual(lookup_res.data[0]['status'], Booking.Status.CONFIRMED)

    def test_expired_hold_returns_410_and_frees_seats_lazily(self):
        hold_res = self.client.post(
            f'/api/shows/{self.show.id}/hold/',
            {'seats': ['C1', 'C2']},
            format='json',
        )
        booking_id = hold_res.data['booking_id']

        # Simulate 5 minutes passing without any background worker
        Booking.objects.filter(pk=booking_id).update(
            expires_at=timezone.now() - timedelta(seconds=5)
        )

        # Seat map read ignores expired holds immediately
        seats_res = self.client.get(f'/api/shows/{self.show.id}/seats/')
        self.assertEqual(seats_res.data['held_seats'], [])

        # Confirming an expired hold returns 410 Gone
        confirm_res = self.client.post(
            f'/api/bookings/{booking_id}/confirm/',
            {'customer_name': 'Heidi', 'phone_number': '5552223333'},
            format='json',
        )
        self.assertEqual(confirm_res.status_code, status.HTTP_410_GONE)
        self.assertIn('expired', confirm_res.data['error'].lower())

        # Another user can immediately hold the expired seats
        rehold_res = self.client.post(
            f'/api/shows/{self.show.id}/hold/',
            {'seats': ['C1', 'C2']},
            format='json',
        )
        self.assertEqual(rehold_res.status_code, status.HTTP_201_CREATED)

    def test_release_hold_frees_seats_and_hides_from_phone_lookup(self):
        hold_res = self.client.post(
            f'/api/shows/{self.show.id}/hold/',
            {'seats': ['D1'], 'customer_name': 'Ivan', 'phone_number': '5554445555'},
            format='json',
        )
        booking_id = hold_res.data['booking_id']

        # Active HELD bookings should not clutter phone lookup
        lookup_before = self.client.get('/api/bookings/?phone=5554445555')
        self.assertEqual(len(lookup_before.data), 0)

        release_res = self.client.post(f'/api/bookings/{booking_id}/release/')
        self.assertEqual(release_res.status_code, status.HTTP_200_OK)
        self.assertEqual(release_res.data['released_seats'], ['D1'])

        seats_res = self.client.get(f'/api/shows/{self.show.id}/seats/')
        self.assertEqual(seats_res.data['held_seats'], [])


class ConcurrentBookingTests(TransactionTestCase):
    def setUp(self):
        self.theatre = Theatre.objects.create(
            name='Concurrent Hall',
            location='Uptown',
            total_rows=5,
            seats_per_row=5,
        )
        self.show = Show.objects.create(
            theatre=self.theatre,
            movie_name='Tenet',
            show_date=date(2026, 12, 12),
            start_time=time(21, 0),
        )

    def test_concurrent_requests_cannot_double_book_same_seat(self):
        def attempt_booking(name, seats):
            client = APIClient()
            try:
                return client.post(
                    f'/api/shows/{self.show.id}/book/',
                    {'customer_name': name, 'phone_number': f'555-{name}', 'seats': seats},
                    format='json',
                )
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            future1 = executor.submit(attempt_booking, 'User1', ['A1', 'A2'])
            future2 = executor.submit(attempt_booking, 'User2', ['A2', 'A3'])
            res1 = future1.result()
            res2 = future2.result()

        statuses = sorted([res1.status_code, res2.status_code])
        self.assertEqual(statuses, [status.HTTP_201_CREATED, status.HTTP_409_CONFLICT])
        self.assertEqual(
            BookingSeat.objects.filter(
                show=self.show,
                row_label='A',
                seat_number=2,
                status=Booking.Status.CONFIRMED,
            ).count(),
            1,
        )
