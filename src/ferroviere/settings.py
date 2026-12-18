import os
from pathlib import Path

RENDER_HOST = os.environ.get("RENDER_EXTERNAL_HOSTNAME")
DEBUG = not RENDER_HOST and os.environ.get("DEBUG") == "1"
SECRET_KEY = (
    os.environ["SECRET_KEY"]
    if RENDER_HOST
    else os.environ.get(
        "SECRET_KEY", "local-development-key-not-for-production"
    )
)
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
if RENDER_HOST:
    ALLOWED_HOSTS.append(RENDER_HOST)

INSTALLED_APPS = ["django.contrib.staticfiles", "ferroviere.web"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "ferroviere.urls"
WSGI_APPLICATION = "ferroviere.wsgi.application"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request"
            ]
        },
    },
]
STATIC_URL = "/static/"
# Collect assets into the checkout from which Gunicorn starts.
STATIC_ROOT = Path.cwd() / "staticfiles"
WHITENOISE_MIMETYPES = {".webmanifest": "application/manifest+json"}
LANGUAGE_CODE = "it"
TIME_ZONE = "Europe/Rome"
ROOT_ROUTE_PROVIDER = os.environ.get("ROOT_ROUTE_PROVIDER", "trenitalia")
BUSONE_CLIENT = os.environ.get("BUSONE_CLIENT", "")
BUSONE_USE = os.environ.get("BUSONE_USE", "personal")
SECURE_SSL_REDIRECT = bool(RENDER_HOST)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = 31536000 if RENDER_HOST else 0
SECURE_REDIRECT_EXEMPT = [r"^health/$"]
