from django.core.management.base import BaseCommand
from django.db import connection
from django.utils import timezone
from ebike.mock_data import RIDING_MODES


def parse_speed_range(speed_range_str):
    try:
        parts = speed_range_str.split('-')
        if len(parts) == 2:
            min_speed = int(parts[0].strip())
            max_speed = int(parts[1].strip())
            return (min_speed + max_speed) // 2
        return int(speed_range_str.strip())
    except (ValueError, AttributeError):
        return 20


class Command(BaseCommand):
    help = 'Загружает начальные данные: режимы езды'

    def handle(self, *args, **options):
        with connection.cursor() as cursor:
            for mode_data in RIDING_MODES:
                average_speed = parse_speed_range(mode_data.get('speed_range', '20'))
                
                cursor.execute(
                    "SELECT id FROM ebike_ridingmode WHERE name = %s",
                    [mode_data['name']]
                )
                
                if not cursor.fetchone():
                    cursor.execute(
                        "INSERT INTO ebike_ridingmode "
                        "(name, description, average_speed, image_key, status, created_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s)",
                        [
                            mode_data['name'],
                            mode_data['description'],
                            average_speed,
                            mode_data.get('image_key'),
                            'active',
                            timezone.now()
                        ]
                    )
