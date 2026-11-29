import os
from urllib.parse import urlsplit, unquote, parse_qs
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "spike-only-synthetic-not-for-production")
DEBUG = False
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
if os.environ.get("SP01_ENV") == "cloud":
    if not os.environ.get("DJANGO_SECRET_KEY") or len(SECRET_KEY) < 32:
        raise ValueError("Explicit cloud secret key required")
    if not os.environ.get("ALLOWED_HOSTS") or "*" in ALLOWED_HOSTS:
        raise ValueError("Explicit cloud hostnames required")
    if not os.environ.get("DATABASE_URL"):
        raise ValueError("Explicit cloud PostgreSQL URL required")
ROOT_URLCONF = "config.urls"
INSTALLED_APPS = []
MIDDLEWARE = []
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
