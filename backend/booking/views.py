from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Booking, BookingSeat, Show, Theatre
from .serializers import BookingSerializer, ShowSerializer, TheatreSerializer

HOLD_DURATION = timedelta(minutes=5)


def _error_response(message, http_status):
    return Response({'error': message}, status=http_status)


def _format_serializer_error(errors):
    if isinstance(errors, dict):
        for field, messages in errors.items():
            if isinstance(messages, list) and messages:
                msg = str(messages[0])
                if field == 'non_field_errors':
                    return msg
                return f'{field}: {msg}'
            return str(messages)
    if isinstance(errors, list) and errors:
        return str(errors[0])
    return str(errors)


def _expire_stale_holds(show, now):
    # lazy expiration: clean up any expired HELD bookings right before checking seat availability
    stale_ids = list(
        Booking.objects.filter(
            show=show,
            status=Booking.Status.HELD,
            expires_at__lte=now,
        ).values_list('id', flat=True)
    )
    if stale_ids:
        Booking.objects.filter(id__in=stale_ids).update(
            status=Booking.Status.CANCELLED,
            expires_at=None,
        )
        BookingSeat.objects.filter(booking_id__in=stale_ids).update(
            status=Booking.Status.CANCELLED,
        )


def _parse_and_validate_seats(theatre, raw_seats):
    parsed_seats = []
    seen_labels = set()
    duplicate_labels = []

    for label in raw_seats:
        row_label, seat_number = theatre.parse_seat_label(label)
        # uppercase so ["A1", "a1"] still gets caught as a duplicate
        normalized = f'{row_label}{seat_number}'
        if normalized in seen_labels:
            if normalized not in duplicate_labels:
                duplicate_labels.append(normalized)
        else:
            seen_labels.add(normalized)
            parsed_seats.append((row_label, seat_number, normalized))

    if duplicate_labels:
        raise ValueError(f'Duplicate seat codes in request: {", ".join(duplicate_labels)}.')

    return parsed_seats


@api_view(['GET'])
def list_theatres(request):
    theatres = Theatre.objects.all()
    serializer = TheatreSerializer(theatres, many=True)
    return Response(serializer.data)


@api_view(['GET'])
def list_theatre_shows(request, theatre_id):
    try:
        theatre = Theatre.objects.get(pk=theatre_id)
    except Theatre.DoesNotExist:
        return _error_response('Theatre not found.', status.HTTP_404_NOT_FOUND)

    shows = theatre.shows.select_related('theatre').all()
    serializer = ShowSerializer(shows, many=True)
    return Response(serializer.data)


@api_view(['POST'])
def create_show(request):
    serializer = ShowSerializer(data=request.data)
    if not serializer.is_valid():
        # DRF catches our unique_show_slot constraint as a 400; return 409 instead to be consistent
        non_field_errors = serializer.errors.get('non_field_errors', [])
        if any(getattr(err, 'code', '') == 'unique' for err in non_field_errors):
            return _error_response(
                'A show is already scheduled for this theatre, date, and start time.',
                status.HTTP_409_CONFLICT,
            )
        return _error_response(
            _format_serializer_error(serializer.errors),
            status.HTTP_400_BAD_REQUEST,
        )

    try:
        show = serializer.save()
    except IntegrityError:
        return _error_response(
            'A show is already scheduled for this theatre, date, and start time.',
            status.HTTP_409_CONFLICT,
        )

    return Response(ShowSerializer(show).data, status=status.HTTP_201_CREATED)


@api_view(['GET'])
def show_seats(request, show_id):
    try:
        show = Show.objects.select_related('theatre').get(pk=show_id)
    except Show.DoesNotExist:
        return _error_response('Show not found.', status.HTTP_404_NOT_FOUND)

    now = timezone.now()
    confirmed_seats = BookingSeat.objects.filter(
        show=show,
        status=Booking.Status.CONFIRMED,
    )
    # ignore HELD seats whose 5-minute window has already passed
    held_seats = BookingSeat.objects.filter(
        show=show,
        status=Booking.Status.HELD,
        booking__expires_at__gt=now,
    )

    return Response({
        'show': ShowSerializer(show).data,
        'theatre': TheatreSerializer(show.theatre).data,
        'booked_seats': [seat.label for seat in confirmed_seats],
        'held_seats': [seat.label for seat in held_seats],
    })


@api_view(['POST'])
def hold_seats(request, show_id):
    raw_seats = request.data.get('seats')
    customer_name = (request.data.get('customer_name') or '').strip()
    phone_number = (request.data.get('phone_number') or '').strip()

    if not isinstance(raw_seats, list) or len(raw_seats) == 0:
        return _error_response('Please select at least one seat.', status.HTTP_400_BAD_REQUEST)

    now = timezone.now()
    expires_at = now + HOLD_DURATION

    try:
        with transaction.atomic():
            # lock the show row first so two people can't hold the same seat at the same time
            try:
                show = Show.objects.select_for_update().select_related('theatre').get(pk=show_id)
            except Show.DoesNotExist:
                return _error_response('Show not found.', status.HTTP_404_NOT_FOUND)

            _expire_stale_holds(show, now)

            try:
                parsed_seats = _parse_and_validate_seats(show.theatre, raw_seats)
            except ValueError as exc:
                return _error_response(str(exc), status.HTTP_400_BAD_REQUEST)

            active_seats = set(
                BookingSeat.objects.filter(
                    show=show,
                    status__in=[Booking.Status.HELD, Booking.Status.CONFIRMED],
                ).values_list('row_label', 'seat_number')
            )

            taken = [
                normalized
                for row_label, seat_number, normalized in parsed_seats
                if (row_label, seat_number) in active_seats
            ]
            if taken:
                return _error_response(
                    f'The following seats are currently held or already booked: {", ".join(taken)}.',
                    status.HTTP_409_CONFLICT,
                )

            booking = Booking.objects.create(
                show=show,
                customer_name=customer_name,
                phone_number=phone_number,
                status=Booking.Status.HELD,
                expires_at=expires_at,
            )
            BookingSeat.objects.bulk_create([
                BookingSeat(
                    booking=booking,
                    show=show,
                    row_label=row_label,
                    seat_number=seat_number,
                    status=Booking.Status.HELD,
                )
                for row_label, seat_number, _ in parsed_seats
            ])
    except IntegrityError:
        return _error_response(
            'One or more selected seats were just held or booked by another user. Please try again.',
            status.HTTP_409_CONFLICT,
        )

    return Response(
        {
            'booking_id': booking.id,
            'id': booking.id,
            'seats': [normalized for _, _, normalized in parsed_seats],
            'status': booking.status,
            'expires_at': booking.expires_at.isoformat(),
            'remaining_seconds': int(HOLD_DURATION.total_seconds()),
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(['POST'])
def confirm_booking(request, booking_id):
    customer_name = (request.data.get('customer_name') or '').strip()
    phone_number = (request.data.get('phone_number') or '').strip()

    now = timezone.now()

    with transaction.atomic():
        try:
            booking = (
                Booking.objects.select_for_update()
                .select_related('show__theatre')
                .get(pk=booking_id)
            )
        except Booking.DoesNotExist:
            return _error_response('Booking not found.', status.HTTP_404_NOT_FOUND)

        # lock the show as well so confirm and hold operations on the same show stay ordered
        Show.objects.select_for_update().get(pk=booking.show_id)

        if booking.status == Booking.Status.CONFIRMED:
            return _error_response('Booking is already confirmed.', status.HTTP_400_BAD_REQUEST)

        if booking.status == Booking.Status.CANCELLED:
            return _error_response(
                'Your 5-minute seat hold has expired. Please select your seats again.',
                status.HTTP_410_GONE,
            )

        if booking.expires_at is not None and booking.expires_at <= now:
            booking.status = Booking.Status.CANCELLED
            booking.expires_at = None
            booking.save(update_fields=['status', 'expires_at'])
            booking.seats.update(status=Booking.Status.CANCELLED)
            return _error_response(
                'Your 5-minute seat hold has expired. Please select your seats again.',
                status.HTTP_410_GONE,
            )

        final_name = customer_name or booking.customer_name
        final_phone = phone_number or booking.phone_number
        if not final_name:
            return _error_response('Customer name is required.', status.HTTP_400_BAD_REQUEST)
        if not final_phone:
            return _error_response('Phone number is required.', status.HTTP_400_BAD_REQUEST)

        booking.customer_name = final_name
        booking.phone_number = final_phone
        booking.status = Booking.Status.CONFIRMED
        booking.expires_at = None
        booking.save(update_fields=['customer_name', 'phone_number', 'status', 'expires_at'])
        booking.seats.update(status=Booking.Status.CONFIRMED)

    booking = (
        Booking.objects.select_related('show__theatre')
        .prefetch_related('seats')
        .get(pk=booking.pk)
    )
    return Response(BookingSerializer(booking).data, status=status.HTTP_200_OK)


@api_view(['POST'])
def release_booking(request, booking_id):
    with transaction.atomic():
        try:
            booking = (
                Booking.objects.select_for_update()
                .prefetch_related('seats')
                .get(pk=booking_id)
            )
        except Booking.DoesNotExist:
            return _error_response('Booking not found.', status.HTTP_404_NOT_FOUND)

        if booking.status != Booking.Status.HELD:
            return _error_response(
                'Only held bookings can be released.',
                status.HTTP_400_BAD_REQUEST,
            )

        released_seats = [seat.label for seat in booking.seats.all()]
        booking.status = Booking.Status.CANCELLED
        booking.expires_at = None
        booking.save(update_fields=['status', 'expires_at'])
        booking.seats.update(status=Booking.Status.CANCELLED)

    return Response(
        {'status': Booking.Status.CANCELLED, 'released_seats': released_seats},
        status=status.HTTP_200_OK,
    )


@api_view(['POST'])
def book_seats(request, show_id):
    customer_name = (request.data.get('customer_name') or '').strip()
    phone_number = (request.data.get('phone_number') or '').strip()
    raw_seats = request.data.get('seats')

    # bail early on bad input before opening a db transaction
    if not customer_name:
        return _error_response('Customer name is required.', status.HTTP_400_BAD_REQUEST)
    if not phone_number:
        return _error_response('Phone number is required.', status.HTTP_400_BAD_REQUEST)
    if not isinstance(raw_seats, list) or len(raw_seats) == 0:
        return _error_response('Please select at least one seat.', status.HTTP_400_BAD_REQUEST)

    now = timezone.now()

    try:
        with transaction.atomic():
            # lock the show row first so two people can't grab the same seat at the same time
            try:
                show = Show.objects.select_for_update().select_related('theatre').get(pk=show_id)
            except Show.DoesNotExist:
                return _error_response('Show not found.', status.HTTP_404_NOT_FOUND)

            _expire_stale_holds(show, now)

            try:
                parsed_seats = _parse_and_validate_seats(show.theatre, raw_seats)
            except ValueError as exc:
                return _error_response(str(exc), status.HTTP_400_BAD_REQUEST)

            existing_active = set(
                BookingSeat.objects.filter(
                    show=show,
                    status__in=[Booking.Status.HELD, Booking.Status.CONFIRMED],
                ).values_list('row_label', 'seat_number')
            )

            taken = [
                normalized
                for row_label, seat_number, normalized in parsed_seats
                if (row_label, seat_number) in existing_active
            ]
            if taken:
                return _error_response(
                    f'The following seats are already booked: {", ".join(taken)}.',
                    status.HTTP_409_CONFLICT,
                )

            booking = Booking.objects.create(
                show=show,
                customer_name=customer_name,
                phone_number=phone_number,
                status=Booking.Status.CONFIRMED,
            )
            BookingSeat.objects.bulk_create([
                BookingSeat(
                    booking=booking,
                    show=show,
                    row_label=row_label,
                    seat_number=seat_number,
                    status=Booking.Status.CONFIRMED,
                )
                for row_label, seat_number, _ in parsed_seats
            ])
    except IntegrityError:
        # fallback in case the db unique constraint catches a race condition
        return _error_response(
            'One or more selected seats were just booked by another user. Please try again.',
            status.HTTP_409_CONFLICT,
        )

    # reload with theatre and seats so the serializer doesn't do extra queries
    booking = (
        Booking.objects.select_related('show__theatre')
        .prefetch_related('seats')
        .get(pk=booking.pk)
    )
    return Response(BookingSerializer(booking).data, status=status.HTTP_201_CREATED)


@api_view(['GET'])
def list_bookings(request):
    phone = (request.query_params.get('phone') or '').strip()
    if not phone:
        return _error_response(
            "Query parameter 'phone' is required.",
            status.HTTP_400_BAD_REQUEST,
        )

    # hide abandoned/expired HELD rows from customer booking history
    bookings = (
        Booking.objects.filter(
            phone_number=phone,
            status__in=[Booking.Status.CONFIRMED, Booking.Status.CANCELLED],
        )
        .select_related('show__theatre')
        .prefetch_related('seats')
    )
    serializer = BookingSerializer(bookings, many=True)
    return Response(serializer.data)


@api_view(['POST'])
def cancel_booking(request, booking_id):
    with transaction.atomic():
        # lock the booking row so double-clicks don't cancel twice
        try:
            booking = (
                Booking.objects.select_for_update()
                .select_related('show__theatre')
                .get(pk=booking_id)
            )
        except Booking.DoesNotExist:
            return _error_response('Booking not found.', status.HTTP_404_NOT_FOUND)

        if booking.status == Booking.Status.CANCELLED:
            return _error_response(
                'Booking is already cancelled.',
                status.HTTP_400_BAD_REQUEST,
            )

        # keep the booking for history, just mark the seats cancelled so they free up
        booking.status = Booking.Status.CANCELLED
        booking.expires_at = None
        booking.save(update_fields=['status', 'expires_at'])
        booking.seats.update(status=Booking.Status.CANCELLED)

    booking = (
        Booking.objects.select_related('show__theatre')
        .prefetch_related('seats')
        .get(pk=booking.pk)
    )
    return Response(BookingSerializer(booking).data, status=status.HTTP_200_OK)
