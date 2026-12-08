import string

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q


class Theatre(models.Model):
    name = models.CharField(max_length=255)
    location = models.CharField(max_length=255)
    total_rows = models.PositiveIntegerField(
        # cap at 26 so rows map 1-to-1 to A-Z
        validators=[MinValueValidator(1), MaxValueValidator(26)]
    )
    seats_per_row = models.PositiveIntegerField(
        validators=[MinValueValidator(1)]
    )

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.name} ({self.location})'

    @property
    def row_labels(self):
        return list(string.ascii_uppercase[: self.total_rows])

    def parse_seat_label(self, label):
        if not isinstance(label, str):
            raise ValueError(f'Invalid seat label: {label!r}.')

        # turn " b3 " into "B3" before checking bounds
        cleaned = label.strip().upper()
        if len(cleaned) < 2 or not cleaned[0].isalpha() or not cleaned[1:].isdigit():
            raise ValueError(f'Invalid seat format: {label!r}. Expected format like "A1".')

        row_label = cleaned[0]
        seat_number = int(cleaned[1:])

        if row_label not in self.row_labels or seat_number < 1 or seat_number > self.seats_per_row:
            max_row = self.row_labels[-1]
            raise ValueError(
                f'Seat {cleaned} is out of bounds for {self.name} '
                f'(valid rows A-{max_row}, seats 1-{self.seats_per_row}).'
            )

        return row_label, seat_number


class Show(models.Model):
    theatre = models.ForeignKey(
        Theatre,
        on_delete=models.CASCADE,
        related_name='shows',
    )
    movie_name = models.CharField(max_length=255)
    show_date = models.DateField()
    start_time = models.TimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['show_date', 'start_time', 'id']
        constraints = [
            # keep cancelled seats in db for history, just block double-booking active ones
            models.UniqueConstraint(
                fields=['theatre', 'show_date', 'start_time'],
                name='unique_show_slot',
            )
        ]

    def __str__(self):
        return f'{self.movie_name} at {self.theatre.name} ({self.show_date} {self.start_time})'


class Booking(models.Model):
    class Status(models.TextChoices):
        HELD = 'HELD', 'Held'
        CONFIRMED = 'CONFIRMED', 'Confirmed'
        CANCELLED = 'CANCELLED', 'Cancelled'

    show = models.ForeignKey(
        Show,
        on_delete=models.CASCADE,
        related_name='bookings',
    )
    customer_name = models.CharField(max_length=255, blank=True, default='')
    # indexed for fast phone lookup on the My Bookings page
    phone_number = models.CharField(max_length=32, db_index=True, blank=True, default='')
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.CONFIRMED,
    )
    # only set while status is HELD; cleared on confirm/cancel
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f'Booking #{self.id} - {self.customer_name} ({self.status})'


class BookingSeat(models.Model):
    booking = models.ForeignKey(
        Booking,
        on_delete=models.CASCADE,
        related_name='seats',
    )
    show = models.ForeignKey(
        Show,
        on_delete=models.CASCADE,
        related_name='booked_seats',
    )
    row_label = models.CharField(max_length=4)
    seat_number = models.PositiveIntegerField()
    status = models.CharField(
        max_length=16,
        choices=Booking.Status.choices,
        default=Booking.Status.CONFIRMED,
    )

    class Meta:
        ordering = ['row_label', 'seat_number']
        constraints = [
            # keep cancelled seats in db for history, just block double-booking held or confirmed ones
            models.UniqueConstraint(
                fields=['show', 'row_label', 'seat_number'],
                condition=Q(status__in=[Booking.Status.HELD, Booking.Status.CONFIRMED]),
                name='unique_active_seat_per_show',
            )
        ]

    @property
    def label(self):
        return f'{self.row_label}{self.seat_number}'

    def __str__(self):
        return f'{self.label} ({self.status}) - Show #{self.show_id}'
