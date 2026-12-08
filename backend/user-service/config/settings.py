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
    "http://localhost:3000,http://127.0.0.1:3000",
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

    'profiles',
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

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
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
        'USER': os.getenv('USER_DB_USER'),
        'PASSWORD': os.getenv('USER_DB_PASSWORD'),
        'HOST': os.getenv('POSTGRES_HOST', '127.0.0.1'),
        'PORT': os.getenv('POSTGRES_PORT', '5432'),
        'OPTIONS': {
            'options': '-c search_path=user_service',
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


STATIC_URL = 'static/'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# --- API et JWT ---------------------------------------------------------
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTStatelessUserAuthentication',
    ],
}

INTERNAL_API_KEY = os.environ['INTERNAL_API_KEY']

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

# Reconnaissance faciale ("fake" pour les tests/démo, "aws" pour Rekognition)
FACE_ENGINE = os.environ.get("FACE_ENGINE", "fake")
FACE_MATCH_THRESHOLD = float(os.environ.get("FACE_MATCH_THRESHOLD", "90"))
AWS_REGION = os.environ.get("AWS_REGION", "eu-west-1")
AWS_ACCESS_KEY_ID = os.environ.get("AWS_ACCESS_KEY_ID", "")
AWS_SECRET_ACCESS_KEY = os.environ.get("AWS_SECRET_ACCESS_KEY", "")
DOCUMENT_MATCH_THRESHOLD = float(os.environ.get("DOCUMENT_MATCH_THRESHOLD", "80"))
DOCUMENT_REVIEW_THRESHOLD = float(os.environ.get("DOCUMENT_REVIEW_THRESHOLD", "65"))
