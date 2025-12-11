from django.conf import settings
from minio import Minio
from minio.error import S3Error
import urllib3


def get_minio_client():
    """Создает клиент Minio"""
    http_client = urllib3.PoolManager(
        timeout=urllib3.util.Timeout.DEFAULT_TIMEOUT,
        cert_reqs='CERT_NONE',
        retries=urllib3.util.Retry(
            total=3,
            backoff_factor=0.3,
            status_forcelist=[500, 502, 503, 504]
        )
    )
    
    client = Minio(
        settings.MINIO_ENDPOINT,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=settings.MINIO_SECURE,
        http_client=http_client
    )
    
    return client


def get_image_url(image_key):
    """Генерирует публичный URL изображения из Minio"""
    protocol = 'https' if settings.MINIO_SECURE else 'http'
    host = 'localhost:9001' if not settings.MINIO_SECURE else settings.MINIO_ENDPOINT
    bucket_name = settings.MINIO_BUCKET_NAME
    
    url = f'{protocol}://{host}/{bucket_name}/{image_key}'
    return url

