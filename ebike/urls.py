from django.urls import path
from . import views

urlpatterns = [
    path('', views.riding_modes_list, name='riding_modes_list'),
    path('riding-modes/<int:mode_id>/', views.riding_mode_detail, name='riding_mode_detail'),
    path('battery-estimate/<int:estimate_id>/', views.battery_estimate_detail, name='battery_estimate_detail'),
]

