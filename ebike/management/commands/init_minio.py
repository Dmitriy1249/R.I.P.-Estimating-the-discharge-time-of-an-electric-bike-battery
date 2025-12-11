from django.core.management.base import BaseCommand
from django.conf import settings
from ebike.minio_client import get_minio_client
from minio.error import S3Error
import json


class Command(BaseCommand):
    help = 'Инициализирует Minio bucket'

    def handle(self, *args, **options):
        self.stdout.write('Инициализация Minio...')
        
        try:
            client = get_minio_client()
            bucket_name = settings.MINIO_BUCKET_NAME
            
            if not client.bucket_exists(bucket_name):
                client.make_bucket(bucket_name)
                self.stdout.write(
                    self.style.SUCCESS(f'Bucket "{bucket_name}" создан успешно')
                )
            else:
                self.stdout.write(
                    self.style.WARNING(f'Bucket "{bucket_name}" уже существует')
                )
            
            policy = {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Principal": {"AWS": ["*"]},
                        "Action": ["s3:GetObject"],
                        "Resource": [f"arn:aws:s3:::{bucket_name}/*"]
                    }
                ]
            }
            
            try:
                client.set_bucket_policy(bucket_name, json.dumps(policy))
                self.stdout.write(
                    self.style.SUCCESS(f'Bucket policy установлена для "{bucket_name}"')
                )
            except Exception as e:
                self.stdout.write(
                    self.style.WARNING(f'Не удалось установить bucket policy: {e}')
                )
            
            self.stdout.write(
                self.style.SUCCESS('\nИнициализация Minio завершена')
            )
            
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f'Ошибка при инициализации Minio: {e}')
            )

