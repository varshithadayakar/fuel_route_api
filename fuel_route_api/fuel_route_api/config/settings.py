"""Django settings for the fuel-route API."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env_float(name, default):
    return float(os.environ.get(name, default))


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-insecure-key-change-me")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "*").split(",")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "rest_framework",
    "routing",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
    }
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

# Route results are cached so repeat requests cost zero external calls.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "fuel-route",
    }
}

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_TZ = True
STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---- Fuel-route domain settings -------------------------------------------
FUEL_ROUTE = {
    "VEHICLE_RANGE_MILES": 500.0,
    "VEHICLE_MPG": 10.0,
    # Tank is full at the start of the trip (the starting fuel is not billed).
    "START_FUEL_MILES": 500.0,
    # Stations within this distance of the route are candidates. Widened
    # automatically when the route would otherwise be infeasible.
    # Prices within this margin ($/gal) count as equal -> fewer, more practical stops.
    "PRICE_TOLERANCE": env_float("PRICE_TOLERANCE", 0.05),
    # Avoid token top-ups: stops buying less than this are removed when the route allows.
    "MIN_PURCHASE_GALLONS": env_float("MIN_PURCHASE_GALLONS", 5),
    "CORRIDOR_MILES": env_float("CORRIDOR_MILES", 10),
    "CORRIDOR_FALLBACK_MILES": (25.0, 50.0),
    "OSRM_BASE_URL": os.environ.get("OSRM_BASE_URL", "https://router.project-osrm.org"),
    "NOMINATIM_URL": os.environ.get("NOMINATIM_URL", "https://nominatim.openstreetmap.org/search"),
    "HTTP_TIMEOUT": 10,
    "USER_AGENT": os.environ.get("HTTP_USER_AGENT", "fuel-route-assessment/1.0 (contact: candidate)"),
    "CACHE_SECONDS": 60 * 60 * 24,
    "STATIONS_CSV": BASE_DIR / "data" / "fuel-prices-for-be-assessment.csv",
}
