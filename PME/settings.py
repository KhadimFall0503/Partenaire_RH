from pathlib import Path
import os
from datetime import timedelta

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(nom, defaut=False):
    """Lit une variable d'environnement booléenne (True, 1, oui…)."""
    return os.environ.get(nom, str(defaut)).strip().lower() in {"1", "true", "vrai", "oui", "yes"}


def env_liste(nom, defaut=""):
    """Lit une liste séparée par des virgules."""
    return [valeur.strip() for valeur in os.environ.get(nom, defaut).split(",") if valeur.strip()]


# =============================================================================
# Sécurité : aucune valeur sensible dans le code, tout passe par l'environnement
# =============================================================================

DEBUG = env_bool("DJANGO_DEBUG", False)

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "cle-de-developpement-uniquement-jamais-en-production"
    else:
        raise ImproperlyConfigured("La variable DJANGO_SECRET_KEY est obligatoire lorsque DEBUG est désactivé.")

ALLOWED_HOSTS = env_liste("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost")
CSRF_TRUSTED_ORIGINS = env_liste("DJANGO_CSRF_ORIGINS")

if env_bool("DJANGO_HTTPS", False):
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

SESSION_COOKIE_HTTPONLY = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"


# =============================================================================
# Applications
# =============================================================================

INSTALLED_APPS = [
    "pages",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "axes",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "axes.middleware.AxesMiddleware",
]

ROOT_URLCONF = "PME.urls"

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
                "pages.context_processors.parametres",
            ],
        },
    },
]

WSGI_APPLICATION = "PME.wsgi.application"


# =============================================================================
# Base de données MySQL
# =============================================================================

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": os.environ.get("DB_NAME", "partenaire_rh"),
        "USER": os.environ.get("DB_USER", "partenaire"),
        "PASSWORD": os.environ.get("DB_PASSWORD", ""),
        "HOST": os.environ.get("DB_HOST", "127.0.0.1"),
        "PORT": os.environ.get("DB_PORT", "3306"),
        "OPTIONS": {
            "charset": "utf8mb4",
            "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
        },
    }
}


# =============================================================================
# Authentification et protection contre la force brute (django-axes)
# =============================================================================

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]

AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=30)
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_TEMPLATE = "admin/compte_bloque.html"


# =============================================================================
# Langue et fuseau horaire
# =============================================================================

LANGUAGE_CODE = "fr-ca"
TIME_ZONE = "America/Toronto"
USE_I18N = True
USE_TZ = True


# =============================================================================
# Fichiers statiques et médias
# =============================================================================

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"] if (BASE_DIR / "static").exists() else []

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# Fichiers privés (soumissions, ressources vendues) : BASE_DIR / "prive", jamais servis par MEDIA_URL


# =============================================================================
# Courriels : SMTP si les identifiants sont définis, sinon affichage console
# =============================================================================

EMAIL_UTILISATEUR = os.environ.get("EMAIL_UTILISATEUR", "")
EMAIL_MOT_DE_PASSE = os.environ.get("EMAIL_MOT_DE_PASSE", "")

if EMAIL_UTILISATEUR and EMAIL_MOT_DE_PASSE:
    MAILERS = {
        "default": {
            "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            "OPTIONS": {
                "host": os.environ.get("EMAIL_SERVEUR", "smtp-relay.brevo.com"),
                "use_tls": True,
                "username": EMAIL_UTILISATEUR,
                "password": EMAIL_MOT_DE_PASSE,
                "timeout": 15,
            },
        },
    }
else:
    MAILERS = {
        "default": {
            "BACKEND": "django.core.mail.backends.console.EmailBackend",
        },
    }

DEFAULT_FROM_EMAIL = os.environ.get("DJANGO_FROM_EMAIL", "no-reply@localhost")
SERVER_EMAIL = DEFAULT_FROM_EMAIL
COURRIEL_EQUIPE = os.environ.get("COURRIEL_EQUIPE", "")


# =============================================================================
# Paiements Stripe (ressources payantes)
# =============================================================================

STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY", "")
STRIPE_PUBLIC_KEY = os.environ.get("STRIPE_PUBLIC_KEY", "")
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
STRIPE_DEVISE = "cad"

# TPS et TVQ calculées par Stripe Tax (à activer dans le tableau de bord Stripe)
STRIPE_TAXES_AUTO = env_bool("STRIPE_TAXES_AUTO", False)

# Adresse publique du site : liens de retour après paiement et liens envoyés par courriel
SITE_URL = os.environ.get("SITE_URL", "http://127.0.0.1:8000").rstrip("/")

PAIEMENTS_ACTIFS = bool(STRIPE_SECRET_KEY and STRIPE_PUBLIC_KEY and STRIPE_WEBHOOK_SECRET)

if not DEBUG and STRIPE_SECRET_KEY.startswith("sk_test_") and not env_bool("STRIPE_TEST_AUTORISE", False):
    raise ImproperlyConfigured(
        "Une clé Stripe de test est utilisée hors développement. "
        "Utilisez une clé « sk_live_ » ou définissez STRIPE_TEST_AUTORISE=True sur un serveur de test."
    )