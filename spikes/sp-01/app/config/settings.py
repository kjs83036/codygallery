import os
from urllib.parse import urlsplit, unquote, parse_qs
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "spike-only-synthetic-not-for-production")
DEBUG = False
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
IS_CLOUD = os.environ.get("SP01_ENV") == "cloud"
if IS_CLOUD:
    if (not os.environ.get("DJANGO_SECRET_KEY") or len(SECRET_KEY) < 50
            or len(set(SECRET_KEY)) < 5 or SECRET_KEY.startswith("django-insecure-")):
        raise ValueError("Explicit cloud secret key required")
    if not os.environ.get("ALLOWED_HOSTS") or "*" in ALLOWED_HOSTS:
        raise ValueError("Explicit cloud hostnames required")
    if not os.environ.get("DATABASE_URL"):
        raise ValueError("Explicit cloud PostgreSQL URL required")
ROOT_URLCONF = "config.urls"
INSTALLED_APPS = []
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https") if IS_CLOUD else None
SECURE_SSL_REDIRECT = IS_CLOUD
SECURE_HSTS_SECONDS = 3600 if IS_CLOUD else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
CSRF_COOKIE_SECURE = IS_CLOUD
SESSION_COOKIE_SECURE = IS_CLOUD
USE_TZ = True
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
if os.environ.get("DATABASE_URL"):
    u = urlsplit(os.environ["DATABASE_URL"])
    if u.scheme not in ("postgres", "postgresql"):
        raise ValueError("PostgreSQL URL required")
    query = parse_qs(u.query)
    options = {"connect_timeout": 10, "sslmode": query.get("sslmode", ["require"])[0]}
    if "channel_binding" in query:
        options["channel_binding"] = query["channel_binding"][0]
    DATABASES = {"default": {"ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(u.path[1:]), "USER": unquote(u.username or ""),
        "PASSWORD": unquote(u.password or ""), "HOST": u.hostname,
        "PORT": u.port or 5432, "CONN_MAX_AGE": 0,
        "OPTIONS": options}}
