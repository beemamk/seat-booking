from rest_framework import serializers

from .models import Booking, Show, Theatre


class TheatreSerializer(serializers.ModelSerializer):
    row_labels = serializers.ListField(read_only=True)

    class Meta:
        model = Theatre
        fields = ['id', 'name', 'location', 'total_rows', 'seats_per_row', 'row_labels']


class ShowSerializer(serializers.ModelSerializer):
    theatre_name = serializers.CharField(source='theatre.name', read_only=True)
    theatre_location = serializers.CharField(source='theatre.location', read_only=True)

    class Meta:
        model = Show
        fields = [
            'id',
            'theatre',
            'theatre_name',
            'theatre_location',
            'movie_name',
            'show_date',
            'start_time',
            'created_at',
        ]
        read_only_fields = ['id', 'created_at']

    def validate_movie_name(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError('Movie name cannot be blank.')
        return cleaned


class BookingSerializer(serializers.ModelSerializer):
    show_details = ShowSerializer(source='show', read_only=True)
    theatre = TheatreSerializer(source='show.theatre', read_only=True)
    seats = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = [
            'id',
            'show',
            'show_details',
            'theatre',
            'customer_name',
            'phone_number',
            'status',
            'expires_at',
            'seats',
            'created_at',
        ]

    def get_seats(self, obj):
        return [seat.label for seat in obj.seats.all()]
