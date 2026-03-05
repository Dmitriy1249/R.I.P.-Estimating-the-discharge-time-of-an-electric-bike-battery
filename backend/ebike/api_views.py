"""
API Views для REST API
"""
import uuid
import os
import pickle
import base64
from pathlib import Path
import requests
import threading
from django.utils import timezone
from django.shortcuts import get_object_or_404
from django.contrib.auth.models import User
from django.contrib.auth import authenticate, login, logout
from django.core.cache import cache
from django_redis import get_redis_connection
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi
from .models import RidingMode, BatteryEstimate, BatteryEstimateRidingMode
from .serializers import (
    RidingModeSerializer, BatteryEstimateListSerializer,
    BatteryEstimateDetailSerializer, BatteryEstimateUpdateSerializer,
    BatteryEstimateRidingModeSerializer, CartIconSerializer,
    UserSerializer, UserRegisterSerializer
)
from .api_utils import get_moderator_user, validate_status_transition
from .permissions import IsModerator, IsCreatorOrReadOnly, IsCreatorOrModerator, IsCreator
from .minio_client import get_minio_client, get_image_url
from django.conf import settings


def build_async_payload(bike_charge):
    modes_payload = []
    for estimate_mode in bike_charge.riding_modes.select_related('riding_mode').all():
        modes_payload.append({
            'distance': estimate_mode.distance,
            'average_speed': estimate_mode.riding_mode.average_speed,
        })

    return {
        'estimate_id': bike_charge.id,
        'elevation_change': bike_charge.elevation_change or 0,
        'modes': modes_payload,
        'callback_url': f"{settings.ASYNC_MAIN_URL}/api/bike-charge/{bike_charge.id}/async-result/",
        'token': settings.ASYNC_SERVICE_TOKEN,
    }


def trigger_async_service(bike_charge):
    def _send():
        try:
            requests.post(
                f"{settings.ASYNC_SERVICE_URL}/async-calc",
                json=build_async_payload(bike_charge),
                timeout=5,
                verify=False,
            )
        except Exception:
            pass

    thread = threading.Thread(target=_send, daemon=True)
    thread.start()


class RidingModeViewSet(viewsets.ModelViewSet):
    """
    ViewSet для режимов езды (услуг)
    """
    queryset = RidingMode.objects.all()
    serializer_class = RidingModeSerializer
    http_method_names = ['get', 'post', 'put', 'delete', 'head', 'options']
    
    def get_queryset(self):
        """Фильтрация по name, status и average_speed"""
        queryset = RidingMode.objects.all()
        name = self.request.query_params.get('name', None)
        status_filter = self.request.query_params.get('status', None)
        speed_min = self.request.query_params.get('average_speed_min', None)
        speed_max = self.request.query_params.get('average_speed_max', None)
        
        if name:
            queryset = queryset.filter(name__icontains=name)
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        if speed_min:
            try:
                queryset = queryset.filter(average_speed__gte=int(speed_min))
            except (ValueError, TypeError):
                pass
        if speed_max:
            try:
                queryset = queryset.filter(average_speed__lte=int(speed_max))
            except (ValueError, TypeError):
                pass
        
        return queryset.order_by('name')
    
    def destroy(self, request, *args, **kwargs):
        """Логическое удаление и удаление изображения из Minio"""
        instance = self.get_object()
        
        if instance.image_key:
            try:
                client = get_minio_client()
                client.remove_object(settings.MINIO_BUCKET_NAME, instance.image_key)
            except Exception:
                pass
        
        instance.status = 'deleted'
        instance.save()
        
        return Response(status=status.HTTP_204_NO_CONTENT)
    
    @action(detail=True, methods=['post'], url_path='add-to-bike-charge', permission_classes=[IsAuthenticated])
    def add_to_estimate(self, request, pk=None):
        """Добавить режим езды в заявку-черновик"""
        riding_mode = self.get_object()
        user = request.user
        
        bike_charge, created = BatteryEstimate.objects.get_or_create(
            creator=user,
            status='draft',
            defaults={
                'trip_name': 'Новая поездка',
                'elevation_change': 0,
            }
        )
        
        BatteryEstimateRidingMode.objects.get_or_create(
            estimate=bike_charge,
            riding_mode=riding_mode,
            defaults={'distance': 0}
        )
        
        return Response({
            'success': True,
            'message': f'Режим {riding_mode.name} добавлен в заявку',
            'bike_charge_id': bike_charge.id
        }, status=status.HTTP_200_OK)
    
    @action(detail=True, methods=['post'], parser_classes=[MultiPartParser, FormParser])
    def image(self, request, pk=None):
        """Добавить/заменить изображение режима езды"""
        riding_mode = self.get_object()
        
        if 'image' not in request.FILES:
            return Response(
                {'error': 'Файл изображения не предоставлен'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        image_file = request.FILES['image']
        
        file_extension = os.path.splitext(image_file.name)[1]
        image_key = f"{uuid.uuid4().hex}{file_extension}"
        
        try:
            client = get_minio_client()
            
            if riding_mode.image_key:
                try:
                    client.remove_object(settings.MINIO_BUCKET_NAME, riding_mode.image_key)
                except Exception:
                    pass
            
            client.put_object(
                settings.MINIO_BUCKET_NAME,
                image_key,
                image_file,
                length=image_file.size,
                content_type=image_file.content_type
            )
            
            riding_mode.image_key = image_key
            riding_mode.save()
            
            return Response({
                'success': True,
                'message': 'Изображение загружено',
                'image_url': get_image_url(image_key)
            }, status=status.HTTP_200_OK)
            
        except Exception as e:
            return Response(
                {'error': f'Ошибка загрузки изображения: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class BatteryEstimateViewSet(viewsets.ReadOnlyModelViewSet):
    """
    ViewSet для заявок (BatteryEstimate)
    """
    queryset = BatteryEstimate.objects.all()
    
    def get_queryset(self):
        """Исключить удаленные и черновики, фильтрация по дате и статусу"""
        user = self.request.user
        
        if not user.is_authenticated:
            return BatteryEstimate.objects.none()
        
        queryset = BatteryEstimate.objects.exclude(
            status__in=['deleted', 'draft']
        ).select_related('creator', 'moderator')
        
        if not user.is_staff:
            queryset = queryset.filter(creator=user)
        
        formed_at_gte = self.request.query_params.get('formed_at__gte', None)
        formed_at_lte = self.request.query_params.get('formed_at__lte', None)
        status_filter = self.request.query_params.get('status', None)
        
        if formed_at_gte:
            queryset = queryset.filter(formed_at__gte=formed_at_gte)
        if formed_at_lte:
            queryset = queryset.filter(formed_at__lte=formed_at_lte)
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        
        return queryset.order_by('-formed_at', '-created_at')
    
    def list(self, request, *args, **kwargs):
        """Получить список заявок с проверкой авторизации"""
        if not request.user.is_authenticated:
            return Response(
                {'error': 'Требуется авторизация'},
                status=status.HTTP_401_UNAUTHORIZED
            )
        return super().list(request, *args, **kwargs)
    
    def retrieve(self, request, *args, **kwargs):
        """Получить детальную информацию о заявке (включая черновики)"""
        try:
            instance = BatteryEstimate.objects.select_related('creator', 'moderator').prefetch_related('riding_modes__riding_mode').get(pk=kwargs['pk'])
        except BatteryEstimate.DoesNotExist:
            return Response(
                {'error': 'Заявка не найдена'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        if instance.status == 'deleted':
            return Response(
                {'error': 'Нельзя просматривать удаленную заявку'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        serializer = self.get_serializer(instance)
        return Response(serializer.data)
    
    def get_serializer_class(self):
        """Выбор сериализатора в зависимости от действия"""
        if self.action == 'list':
            return BatteryEstimateListSerializer
        return BatteryEstimateDetailSerializer
    
    @action(detail=False, methods=['get'], url_path='cart-icon', permission_classes=[IsAuthenticated])
    def cart_icon(self, request):
        """Получить информацию для иконки корзины"""
        user = request.user
        
        bike_charge = BatteryEstimate.objects.filter(
            creator=user,
            status='draft'
        ).first()
        
        if bike_charge:
            modes_count = bike_charge.riding_modes.count()
            serializer = CartIconSerializer({
                'bike_charge_id': bike_charge.id,
                'modes_count': modes_count
            })
        else:
            serializer = CartIconSerializer({
                'bike_charge_id': None,
                'modes_count': 0
            })
        
        return Response(serializer.data)
    
    @action(detail=True, methods=['put'], url_path='update-bike-charge', permission_classes=[IsAuthenticated, IsCreatorOrReadOnly])
    def update_estimate(self, request, pk=None):
        """Обновить поля заявки"""
        try:
            bike_charge = BatteryEstimate.objects.get(pk=pk)
        except BatteryEstimate.DoesNotExist:
            return Response(
                {'error': 'Заявка не найдена'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        if bike_charge.creator != request.user:
            return Response(
                {'error': 'Только создатель может изменять заявку'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        if bike_charge.status == 'deleted':
            return Response(
                {'error': 'Нельзя изменять удаленную заявку'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        serializer = BatteryEstimateUpdateSerializer(bike_charge, data=request.data, partial=True)
        
        if serializer.is_valid():
            serializer.save()
            detail_serializer = BatteryEstimateDetailSerializer(bike_charge)
            return Response(detail_serializer.data)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['put'], permission_classes=[IsAuthenticated, IsCreator])
    def form(self, request, pk=None):
        """Сформировать заявку создателем"""
        try:
            bike_charge = BatteryEstimate.objects.get(pk=pk)
        except BatteryEstimate.DoesNotExist:
            return Response(
                {'error': 'Заявка не найдена'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        if bike_charge.creator != request.user:
            return Response(
                {'error': 'Только создатель может формировать заявку'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        if bike_charge.status != 'draft':
            return Response(
                {'error': 'Можно формировать только черновик'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if not bike_charge.trip_name:
            return Response(
                {'error': 'Необходимо указать название поездки'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if bike_charge.elevation_change is None:
            return Response(
                {'error': 'Необходимо указать перепад высот'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if not bike_charge.riding_modes.exists():
            return Response(
                {'error': 'В заявке должна быть хотя бы одна услуга'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        bike_charge.status = 'formed'
        bike_charge.formed_at = timezone.now()
        bike_charge.save()
        
        serializer = BatteryEstimateDetailSerializer(bike_charge)
        return Response(serializer.data)
    
    @swagger_auto_schema(
        method='put',
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=['status'],
            properties={
                'status': openapi.Schema(
                    type=openapi.TYPE_STRING,
                    enum=['completed', 'rejected'],
                    description='Статус заявки: completed или rejected'
                ),
            }
        ),
        responses={
            200: openapi.Response('Заявка обновлена', BatteryEstimateDetailSerializer),
            400: openapi.Response('Ошибка валидации'),
            403: openapi.Response('Доступ запрещен'),
            404: openapi.Response('Заявка не найдена'),
        }
    )
    @action(detail=True, methods=['put'], url_path='moderate', permission_classes=[IsAuthenticated, IsModerator])
    def moderate(self, request, pk=None):
        """Завершить или отклонить заявку модератором"""
        try:
            bike_charge = BatteryEstimate.objects.get(pk=pk)
        except BatteryEstimate.DoesNotExist:
            return Response(
                {'error': 'Заявка не найдена'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        if not request.user.is_staff:
            return Response(
                {'error': 'Только модератор может завершать или отклонять заявки'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        if bike_charge.status != 'formed':
            return Response(
                {'error': 'Можно завершить или отклонить только сформированную заявку'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        new_status = request.data.get('status')
        if not new_status:
            return Response(
                {'error': 'Поле status обязательно'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if new_status not in ['completed', 'rejected']:
            return Response(
                {'error': 'Статус должен быть "completed" или "rejected"'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            validate_status_transition(bike_charge, new_status, is_moderator=True)
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        bike_charge.status = new_status
        bike_charge.moderator = request.user
        
        if new_status == 'completed':
            bike_charge.predicted_consumption = None
        
        bike_charge.save()
        
        if new_status == 'completed':
            trigger_async_service(bike_charge)
        
        serializer = BatteryEstimateDetailSerializer(bike_charge)
        return Response(serializer.data)
    
    @action(detail=True, methods=['delete'], url_path='delete-bike-charge', permission_classes=[IsAuthenticated, IsCreator])
    def delete_estimate(self, request, pk=None):
        """Логическое удаление заявки создателем"""
        try:
            bike_charge = BatteryEstimate.objects.get(pk=pk)
        except BatteryEstimate.DoesNotExist:
            return Response(
                {'error': 'Заявка не найдена'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        if bike_charge.creator != request.user:
            return Response(
                {'error': 'Только создатель может удалить заявку'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        bike_charge.status = 'deleted'
        bike_charge.save()
        
        return Response({'success': True, 'message': 'Заявка удалена'})

    @action(detail=True, methods=['post'], url_path='async-calc', permission_classes=[IsAuthenticated, IsCreatorOrModerator])
    def async_calc(self, request, pk=None):
        """Запустить асинхронный расчет"""
        bike_charge = get_object_or_404(BatteryEstimate, pk=pk)
        trigger_async_service(bike_charge)
        return Response({'success': True, 'message': 'Асинхронный расчет запущен'})

    @action(detail=True, methods=['put'], url_path='async-result', permission_classes=[AllowAny])
    def async_result(self, request, pk=None):
        """Обновить результат асинхронного расчета по ключу"""
        token = request.headers.get('X-Async-Key') or request.data.get('token')
        if token != settings.ASYNC_SERVICE_TOKEN:
            return Response({'error': 'Неверный ключ'}, status=status.HTTP_403_FORBIDDEN)

        bike_charge = get_object_or_404(BatteryEstimate, pk=pk)
        predicted_consumption = request.data.get('predicted_consumption')

        try:
            predicted_consumption = int(predicted_consumption)
        except (TypeError, ValueError):
            return Response({'error': 'predicted_consumption должен быть числом'}, status=status.HTTP_400_BAD_REQUEST)

        bike_charge.predicted_consumption = predicted_consumption
        bike_charge.save()

        serializer = BatteryEstimateDetailSerializer(bike_charge)
        return Response(serializer.data)


class BatteryEstimateRidingModeView(APIView):
    """
    API для работы с м-м таблицей (услуги в заявке)
    """
    permission_classes = [IsAuthenticated, IsCreatorOrReadOnly]
    
    def delete(self, request, bike_charge_id, mode_id):
        """Удалить услугу из заявки"""
        bike_charge = get_object_or_404(BatteryEstimate, id=bike_charge_id)
        
        if bike_charge.creator != request.user:
            return Response(
                {'error': 'Только создатель может удалять услуги из заявки'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        riding_mode = get_object_or_404(RidingMode, id=mode_id)
        
        deleted_count, _ = BatteryEstimateRidingMode.objects.filter(
            estimate=bike_charge,
            riding_mode=riding_mode
        ).delete()
        
        if deleted_count > 0:
            return Response({'success': True, 'message': 'Услуга удалена из заявки'})
        else:
            return Response(
                {'error': 'Услуга не найдена в заявке'},
                status=status.HTTP_404_NOT_FOUND
            )
    
    def put(self, request, bike_charge_id, mode_id):
        """Изменить distance в м-м записи"""
        bike_charge = get_object_or_404(BatteryEstimate, id=bike_charge_id)
        
        if bike_charge.creator != request.user:
            return Response(
                {'error': 'Только создатель может изменять услуги в заявке'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        riding_mode = get_object_or_404(RidingMode, id=mode_id)
        
        distance = request.data.get('distance')
        if distance is None:
            return Response(
                {'error': 'Поле distance обязательно'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            distance = int(distance)
        except (ValueError, TypeError):
            return Response(
                {'error': 'distance должен быть числом'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            bike_charge_mode = BatteryEstimateRidingMode.objects.get(
                estimate=bike_charge,
                riding_mode=riding_mode
            )
        except BatteryEstimateRidingMode.DoesNotExist:
            return Response(
                {'error': 'Услуга не найдена в заявке'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        bike_charge_mode.distance = distance
        bike_charge_mode.save()
        
        serializer = BatteryEstimateRidingModeSerializer(bike_charge_mode)
        return Response(serializer.data)


class UserRegisterView(APIView):
    """Регистрация нового пользователя"""
    permission_classes = [AllowAny]
    
    @swagger_auto_schema(
        request_body=UserRegisterSerializer,
        responses={
            201: openapi.Response('Пользователь создан', UserSerializer),
            400: openapi.Response('Ошибка валидации'),
        }
    )
    def post(self, request):
        serializer = UserRegisterSerializer(data=request.data)
        if serializer.is_valid():
            user = serializer.save()
            response_serializer = UserSerializer(user)
            return Response(response_serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class UserMeView(APIView):
    """Получить или обновить информацию о текущем пользователе (личный кабинет)"""
    permission_classes = [IsAuthenticated]
    
    @swagger_auto_schema(
        responses={
            200: openapi.Response('Информация о пользователе', UserSerializer),
            401: openapi.Response('Требуется авторизация'),
        }
    )
    def get(self, request):
        serializer = UserSerializer(request.user)
        return Response({
            'success': True,
            'user': serializer.data
        })
    
    @swagger_auto_schema(
        request_body=UserSerializer,
        responses={
            200: openapi.Response('Пользователь обновлен', UserSerializer),
            400: openapi.Response('Ошибка валидации'),
            401: openapi.Response('Требуется авторизация'),
        }
    )
    def put(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response({
                'success': True,
                'user': serializer.data
            })
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class UserLoginView(APIView):
    """Аутентификация пользователя"""
    permission_classes = [AllowAny]
    
    @swagger_auto_schema(
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=['username', 'password'],
            properties={
                'username': openapi.Schema(type=openapi.TYPE_STRING, description='Имя пользователя'),
                'password': openapi.Schema(type=openapi.TYPE_STRING, description='Пароль'),
            }
        ),
        responses={
            200: openapi.Response('Успешная аутентификация', UserSerializer),
            401: openapi.Response('Неверные учетные данные'),
        }
    )
    def post(self, request):
        username = request.data.get('username')
        password = request.data.get('password')
        
        if not username or not password:
            return Response(
                {'error': 'Требуются username и password'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        user = authenticate(request, username=username, password=password)
        
        if user is None:
            return Response(
                {'error': 'Неверные учетные данные'},
                status=status.HTTP_401_UNAUTHORIZED
            )
        
        if not user.is_active:
            return Response(
                {'error': 'Учетная запись неактивна'},
                status=status.HTTP_401_UNAUTHORIZED
            )
        
        login(request, user)
        serializer = UserSerializer(user)
        return Response({
            'success': True,
            'message': 'Вход выполнен успешно',
            'user': serializer.data
        })


class UserLogoutView(APIView):
    """Деавторизация пользователя"""
    permission_classes = [IsAuthenticated]
    
    @swagger_auto_schema(
        responses={
            200: openapi.Response('Выход выполнен успешно'),
            401: openapi.Response('Требуется авторизация'),
        }
    )
    def post(self, request):
        logout(request)
        return Response({
            'success': True,
            'message': 'Выход выполнен успешно'
        })


class ActiveSessionsView(APIView):
    """
    API для получения активных сессий (только для модераторов)
    """
    permission_classes = [IsAuthenticated, IsModerator]
    
    @swagger_auto_schema(
        responses={
            200: openapi.Response(
                'Список активных сессий',
                openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        'count': openapi.Schema(type=openapi.TYPE_INTEGER),
                        'sessions': openapi.Schema(
                            type=openapi.TYPE_ARRAY,
                            items=openapi.Schema(
                                type=openapi.TYPE_OBJECT,
                                properties={
                                    'session_key': openapi.Schema(type=openapi.TYPE_STRING),
                                    'username': openapi.Schema(type=openapi.TYPE_STRING, nullable=True),
                                    'user_id': openapi.Schema(type=openapi.TYPE_INTEGER, nullable=True),
                                    'email': openapi.Schema(type=openapi.TYPE_STRING, nullable=True),
                                }
                            )
                        )
                    }
                )
            ),
            403: openapi.Response('Доступ запрещен'),
        }
    )
    def get(self, request):
        """Получить все активные сессии с логинами пользователей через Lua скрипт"""
        try:
            lua_script_path = Path(__file__).parent / 'lua' / 'get_active_sessions.lua'
            with open(lua_script_path, 'r', encoding='utf-8') as f:
                lua_script = f.read()
            
            redis_conn = get_redis_connection('default')
            script = redis_conn.register_script(lua_script)
            
            sessions_data = script()
            
            active_sessions = []
            for session_item in sessions_data:
                session_key = session_item.get('session_key', '')
                session_data_raw = session_item.get('data', '')
                
                username = None
                user_id = None
                email = None
                
                try:
                    if session_data_raw:
                        try:
                            session_data = pickle.loads(session_data_raw)
                        except:
                            try:
                                session_data = pickle.loads(base64.b64decode(session_data_raw))
                            except:
                                session_data = {}
                        
                        user_id = session_data.get('_auth_user_id')
                        
                        if user_id:
                            try:
                                user = User.objects.get(id=user_id)
                                username = user.username
                                email = user.email
                            except User.DoesNotExist:
                                pass
                except Exception:
                    pass
                
                active_sessions.append({
                    'session_key': session_key,
                    'username': username,
                    'user_id': user_id,
                    'email': email
                })
            
            return Response({
                'count': len(active_sessions),
                'sessions': active_sessions
            })
            
        except Exception as e:
            return Response(
                {'error': f'Ошибка получения сессий: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
