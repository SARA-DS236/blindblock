"""Autoprueba: comprueba que el juego puede funcionar en este equipo y escribe un informe.
Se ejecuta con: Blindblock.exe --selftest   (deja selftest.txt junto al programa)
No abre ningún puerto a la red (solo comprueba que se puede abrir uno local) ni toca el cortafuegos."""
import os
import socket
import sys
import tempfile

from .. import __version__
from . import paths


def _line(lines, ok, text):
    lines.append(("OK    " if ok else "FALLA ") + text)
    return ok


def run():
    lines, good = [f"Blindblock {__version__}", f"Python {sys.version.split()[0]}, "
                   f"{'empaquetado' if getattr(sys, 'frozen', False) else 'desde el código'}",
                   f"Carpeta del juego: {paths.app_root()}"], True

    # Audio
    try:
        from .openal import OpenAL, _dll_path
        al = OpenAL()
        al.close()
        good &= _line(lines, True, f"OpenAL funciona ({os.path.basename(os.path.dirname(_dll_path())) or 'raíz'})")
    except Exception as e:                                     # noqa: BLE001
        good &= _line(lines, False, f"OpenAL: {e}")

    # Decodificar un sonido (libsndfile)
    try:
        import soundfile as sf
        from .sounds import EVENTS
        missing = [n for n in EVENTS.values()
                   if not os.path.exists(os.path.join(paths.asset("sounds"), n + ".ogg"))]
        good &= _line(lines, not missing, f"{len(EVENTS) - len(missing)} de {len(EVENTS)} sonidos presentes"
                      + (f"; faltan: {', '.join(missing)}" if missing else ""))
        first = os.path.join(paths.asset("sounds"), next(iter(EVENTS.values())) + ".ogg")
        data, rate = sf.read(first)
        good &= _line(lines, len(data) > 0, f"se decodificó un .ogg ({rate} Hz)")
    except Exception as e:                                     # noqa: BLE001
        good &= _line(lines, False, f"sonidos: {e}")

    # Música
    music = [n for n in ("menumusic", "gamemusic") if os.path.exists(os.path.join(paths.asset("music"), n + ".ogg"))]
    good &= _line(lines, len(music) == 2, f"música: {', '.join(music) or 'ninguna'}")

    # Voz
    try:
        from .speech import Speech
        s = Speech(enabled=False)
        good &= _line(lines, s.backend is not None, f"lector de pantalla: {s.backend_name}")
    except Exception as e:                                     # noqa: BLE001
        good &= _line(lines, False, f"voz: {e}")

    # Idiomas
    try:
        from .i18n import I18n
        langs = [code for code, _ in I18n(paths.locales_dir()).languages()]
        good &= _line(lines, {"en", "es"} <= set(langs), f"idiomas: {', '.join(langs)}")
    except Exception as e:                                     # noqa: BLE001
        good &= _line(lines, False, f"idiomas: {e}")

    # Pygame
    try:
        import pygame
        good &= _line(lines, True, f"pygame-ce {pygame.version.ver}, SDL {'.'.join(map(str, pygame.get_sdl_version()))}")
    except Exception as e:                                     # noqa: BLE001
        good &= _line(lines, False, f"pygame: {e}")

    # Actualizador (solo tiene sentido en el programa descargado)
    if getattr(sys, "frozen", False):
        from . import updater
        helper = os.path.join(paths.app_root(), "Actualizador.exe")
        good &= _line(lines, os.path.isfile(helper), "Actualizador.exe presente")
        _line(lines, updater.can_write(paths.app_root()),
              "se puede escribir en la carpeta del juego (necesario para actualizar solo)")

    # Carpeta de datos escribible
    try:
        with tempfile.NamedTemporaryFile(dir=paths.userdata(), delete=True):
            pass
        good &= _line(lines, True, "se puede escribir en la carpeta userdata")
    except OSError as e:
        good &= _line(lines, False, f"no se puede escribir en userdata: {e}")

    # Red (solo local, no abre nada hacia fuera)
    try:
        from ..net.addresses import local_addresses
        found = local_addresses()
        _line(lines, bool(found), "direcciones para conectarse: "
              + (", ".join(f"{k} {ip}" for k, ip in found) if found else "ninguna (¿sin red?)"))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
        good &= _line(lines, True, "se puede abrir un puerto local")
    except OSError as e:
        good &= _line(lines, False, f"red: {e}")

    lines.append("")
    lines.append("RESULTADO: todo bien" if good else "RESULTADO: hay problemas (ver las líneas FALLA)")
    return good, "\n".join(lines)


def main():
    good, report = run()
    try:
        with open(os.path.join(paths.app_root(), "selftest.txt"), "w", encoding="utf-8") as f:
            f.write(report + "\n")
    except OSError:
        pass
    if sys.stdout:
        print(report)
    return 0 if good else 1