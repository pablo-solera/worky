"""Interacción con la vista 'Introducción de horas' de Workday.

Selectores y flujos validados en vivo durante la exploración:
- Cada fichaje es un ``[data-automation-id="calendarevent"]`` con atributos
  ``data-automation-startdate`` / ``-enddate`` en formato ``M-D-H-m``,
  ``data-automation-eventid`` (id interno) y un hijo con ``title``.
- Crear: click NATIVO en un hueco del panel del día -> rellenar inputs
  "Entrada"/"Salida" -> botón "Aceptar".
- Borrar: click en el fichaje -> botón "Eliminar" -> confirmar "Aceptar".

Nota: GWT ignora clicks sintéticos; Playwright hace clicks nativos, así que
funcionan correctamente.
"""
from dataclasses import dataclass

from playwright.sync_api import (
    Error as PlaywrightError,
    Page,
    TimeoutError as PlaywrightTimeout,
)

from . import config

EVENT_SELECTOR = "[data-automation-id='calendarevent']"
DIALOG_SELECTOR = "[data-automation-id='popUpDialog']"
APPT_PANEL_SELECTOR = ".gwt-appointment-panel"
VIEW_OPTION_SELECTOR = "[data-automation-id='dropdown-option']"


@dataclass
class Punch:
    """Un fichaje leído del calendario."""
    row_id: int          # id local por fila (1, 2, 3...) mostrado al usuario
    event_id: str        # id interno de Workday (ej. "5773$12247029")
    start: str           # "HH:MM"
    end: str             # "HH:MM"
    hours: str           # duración textual (ej. "1 Hora(s)")
    status: str          # ej. "No enviado"
    start_minutes: int   # para ordenar


def _parse_dt_attr(value: str) -> tuple[int, int]:
    """Convierte 'M-D-H-m' -> (hora, minuto). Ej: '7-9-18-30' -> (18, 30).

    Ante un formato inesperado devuelve (0, 0) para no romper la lectura.
    """
    parts = (value or "").split("-")
    if len(parts) != 4 or not all(p.lstrip("-").isdigit() for p in parts):
        return (0, 0)
    return int(parts[2]), int(parts[3])


def _fmt_hhmm(h: int, m: int) -> str:
    return f"{h:02d}:{m:02d}"


def open_time_entry(page: Page) -> None:
    """Asegura que estamos en la vista de introducción de horas de hoy (día)."""
    if config.TIME_ENTRY_URL not in (page.url or ""):
        page.goto(config.TIME_ENTRY_URL, wait_until="domcontentloaded")
    # Esperar a que cargue el calendario (aparezca el panel o algún evento).
    try:
        page.wait_for_selector(APPT_PANEL_SELECTOR, timeout=config.DEFAULT_TIMEOUT)
    except PlaywrightTimeout:
        pass
    ensure_day_view(page)


def ensure_day_view(page: Page) -> None:
    """Cambia la vista del calendario a 'Día' si está en 'Semana'.

    La vista se controla con una pill (botón con title='Semana'/'Día'). Al
    fichar en modo Semana el hueco del panel no corresponde al día correcto,
    por eso forzamos siempre la vista Día.
    """
    pill = page.locator("button[title='Semana']").first
    try:
        # Si la pill no dice "Semana" (ya está en Día), no hay nada que hacer.
        if pill.count() == 0 or not pill.is_visible():
            return
    except PlaywrightError:
        return

    try:
        pill.click()
        # Elegir la opción "Día" del desplegable.
        page.locator(VIEW_OPTION_SELECTOR, has_text="Día").first.click(
            timeout=config.DEFAULT_TIMEOUT
        )
        # Esperar a que el calendario se re-renderice en vista día.
        page.wait_for_timeout(1000)
        page.wait_for_selector(APPT_PANEL_SELECTOR, timeout=config.DEFAULT_TIMEOUT)
    except PlaywrightError:
        # Si el cambio de vista falla, seguimos: puede que ya estuviera en Día.
        pass


def read_punches(page: Page) -> list[Punch]:
    """Lee los fichajes del día actual y los devuelve ordenados por hora."""
    open_time_entry(page)

    raw = page.eval_on_selector_all(
        EVENT_SELECTOR,
        """
        (els) => els.map(e => {
            const titleEl = e.querySelector('[title]');
            return {
                eventId: e.getAttribute('data-automation-eventid') || '',
                start: e.getAttribute('data-automation-startdate') || '',
                end: e.getAttribute('data-automation-enddate') || '',
                title: titleEl ? titleEl.getAttribute('title') : ''
            };
        })
        """,
    )

    punches: list[Punch] = []
    for item in raw:
        sh, sm = _parse_dt_attr(item["start"])
        eh, em = _parse_dt_attr(item["end"])
        # title: "Regular | 6:00 - 6:30 | 0,5 Hora(s) | No enviado"
        parts = [p.strip() for p in (item["title"] or "").split("|")]
        hours = parts[2] if len(parts) > 2 else ""
        status = parts[3] if len(parts) > 3 else ""
        punches.append(
            Punch(
                row_id=0,  # se asigna tras ordenar
                event_id=item["eventId"],
                start=_fmt_hhmm(sh, sm),
                end=_fmt_hhmm(eh, em),
                hours=hours,
                status=status,
                start_minutes=sh * 60 + sm,
            )
        )

    punches.sort(key=lambda p: p.start_minutes)
    for i, p in enumerate(punches, start=1):
        p.row_id = i
    return punches


def add_punch(page: Page, time_in: str, time_out: str) -> None:
    """Crea un fichaje con las horas dadas ('HH:MM').

    Abre el diálogo de creación con un click nativo en el panel del día y
    corrige las horas exactas en los inputs de tiempo.
    """
    open_time_entry(page)
    _open_create_dialog(page)

    # Diálogo activo (el más reciente si hubiera varios en el DOM).
    dialog = page.locator(DIALOG_SELECTOR).last
    dialog.wait_for(timeout=config.DEFAULT_TIMEOUT)

    # Los inputs de tiempo son 'standaloneTimeWidget': [0]=Entrada, [1]=Salida.
    widgets = dialog.locator("[data-automation-id='standaloneTimeWidget']")
    widgets.first.locator("input").fill(time_in)
    widgets.last.locator("input").fill(time_out)

    # Blur para que Workday valide/recalcule antes de aceptar.
    page.keyboard.press("Tab")

    dialog.get_by_role("button", name="Aceptar").last.click(force=True)

    # Esperar a que el diálogo se cierre (cambio aplicado).
    _wait_dialog_closed(page)
    # Dar tiempo a que Workday persista y refresque el calendario.
    page.wait_for_timeout(1500)


def delete_punch(page: Page, row_id: int) -> Punch:
    """Borra el fichaje con el id de fila dado. Devuelve el fichaje borrado."""
    punches = read_punches(page)
    target = next((p for p in punches if p.row_id == row_id), None)
    if target is None:
        raise ValueError(
            f"No existe un fichaje con id {row_id}. "
            f"Usa 'worky -report' para ver los ids disponibles."
        )

    # Abrir el fichaje concreto por su event_id (selector único y estable).
    event = page.locator(f"{EVENT_SELECTOR}[data-automation-eventid='{target.event_id}']")
    event.wait_for(timeout=config.DEFAULT_TIMEOUT)
    event.scroll_into_view_if_needed()
    event.click(force=True)

    # Diálogo de detalle (el más reciente si hubiera varios en el DOM).
    dialog = page.locator(DIALOG_SELECTOR).last
    dialog.wait_for(timeout=config.DEFAULT_TIMEOUT)

    # Botón "Eliminar" dentro del diálogo de detalle. Se usa force porque un
    # overlay de posicionamiento del popup puede interceptar el pointer.
    dialog.get_by_role("button", name="Eliminar").last.click(force=True)

    # Aparece el diálogo de confirmación "Eliminación de bloque de horas".
    # Esperamos a su título (h2 del header) y confirmamos con "Aceptar".
    page.locator(
        "[data-automation-id='pageHeaderTitleText']",
        has_text="Eliminación de bloque de horas",
    ).wait_for(timeout=config.DEFAULT_TIMEOUT)

    accept = page.locator(DIALOG_SELECTOR).get_by_role("button", name="Aceptar").last
    accept.wait_for(timeout=config.DEFAULT_TIMEOUT)
    accept.click(force=True)

    # El diálogo se cierra al completarse el borrado.
    _wait_dialog_closed(page)
    # Dar tiempo a que Workday persista y refresque el calendario.
    page.wait_for_timeout(1500)
    return target


def _wait_dialog_closed(page: Page) -> None:
    """Espera a que no quede ningún diálogo visible (sin fallar por strict mode)."""
    try:
        page.wait_for_function(
            """() => {
                const d = document.querySelector(
                    "[data-automation-id='popUpDialog']");
                return !d || d.offsetParent === null;
            }""",
            timeout=config.DEFAULT_TIMEOUT,
        )
    except PlaywrightTimeout:
        pass


def _open_create_dialog(page: Page) -> None:
    """Abre el diálogo de creación con un click nativo en una franja libre.

    Calcula una hora que no esté ocupada por ningún fichaje, la lleva a la
    vista (scroll) y hace click por coordenadas (click nativo real; GWT ignora
    los clicks sintéticos por JS). Un overlay del calendario intercepta el
    click, por eso se clica por coordenadas y no sobre un elemento concreto.
    """
    data = page.evaluate(
        """
        () => {
            const panel = document.querySelector('.gwt-appointment-panel');
            if (!panel) return null;
            // Horas ocupadas (por hora entera) según los fichajes existentes.
            const busy = new Set();
            document.querySelectorAll("[data-automation-id='calendarevent']")
                .forEach(e => {
                    const s = (e.getAttribute('data-automation-startdate')||'').split('-');
                    const en = (e.getAttribute('data-automation-enddate')||'').split('-');
                    if (s.length===4 && en.length===4) {
                        const sh = +s[2];
                        // Fin exclusivo; si cruza medianoche o es inválido,
                        // marcamos solo la hora de inicio para no fallar.
                        let eh = +en[2];
                        if (eh < sh) eh = sh;
                        for (let h = sh; h <= eh; h++) busy.add(h);
                    }
                });
            // Elegir una hora libre, priorizando franjas centrales.
            const prefer = [10, 11, 15, 16, 17, 18, 19, 14, 12, 9, 20, 21, 8, 22, 7];
            let hour = prefer.find(h => !busy.has(h));
            if (hour === undefined) {
                for (let h = 6; h <= 22; h++) { if (!busy.has(h)) { hour = h; break; } }
            }
            if (hour === undefined) return null;  // día lleno

            const r = panel.getBoundingClientRect();
            return { hour, panelTopDoc: r.top + window.scrollY,
                     left: r.left, width: r.width, height: r.height };
        }
        """
    )
    if not data:
        raise RuntimeError(
            "No se pudo encontrar una franja horaria libre para crear el fichaje."
        )

    hour = data["hour"]
    px_per_hour = data["height"] / 24
    # Posición del punto dentro del documento (a mitad de la hora elegida).
    y_doc = data["panelTopDoc"] + (hour + 0.5) * px_per_hour
    x = data["left"] + data["width"] / 2

    # Llevar ese punto a la zona visible y clicar por coordenadas de viewport.
    page.evaluate("(y) => window.scrollTo(0, Math.max(0, y - 300))", y_doc)
    page.wait_for_timeout(300)

    y_view = page.evaluate("(y) => y - window.scrollY", y_doc)
    page.mouse.click(x, y_view)
