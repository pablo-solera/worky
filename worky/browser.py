"""Gestión del navegador con contexto persistente de Playwright.

La sesión (cookies + localStorage) se guarda en ``USER_DATA_DIR`` para
conservar el login SSO/2FA entre ejecuciones.
"""
from contextlib import contextmanager

from playwright.sync_api import sync_playwright

from . import config


@contextmanager
def browser_context(headless: bool):
    """Abre un contexto persistente de Chromium.

    Args:
        headless: si True, sin ventana (sesión ya válida). Si False, muestra
            la ventana para poder completar el login/OTP manualmente.

    Yields:
        (context, page): el contexto persistente y su primera página.

    Nota: se usa el Chromium completo (no headless-shell) y el modo headless
    "new" para que el perfil, cookies y localStorage se compartan de forma
    consistente entre ejecuciones visibles y headless. Así la sesión SSO se
    conserva y no hay que reintroducir el 2FA cada vez.
    """
    launch_args = ["--start-maximized"] if not headless else ["--headless=new"]

    with sync_playwright() as p:
        p.selectors.set_test_id_attribute(config.TEST_ID_ATTR)

        context = p.chromium.launch_persistent_context(
            user_data_dir=str(config.USER_DATA_DIR),
            # headless=False + '--headless=new' => usa el Chromium completo en
            # modo headless nuevo (mismo binario/perfil que el modo visible).
            headless=False,
            channel="chromium",
            args=launch_args,
            # En headless usamos un viewport alto para que el calendario del día
            # (24h ~ 1152px) quepa entero sin scroll y los clicks por
            # coordenadas sean fiables. En visible dejamos la ventana libre.
            viewport={"width": 1600, "height": 1400} if headless else None,
            no_viewport=not headless,
        )
        context.set_default_timeout(config.DEFAULT_TIMEOUT)

        page = context.pages[0] if context.pages else context.new_page()
        try:
            yield context, page
        finally:
            context.close()
