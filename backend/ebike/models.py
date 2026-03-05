from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError


class RidingMode(models.Model):
    STATUS_CHOICES = [
        ('active', 'Действует'),
        ('deleted', 'Удалён'),
    ]

    name = models.CharField(max_length=100, unique=True, verbose_name='Название')
    description = models.TextField(verbose_name='Описание')
    average_speed = models.IntegerField(verbose_name='Средняя скорость (км/ч)')
    image_key = models.CharField(max_length=255, null=True, blank=True, verbose_name='Ключ изображения')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active', verbose_name='Статус')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Дата создания')

    class Meta:
        verbose_name = 'Режим езды'
        verbose_name_plural = 'Режимы езды'
        ordering = ['name']

    def __str__(self):
        return self.name


class BatteryEstimate(models.Model):
    STATUS_CHOICES = [
        ('draft', 'Черновик'),
        ('deleted', 'Удалён'),
        ('formed', 'Сформирован'),
        ('completed', 'Завершён'),
        ('rejected', 'Отклонён'),
    ]

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft', verbose_name='Статус')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Дата создания')
    creator = models.ForeignKey(User, on_delete=models.RESTRICT, related_name='created_estimates', verbose_name='Создатель')
    trip_name = models.CharField(max_length=255, null=True, blank=True, verbose_name='Название поездки')
    elevation_change = models.IntegerField(null=True, blank=True, verbose_name='Перепад высот (м)')
    predicted_consumption = models.IntegerField(null=True, blank=True, verbose_name='Прогнозируемый расход заряда (мАч)')
    formed_at = models.DateTimeField(null=True, blank=True, verbose_name='Дата формирования')
    moderator = models.ForeignKey(User, on_delete=models.RESTRICT, null=True, blank=True, related_name='moderated_estimates', verbose_name='Модератор')

    class Meta:
        verbose_name = 'Оценка батареи'
        verbose_name_plural = 'Оценки батареи'
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['creator', 'status'],
                condition=models.Q(status='draft'),
                name='unique_draft_per_user'
            )
        ]

    def __str__(self):
        return f'Оценка #{self.id} - {self.get_status_display()}'

    def clean(self):
        if self.status == 'draft':
            existing_draft = BatteryEstimate.objects.filter(
                creator=self.creator,
                status='draft'
            ).exclude(pk=self.pk)
            if existing_draft.exists():
                raise ValidationError('У пользователя уже есть заявка в статусе черновик')

    def calculate_predicted_consumption(self):
        BASE_CONSUMPTION_PER_KM = 100
        
        total_consumption = 0
        
        for estimate_mode in self.riding_modes.all():
            mode = estimate_mode.riding_mode
            distance = estimate_mode.distance
            
            speed_coefficient = 0.4 + (mode.average_speed / 80)
            mode_consumption = BASE_CONSUMPTION_PER_KM * distance * speed_coefficient
            total_consumption += mode_consumption
        
        if self.elevation_change:
            elevation_factor = 1 + (self.elevation_change / 1000)
            total_consumption *= elevation_factor
        
        return int(total_consumption)


class BatteryEstimateRidingMode(models.Model):
    estimate = models.ForeignKey(BatteryEstimate, on_delete=models.RESTRICT, related_name='riding_modes', verbose_name='Оценка батареи')
    riding_mode = models.ForeignKey(RidingMode, on_delete=models.RESTRICT, related_name='estimates', verbose_name='Режим езды')
    distance = models.IntegerField(verbose_name='Расстояние (км)')

    class Meta:
        verbose_name = 'Режим в оценке'
        verbose_name_plural = 'Режимы в оценках'
        unique_together = [['estimate', 'riding_mode']]

    def __str__(self):
        return f'{self.estimate} - {self.riding_mode} ({self.distance} км)'

