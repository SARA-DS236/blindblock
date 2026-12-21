"""Rutas de la aplicación. Todo es relativo a la carpeta del juego para que sea portable."""
import os
import sys


def app_root():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))


def asset(*parts):
    return os.path.join(app_root(), "assets", *parts)


def locales_dir():
    return os.path.join(app_root(), "locales")


_userdata_root = None


def set_userdata_root(path):
    """Cambia dónde se guardan opciones, partidas y récords (las pruebas usan una carpeta temporal)."""
    global _userdata_root
    _userdata_root = path


def userdata(*parts):
    folder = _userdata_root or os.path.join(app_root(), "userdata")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, *parts)
