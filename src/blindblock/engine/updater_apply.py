"""Reemplazo de los archivos del juego. Lo ejecuta Actualizador.exe cuando el juego ya se cerró.
Solo usa la biblioteca estándar y todo lo que necesita se importa al principio: durante el reemplazo los archivos
del propio actualizador se renombran, y un import tardío ya no los encontraría."""
import json
import os
import shutil
import subprocess
import sys
import time
import traceback

KEEP = ("userdata", "_update", "_anterior")           # nunca se tocan ni se copian a la copia de seguridad


def _files(root):
    """Rutas relativas (con '/') de todos los archivos bajo root."""
    out = []
    for folder, _dirs, names in os.walk(root):
        for name in names:
            out.append(os.path.relpath(os.path.join(folder, name), root).replace(os.sep, "/"))
    return sorted(out)


def apply_swap(new_root, install_root, backup_root, log=lambda text: None):
    """Pone los archivos de new_root en install_root. Lo anterior va a backup_root (con la misma estructura).
    Si algo falla, devuelve todo a como estaba y vuelve a lanzar el error. userdata no se toca.
    Los archivos en uso por este mismo proceso (Actualizador.exe y sus bibliotecas) se pueden renombrar en Windows
    aunque no se puedan borrar, y por eso todo se hace moviendo: primero lo viejo a la copia, luego lo nuevo."""
    shutil.rmtree(backup_root, ignore_errors=True)
    new_files = _files(new_root)
    new_set = set(new_files)
    placed, moved = [], []             # placed: archivos nuevos puestos; moved: (copia, original) de lo viejo apartado

    def move_old(rel):
        dst = os.path.join(install_root, *rel.split("/"))
        bkp = os.path.join(backup_root, *rel.split("/"))
        os.makedirs(os.path.dirname(bkp), exist_ok=True)
        os.replace(dst, bkp)
        moved.append((bkp, dst))

    try:
        for rel in new_files:
            dst = os.path.join(install_root, *rel.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.exists(dst):
                move_old(rel)
            os.replace(os.path.join(new_root, *rel.split("/")), dst)
            placed.append(dst)
        log(f"{len(new_files)} archivos nuevos colocados")
        for rel in _files(install_root):                           # lo que ya no existe en la versión nueva
            if rel.split("/")[0] in KEEP or rel in new_set:
                continue
            move_old(rel)
        log(f"{len(moved)} archivos anteriores guardados en la copia de seguridad")
    except Exception:
        log("falló el reemplazo; se deshace todo")
        rollback(placed, moved, log)
        raise


def rollback(placed, moved, log=lambda text: None):
    for path in reversed(placed):
        try:
            os.remove(path)
        except OSError as e:
            log(f"no se pudo quitar {path}: {e}")
    for bkp, original in reversed(moved):
        try:
            os.makedirs(os.path.dirname(original), exist_ok=True)
            os.replace(bkp, original)
        except OSError as e:
            log(f"no se pudo restaurar {original}: {e}")


def wait_for_exit(pid, timeout=60.0):
    """Espera a que el proceso del juego termine. True si terminó."""
    if not pid:
        return True
    try:
        import psutil
    except ImportError:
        psutil = None
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if psutil is not None:
            if not psutil.pid_exists(pid):
                return True
        else:
            try:
                os.kill(pid, 0)
            except OSError:
                return True
        time.sleep(0.2)
    return False


def _write_result(install_root, ok, version, error=""):
    folder = os.path.join(install_root, "userdata")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "update_result.json"), "w", encoding="utf-8") as f:
        json.dump({"ok": ok, "version": version, "error": error}, f)


def run(pid, install_root, exe_name, version, relaunch=True):
    """Todo el relevo. Devuelve True si se actualizó. Escribe userdata/actualizacion.log y update_result.json."""
    install_root = os.path.abspath(install_root)
    os.makedirs(os.path.join(install_root, "userdata"), exist_ok=True)
    log_path = os.path.join(install_root, "userdata", "actualizacion.log")

    def log(text):
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")
        except OSError:
            pass

    ok, error = False, ""
    new_root = os.path.join(install_root, "_update", "nueva", "Blindblock")
    try:
        log(f"inicio: versión nueva {version}, esperando al proceso {pid}")
        if not wait_for_exit(pid):
            raise RuntimeError("el juego no se cerró a tiempo")
        if not os.path.isfile(os.path.join(new_root, exe_name)):
            raise RuntimeError("no está la versión nueva preparada")
        apply_swap(new_root, install_root, os.path.join(install_root, "_anterior"), log)
        ok = True
        log("actualización aplicada")
    except Exception as e:                                         # noqa: BLE001
        error = f"{type(e).__name__}: {e}"
        log(f"ERROR {error}\n{traceback.format_exc()}")
    try:
        _write_result(install_root, ok, version if ok else None, error)
    except OSError:
        pass
    if relaunch:
        try:
            subprocess.Popen([os.path.join(install_root, exe_name)], cwd=install_root, close_fds=True,
                             creationflags=getattr(subprocess, "DETACHED_PROCESS", 0)
                             | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
            log("juego abierto otra vez")
        except OSError as e:
            log(f"no se pudo abrir el juego: {e}")
    return ok


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description="Actualizador de Blindblock")
    parser.add_argument("--pid", type=int, default=0)
    parser.add_argument("--install", required=True)
    parser.add_argument("--exe", default="Blindblock.exe")
    parser.add_argument("--version", default="")
    parser.add_argument("--sin-abrir", action="store_true", help="no vuelve a abrir el juego (para pruebas)")
    args = parser.parse_args(argv)
    return 0 if run(args.pid, args.install, args.exe, args.version, relaunch=not args.sin_abrir) else 1


if __name__ == "__main__":
    sys.exit(main())
