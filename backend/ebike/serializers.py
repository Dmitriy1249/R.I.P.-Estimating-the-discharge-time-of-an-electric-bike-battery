"""
Сериализаторы для REST API
"""
from rest_framework import serializers
from .models import RidingMode, BatteryEstimate, BatteryEstimateRidingMode
from django.contrib.auth.models import User
from .minio_client import get_image_url


class RidingModeSerializer(serializers.ModelSerializer):
    """Сериализатор для режима езды"""
    image_url = serializers.SerializerMethodField()
    
    class Meta:
        model = RidingMode
        fields = ['id', 'name', 'description', 'average_speed', 'image_key', 
                  'image_url', 'status', 'created_at']
        read_only_fields = ['id', 'created_at']
    
    def get_image_url(self, obj):
        """Получить URL изображения из Minio"""
        if obj.image_key:
            return get_image_url(obj.image_key)
        return None


class BatteryEstimateRidingModeSerializer(serializers.ModelSerializer):
    """Сериализатор для связи заявки и режима езды"""
    mode_id = serializers.IntegerField(source='riding_mode.id', read_only=True)
    name = serializers.CharField(source='riding_mode.name', read_only=True)
    average_speed = serializers.IntegerField(source='riding_mode.average_speed', read_only=True)
    image_url = serializers.SerializerMethodField()
    
    class Meta:
        model = BatteryEstimateRidingMode
        fields = ['mode_id', 'name', 'average_speed', 'distance', 'image_url']
    
    def get_image_url(self, obj):
        """Получить URL изображения режима езды"""
        if obj.riding_mode.image_key:
            return get_image_url(obj.riding_mode.image_key)
        return None


class BatteryEstimateListSerializer(serializers.ModelSerializer):
    """Сериализатор для списка заявок"""
    creator_username = serializers.CharField(source='creator.username', read_only=True)
    moderator_username = serializers.CharField(source='moderator.username', read_only=True, allow_null=True)
    calculated_field = serializers.SerializerMethodField()
    
    class Meta:
        model = BatteryEstimate
        fields = ['id', 'status', 'trip_name', 'creator_username', 'moderator_username',
                  'formed_at', 'predicted_consumption', 'calculated_field']
    
    def get_calculated_field(self, obj):
        """
        Вычисляемое поле: количество записей м-м с непустым predicted_consumption.
        Если результат в м-м, то считаем количество записей с непустым полем.
        В данном случае predicted_consumption в заявке, но можно считать количество услуг.
        """
        return obj.riding_modes.count()


class BatteryEstimateDetailSerializer(serializers.ModelSerializer):
    """Сериализатор для детальной информации о заявке"""
    creator_username = serializers.CharField(source='creator.username', read_only=True)
    moderator_username = serializers.CharField(source='moderator.username', read_only=True, allow_null=True)
    riding_modes = BatteryEstimateRidingModeSerializer(many=True, read_only=True)
    
    class Meta:
        model = BatteryEstimate
        fields = ['id', 'status', 'created_at', 'trip_name', 'elevation_change',
                  'predicted_consumption', 'formed_at', 'creator_username',
                  'moderator_username', 'riding_modes']
        read_only_fields = ['id', 'status', 'created_at', 'formed_at', 
                           'creator_username', 'moderator_username', 'predicted_consumption']


class BatteryEstimateUpdateSerializer(serializers.ModelSerializer):
    """Сериализатор для обновления заявки (только разрешенные поля)"""
    class Meta:
        model = BatteryEstimate
        fields = ['trip_name', 'elevation_change']
    
    def validate(self, data):
        """Запретить изменение системных полей"""
        forbidden_fields = ['id', 'status', 'creator', 'moderator', 
                          'created_at', 'formed_at', 'predicted_consumption']
        for field in forbidden_fields:
            if field in data:
                raise serializers.ValidationError(
                    f'Поле {field} нельзя изменять через API'
                )
        return data


class CartIconSerializer(serializers.Serializer):
    """Сериализатор для иконки корзины"""
    bike_charge_id = serializers.IntegerField(allow_null=True)
    modes_count = serializers.IntegerField()


class UserSerializer(serializers.ModelSerializer):
    """Сериализатор для пользователя"""
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 
                  'date_joined', 'is_active']
        read_only_fields = ['id', 'username', 'date_joined', 'is_active']


class UserRegisterSerializer(serializers.ModelSerializer):
    """Сериализатор для регистрации пользователя"""
    password = serializers.CharField(write_only=True, min_length=8)
    
    class Meta:
        model = User
        fields = ['username', 'email', 'password', 'first_name', 'last_name']
    
    def create(self, validated_data):
        """Создать пользователя с хешированием пароля"""
        password = validated_data.pop('password')
        user = User.objects.create_user(password=password, **validated_data)
        return user

