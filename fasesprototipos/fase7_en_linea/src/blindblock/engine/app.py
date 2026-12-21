"""Aplicación: ventana, bucle principal, pila de pantallas, teclado y servicios compartidos."""
import time

import pygame

from . import paths
from .anticheat import AntiCheat
from .audio import Audio
from .i18n import I18n
from .menu import Key
from .quickhelp import QuickHelp
from .speech import Speech
from ..data.history import load_history, save_history
from ..data.records import Records
from ..data.saves import SaveManager
from ..data.settings import Settings

KEY_NAMES = {
    pygame.K_UP: "up", pygame.K_DOWN: "down", pygame.K_LEFT: "left", pygame.K_RIGHT: "right",
    pygame.K_RETURN: "enter", pygame.K_KP_ENTER: "enter", pygame.K_ESCAPE: "escape",
    pygame.K_SPACE: "space", pygame.K_HOME: "home", pygame.K_END: "end",
    pygame.K_TAB: "tab", pygame.K_BACKSPACE: "backspace",
    pygame.K_PAGEUP: "pageup", pygame.K_PAGEDOWN: "pagedown",
}
for _n in range(1, 13):
    KEY_NAMES[getattr(pygame, f"K_F{_n}")] = f"f{_n}"


def translate_key(event):
    name = KEY_NAMES.get(event.key)
    char = (event.unicode or "").lower()
    if name is None:
        name = char if char.isprintable() and char else pygame.key.name(event.key)
    return Key(name=name,
               ctrl=bool(event.mod & pygame.KMOD_CTRL),
               shift=bool(event.mod & pygame.KMOD_SHIFT),
               alt=bool(event.mod & pygame.KMOD_ALT),
               char=char,
               text=event.unicode or "")


class App:
    def __init__(self, headless=False, userdata_dir=None, dev=False):
        # Modo desarrollo (main.py --dev): sin anticheat y con pausa al perder el foco. Se quitará al final.
        self.dev = dev
        if userdata_dir:
            paths.set_userdata_root(userdata_dir)
        self.settings = Settings(paths.userdata("settings.json"))
        self.i18n = I18n(paths.locales_dir(), self.settings["language"])
        self.speech = Speech(self.settings["speech"])
        self.audio = Audio(paths.asset("sounds"), paths.asset("music"),
                           effects_volume=self.settings["effects_volume"] / 100,
                           music_volume=self.settings["music_volume"] / 100)
        pygame.display.init()
        pygame.font.init()
        from . import visual
        visual._fonts.clear()            # las fuentes en caché dejan de valer si pygame se reinició
        self.surface = pygame.display.set_mode((960, 640), pygame.RESIZABLE)
        pygame.display.set_caption("Blindblock")
        pygame.key.set_repeat(350, 70)
        self.clock = pygame.time.Clock()
        self.screens = []
        self.running = False
        self.current_music = None
        self._muted_from = None
        self._queue_next = False   # el próximo mensaje no interrumpe al anterior
        self.quit_screen = None    # fábrica de la pantalla de confirmación de salida
        self.history_path = paths.userdata("history.json")
        self.hole_history = load_history(self.history_path)   # dificultad -> últimos huecos usados
        self.anticheat = AntiCheat(enabled=not dev)
        self._shutdown_at = None
        self.records = Records(paths.userdata("records.json"))
        self.saves = SaveManager(paths.userdata("saves"))

    # ---------- servicios para las pantallas ----------
    def t(self, key, **params):
        return self.i18n.t(key, **params)

    def say(self, text, interrupt=True):
        if self._queue_next:
            interrupt, self._queue_next = False, False
        self.speech.speak(text, interrupt)

    def save_history(self):
        save_history(self.history_path, self.hole_history)

    def play(self, event, volume=1.0):
        self.audio.play_event(event, volume)

    @property
    def top(self):
        return self.screens[-1] if self.screens else None

    def push(self, screen):
        self.screens.append(screen)
        self._music_for_top()
        screen.on_enter(self)

    def pop(self, resume=True, message=None):
        """Quita la pantalla de arriba. Con resume=False no se anuncia la de debajo, útil al cerrar varias
        pantallas seguidas. Con message, primero se dice el mensaje y la pantalla de debajo se anuncia
        después sin cortarlo (así un aviso de error no se pierde)."""
        self.screens.pop()
        if not self.screens:
            self.running = False
            return
        self._music_for_top()
        if message is not None:
            self._resume_with_message(message)
        elif resume:
            self.top.on_resume(self)

    def pop_to_root(self, message=None):
        """Vuelve a la primera pantalla (el menú principal)."""
        while len(self.screens) > 1:
            self.screens.pop()
        self._music_for_top()
        if message is not None:
            self._resume_with_message(message)
        else:
            self.top.on_resume(self)

    def _resume_with_message(self, message):
        self.say(message)
        opener = getattr(self.top, "announce_open", None)
        if opener:
            opener(self, interrupt=False)

    def replace(self, screen):
        self.screens.pop()
        self.push(screen)

    def quit(self):
        self.running = False

    def shutdown_in(self, seconds):
        """Cierra la aplicación tras unos segundos, para que se alcance a oír el último aviso."""
        self._shutdown_at = time.monotonic() + seconds

    def ensure_music(self, track):
        """Deja sonando solo 'track'. Las demás pistas se detienen."""
        for name in list(self.audio.streams):
            if name != track:
                self.audio.stop_music(name)
        stream = self.audio.streams.get(track)
        if stream is None or not stream.started:
            self.audio.play_music(track)
        self.current_music = track

    def _music_for_top(self):
        track = getattr(self.top, "music", None)
        if track is not None and track != self.current_music:
            self.ensure_music(track)
        elif track is not None and not self.audio.streams.get(track):
            self.ensure_music(track)

    # ---------- volumen de la música (F1 a F4) ----------
    def set_music_volume(self, percent, speak=True):
        percent = max(0, min(100, percent))
        self.settings["music_volume"] = percent
        self.audio.set_music_volume(percent / 100)
        if speak:
            self.say(self.t("volume.muted") if percent == 0
                     else self.t("volume.music", value=percent))

    def set_effects_volume(self, percent, speak=True):
        percent = max(0, min(100, percent))
        self.settings["effects_volume"] = percent
        self.audio.set_effects_volume(percent / 100)
        if speak:
            self.say(self.t("volume.effects", value=percent))
        self.play("menu_move")             # permite oír el nivel elegido

    def _step_volume(self, kind, delta):
        """Sube o baja un volumen de 10 en 10. Al llegar al límite suena el sonido de borde."""
        key = "music_volume" if kind == "music" else "effects_volume"
        current = self.settings[key]
        if not 0 <= current + 10 * delta <= 100:
            self.play("border")
        if kind == "music":
            self.set_music_volume(current + 10 * delta)
        else:
            self.set_effects_volume(current + 10 * delta)

    def open_help(self):
        if isinstance(self.top, QuickHelp):
            return
        opener = getattr(self.top, "open_help", None)    # la partida detiene el reloj al abrirla
        if opener:
            opener(self)
        else:
            self.push(QuickHelp())

    def _global_key(self, key):
        if key.name == "f1" and key.ctrl:
            self.open_help()
            return True
        if key.name in ("f6", "f7"):
            self._step_volume("effects" if key.shift else "music", -1 if key.name == "f6" else 1)
        elif key.name == "f1":
            if self.settings["music_volume"] > 0:
                self._muted_from = self.settings["music_volume"]
                self.set_music_volume(0)
            else:
                self.set_music_volume(self._muted_from or 50)
        elif key.name == "f2":
            self.set_music_volume(self.settings["music_volume"] - 10)
        elif key.name == "f3":
            self.set_music_volume(self.settings["music_volume"] + 10)
        elif key.name == "f4":
            self.set_music_volume(50)
        else:
            return False
        return True

    # ---------- bucle ----------
    def handle_key(self, key):
        if self._global_key(key):
            return
        if self.top:
            self.top.on_key(self, key)

    def process_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                if self.quit_screen and not isinstance(self.top, self.quit_screen):
                    self.push(self.quit_screen())
            elif event.type == pygame.KEYDOWN:
                self.handle_key(translate_key(event))
            elif event.type == pygame.VIDEORESIZE:
                self.surface = pygame.display.get_surface()
            elif event.type == pygame.WINDOWFOCUSLOST and self.dev:
                handler = getattr(self.top, "on_focus_lost", None)
                if handler:
                    handler(self)

    def log_crash(self):
        """Guarda el error en userdata/crash.log y lo dice en voz alta (un cierre mudo es peor)."""
        import datetime
        import traceback
        text = traceback.format_exc()
        try:
            with open(paths.userdata("crash.log"), "a", encoding="utf-8") as f:
                f.write(f"--- {datetime.datetime.now().isoformat(timespec='seconds')} ---\n{text}\n")
        except OSError:
            pass
        self.speech.enabled = self.settings["speech"]
        self.say(self.t("error.crash"))
        return text

    def run(self, first_screen, quit_screen=None, frames=None, crash_pause=4.0):
        """frames: si se indica, termina tras ese número de cuadros (para pruebas)."""
        self.running = True
        self.quit_screen = quit_screen
        self.say(self.t("app.ready"), interrupt=False)
        self._queue_next = True
        self.screens = []
        self.crashed = None
        count = 0
        try:
            self.push(first_screen)
            while self.running:
                self.process_events()
                if self.top:
                    self.top.update(self)
                    self.top.draw(self, self.surface)
                pygame.display.flip()
                self.audio.update()
                if self._shutdown_at is not None and time.monotonic() >= self._shutdown_at:
                    break
                self.clock.tick(60)
                count += 1
                if frames is not None and count >= frames:
                    break
        except Exception:
            self.crashed = self.log_crash()
            time.sleep(crash_pause)
        finally:
            self.settings.save()
            self.audio.close()
            pygame.quit()