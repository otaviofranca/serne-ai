"""Configurações do projeto. Valores sensíveis vêm do arquivo .env."""
import os
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_list(name, default=""):
    return [v.strip() for v in os.getenv(name, default).split(",") if v.strip()]


SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-inseguro-troque-no-env")
DEBUG = os.getenv("DJANGO_DEBUG", "False").lower() == "true"
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")
# formulario expirado mostra uma pagina no visual do sistema (templates/csrf_failure.html)
CSRF_FAILURE_VIEW = "core.views.csrf_failure"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Apps do projeto
    "accounts",
    "documents",
    "summaries",
    "core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Banco: SQLite local; PostgreSQL (RDS) em produção via DATABASE_URL.
# "or" trata também o caso DATABASE_URL= (vazio) no .env.
DATABASES = {
    "default": dj_database_url.parse(
        os.getenv("DATABASE_URL") or f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
    )
}

# Autenticação
AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "core:dashboard"
LOGOUT_REDIRECT_URL = "accounts:login"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Fortaleza"
USE_I18N = True
USE_TZ = True

# CSS/JS. Em produção quem serve é o Nginx (collectstatic joga tudo em STATIC_ROOT)
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# fotos de perfil (pública, o Nginx serve em /media/)
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# PDFs ficam numa pasta separada que não tem URL pública.
# Só dá pra baixar pela view document_file, que confere se o usuário é o dono.
PRIVATE_STORAGE_ROOT = BASE_DIR / "private_storage"

# Upload: limite de 50 MB por PDF (RF-002)
MAX_PDF_UPLOAD_SIZE = 50 * 1024 * 1024
# Arquivos acima de 2,5 MB vão para disco temporário em vez de memória
FILE_UPLOAD_MAX_MEMORY_SIZE = 2_621_440
# limite da requisição, um pouco acima de 50 MB
DATA_UPLOAD_MAX_MEMORY_SIZE = 55 * 1024 * 1024

# LLM
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "mock").lower()
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "")
LLM_TIMEOUT = int(os.getenv("LLM_TIMEOUT", "25"))

# Segurança
# SAMEORIGIN permite o <iframe> do visualizador de PDF dentro do próprio site
X_FRAME_OPTIONS = "SAMEORIGIN"
# o check --deploy reclama de nao ser DENY, mas o iframe do PDF precisa do SAMEORIGIN
SILENCED_SYSTEM_CHECKS = ["security.W019"]
SECURE_CONTENT_TYPE_NOSNIFF = True

# Com HTTPS (Certbot) configurado, colocar DJANGO_HTTPS=True no .env.
# Liga cookies seguros, redirecionamento pra https e HSTS (resolve os
# avisos do "manage.py check --deploy").
if os.getenv("DJANGO_HTTPS", "False").lower() == "true":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30  # 30 dias
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    # o /health e chamado direto no Gunicorn pelos scripts de deploy, sem https
    SECURE_REDIRECT_EXEMPT = [r"^health/$"]
    # preload e pra lista fixa dos navegadores, nao faz sentido num dominio de trabalho
    SILENCED_SYSTEM_CHECKS.append("security.W021")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simples": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"},
    },
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "simples"}},
    "loggers": {
        "summaries": {"handlers": ["console"], "level": "INFO"},
        "documents": {"handlers": ["console"], "level": "INFO"},
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
    },
}

# Em produção os logs também vão pra arquivo (DJANGO_LOG_DIR=/var/log/serne no .env).
# O arquivo gira em 5 MB e guarda os 3 últimos.
LOG_DIR = os.getenv("DJANGO_LOG_DIR", "")
if LOG_DIR:
    LOGGING["handlers"]["arquivo"] = {
        "class": "logging.handlers.RotatingFileHandler",
        "filename": os.path.join(LOG_DIR, "serne.log"),
        "maxBytes": 5 * 1024 * 1024,
        "backupCount": 3,
        "formatter": "simples",
        "encoding": "utf-8",
    }
    for logger in LOGGING["loggers"].values():
        logger["handlers"].append("arquivo")
