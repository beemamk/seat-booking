from django.contrib import admin

from .models import Booking, BookingSeat, Show, Theatre


@admin.register(Theatre)
class TheatreAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'location', 'total_rows', 'seats_per_row')


@admin.register(Show)
class ShowAdmin(admin.ModelAdmin):
    list_display = ('id', 'movie_name', 'theatre', 'show_date', 'start_time')
    list_filter = ('theatre', 'show_date')


class BookingSeatInline(admin.TabularInline):
    model = BookingSeat
    extra = 0


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer_name', 'phone_number', 'show', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('phone_number', 'customer_name')
    inlines = [BookingSeatInline]
