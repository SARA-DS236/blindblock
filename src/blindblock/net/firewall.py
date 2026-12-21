"""Regla del cortafuegos de Windows para poder alojar una sala, con un asistente que pide permiso.

Cómo funciona: la primera vez que alguien crea una sala, el juego explica para qué sirve la regla y,
si la persona acepta, la crea en segundo plano. Windows muestra su propio aviso de administrador
(UAC) y no se toca nada más. La regla:
  - solo permite conexiones ENTRANTES de TCP,
  - solo al puerto de la sala (7777),
  - solo para este programa,
  - solo en redes privadas (o en todas, si la persona lo elige),
  - se llama "Blindblock" y se puede quitar cuando se quiera.
Nada de esto se ejecuta sin que la persona lo acepte, y las pruebas nunca tocan el cortafuegos real."""
import subprocess
import sys

RULE_NAME = "Blindblock"
PROFILES = {"private": "private", "all": "private,public,domain"}
CREATE_NO_WINDOW = 0x08000000


def _run(args):
    """Ejecuta un comando sin ventana y devuelve (código, salida). Nunca lanza."""
    try:
        done = subprocess.run(args, capture_output=True, text=True, timeout=60,
                              creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0)
        return done.returncode, (done.stdout or "") + (done.stderr or "")
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def available():
    """El cortafuegos de Windows solo existe en Windows."""
    return sys.platform == "win32"


def rule_exists(runner=_run):
    """Consulta (sin permisos de administrador) si ya existe la regla."""
    if not available():
        return False
    code, _ = runner(["netsh", "advfirewall", "firewall", "show", "rule", f"name={RULE_NAME}"])
    return code == 0


def add_rule_args(program, port, profile):
    if profile not in PROFILES:
        raise ValueError("perfil no permitido")
    if not isinstance(port, int) or not 1024 <= port <= 65535:
        raise ValueError("puerto no permitido")
    if '"' in program or "\n" in program:
        raise ValueError("ruta no permitida")
    return ["advfirewall", "firewall", "add", "rule", f"name={RULE_NAME}", "dir=in", "action=allow",
            f"program={program}", "protocol=TCP", f"localport={port}", f"profile={PROFILES[profile]}"]


def remove_rule_args():
    return ["advfirewall", "firewall", "delete", "rule", f"name={RULE_NAME}"]


def _ps_quote(text):
    return "'" + text.replace("'", "''") + "'"


def _quote_arg(arg):
    """Pone comillas al valor si tiene espacios: program=C:/Mi ruta/x.exe pasa a program="C:/Mi ruta/x.exe"."""
    if "=" in arg:
        key, value = arg.split("=", 1)
        if " " in value:
            return f'{key}="{value}"'
    return arg


def run_elevated(netsh_args, runner=_run):
    """Ejecuta netsh con permisos de administrador. Windows muestra su aviso (UAC); si se rechaza, falla."""
    arg_string = " ".join(_quote_arg(a) for a in netsh_args)
    script = (f"$p = Start-Process -FilePath netsh -ArgumentList {_ps_quote(arg_string)} "
              "-Verb RunAs -Wait -PassThru -WindowStyle Hidden; exit $p.ExitCode")
    code, _ = runner(["powershell", "-NoProfile", "-NonInteractive", "-Command", script])
    return code == 0


def add_rule(program, port, profile="private", elevated=run_elevated):
    """Crea la regla. Devuelve True si se creó. Nunca debe llamarse sin el permiso de la persona."""
    if not available():
        return False
    return bool(elevated(add_rule_args(program, port, profile)))


def remove_rule(elevated=run_elevated):
    if not available():
        return False
    return bool(elevated(remove_rule_args()))


def current_program():
    """El programa al que se asocia la regla: el .exe del juego (o python.exe si se ejecuta con Python)."""
    return sys.executable
