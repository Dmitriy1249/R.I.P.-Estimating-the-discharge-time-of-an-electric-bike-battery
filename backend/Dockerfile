FROM python:3.11-slim

WORKDIR /app

# Установка системных зависимостей
RUN apt-get update && apt-get install -y \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Копирование файлов зависимостей
COPY requirements.txt .

# Установка Python зависимостей
RUN pip install --no-cache-dir -r requirements.txt

# Копирование кода приложения
COPY . .

# Создание директорий для статических файлов
RUN mkdir -p /app/static/images
RUN mkdir -p /app/static/css
RUN mkdir -p /app/staticfiles

# Порт для приложения
EXPOSE 8000 8443

# Команда запуска
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]

