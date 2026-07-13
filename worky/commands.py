"""Orquestación de los comandos de la CLI: fichar, reportar y borrar.

Estrategia de sesión (robusta):
- Las cookies de sesión de Workday expiran al cerrar el navegador, pero las de
  Microsoft persisten. Por eso, al reabrir, se intenta un re-login SSO
  AUTOMÁTICO en headless (Microsoft ya reconoce la sesión y no pide OTP).
- Solo si ese SSO automático no basta (Microsoft pide credenciales/OTP), se
  abre el navegador en modo visible para el login manual.
"""
from rich.console import Console
from rich.table import Table

from . import auth, config
from .browser import browser_context
from .workday import Punch, add_punch, delete_punch, read_punches

console = Console()


def _run(action):
    """Ejecuta ``action(page)`` gestionando la sesión de forma inteligente.

    Importante: el manejo de errores de la fase de AUTENTICACIÓN está separado
    de la ejecución de ``action``. Así, si la acción (fichar/borrar) falla a
    mitad, el error se propaga y NO se reintenta (evita duplicar o borrar de
    más). Solo los fallos de sesión provocan el fallback a login visible.
    """
    # --- Intento 1: headless (reutiliza sesión o SSO automático sin OTP) ---
    session_ready = False
    try:
        cm = browser_context(headless=True)
        _context, page = cm.__enter__()
    except Exception as exc:  # noqa: BLE001 - fallo al lanzar el navegador
        console.print(f"[yellow]No se pudo abrir el navegador headless ({exc}).[/]")
        cm = None

    if cm is not None:
        try:
            if auth.is_in_workday_after_goto(page) or auth.try_sso_autologin(page):
                session_ready = True
        except Exception as exc:  # noqa: BLE001 - fallo solo de autenticación
            console.print(f"[yellow]No se pudo usar la sesión guardada ({exc}).[/]")

        if session_ready:
            try:
                config.write_session_marker()
                return action(page)  # errores de la acción propagan (no reintento)
            finally:
                cm.__exit__(None, None, None)
        else:
            cm.__exit__(None, None, None)

    # --- Intento 2: login manual en ventana visible ---
    console.print("[yellow]Hace falta iniciar sesión. Abriendo el navegador...[/]")
    with browser_context(headless=False) as (_context, page):
        if auth.needs_login(page):
            auth.wait_for_manual_login(page)
        if not auth.is_in_workday(page):
            raise RuntimeError(
                "No se pudo confirmar el inicio de sesión en Workday."
            )
        config.write_session_marker()
        return action(page)


def cmd_punch(time_in: str, time_out: str) -> None:
    """Comando: crear un fichaje entrada/salida."""
    def action(page):
        add_punch(page, time_in, time_out)
        console.print(
            f"[green]Fichaje registrado:[/] {time_in} - {time_out}"
        )

    _run(action)


def cmd_report() -> None:
    """Comando: mostrar la tabla de fichajes de hoy."""
    def action(page):
        punches = read_punches(page)
        _print_report(punches)

    _run(action)


def cmd_delete(row_id: int) -> None:
    """Comando: borrar un fichaje por su id de fila."""
    def action(page):
        deleted = delete_punch(page, row_id)
        console.print(
            f"[green]Fichaje eliminado:[/] "
            f"[{deleted.row_id}] {deleted.start} - {deleted.end}"
        )

    _run(action)


def _print_report(punches: list[Punch]) -> None:
    """Imprime los fichajes en una tabla rich."""
    if not punches:
        console.print("[yellow]No hay fichajes registrados hoy.[/]")
        return

    table = Table(title="Fichajes de hoy", header_style="bold cyan")
    table.add_column("ID", justify="right", style="bold")
    table.add_column("Entrada", justify="center")
    table.add_column("Salida", justify="center")
    table.add_column("Duración", justify="left")
    table.add_column("Estado", justify="left", style="dim")

    for p in punches:
        table.add_row(str(p.row_id), p.start, p.end, p.hours, p.status)

    console.print(table)
