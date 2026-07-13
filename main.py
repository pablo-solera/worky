"""worky - CLI para imputar horas en Workday.

Uso:
    python main.py -in 8:00 -out 13:00   # Fichar un tramo
    python main.py -report               # Ver la tabla de fichajes de hoy
    python main.py -delete 2             # Borrar el fichaje con id 2
"""
import argparse
import re
import sys

from worky import commands

TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


def _valid_time(value: str) -> str:
    """Valida y normaliza una hora 'H:MM' o 'HH:MM' -> 'HH:MM'."""
    m = TIME_RE.match(value.strip())
    if not m:
        raise argparse.ArgumentTypeError(
            f"Hora inválida: '{value}'. Formato esperado HH:MM (ej. 08:30)."
        )
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="worky",
        description="Imputa, consulta y elimina fichajes en Workday.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Ejemplos:\n"
            "  python main.py -in 8:00 -out 13:00\n"
            "  python main.py -report\n"
            "  python main.py -delete 2\n"
        ),
    )
    parser.add_argument(
        "-in", dest="time_in", type=_valid_time, metavar="HH:MM",
        help="Hora de entrada (ej. 08:00)",
    )
    parser.add_argument(
        "-out", dest="time_out", type=_valid_time, metavar="HH:MM",
        help="Hora de salida (ej. 13:00)",
    )
    parser.add_argument(
        "-report", dest="report", action="store_true",
        help="Muestra la tabla de fichajes de hoy",
    )
    parser.add_argument(
        "-delete", dest="delete", type=int, metavar="ID",
        help="Elimina el fichaje con el ID indicado en la tabla",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    # Validación de combinaciones de argumentos.
    is_punch = args.time_in is not None or args.time_out is not None

    selected = sum([is_punch, args.report, args.delete is not None])
    if selected == 0:
        parser.print_help()
        return 1
    if selected > 1:
        parser.error("Usa solo una acción a la vez: fichar (-in/-out), -report o -delete.")

    try:
        if is_punch:
            if args.time_in is None or args.time_out is None:
                parser.error("Para fichar debes indicar -in y -out juntos.")
            commands.cmd_punch(args.time_in, args.time_out)
        elif args.report:
            commands.cmd_report()
        elif args.delete is not None:
            commands.cmd_delete(args.delete)
    except KeyboardInterrupt:
        print("\nOperación cancelada.")
        return 130
    except Exception as exc:  # noqa: BLE001 - queremos mensaje limpio en CLI
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
