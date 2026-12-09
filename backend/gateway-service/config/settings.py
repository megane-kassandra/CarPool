import os
import sys
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent.parent
BACKEND_ROOT = PROJECT_ROOT / 'backend'
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))
load_dotenv(PROJECT_ROOT / '.env')

SECRET_KEY = os.getenv('DJANGO_SECRET_KEY', 'local-gateway-key-change-before-deployment')
DEBUG = os.getenv('DJANGO_DEBUG', 'True').lower() == 'true'
ALLOWED_HOSTS = [value.strip() for value in os.getenv('DJANGO_ALLOWED_HOSTS', '127.0.0.1,localhost').split(',') if value.strip()]
CORS_ALLOWED_ORIGINS = [value.strip() for value in os.getenv('CORS_ALLOWED_ORIGINS', '').split(',') if value.strip()]

INSTALLED_APPS = ['django.contrib.staticfiles', 'corsheaders']
MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.middleware.common.CommonMiddleware',
]
ROOT_URLCONF = 'config.urls'
WSGI_APPLICATION = 'config.wsgi.application'
TEMPLATES = []
STATIC_URL = '/static/'
STATICFILES_DIRS = [BACKEND_ROOT / 'shared' / 'static']
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
USE_TZ = True

CONFIG_SERVICE_URL = os.getenv('CONFIG_SERVICE_URL', 'http://127.0.0.1:8501').rstrip('/')
SERVICE_REGISTRY_URL = os.getenv('SERVICE_REGISTRY_URL', 'http://127.0.0.1:8500').rstrip('/')
INTERNAL_API_KEY = os.getenv('INTERNAL_API_KEY', '')
