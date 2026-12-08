from django.urls import path

from . import views

urlpatterns = [
    path('theatres/', views.list_theatres, name='theatre-list'),
    path('theatres/<int:theatre_id>/shows/', views.list_theatre_shows, name='theatre-shows'),
    path('shows/', views.create_show, name='show-create'),
    path('shows/<int:show_id>/seats/', views.show_seats, name='show-seats'),
    path('shows/<int:show_id>/hold/', views.hold_seats, name='show-hold'),
    path('shows/<int:show_id>/book/', views.book_seats, name='show-book'),
    path('bookings/', views.list_bookings, name='booking-list'),
    path('bookings/<int:booking_id>/confirm/', views.confirm_booking, name='booking-confirm'),
    path('bookings/<int:booking_id>/release/', views.release_booking, name='booking-release'),
    path('bookings/<int:booking_id>/cancel/', views.cancel_booking, name='booking-cancel'),
]
