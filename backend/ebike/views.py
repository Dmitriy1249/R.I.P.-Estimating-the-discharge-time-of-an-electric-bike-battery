from django.shortcuts import render, redirect
from django.http import Http404
from django.db import connection
from .minio_client import get_image_url


def handler404(request, exception):
    return redirect('riding_modes_list')


def riding_modes_list(request):
    mode_name_query = request.GET.get('mode_name', '').strip()
    
    with connection.cursor() as cursor:
        if mode_name_query:
            cursor.execute(
                "SELECT id, name, description, average_speed, image_key, status, created_at "
                "FROM ebike_ridingmode "
                "WHERE status = %s AND name ILIKE %s "
                "ORDER BY name",
                ['active', f'%{mode_name_query}%']
            )
        else:
            cursor.execute(
                "SELECT id, name, description, average_speed, image_key, status, created_at "
                "FROM ebike_ridingmode "
                "WHERE status = %s "
                "ORDER BY name",
                ['active']
            )
        
        columns = [col[0] for col in cursor.description]
        modes_list = []
        for row in cursor.fetchall():
            mode_dict = dict(zip(columns, row))
            mode_dict['image_url'] = get_image_url(mode_dict['image_key']) if mode_dict['image_key'] else None
            modes_list.append(mode_dict)
    
    context = {
        'riding_modes': modes_list,
        'mode_name_query': mode_name_query,
    }
    
    return render(request, 'riding_modes/list.html', context)


def riding_mode_detail(request, mode_id):
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT id, name, description, average_speed, image_key, status, created_at "
            "FROM ebike_ridingmode "
            "WHERE id = %s AND status = %s",
            [mode_id, 'active']
        )
        
        row = cursor.fetchone()
        if not row:
            return redirect('riding_modes_list')
        
        columns = [col[0] for col in cursor.description]
        mode_dict = dict(zip(columns, row))
        mode_dict['image_url'] = get_image_url(mode_dict['image_key']) if mode_dict['image_key'] else None
    
    context = {
        'riding_mode': mode_dict,
    }
    
    return render(request, 'riding_modes/detail.html', context)


def battery_estimate_detail(request, estimate_id):
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT id, status, created_at, creator_id, trip_name, elevation_change, "
            "predicted_consumption, formed_at, moderator_id "
            "FROM ebike_batteryestimate "
            "WHERE id = %s",
            [estimate_id]
        )
        
        row = cursor.fetchone()
        if not row:
            return redirect('riding_modes_list')
        
        columns = [col[0] for col in cursor.description]
        estimate_data = dict(zip(columns, row))
        
        if estimate_data['status'] == 'deleted':
            return redirect('riding_modes_list')
        
        cursor.execute(
            "SELECT rm.id, rm.name, rm.average_speed, rm.image_key, berm.distance "
            "FROM ebike_batteryestimateridingmode berm "
            "INNER JOIN ebike_ridingmode rm ON berm.riding_mode_id = rm.id "
            "WHERE berm.estimate_id = %s",
            [estimate_id]
        )
        
        estimate_modes = []
        total_distance = 0
        for row in cursor.fetchall():
            mode_id, name, average_speed, image_key, distance = row
            distance = distance if distance is not None else 0
            total_distance += distance
            mode_dict = {
                'mode_id': mode_id,
                'name': name,
                'average_speed': average_speed,
                'distance': distance,
                'image_key': image_key,
                'image_url': get_image_url(image_key) if image_key else None,
            }
            estimate_modes.append(mode_dict)
        
        estimate_dict = {
            'id': estimate_data['id'],
            'trip_name': estimate_data['trip_name'],
            'elevation_change': estimate_data['elevation_change'],
            'predicted_consumption': estimate_data['predicted_consumption'],
            'status': estimate_data['status'],
            'riding_modes': estimate_modes,
        }
    
    context = {
        'estimate': estimate_dict,
        'total_distance': total_distance,
    }
    
    return render(request, 'battery_estimate/detail.html', context)


def add_mode_to_estimate(request, mode_id):
    from .utils import get_default_user_id
    user_id = get_default_user_id()
    
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT id FROM ebike_ridingmode WHERE id = %s AND status = %s",
            [mode_id, 'active']
        )
        if not cursor.fetchone():
            return redirect('riding_modes_list')
        
        cursor.execute(
            "SELECT id FROM ebike_batteryestimate "
            "WHERE creator_id = %s AND status = %s",
            [user_id, 'draft']
        )
        estimate_row = cursor.fetchone()
        
        if estimate_row:
            estimate_id = estimate_row[0]
        else:
            from django.utils import timezone
            cursor.execute(
                "INSERT INTO ebike_batteryestimate "
                "(status, created_at, creator_id, trip_name, elevation_change) "
                "VALUES (%s, %s, %s, %s, %s) "
                "RETURNING id",
                ['draft', timezone.now(), user_id, 'Новая поездка', 0]
            )
            estimate_id = cursor.fetchone()[0]
        
        cursor.execute(
            "SELECT id FROM ebike_batteryestimateridingmode "
            "WHERE estimate_id = %s AND riding_mode_id = %s",
            [estimate_id, mode_id]
        )
        if not cursor.fetchone():
            cursor.execute(
                "INSERT INTO ebike_batteryestimateridingmode "
                "(estimate_id, riding_mode_id, distance) "
                "VALUES (%s, %s, %s)",
                [estimate_id, mode_id, 0]
            )
    
    return redirect('riding_modes_list')


def delete_estimate(request, estimate_id):
    from .utils import get_default_user_id
    user_id = get_default_user_id()
    
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT status FROM ebike_batteryestimate WHERE id = %s AND creator_id = %s",
            [estimate_id, user_id]
        )
        estimate_row = cursor.fetchone()
        
        if not estimate_row:
            return redirect('riding_modes_list')
        
        if estimate_row[0] != 'deleted':
            cursor.execute(
                "UPDATE ebike_batteryestimate SET status = %s WHERE id = %s",
                ['deleted', estimate_id]
            )
    
    return redirect('riding_modes_list')
