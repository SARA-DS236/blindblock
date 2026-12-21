"""Anticheat local: detecta herramientas conocidas para editar la memoria del juego.

Es un freno, no una defensa real: un programa local siempre puede ser modificado por quien lo
ejecuta. Sirve para que el jugador casual no use Cheat Engine sin querer y para dejar claro
que el juego lo considera trampa. En partidas en línea lo que cuenta es que el servidor valida
cada jugada y mide el tiempo él mismo."""
import re
import time

# Fragmentos (en minúscula) de nombres de proceso o de título de ventana de herramientas de trampas.
SUSPECT_NAMES = (
    "cheatengine", "cheat engine", "artmoney", "gameconqueror", "scanmem", "wemod",
    "squalr", "tsearch", "gamekiller", "speedhack",
)
CHECK_INTERVAL = 5.0


def _process_names():
    try:
        import psutil
        return [p.info["name"] or "" for p in psutil.process_iter(["name"])]
    except Exception:
        return []


def _window_titles():
    """Títulos de las ventanas visibles (solo Windows). Detecta Cheat Engine aunque cambie el .exe."""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        titles = []
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def callback(hwnd, _):
            if user32.IsWindowVisible(hwnd):
                n = user32.GetWindowTextLengthW(hwnd)
                if n:
                    buf = ctypes.create_unicode_buffer(n + 1)
                    user32.GetWindowTextW(hwnd, buf, n + 1)
                    titles.append(buf.value)
            return True

        user32.EnumWindows(callback_type(callback), 0)
        return titles
    except Exception:
        return []


# El título de la ventana de Cheat Engine es solo "Cheat Engine 7.5". Se exige que sea exactamente así
# para no confundirlo con una pestaña del navegador que hable del tema.
_TITLE_PATTERN = re.compile(r"cheat engine( v?[\d.]+)?|artmoney.*")


def find_cheat_tools(names=None, titles=None):
    """Devuelve la lista de nombres sospechosos. 'names' y 'titles' se pueden inyectar en pruebas."""
    names = _process_names() if names is None else names
    titles = _window_titles() if titles is None else titles
    found = []
    for text in names:
        if any(s in text.lower() for s in SUSPECT_NAMES) and text not in found:
            found.append(text)
    for text in titles:
        if _TITLE_PATTERN.fullmatch(text.strip().lower()) and text not in found:
            found.append(text)
    return found


class AntiCheat:
    def __init__(self, enabled=True, interval=CHECK_INTERVAL, scanner=find_cheat_tools, now=time.monotonic):
        self.enabled = enabled
        self.interval = interval
        self.scanner = scanner
        self.now = now
        self._next = 0.0

    def poll(self, force=False):
        """Revisa cada 'interval' segundos. Devuelve la lista de herramientas halladas (vacía si no hay)."""
        if not self.enabled:
            return []
        t = self.now()
        if not force and t < self._next:
            return []
        self._next = t + self.interval
        return self.scanner()
