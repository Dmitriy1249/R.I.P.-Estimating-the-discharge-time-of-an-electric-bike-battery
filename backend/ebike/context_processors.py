from django.db import connection
from .utils import get_default_user_id


def current_estimate(request):
    user_id = get_default_user_id()
    
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT id FROM ebike_batteryestimate "
            "WHERE creator_id = %s AND status = %s "
            "ORDER BY created_at DESC LIMIT 1",
            [user_id, 'draft']
        )
        estimate_row = cursor.fetchone()
        
        if estimate_row:
            estimate_id = estimate_row[0]
            cursor.execute(
                "SELECT COUNT(*) FROM ebike_batteryestimateridingmode "
                "WHERE estimate_id = %s",
                [estimate_id]
            )
            count = cursor.fetchone()[0]
            return {
                'estimate_id': estimate_id,
                'estimate_modes_count': count,
            }
    
    return {
        'estimate_id': None,
        'estimate_modes_count': 0,
    }
