"""
Утилиты для API: singleton функция для пользователя и валидация статусов
"""
from django.contrib.auth.models import User
from rest_framework.exceptions import ValidationError, PermissionDenied


_CURRENT_USER = None


def get_current_user():
    """
    Singleton функция для получения текущего пользователя (константа).
    Возвращает одного и того же пользователя во всех методах API.
    """
    global _CURRENT_USER
    
    if _CURRENT_USER is None:
        _CURRENT_USER, _ = User.objects.get_or_create(
            username='api_user',
            defaults={
                'email': 'api_user@example.com',
                'first_name': 'API',
                'last_name': 'User',
                'is_active': True,
            }
        )
    
    return _CURRENT_USER


def get_moderator_user():
    """
    Получить пользователя-модератора (константа).
    """
    moderator, _ = User.objects.get_or_create(
        username='moderator',
        defaults={
            'email': 'moderator@example.com',
            'first_name': 'Moderator',
            'last_name': 'User',
            'is_active': True,
            'is_staff': True,
        }
    )
    return moderator


def validate_status_transition(estimate, new_status, is_moderator=False):
    """
    Валидация перехода статуса заявки.
    
    Правила:
    - Создатель может: draft -> deleted, draft -> formed
    - Модератор может: formed -> completed, formed -> rejected
    """
    current_status = estimate.status
    allowed_transitions = {
        'draft': ['deleted', 'formed'],
        'formed': ['completed', 'rejected'],
    }
    
    if current_status not in allowed_transitions:
        raise ValidationError(f'Нельзя изменить статус с {current_status}')
    
    if new_status not in allowed_transitions[current_status]:
        raise ValidationError(
            f'Нельзя перейти из статуса {current_status} в {new_status}'
        )
    
    if current_status == 'draft' and is_moderator:
        raise PermissionDenied('Только создатель может изменять черновик')
    
    if current_status == 'formed' and not is_moderator:
        raise PermissionDenied('Только модератор может завершать/отклонять сформированную заявку')
    
    return True

