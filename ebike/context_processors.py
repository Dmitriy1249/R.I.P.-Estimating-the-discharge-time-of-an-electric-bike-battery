from .mock_data import get_battery_estimate


def current_estimate(request):
    """Добавляет информацию о текущей оценке батареи во все шаблоны"""
    current_estimate = get_battery_estimate(1)
    return {
        'estimate_id': current_estimate['id'] if current_estimate else None,
        'estimate_modes_count': len(current_estimate['riding_modes']) if current_estimate else 0,
    }

