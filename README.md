# worky - Fichajes en Workday desde la terminal

CLI para imputar, consultar y eliminar fichajes en **Workday** sin abrir el
navegador cada vez. Automatiza la web de Workday con Playwright y **conserva la
sesión** para no tener que introducir el 2FA constantemente.

## Qué hace

- **Fichar** un tramo horario: `worky -in 8:00 -out 13:00`
- **Ver** los fichajes de hoy en una tabla: `worky -report`
- **Eliminar** un fichaje por su id: `worky -delete 2`
- **Conserva la sesión SSO/2FA**: solo inicias sesión la primera vez; después
  se ejecuta en segundo plano sin pedir credenciales ni OTP.

## Instalación

### 1. Entorno virtual
```bash
python -m venv .venv
source .venv/Scripts/activate   # Windows (bash)
# source .venv/bin/activate     # Linux/Mac
```

### 2. Dependencias
```bash
pip install -r requirements.txt
playwright install chromium
```

### 3. Credenciales
Crea un archivo `.env` a partir de `.env.example`:
```
TIMERTASK_USERNAME=tu.correo@empresa.com
TIMERTASK_PASSWORD=tu_contraseña
```
> Las credenciales solo se usan como referencia; el login de la primera vez es
> manual (por el SSO + 2FA). El archivo `.env` está en `.gitignore` y nunca
> debe subirse al repositorio.

## Uso

```bash
# Fichar un tramo (entrada / salida)
python main.py -in 8:00 -out 13:00

# Ver la tabla de fichajes de hoy
python main.py -report

# Eliminar el fichaje con id 2 (el id se ve en -report)
python main.py -delete 2
```

Ejemplo de `-report`:
```
        Fichajes de hoy
┌────┬─────────┬────────┬──────────────────┬────────────┐
│ ID │ Entrada │ Salida │ Duración         │ Estado     │
├────┼─────────┼────────┼──────────────────┼────────────┤
│  1 │  07:00  │  08:00 │ 1 Hora(s)        │ No enviado │
│  2 │  08:40  │  13:00 │ 4,333333 Hora(s) │ No enviado │
└────┴─────────┴────────┴──────────────────┴────────────┘
```

## Cómo funciona la sesión

1. La **primera** ejecución abre una ventana del navegador para que inicies
   sesión manualmente (usuario, contraseña y código 2FA). Marca "mantener la
   sesión iniciada".
2. La sesión se guarda en la carpeta `.worky_session/` (ignorada por git).
3. Las **siguientes** ejecuciones corren en segundo plano (sin ventana) y no
   piden nada, hasta que la sesión caduque según la política de la empresa.

## Estructura del proyecto

```
worky/
├── main.py              # Punto de entrada: parseo de argumentos y dispatch
└── worky/
    ├── config.py        # Configuración: credenciales, URLs, rutas, timeouts
    ├── browser.py       # Contexto persistente de Playwright (headless/visible)
    ├── auth.py          # Detección de sesión y login manual la primera vez
    ├── workday.py       # Lectura, creación y borrado de fichajes
    └── commands.py      # Orquestación de los comandos y tabla de report
```
