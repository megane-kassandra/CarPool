"""
Paramètres Django de l'Auth Service CarPool.
Les secrets viennent du fichier .env à la racine du projet CarPool.
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
# Racine du projet CarPool (là où se trouve .env)
PROJECT_ROOT = BASE_DIR.parent.parent
# Les modules partagés vivent dans backend/shared et doivent être importables
# quel que soit le dossier depuis lequel manage.py est lancé.
BACKEND_ROOT = PROJECT_ROOT / 'backend'
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

load_dotenv(PROJECT_ROOT / ".env")


def env_list(name, default=""):
    """Lit une variable d'environnement 'a,b,c' et renvoie la liste ['a','b','c']."""
    return [v.strip() for v in os.getenv(name, default).split(",") if v.strip()]


# --- Sécurité -----------------------------------------------------------
# Plus de clé en dur : on exige qu'elle soit définie dans .env
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]

DEBUG = os.getenv("DJANGO_DEBUG", "True") == "True"

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost")

CORS_ALLOWED_ORIGINS = env_list(
    "CORS_ALLOWED_ORIGINS",
    "http://localhost:3000,http://127.0.0.1:3000,http://localhost:8000,http://127.0.0.1:8000,http://localhost:8001,http://127.0.0.1:8001,http://localhost:8002,http://127.0.0.1:8002,http://localhost:8003,http://127.0.0.1:8003,http://localhost:8004,http://127.0.0.1:8004",
)


# --- Applications -------------------------------------------------------
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    'rest_framework',
    'corsheaders',

    'trips',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',   # doit être le premier
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

# OpenStreetMap bloque les tuiles si le navigateur n'envoie pas de Referer.
# Cette politique ne transmet que l'origine sur les requêtes externes.
SECURE_REFERRER_POLICY = os.getenv(
    'DJANGO_SECURE_REFERRER_POLICY', 'strict-origin-when-cross-origin',
)

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [PROJECT_ROOT / 'backend' / 'shared' / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'shared.context_processors.service_urls',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'


# --- Base de données ----------------------------------------------------
# PostgreSQL : une base 'carpool', un schéma isolé par service (auth_service ici).
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.getenv('POSTGRES_DB'),
        'USER': os.getenv('TRIP_DB_USER'),
        'PASSWORD': os.getenv('TRIP_DB_PASSWORD'),
        'HOST': os.getenv('POSTGRES_HOST', '127.0.0.1'),
        'PORT': os.getenv('POSTGRES_PORT', '5432'),
        'OPTIONS': {
            'options': '-c search_path=trip_service',
        },
    }
}

# Pour `python manage.py test` : base SQLite en mémoire.
# (La base de test PostgreSQL n'aurait pas le schéma auth_service.)
if 'test' in sys.argv:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': ':memory:',
        }
    }


# --- Mots de passe ------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]


# --- Internationalisation ----------------------------------------------
LANGUAGE_CODE = 'fr'
TIME_ZONE = 'Africa/Douala'
USE_I18N = True
USE_TZ = True


STATIC_URL = '/static/'
STATICFILES_DIRS = [PROJECT_ROOT / 'backend' / 'shared' / 'static']
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# --- API et JWT ---------------------------------------------------------
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTStatelessUserAuthentication',
    ],
}

INTERNAL_API_KEY = os.environ['INTERNAL_API_KEY']
BOOKING_SERVICE_URL = os.getenv('BOOKING_SERVICE_URL', 'http://127.0.0.1:8002')
OSM_NOMINATIM_URL = os.getenv('OSM_NOMINATIM_URL', 'https://nominatim.openstreetmap.org/search')
OSM_NOMINATIM_REVERSE_URL = os.getenv('OSM_NOMINATIM_REVERSE_URL', 'https://nominatim.openstreetmap.org/reverse')
OSM_NOMINATIM_USER_AGENT = os.getenv(
    'OSM_NOMINATIM_USER_AGENT',
    'CarPool/0.1 (+https://github.com/megane-kassandra/CarPool)',
)
OSRM_ROUTING_URL = os.getenv('OSRM_ROUTING_URL', 'https://router.project-osrm.org')
# Taux indicatif utilisé par l'interface : FCFA par kilomètre et par place.
TRIP_PRICE_PER_KM = max(1, int(os.getenv('TRIP_PRICE_PER_KM', '50')))
USER_SERVICE_URL = os.getenv('USER_SERVICE_URL', 'http://127.0.0.1:8004')
EXPRESS_PICKUP_RADIUS_METERS = int(os.getenv('EXPRESS_PICKUP_RADIUS_METERS', '10000'))

from datetime import timedelta  # noqa: E402

SIMPLE_JWT = {
    # Clé DÉDIE aux jetons, partagée avec les autres services (qui ne font que vérifier).
    # Elle est distincte de SECRET_KEY, qui reste propre à cet Auth Service.
    'SIGNING_KEY': os.environ['JWT_SIGNING_KEY'],
    'ALGORITHM': 'HS256',
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=30),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'AUTH_HEADER_TYPES': ('Bearer',),
    'USER_ID_FIELD': 'id',
    'USER_ID_CLAIM': 'user_id',
}
