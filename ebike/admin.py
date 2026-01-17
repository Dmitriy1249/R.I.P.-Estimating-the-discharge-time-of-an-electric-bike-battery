from django.contrib import admin
from .models import RidingMode, BatteryEstimate, BatteryEstimateRidingMode


class BatteryEstimateRidingModeInline(admin.TabularInline):
    model = BatteryEstimateRidingMode
    extra = 1
    fields = ('riding_mode', 'distance')


@admin.register(RidingMode)
class RidingModeAdmin(admin.ModelAdmin):
    list_display = ('name', 'average_speed', 'status', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('name', 'description')
    readonly_fields = ('created_at',)


@admin.register(BatteryEstimate)
class BatteryEstimateAdmin(admin.ModelAdmin):
    list_display = ('id', 'status', 'trip_name', 'creator', 'created_at', 'predicted_consumption')
    list_filter = ('status', 'created_at')
    search_fields = ('trip_name', 'creator__username')
    readonly_fields = ('created_at',)
    inlines = [BatteryEstimateRidingModeInline]
    fieldsets = (
        ('Основная информация', {
            'fields': ('status', 'creator', 'trip_name', 'elevation_change', 'predicted_consumption')
        }),
        ('Даты и пользователи', {
            'fields': ('created_at', 'formed_at', 'moderator')
        }),
    )


@admin.register(BatteryEstimateRidingMode)
class BatteryEstimateRidingModeAdmin(admin.ModelAdmin):
    list_display = ('estimate', 'riding_mode', 'distance')
    list_filter = ('riding_mode',)
    search_fields = ('estimate__trip_name', 'riding_mode__name')

