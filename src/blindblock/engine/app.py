"""Aplicación: ventana, bucle principal, pila de pantallas, teclado y servicios compartidos."""
import time

import pygame

from . import paths, updater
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


FOCUS_CLICK_GRACE = 0.35      # segundos tras recuperar el foco en los que se ignoran los clics


class App:
    def __init__(self, headless=False, userdata_dir=None, anticheat=True):
        # 'anticheat=False' solo lo usan las pruebas automáticas, para no vigilar los procesos reales.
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
        self.anticheat = AntiCheat(enabled=anticheat)
        self._shutdown_at = None
        self.update_check = None   # búsqueda de versión nueva en segundo plano (updater.BackgroundCheck)
        self.subtitles = []        # mensajes de la última ráfaga hablada, para mostrarlos en pantalla
        self.hot = []              # zonas con clic del último cuadro dibujado: [(pygame.Rect, función)]
        self._focus_at = time.monotonic()
        self.records = Records(paths.userdata("records.json"))
        self.saves = SaveManager(paths.userdata("saves"))

    # ---------- servicios para las pantallas ----------
    def t(self, key, **params):
        return self.i18n.t(key, **params)

    def say(self, text, interrupt=True, force=False):
        if self._queue_next:
            interrupt, self._queue_next = False, False
        self.speech.speak(text, interrupt, force) if force else self.speech.speak(text, interrupt)
        self._note_subtitle(text, interrupt)

    # ---------- tecla de rescate: funciona en cualquier pantalla ----------
    def restore_accessibility(self):
        """Ctrl+Mayús+A. Deja activadas la voz del lector y el modo visual, siempre: no alterna. Quien la necesita
        puede no ver ni oír en qué estado está el juego, y una tecla que alterna lo dejaría peor al pulsarla dos veces."""
        already = self.settings["speech"] and self.settings["visual_mode"]
        self.settings["speech"] = True
        self.settings["visual_mode"] = True
        self.speech.enabled = True
        self.settings.save()
        self.play("menu_select")
        self.say(self.t("access.already" if already else "access.restored"))

    def _after_update_notice(self):
        """Tras una actualización, Actualizador.exe deja un resultado: se dice una vez y se limpia."""
        if not updater.can_update():
            return
        from .. import __version__
        outcome = updater.take_result(paths.app_root(), __version__)
        if outcome is None:
            return
        if outcome[0] == "ok":
            self.say(self.t("update.done", v=outcome[1]), interrupt=False)
        else:
            self.say(self.t("update.failed_apply"), interrupt=False)

    def _start_update_check(self):
        """Búsqueda silenciosa de una versión nueva al iniciar; solo en el programa descargado y si no se apagó en Opciones."""
        if self.settings["auto_update_check"] and updater.can_update() and self.update_check is None:
            from .. import __version__
            self.update_check = updater.BackgroundCheck(__version__).start()

    def _announce_muted_reader(self):
        """Si hay un lector de pantalla abierto pero la voz del juego está apagada, casi seguro fue sin querer:
        se dice una sola vez cómo reactivarla."""
        if not self.settings["speech"] and self.speech.reader_active:
            self.play("menu_select")
            self.say(self.t("access.speech_muted_hint"), interrupt=False, force=True)

    def _note_subtitle(self, text, interrupt):
        """Una ráfaga son los mensajes que se encadenan sin interrumpirse; un mensaje que interrumpe empieza otra."""
        if interrupt:
            self.subtitles = [text]
        else:
            self.subtitles.append(text)
        del self.subtitles[:-4]

    # ---------- mouse ----------
    def add_hot(self, rect, callback):
        """Las pantallas registran aquí, al dibujarse, cada zona donde un clic hace algo."""
        self.hot.append((pygame.Rect(rect), callback))

    def press(self, name, **mods):
        """Un clic que equivale a una tecla pasa por el mismo camino que el teclado."""
        self.handle_key(Key(name=name, char=name if len(name) == 1 else "", **mods))

    def handle_click(self, pos, button=1):
        """Clic izquierdo: acciona la zona que haya bajo el puntero. Clic derecho: lo atiende la pantalla.
        Las zonas se consumen: un segundo clic antes de redibujar no puede caer en una pantalla ya cambiada."""
        top = self.top
        if top is None:
            return False
        if button == 3:
            handler = getattr(top, "on_right_click", None)
            return bool(handler and handler(self))
        if button != 1:
            return False
        for rect, callback in reversed(self.hot):
            if rect.collidepoint(pos):
                self.hot = []
                callback()
                return True
        return False

    def handle_wheel(self, dy):
        if self.top and getattr(self.top, "mouse_wheel", True) and dy:
            self.press("up" if dy > 0 else "down")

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
        if key.ctrl and key.shift and not key.alt and key.name == "a":
            self.restore_accessibility()
            return True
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
            elif event.type == pygame.WINDOWFOCUSGAINED:
                self._focus_at = time.monotonic()
            elif event.type == pygame.MOUSEBUTTONDOWN:
                # El clic que solo sirve para dar el foco a la ventana no debe activar nada por accidente.
                if time.monotonic() - self._focus_at > FOCUS_CLICK_GRACE:
                    self.handle_click(event.pos, event.button)
            elif event.type == pygame.MOUSEWHEEL:
                if time.monotonic() - self._focus_at > FOCUS_CLICK_GRACE:
                    self.handle_wheel(event.y)
            elif event.type == pygame.VIDEORESIZE:
                self.surface = pygame.display.get_surface()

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
        from . import visual
        self.running = True
        self.quit_screen = quit_screen
        self.say(self.t("app.ready"), interrupt=False)
        self._announce_muted_reader()
        self._after_update_notice()
        self._start_update_check()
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
                    visual.draw_subtitles(self, self.surface)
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