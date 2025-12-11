from django.shortcuts import render
from .mock_data import get_riding_modes, get_battery_estimate
from .minio_client import get_image_url


def riding_modes_list(request):
    """Список режимов езды"""
    search_query = request.GET.get('mode_name', '').strip()
    
    riding_modes = get_riding_modes()
    
    if search_query:
        riding_modes = [m for m in riding_modes if search_query.lower() in m['name'].lower()]
    
    for mode in riding_modes:
        mode['image_url'] = get_image_url(mode['image_key'])
    
    context = {
        'riding_modes': riding_modes,
        'search_query': search_query,
    }
    
    return render(request, 'riding_modes/list.html', context)


def riding_mode_detail(request, mode_id):
    """Детали режима езды"""
    riding_modes = get_riding_modes()
    riding_mode = next((m for m in riding_modes if m['id'] == mode_id), None)
    
    if not riding_mode:
        from django.http import Http404
        raise Http404("Riding mode not found")
    
    riding_mode['image_url'] = get_image_url(riding_mode['image_key'])
    
    context = {
        'riding_mode': riding_mode,
    }
    
    return render(request, 'riding_modes/detail.html', context)


def battery_estimate_detail(request, estimate_id):
    """Страница оценки батареи"""
    estimate = get_battery_estimate(estimate_id)
    
    if not estimate:
        from django.http import Http404
        raise Http404("Battery estimate not found")
    
    total_distance = sum(mode['distance'] for mode in estimate['riding_modes'])
    
    for estimate_mode in estimate['riding_modes']:
        mode = next((m for m in get_riding_modes() if m['id'] == estimate_mode['mode_id']), None)
        if mode:
            estimate_mode['image_url'] = get_image_url(mode['image_key'])
            estimate_mode['name'] = mode['name']
            estimate_mode['speed_range'] = mode['speed_range']
    
    context = {
        'estimate': estimate,
        'total_distance': total_distance,
    }
    
    return render(request, 'battery_estimate/detail.html', context)

