"""Actualizador: busca la última versión en GitHub, la descarga, la verifica y la prepara.
No depende de pygame. Reglas de seguridad, todas comprobadas en tests/test_updater.py:
  - Solo se habla con la API pública de GitHub del repositorio del juego y solo se descarga de github.com
    (o de su red de descargas, githubusercontent.com), siempre por https, también en las redirecciones.
  - No se instala nada que no traiga su huella SHA-256 en la respuesta de GitHub, y la descarga debe coincidir.
  - Al descomprimir se rechaza cualquier ruta que se salga de la carpeta, y nunca se toca userdata.
  - No se ejecuta nada descargado antes de reemplazar: el reemplazo lo hace Actualizador.exe, que ya estaba instalado.
Limite conocido: la huella viene del mismo GitHub que el archivo, así que protege de descargas dañadas o cambiadas
en el camino, pero no de alguien que controle la cuenta de GitHub del juego."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from urllib.parse import urlparse

REPO = "SARA-DS236/blindblock"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET = "Blindblock.zip"
TOP = "Blindblock"                                      # carpeta que contiene todo dentro del zip
DOWNLOAD_PREFIX = f"https://github.com/{REPO}/releases/download/"
ALLOWED_HOSTS = ("github.com", "githubusercontent.com")
USER_AGENT = "Blindblock-updater"
TIMEOUT = 20
MAX_ZIP = 300 * 1024 * 1024
MAX_UNPACKED = 700 * 1024 * 1024
MAX_FILES = 6000
CHUNK = 64 * 1024
RESULT_FILE = "update_result.json"                      # lo escribe Actualizador.exe y lo lee el juego al iniciar


class UpdateError(Exception):
    """'code' elige el mensaje que se le dice a la persona: update.err.<code>."""

    def __init__(self, code, detail=""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


@dataclass
class UpdateInfo:
    version: str            # por ejemplo "1.3.0"
    tag: str                # "v1.3.0"
    url: str
    size: int
    sha256: str


def parse_version(text):
    """'v1.2.0' o '1.2' -> (1, 2, 0). Devuelve None si no es una versión."""
    m = re.fullmatch(r"v?(\d{1,4})\.(\d{1,4})(?:\.(\d{1,4}))?", str(text or "").strip())
    return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)) if m else None


def short_version(version):
    """'1.2.0' -> '1.2' (como se dice en voz alta)."""
    return version[:-2] if version.endswith(".0") else version


def can_update():
    """Solo el programa descargado (Blindblock.exe) se actualiza solo; desde el código fuente no."""
    return bool(getattr(sys, "frozen", False))


# ---------------------------------------------------------------- red

class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    """Cada salto debe ser https y de un servidor de GitHub."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _allowed_url(newurl):
            raise UpdateError("unsafe", f"redirección no permitida: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _allowed_url(url):
    p = urlparse(url)
    host = (p.hostname or "").lower()
    return p.scheme == "https" and any(host == h or host.endswith("." + h) for h in ALLOWED_HOSTS)


def default_opener():
    return urllib.request.build_opener(_SafeRedirect())


def fetch_json(url=API_URL, opener=None):
    if not _allowed_url(url):
        raise UpdateError("unsafe", url)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    try:
        with (opener or default_opener()).open(req, timeout=TIMEOUT) as resp:
            raw = resp.read(1024 * 1024 + 1)
    except urllib.error.HTTPError as e:
        raise UpdateError("rate_limit" if e.code in (403, 429) else "network", f"HTTP {e.code}") from e
    except UpdateError:
        raise
    except Exception as e:                                       # sin internet, tiempo agotado, certificado...
        raise UpdateError("network", str(e)) from e
    if len(raw) > 1024 * 1024:
        raise UpdateError("format", "respuesta demasiado grande")
    try:
        return json.loads(raw.decode("utf-8"))
    except ValueError as e:
        raise UpdateError("format", "no es JSON") from e


def parse_release(data, current):
    """Convierte la respuesta de GitHub en UpdateInfo, o None si no hay nada más nuevo que 'current'.
    Rechaza (UpdateError) todo lo que no cumpla las reglas de seguridad."""
    if not isinstance(data, dict):
        raise UpdateError("format", "no es un objeto")
    if data.get("draft") or data.get("prerelease"):
        return None
    tag = data.get("tag_name")
    latest, mine = parse_version(tag), parse_version(current)
    if latest is None or mine is None:
        raise UpdateError("format", f"versión no válida: {tag!r}")
    if latest <= mine:
        return None
    assets = [a for a in (data.get("assets") or []) if isinstance(a, dict) and a.get("name") == ASSET]
    if not assets:
        raise UpdateError("no_asset")
    asset = assets[0]
    url, size, digest = asset.get("browser_download_url"), asset.get("size"), asset.get("digest")
    if not isinstance(url, str) or not url.startswith(DOWNLOAD_PREFIX) or not _allowed_url(url):
        raise UpdateError("unsafe", f"dirección de descarga no permitida: {url!r}")
    if not isinstance(size, int) or isinstance(size, bool) or not 0 < size <= MAX_ZIP:
        raise UpdateError("format", f"tamaño no válido: {size!r}")
    if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise UpdateError("no_digest")
    return UpdateInfo(".".join(map(str, latest)), tag, url, size, digest.split(":", 1)[1])


def check_latest(current, fetch=fetch_json):
    return parse_release(fetch(), current)


class BackgroundCheck:
    """Busca en segundo plano al iniciar el juego, sin bloquear nada ni molestar si falla."""

    def __init__(self, current, check=check_latest):
        self.current, self.check = current, check
        self.done = False
        self.info = None
        self.error = None
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def _run(self):
        try:
            self.info = self.check(self.current)
        except Exception as e:                                    # noqa: BLE001  una comprobación al inicio nunca debe molestar
            self.error = e
        self.done = True


# ---------------------------------------------------------------- descarga y descompresión

def download(info, dest_dir, progress=None, cancel=None, opener=None):
    """Descarga a dest_dir/Blindblock.zip y comprueba tamaño y SHA-256. Devuelve la ruta del zip.
    progress(hechos, total) se llama a cada bloque; cancel() devuelve True para cancelar."""
    os.makedirs(dest_dir, exist_ok=True)
    if shutil.disk_usage(dest_dir).free < info.size * 3:           # el zip, lo descomprimido y la copia de seguridad
        raise UpdateError("disk")
    if not info.url.startswith(DOWNLOAD_PREFIX) or not _allowed_url(info.url):
        raise UpdateError("unsafe", info.url)
    part, final = os.path.join(dest_dir, ASSET + ".part"), os.path.join(dest_dir, ASSET)
    for path in (part, final):
        if os.path.exists(path):
            os.remove(path)
    sha, done = hashlib.sha256(), 0
    req = urllib.request.Request(info.url, headers={"User-Agent": USER_AGENT})
    try:
        with (opener or default_opener()).open(req, timeout=TIMEOUT) as resp, open(part, "wb") as out:
            while True:
                if cancel and cancel():
                    raise UpdateError("cancelled")
                block = resp.read(CHUNK)
                if not block:
                    break
                done += len(block)
                if done > info.size:
                    raise UpdateError("bad_hash", "llegó más de lo anunciado")
                sha.update(block)
                out.write(block)
                if progress:
                    progress(done, info.size)
    except UpdateError:
        _silent_remove(part)
        raise
    except urllib.error.HTTPError as e:
        _silent_remove(part)
        raise UpdateError("network", f"HTTP {e.code}") from e
    except OSError as e:
        _silent_remove(part)
        raise UpdateError("network", str(e)) from e
    if done != info.size or sha.hexdigest() != info.sha256:
        _silent_remove(part)
        raise UpdateError("bad_hash", f"tamaño {done}/{info.size}")
    os.replace(part, final)
    return final


def _silent_remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _safe_member(name):
    """Ruta relativa segura (con '/') de un archivo del zip, o None si hay que rechazarlo."""
    n = name.replace("\\", "/")
    if n.startswith("/") or re.match(r"^[A-Za-z]:", n) or "\x00" in n:
        return None
    parts = n.split("/")
    if any(p in ("..", ".") for p in parts[:-1]) or parts[-1] == "..":
        return None
    return n


def extract(zip_path, staging_dir, max_files=MAX_FILES, max_unpacked=MAX_UNPACKED):
    """Descomprime el zip en staging_dir y devuelve staging_dir/Blindblock. Rechaza rutas peligrosas."""
    shutil.rmtree(staging_dir, ignore_errors=True)
    os.makedirs(staging_dir)
    root = os.path.realpath(staging_dir)
    try:
        with zipfile.ZipFile(zip_path) as zf:
            infos = zf.infolist()
            if len(infos) > max_files or sum(i.file_size for i in infos) > max_unpacked:
                raise UpdateError("unsafe", "demasiados archivos o demasiado grande")
            for item in infos:
                rel = _safe_member(item.filename)
                if rel is None or not (rel == TOP + "/" or rel.startswith(TOP + "/")):
                    raise UpdateError("unsafe", item.filename)
                inner = rel[len(TOP) + 1:]
                if inner.split("/")[0].lower() in ("userdata", "_update", "_anterior"):
                    raise UpdateError("unsafe", f"el zip no puede traer {inner.split('/')[0]}")
                target = os.path.realpath(os.path.join(staging_dir, *rel.split("/")))
                if target != root and not target.startswith(root + os.sep):
                    raise UpdateError("unsafe", item.filename)
                if item.is_dir() or rel.endswith("/"):
                    os.makedirs(target, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with zf.open(item) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst, CHUNK)
    except UpdateError:
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise
    except (zipfile.BadZipFile, OSError) as e:
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise UpdateError("unsafe", f"zip dañado: {e}") from e
    new_root = os.path.join(staging_dir, TOP)
    if not os.path.isfile(os.path.join(new_root, "Blindblock.exe")):
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise UpdateError("unsafe", "el zip no trae Blindblock.exe")
    return new_root


# ---------------------------------------------------------------- relevo con Actualizador.exe

def download_dir(install_root):
    """Dónde cae el zip. Va aparte de staging_dir porque descomprimir vacía su carpeta de destino."""
    return os.path.join(install_root, "_update", "descarga")


def staging_dir(install_root):
    """Dónde queda descomprimida la versión nueva: staging_dir/Blindblock. Actualizador.exe la lee de aquí."""
    return os.path.join(install_root, "_update", "nueva")


def can_write(install_root):
    """Hace falta poder crear y borrar archivos en la carpeta del juego (no vale Archivos de programa)."""
    probe = os.path.join(install_root, "_prueba_escritura")
    try:
        with open(probe, "w") as f:
            f.write("x")
        os.remove(probe)
        return True
    except OSError:
        return False


def launch_helper(install_root, version, pid=None, popen=subprocess.Popen):
    """Arranca Actualizador.exe y sigue de largo: el juego debe cerrarse enseguida para que pueda reemplazarlo."""
    helper = os.path.join(install_root, "Actualizador.exe")
    if not os.path.isfile(helper):
        raise UpdateError("no_helper")
    args = [helper, "--pid", str(pid or os.getpid()), "--install", install_root, "--exe", "Blindblock.exe",
            "--version", version]
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    try:
        popen(args, cwd=install_root, creationflags=flags, close_fds=True,
              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        raise UpdateError("other", str(e)) from e


def take_result(install_root, current):
    """Al iniciar: si Actualizador.exe dejó un resultado, lo devuelve (('ok', versión) o ('failed', error)),
    lo borra y limpia las carpetas de trabajo. Si no hubo actualización, devuelve None."""
    path = os.path.join(install_root, "userdata", RESULT_FILE)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    _silent_remove(path)
    ok = bool(data.get("ok")) and parse_version(data.get("version")) == parse_version(current)
    shutil.rmtree(os.path.join(install_root, "_update"), ignore_errors=True)      # el zip y lo descomprimido
    if ok:
        shutil.rmtree(os.path.join(install_root, "_anterior"), ignore_errors=True)
        return ("ok", short_version(current))
    return ("failed", str(data.get("error") or ""))
