from datetime import date, time

from django.core.management.base import BaseCommand

from booking.models import Show, Theatre


class Command(BaseCommand):
    help = 'Seed sample theatres and shows idempotently.'

    def handle(self, *args, **options):
        # fixed dates + get_or_create so re-running seed_data never creates duplicates
        theatres_data = [
            {
                'name': 'Grand Cinema Hall',
                'location': 'Downtown',
                'total_rows': 8,
                'seats_per_row': 10,
                'shows': [
                    ('Interstellar', date(2026, 12, 10), time(14, 0)),
                    ('Dune: Part Two', date(2026, 12, 10), time(18, 30)),
                    ('Inception', date(2026, 12, 11), time(20, 0)),
                ],
            },
            {
                'name': 'Indie Art House',
                'location': 'Midtown',
                'total_rows': 6,
                'seats_per_row': 8,
                'shows': [
                    ('Past Lives', date(2026, 12, 10), time(16, 0)),
                    ('Spirited Away', date(2026, 12, 11), time(19, 15)),
                ],
            },
        ]

        created_theatres = 0
        created_shows = 0

        for item in theatres_data:
            theatre, theatre_created = Theatre.objects.get_or_create(
                name=item['name'],
                location=item['location'],
                defaults={
                    'total_rows': item['total_rows'],
                    'seats_per_row': item['seats_per_row'],
                },
            )
            if theatre_created:
                created_theatres += 1

            for movie_name, show_date, start_time in item['shows']:
                _, show_created = Show.objects.get_or_create(
                    theatre=theatre,
                    show_date=show_date,
                    start_time=start_time,
                    defaults={'movie_name': movie_name},
                )
                if show_created:
                    created_shows += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Seed complete: {created_theatres} theatre(s) and {created_shows} show(s) created.'
            )
        )
