"""Asistente de publicación de Blindblock (sin gastar tokens: lo ejecutas tú).

Uso normal: doble clic en PUBLICAR.bat (o  .venv\\Scripts\\python.exe tools\\publicar.py).
Opciones:  --prueba   hace todo menos subir nada a GitHub (para ensayar).

Pasos, cada uno con su pregunta s/n:
  1. Comprobar que git y gh están listos y que la versión es coherente.
  2. Pasar las pruebas.
  3. Empaquetar el zip (dist_cx/Blindblock.zip).
  4. Guardar los cambios (commit) y subirlos (push).
  5. Crear la release con el zip y las notas, sacadas de CHANGELOG.txt y CAMBIOS.txt.

El texto sale línea a línea, sin barras de progreso, para que NVDA lo lea bien.
Lo que imprimen las pruebas y el empaquetado va al archivo dist_cx/publicar_registro.txt.
"""
import os
import re
import shutil
import subprocess
import sys
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "dist_cx")
ZIP = os.path.join(OUT, "Blindblock.zip")
LOG = os.path.join(OUT, "publicar_registro.txt")
REPO = "SARA-DS236/blindblock"
SENSITIVE = ("userdata", ".env", "token", ".pem", "secret", "password", "crash.log", "selftest.txt")


class Stop(Exception):
    """Fin ordenado del asistente: se muestra el mensaje y se cierra."""


def say(text=""):
    print(text, flush=True)


def ask(question, default=True, input_fn=input):
    """Pregunta s/n. Enter responde lo marcado por defecto."""
    hint = "s/n, Enter = " + ("sí" if default else "no")
    while True:
        raw = input_fn(f"{question} ({hint}): ").strip().lower()
        if raw == "":
            return default
        if raw in ("s", "si", "sí", "y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        say("Responde con s o n.")


def read_version(root=ROOT):
    with open(os.path.join(root, "src", "blindblock", "__init__.py"), encoding="utf-8") as f:
        m = re.search(r'__version__\s*=\s*"([^"]+)"', f.read())
    if not m:
        raise Stop("No encontré la versión en src/blindblock/__init__.py.")
    return m.group(1)


def short_version(version):
    """1.1.0 -> 1.1 ; 1.2.3 -> 1.2.3"""
    return version[:-2] if version.endswith(".0") else version


def build_script_version(root=ROOT):
    with open(os.path.join(root, "tools", "build_cxfreeze.py"), encoding="utf-8") as f:
        m = re.search(r'version="([^"]+)"', f.read())
    return m.group(1) if m else None


def extract_section(text, short):
    """Devuelve el bloque de la versión `short` de un registro de cambios en TXT.
    Las cabeceras son 'Version 1.1 - fecha' o 'Versión 1.1 - fecha'."""
    header = re.compile(r"^Versi[oó]n\s+(\S+)\s*-", re.IGNORECASE)
    lines = text.replace("\r\n", "\n").split("\n")
    start = None
    for i, line in enumerate(lines):
        m = header.match(line)
        if m and m.group(1) == short:
            start = i
            break
    if start is None:
        return None
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if header.match(lines[j]):
            end = j
            break
    return "\n".join(lines[start + 1:end]).strip("\n")


def to_markdown(section):
    """Los títulos tipo 'Novedades:' pasan a negrita para que se lean como títulos en GitHub."""
    out = []
    for line in section.split("\n"):
        stripped = line.strip()
        if stripped and not stripped.startswith("-") and stripped.endswith(":"):
            out.extend(["", f"**{stripped}**", ""])
        else:
            out.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def build_notes(root, version):
    short = short_version(version)
    parts = []
    for filename, title in (("CAMBIOS.txt", "Español"), ("CHANGELOG.txt", "English")):
        with open(os.path.join(root, filename), encoding="utf-8") as f:
            section = extract_section(f.read(), short)
        if section is None:
            raise Stop(f"{filename} no tiene una sección para la versión {short}. Añádela y vuelve a ejecutar.")
        parts.append(f"## {title}\n\n{to_markdown(section)}")
    intro = (f"**Blindblock {short}** — Descarga `Blindblock.zip` más abajo, descomprímelo y ejecuta `Blindblock.exe`. "
             f"Download `Blindblock.zip` below, unzip it and run `Blindblock.exe`.")
    return intro + "\n\n" + "\n\n".join(parts) + "\n"


def sensitive_paths(paths):
    return [p for p in paths if any(word in p.lower() for word in SENSITIVE)]


# ---------------------------------------------------------------- ejecución

def find_tool(name, extra=()):
    found = shutil.which(name)
    if found:
        return found
    for path in extra:
        if os.path.isfile(path):
            return path
    return None


def run(cmd, log=False, **kw):
    """Ejecuta y devuelve (código, salida). Con log=True la salida va al archivo de registro."""
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)
    out = (proc.stdout or "") + (proc.stderr or "")
    if log:
        os.makedirs(OUT, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"\n===== {' '.join(map(str, cmd))} (código {proc.returncode}) =====\n{out}\n")
    return proc.returncode, out


def tail(text, n=12):
    return "\n".join(text.strip().splitlines()[-n:])


class Publisher:
    def __init__(self, dry_run=False, input_fn=input):
        self.dry = dry_run
        self.input = input_fn
        self.version = read_version()
        self.short = short_version(self.version)
        self.tag = f"v{self.version}"
        self.git = find_tool("git")
        self.gh = find_tool("gh", [r"C:\Program Files\GitHub CLI\gh.exe"])

    def q(self, text, default=True):
        return ask(text, default, self.input)

    def step_checks(self):
        say("Paso 1: comprobaciones.")
        if not self.git:
            raise Stop("No encuentro git. Instálalo o abre una terminal donde funcione el comando git.")
        if not self.gh:
            raise Stop("No encuentro la herramienta gh de GitHub. Dímelo y la instalamos.")
        code, out = run([self.gh, "auth", "status"])
        if code != 0:
            raise Stop("GitHub no tiene tu sesión abierta. Escribe en una terminal:  gh auth login --web  "
                       "y vuelve a ejecutar este asistente. Tu contraseña la escribes tú en el navegador, nunca aquí.")
        say("La sesión de GitHub está abierta.")
        extra = build_script_version()
        if extra != self.version:
            raise Stop(f"La versión no coincide: __init__.py dice {self.version} y tools/build_cxfreeze.py dice {extra}. "
                       f"Corrígelo y vuelve a ejecutar.")
        build_notes(ROOT, self.version)   # si falta la sección en los registros, se detiene aquí
        say(f"Versión {self.version}. Los registros de cambios (CAMBIOS.txt y CHANGELOG.txt) tienen su sección.")
        _, branch = run([self.git, "rev-parse", "--abbrev-ref", "HEAD"])
        if branch.strip() != "main":
            raise Stop(f"Estás en la rama {branch.strip()}, no en main. Cámbiate a main antes de publicar.")
        if self.dry:
            say("MODO PRUEBA: no se subirá nada a GitHub.")

    def step_tests(self):
        say("")
        say("Paso 2: pruebas.")
        if not self.q("¿Paso las pruebas ahora? Tarda un par de minutos"):
            say("Pruebas omitidas.")
            return
        say("Pasando las pruebas, espera...")
        code, out = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-q"], log=True)
        if code != 0:
            say("Las pruebas FALLARON. Últimas líneas:")
            say(tail(out))
            raise Stop("No publico con pruebas fallando. El detalle completo está en dist_cx/publicar_registro.txt.")
        m = re.search(r"Ran (\d+) tests?", out)
        say(f"Todas las pruebas pasaron ({m.group(1) if m else '?'}).")

    def step_build(self):
        say("")
        say("Paso 3: empaquetar el zip.")
        if os.path.isfile(ZIP):
            say("Ya hay un zip anterior en dist_cx.")
        if not self.q("¿Empaqueto ahora? Tarda unos minutos. Contesta n solo si ya empaquetaste después de tu último cambio",
                      default=True):
            if not os.path.isfile(ZIP):
                raise Stop("No hay zip que publicar. Vuelve a ejecutar y contesta sí al empaquetado.")
            say("Empaquetado omitido; se usará el zip que ya existe.")
            return
        say("Empaquetando, espera...")
        code, out = run([sys.executable, os.path.join("tools", "build_cxfreeze.py")], log=True)
        if code != 0 or not os.path.isfile(ZIP):
            say("El empaquetado FALLÓ. Últimas líneas:")
            say(tail(out))
            raise Stop("Detalle completo en dist_cx/publicar_registro.txt.")
        say(f"Zip listo: {os.path.getsize(ZIP) / 1024 / 1024:.0f} MB.")

    def step_commit(self):
        say("")
        say("Paso 4: guardar y subir los cambios del código.")
        _, status = run([self.git, "status", "--porcelain"])
        changed = [line[3:].strip().strip('"') for line in status.splitlines() if line.strip()]
        if changed:
            say(f"Hay {len(changed)} archivos con cambios:")
            for name in changed[:20]:
                say(f"  {name}")
            if len(changed) > 20:
                say(f"  y {len(changed) - 20} más.")
            risky = sensitive_paths(changed)
            if risky:
                raise Stop("Entre los cambios hay nombres que parecen privados: " + ", ".join(risky) +
                           ". No sigo. Revísalos o añádelos a .gitignore.")
            if not self.q("¿Los guardo (commit)?"):
                raise Stop("Cancelado: hay cambios sin guardar y no quisiste guardarlos.")
            msg = self.input(f"Mensaje del commit (Enter = «Versión {self.short}»): ").strip() or f"Versión {self.short}"
            run([self.git, "add", "-A"])
            code, out = run([self.git, "commit", "-q", "-m", msg])
            if code != 0:
                raise Stop("No se pudo guardar:\n" + tail(out))
            say("Cambios guardados.")
        else:
            say("No hay cambios sin guardar.")
        _, ahead = run([self.git, "rev-list", "--count", "@{u}..HEAD"])
        pending = ahead.strip() not in ("", "0")
        if not pending and not changed:
            say("GitHub ya tiene todo el código.")
            return
        if self.dry:
            say("MODO PRUEBA: me salto el push.")
            return
        if not self.q("¿Subo el código a GitHub (push)?"):
            raise Stop("Cancelado antes de subir.")
        say("Subiendo, espera...")
        code, out = run([self.git, "push"], log=True)
        if code != 0:
            raise Stop("El push falló:\n" + tail(out))
        say("Código subido.")

    def step_release(self):
        say("")
        say("Paso 5: la release (la descarga para los usuarios).")
        notes = build_notes(ROOT, self.version)
        notes_path = os.path.join(OUT, "notas_release.md")
        os.makedirs(OUT, exist_ok=True)
        with open(notes_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(notes)
        say(f"Se publicará la versión {self.tag} con el título «Blindblock {self.short}» y el archivo Blindblock.zip "
            f"({os.path.getsize(ZIP) / 1024 / 1024:.0f} MB).")
        say("Las notas salen de CAMBIOS.txt y CHANGELOG.txt; las guardé en dist_cx/notas_release.md por si quieres leerlas.")
        if self.dry:
            say("MODO PRUEBA: no se crea la release.")
            return
        code, _ = run([self.gh, "release", "view", self.tag, "--repo", REPO])
        exists = code == 0
        if exists:
            say(f"La release {self.tag} YA existe en GitHub.")
            if not self.q("¿Reemplazo su zip y sus notas por los nuevos?", default=False):
                raise Stop("Cancelado. No cambié nada de la release.")
        elif not self.q("¿Publico la release ahora? Será pública y cualquiera podrá descargarla"):
            raise Stop("Cancelado. No publiqué nada.")
        say("Subiendo el zip, espera...")
        if exists:
            code, out = run([self.gh, "release", "upload", self.tag, ZIP, "--clobber", "--repo", REPO], log=True)
            if code == 0:
                code, out = run([self.gh, "release", "edit", self.tag, "--repo", REPO, "--title", f"Blindblock {self.short}",
                                 "--notes-file", notes_path, "--latest"], log=True)
        else:
            code, out = run([self.gh, "release", "create", self.tag, ZIP, "--repo", REPO, "--target", "main",
                             "--title", f"Blindblock {self.short}", "--notes-file", notes_path, "--latest"], log=True)
        if code != 0:
            raise Stop("La release falló:\n" + tail(out))
        say("Release publicada.")
        self.verify()

    def verify(self):
        url = f"https://github.com/{REPO}/releases/latest/download/Blindblock.zip"
        try:
            req = urllib.request.Request(url, method="HEAD")
            with urllib.request.urlopen(req, timeout=30) as resp:
                say(f"Comprobé el enlace de descarga: responde bien (código {resp.status}).")
        except Exception as exc:   # solo informa: la release ya está creada
            say(f"No pude comprobar el enlace ({exc}). Pruébalo tú en unos minutos.")
        say("")
        say("Enlace que puedes compartir (siempre la última versión):")
        say(url)
        say(f"Página de la release: https://github.com/{REPO}/releases/tag/{self.tag}")

    def run(self):
        say(f"Asistente de publicación de Blindblock {self.version}.")
        say("Te preguntaré antes de cada paso. Con Enter aceptas la opción recomendada. Ctrl+C cancela en cualquier momento.")
        say("")
        self.step_checks()
        self.step_tests()
        self.step_build()
        self.step_commit()
        self.step_release()
        say("")
        say("Terminé.")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        Publisher(dry_run="--prueba" in argv).run()
        return 0
    except Stop as stop:
        say("")
        say(f"Me detuve: {stop}")
        return 1
    except (KeyboardInterrupt, EOFError):
        say("")
        say("Cancelado. No se publicó nada más.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
