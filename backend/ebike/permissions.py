"""
Permissions классы для контроля доступа к API
"""
from rest_framework import permissions


class IsModerator(permissions.BasePermission):
    """
    Разрешение только для модераторов (is_staff=True)
    """
    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated and request.user.is_staff


class IsCreatorOrReadOnly(permissions.BasePermission):
    """
    Разрешение: создатель может изменять, остальные только читать
    """
    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        
        if hasattr(obj, 'creator'):
            return obj.creator == request.user
        
        return False


class IsCreatorOrModerator(permissions.BasePermission):
    """
    Разрешение: создатель или модератор могут изменять
    """
    def has_object_permission(self, request, view, obj):
        if request.user.is_staff:
            return True
        
        if hasattr(obj, 'creator'):
            return obj.creator == request.user
        
        return False


class IsCreator(permissions.BasePermission):
    """
    Разрешение только для создателя объекта
    """
    def has_object_permission(self, request, view, obj):
        if hasattr(obj, 'creator'):
            return obj.creator == request.user
        return False





