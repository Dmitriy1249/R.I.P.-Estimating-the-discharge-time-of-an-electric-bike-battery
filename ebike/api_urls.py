"""
URL маршруты для REST API
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .api_views import (
    RidingModeViewSet, BatteryEstimateViewSet,
    BatteryEstimateRidingModeView, UserRegisterView, UserMeView,
    UserLoginView, UserLogoutView, ActiveSessionsView
)

router = DefaultRouter()
router.register(r'riding-modes', RidingModeViewSet, basename='riding-mode')
router.register(r'bike-charge', BatteryEstimateViewSet, basename='estimate')

urlpatterns = [
    path('', include(router.urls)),
    path('bike-charge/<int:bike_charge_id>/modes/<int:mode_id>/', 
         BatteryEstimateRidingModeView.as_view(), 
         name='estimate-mode-detail'),
    path('users/register/', 
         UserRegisterView.as_view(), 
         name='user-register'),
    path('users/me/', 
         UserMeView.as_view(), 
         name='user-me'),
    path('users/login/', 
         UserLoginView.as_view(), 
         name='user-login'),
    path('users/logout/', 
         UserLogoutView.as_view(), 
         name='user-logout'),
    path('users/active-sessions/', 
         ActiveSessionsView.as_view(), 
         name='active-sessions'),
]

