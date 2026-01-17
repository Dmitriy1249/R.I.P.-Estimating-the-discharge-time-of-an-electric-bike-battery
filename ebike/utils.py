"""
Утилиты для расчета прогнозируемого расхода заряда батареи

Формула расчета:
Для каждого режима езды:
  consumption_mode = BASE_CONSUMPTION_PER_KM * distance * speed_coefficient
  
Где:
  BASE_CONSUMPTION_PER_KM = 100 мАч/км (базовый расход при скорости 20 км/ч)
  speed_coefficient = 0.4 + (average_speed / 80)
  
Общий расход:
  total_consumption = sum(consumption_mode для всех режимов) * elevation_factor
  
Где:
  elevation_factor = 1 + (elevation_change / 1000)
  (перепад высот в метрах, +10% за каждые 100м)

Пример:
  Режим Eco: средняя скорость 17 км/ч, расстояние 20 км
  speed_coefficient = 0.4 + (17 / 80) = 0.6125
  consumption = 100 * 20 * 0.6125 = 1225 мАч
  
  Режим Tour: средняя скорость 22 км/ч, расстояние 30 км
  speed_coefficient = 0.4 + (22 / 80) = 0.675
  consumption = 100 * 30 * 0.675 = 2025 мАч
  
  Общий расход без учета высоты: 1225 + 2025 = 3250 мАч
  С перепадом высот 200м: 3250 * (1 + 200/1000) = 3250 * 1.2 = 3900 мАч
"""

from django.db import connection


def get_default_user_id():
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT id FROM auth_user WHERE username = %s",
            ['default_user']
        )
        user_row = cursor.fetchone()
        
        if user_row:
            return user_row[0]
        else:
            from django.utils import timezone
            cursor.execute(
                "INSERT INTO auth_user (username, email, first_name, last_name, "
                "password, is_superuser, is_staff, is_active, date_joined) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "RETURNING id",
                ['default_user', '', '', '', '!', False, False, True, timezone.now()]
            )
            return cursor.fetchone()[0]
