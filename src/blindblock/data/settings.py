"""Opciones del jugador, guardadas en userdata/settings.json junto al juego (portable)."""
import json
import os

DEFAULTS = {
    "language": None,              # None = elegir según el idioma de Windows
    "speech": True,                # el lector de pantalla habla
    "announce_coordinates": False, # decir la coordenada en cada paso (el original no lo hacía)
    "music_volume": 50,            # 0 a 100
    "effects_volume": 100,         # 0 a 100
    "visual_mode": True,
    "rival_alerts": "both",        # off, sound, speech, both
    "player_name": "",
    "last_address": "",            # última sala a la que se unió
    "auto_update_check": True,     # al iniciar, buscar en GitHub si hay una versión nueva (solo avisa)
    "firewall_asked": False,       # ya se explicó (y se aceptó o se pidió no volver a preguntar) el permiso de red
}
RIVAL_ALERT_MODES = ["off", "sound", "speech", "both"]


def system_language():
    """'es' si Windows está en español; si no, 'en'."""
    try:
        import ctypes
        lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        return "es" if (lang_id & 0x3FF) == 0x0A else "en"
    except Exception:
        return "en"


class Settings:
    def __init__(self, path=None):
        self.path = path
        self.values = dict(DEFAULTS)
        if path and os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    loaded = json.load(f)
                for k, v in loaded.items():
                    if k in DEFAULTS:
                        self.values[k] = v
            except (OSError, ValueError):
                pass
        if self.values["language"] is None:
            self.values["language"] = system_language()

    def __getitem__(self, key):
        return self.values[key]

    def __setitem__(self, key, value):
        self.values[key] = value

    def save(self):
        if not self.path:
            return
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.values, f, indent=2, ensure_ascii=False)
        except OSError:
            pass
