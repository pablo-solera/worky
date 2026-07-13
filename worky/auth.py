"""Autenticación en Workday vía SSO de Microsoft.

Estrategia (login manual la primera vez, luego sesión persistente):
- Se navega directamente a la página de fichajes.
- Si Workday nos redirige al login SSO, se abre la ventana visible y se
  ESPERA a que el usuario complete el login manualmente (email, contraseña,
  OTP y "mantener sesión iniciada"). No se automatiza ningún paso, lo que
  evita depender del orden concreto de pantallas de Microsoft.
- Gracias al contexto persistente, en ejecuciones posteriores ya hay sesión
  y no se pide nada (corre en headless).
"""
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeout

from . import config


def is_on_login(page: Page) -> bool:
    """True si la URL actual corresponde a una pantalla de login SSO."""
    url = (page.url or "").lower()
    return any(hint in url for hint in config.LOGIN_HOST_HINTS)


def is_in_workday(page: Page) -> bool:
    """True si estamos dentro de Workday (dominio myworkday y no en login)."""
    url = (page.url or "").lower()
    return "myworkday.com" in url and not is_on_login(page)


def goto_time_entry(page: Page) -> None:
    """Navega a la vista de introducción de horas."""
    page.goto(config.TIME_ENTRY_URL, wait_until="domcontentloaded")
    try:
        page.wait_for_load_state("networkidle", timeout=config.DEFAULT_TIMEOUT)
    except PlaywrightTimeout:
        pass


def needs_login(page: Page) -> bool:
    """Navega a la página de fichajes y devuelve True si hace falta login."""
    goto_time_entry(page)
    return not is_in_workday(page)


def is_in_workday_after_goto(page: Page) -> bool:
    """Navega a la página de fichajes y confirma que hay sesión útil.

    No basta con que la URL sea de Workday: verificamos además que el panel del
    calendario haya cargado, para descartar pantallas intermedias o de error.
    """
    goto_time_entry(page)
    if not is_in_workday(page):
        return False
    try:
        page.wait_for_selector(
            config.CALENDAR_READY_SELECTOR, timeout=config.DEFAULT_TIMEOUT
        )
        return True
    except PlaywrightTimeout:
        return False


def try_sso_autologin(page: Page) -> bool:
    """Intenta completar el SSO automáticamente reutilizando la sesión de Microsoft.

    Las cookies de sesión de Workday (JSESSIONID) expiran al cerrar el
    navegador, pero las de Microsoft persisten. Por eso, al reabrir, Workday
    manda de nuevo por el SSO; si Microsoft aún reconoce la sesión, el flujo se
    completa solo (sin credenciales ni OTP).

    Devuelve True si acabamos dentro de Workday; False si Microsoft pide
    interacción (credenciales/OTP), en cuyo caso hace falta el login manual.
    """
    # Si estamos en la pantalla de selección de método de Workday, pulsar SSO.
    _click_sso_option(page)

    # Dar tiempo a que la cadena de redirecciones SSO se complete sola.
    try:
        page.wait_for_url(
            lambda url: "myworkday.com" in url.lower()
            and not any(h in url.lower() for h in config.LOGIN_HOST_HINTS),
            timeout=config.SSO_AUTOLOGIN_TIMEOUT,
        )
    except PlaywrightTimeout:
        return False

    try:
        page.wait_for_load_state("networkidle", timeout=config.DEFAULT_TIMEOUT)
    except PlaywrightTimeout:
        pass
    return is_in_workday(page)


def _click_sso_option(page: Page) -> None:
    """Pulsa 'Login using Single Sign-On' si aparece la pantalla de selección."""
    candidates = [
        lambda: page.get_by_role("link", name="Login using Single Sign-On"),
        lambda: page.get_by_text("Login using Single Sign-On", exact=False),
        lambda: page.locator("a[href*='login-saml2']"),
        lambda: page.locator("[class*='authSelectorButton']").first,
    ]
    for factory in candidates:
        try:
            el = factory()
            el.wait_for(timeout=4000)
            el.click()
            return
        except PlaywrightTimeout:
            continue
        except Exception:
            continue


def wait_for_manual_login(page: Page) -> None:
    """Espera a que el usuario complete el login manualmente en la ventana.

    Si aparece la pantalla intermedia de Workday para elegir método de
    autenticación (SSO), se pulsa automáticamente para no añadir un paso extra.
    Después se muestran instrucciones y se bloquea hasta que la navegación
    vuelva a un dominio de Workday.
    """
    _click_sso_option(page)

    print("=" * 64)
    print("  INICIO DE SESIÓN NECESARIO")
    print("  Se ha abierto una ventana del navegador.")
    print("  Completa el login en ella (usuario, contraseña y código 2FA).")
    print("  Cuando marques 'mantener la sesión iniciada', worky recordará")
    print("  la sesión y las próximas veces no te pedirá nada.")
    print("  Esperando a que entres en Workday...")
    print("=" * 64)

    try:
        # Esperamos hasta que la URL sea de Workday (login completado).
        page.wait_for_url(
            lambda url: "myworkday.com" in url.lower()
            and not any(h in url.lower() for h in config.LOGIN_HOST_HINTS),
            timeout=config.LOGIN_TIMEOUT,
        )
    except PlaywrightTimeout as exc:
        raise RuntimeError(
            "Se agotó el tiempo de espera del login. Vuelve a ejecutar el "
            "comando e inicia sesión en la ventana del navegador."
        ) from exc

    try:
        page.wait_for_load_state("networkidle", timeout=config.DEFAULT_TIMEOUT)
    except PlaywrightTimeout:
        pass

    print("Sesión iniciada correctamente. Continuando...")
