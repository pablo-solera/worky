"""Configuración central de worky."""
import os
from pathlib import Path

from dotenv import load_dotenv

# Raíz del proyecto (carpeta que contiene el paquete worky/)
ROOT = Path(__file__).resolve().parent.parent

load_dotenv(ROOT / ".env")

# --- Credenciales (desde .env) ---
# Referencia informativa de la cuenta. El login es manual/SSO, por lo que no
# se usan para autenticar automáticamente (evita depender de las pantallas de
# Microsoft). Se conservan por compatibilidad con el .env existente.
USERNAME = os.getenv("TIMERTASK_USERNAME", "")
PASSWORD = os.getenv("TIMERTASK_PASSWORD", "")

# --- Sesión persistente de Playwright ---
# Aquí se guardan cookies + localStorage para conservar el SSO/2FA.
USER_DATA_DIR = ROOT / ".worky_session"

# --- URLs de Workday ---
LOGIN_URL = "https://wd5.myworkday.com/solera/login-saml2.htmld"
# URL directa a la vista "Introducción de horas" (día actual).
# Descubierta en la fase de exploración; evita navegar por menús.
TIME_ENTRY_URL = "https://wd5.myworkday.com/solera/d/task/2997$4767.htmld"

# Dominios/rutas que indican que NO hay sesión (estamos en el login SSO o en
# la pantalla intermedia de selección de método de Workday).
LOGIN_HOST_HINTS = (
    "login.microsoftonline.com",
    "login-saml2",
    "adfs",
    "/login",
    "-identity.myworkday.com",  # pantalla "Login using Single Sign-On"
    "authgwy",
)

# Atributo usado como test-id en Workday.
TEST_ID_ATTR = "data-automation-id"

# Selector que confirma que el calendario de fichajes ha cargado (sesión útil).
CALENDAR_READY_SELECTOR = ".gwt-appointment-panel"

# Timeouts (ms)
DEFAULT_TIMEOUT = 20000
LOGIN_TIMEOUT = 120000  # el login manual con OTP puede tardar
SSO_AUTOLOGIN_TIMEOUT = 25000  # espera para el re-login SSO automático (sin OTP)

# --- Marcador de sesión ---
# Archivo que indica que ya se completó un login manual alguna vez. Sirve para
# decidir si arrancar en headless (silencioso) o en visible (para loguear).
SESSION_MARKER = USER_DATA_DIR / ".worky_logged_in"


def session_marker_exists() -> bool:
    """True si ya se ha iniciado sesión manualmente en el pasado."""
    return SESSION_MARKER.exists()


def write_session_marker() -> None:
    """Registra que ya hay una sesión iniciada."""
    SESSION_MARKER.parent.mkdir(parents=True, exist_ok=True)
    SESSION_MARKER.touch()
