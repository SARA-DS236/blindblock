"""Pantallas de la fase 2: menú principal, dificultad, opciones, prueba de sonidos y salir."""
from .. import __version__
from ..core.config import DIFFICULTIES, DIFFICULTY_ORDER
from ..data.saves import SLOTS, SaveError
from ..data.settings import RIVAL_ALERT_MODES
from ..engine.menu import Item, Menu, cycle
from ..engine.updater import short_version as updater_short
from ..engine.sounds import EVENTS
from ..engine.textinput import TextInput
from .online import OnlineMenu
from .play import GameScreen, format_duration, slot_text
from .update import UpdateScreen


class ConfirmQuit(Menu):
    """¿Salir? Si la persona eligió "Salir" a propósito (default_yes), "Sí" queda preseleccionado para
    confirmar con Enter. Si apareció por Escape o por cerrar la ventana, "No" queda preseleccionado
    por seguridad. Escape siempre cancela."""
    show_back = False

    def __init__(self, default_yes=False):
        super().__init__(lambda: self.tr("confirm.quit"), [])
        self.items = [Item(lambda: self.tr("common.yes"), lambda app: app.quit()),
                      Item(lambda: self.tr("common.no"), lambda app: app.pop())]
        self.index = 0 if default_yes else 1

    def on_key(self, app, key):
        if key.char in ("y", "s"):           # y = yes, s = sí
            app.quit()
            return True
        if key.char == "n":
            self.on_escape(app)
            return True
        return super().on_key(app, key)


class MainMenu(Menu):
    show_back = False
    def __init__(self):
        super().__init__(lambda: self.tr("menu.main.title"), [])
        self.items = [
            Item(lambda: self.tr("menu.main.start"), lambda app: app.push(DifficultyMenu())),
            Item(lambda: self.tr("menu.main.online"), lambda app: app.push(OnlineMenu())),
            Item(lambda: self.tr("menu.main.load"), lambda app: app.push(LoadMenu())),
            Item(lambda: self.tr("menu.main.scores"), lambda app: app.push(ScoresMenu())),
            Item(lambda: self.tr("menu.main.sounds"), lambda app: app.push(LearnSounds())),
            Item(lambda: self.tr("menu.main.options"), lambda app: app.push(OptionsMenu())),
            Item(lambda: self.tr("menu.main.update"), lambda app: app.push(UpdateScreen())),
            # Autoría. Por ahora no hace nada al pulsarla: más adelante llevará a la página web de la autora.
            Item(lambda: self.tr("menu.main.author")),
            Item(lambda: self.tr("menu.main.quit"), lambda app: app.push(ConfirmQuit(default_yes=True))),
        ]

    def on_escape(self, app):
        app.play("menu_back")
        app.push(ConfirmQuit())

    def update(self, app):
        """La búsqueda automática de versión nueva corre en segundo plano; aquí se avisa una sola vez."""
        check = getattr(app, "update_check", None)
        if check is None or not check.done or getattr(app, "_update_announced", False):
            return
        app._update_announced = True
        if check.info is not None and app.top is self:
            app.say(app.t("update.available_hint", v=updater_short(check.info.version)), interrupt=False)

    def on_key(self, app, key):
        if key.char == "h":                             # como en el original: decir los récords
            lines = []
            for d in DIFFICULTY_ORDER:
                best = app.records.best(d)
                if best:
                    lines.append(app.t("scores.best_line", difficulty=app.t("difficulty." + d), score=best["score"]))
            app.say(", ".join(lines) if lines else app.t("scores.none"))
            return True
        if key.char == "v":                             # decir la versión
            app.say(app.t("menu.main.version", v=__version__))
            return True
        return super().on_key(app, key)


class DifficultyMenu(Menu):
    def __init__(self):
        super().__init__(lambda: self.tr("menu.difficulty.title"), [])
        self.items = [Item(self._label(d), self._pick(d)) for d in DIFFICULTY_ORDER]

    def _label(self, d):
        return lambda: self.tr("menu.difficulty.item", name=self.tr("difficulty." + d), size=DIFFICULTIES[d])

    @staticmethod
    def _pick(d):
        def action(app):
            app.push(GameScreen(d))
        return action


class OptionsMenu(Menu):
    def __init__(self):
        super().__init__(lambda: self.tr("menu.options.title"), [])
        self.items = [
            Item(lambda: self.tr("options.language"), self._language_action, self._language_name, self._language_adjust),
            self._toggle("options.speech", "speech", self._speech_changed),
            self._toggle("options.announce", "announce_coordinates"),
            self._volume("options.music_volume", "music_volume"),
            self._volume("options.effects_volume", "effects_volume"),
            self._toggle("options.visual", "visual_mode", self._visual_changed),
            Item(lambda: self.tr("options.rival_alerts"), self._alerts_action,
                 lambda: self.tr("alerts." + self.app.settings["rival_alerts"]), self._alerts_adjust),
            self._toggle("options.auto_update", "auto_update_check"),
            Item(lambda: self.tr("options.player_name"), self._name_action, self._name_value),
            Item(lambda: self.tr("common.back"), lambda app: self.on_escape(app)),
        ]

    # --- nombre del jugador ---
    def _name_value(self):
        return self.app.settings["player_name"] or self.tr("options.name_unset")

    def _name_action(self, app):
        def done(app, value):
            app.settings["player_name"] = value
            app.settings.save()
        app.push(TextInput("options.player_name", app.settings["player_name"], on_done=done))

    # --- idioma ---
    def _language_name(self):
        code = self.app.settings["language"]
        return dict(self.app.i18n.languages()).get(code, code)

    def _language_adjust(self, app, delta):
        codes = [c for c, _ in app.i18n.languages()]
        new = cycle(codes, app.settings["language"], delta)
        app.settings["language"] = new
        app.i18n.set_language(new)

    def _language_action(self, app):
        self._language_adjust(app, 1)
        app.say(self.current().text())

    # --- interruptores ---
    def _toggle(self, label_key, setting, on_change=None):
        def value():
            return self.app.t("common.on" if self.app.settings[setting] else "common.off")

        def adjust(app, delta):
            app.settings[setting] = not app.settings[setting]
            if on_change:
                on_change(app)

        def action(app):
            adjust(app, 1)
            app.say(item.text())
        item = Item(lambda: self.tr(label_key), action, value, adjust)
        return item

    def _speech_changed(self, app):
        if app.settings["speech"]:
            app.speech.enabled = True
        else:
            app.say(self.current().text())      # último mensaje antes de callar la voz
            app.say(app.t("access.speech_hint"), interrupt=False)
            app.speech.enabled = False

    def _visual_changed(self, app):
        if not app.settings["visual_mode"]:
            app.say(app.t("access.visual_hint"), interrupt=False)

    # --- volúmenes ---
    def _volume(self, label_key, setting):
        def value():
            return self.app.t("volume.percent", value=self.app.settings[setting])

        def adjust(app, delta):
            new = app.settings[setting] + 10 * delta
            if not 0 <= new <= 100:
                app.play("border")
                return
            app.settings[setting] = new
            if setting == "music_volume":
                app.audio.set_music_volume(new / 100)
            else:
                app.audio.set_effects_volume(new / 100)
                app.play("menu_move")           # muestra el nuevo volumen

        def action(app):
            adjust(app, 1)
            app.say(item.text())
        item = Item(lambda: self.tr(label_key), action, value, adjust)
        return item

    # --- avisos del rival ---
    def _alerts_adjust(self, app, delta):
        app.settings["rival_alerts"] = cycle(RIVAL_ALERT_MODES, app.settings["rival_alerts"], delta)
        if app.settings["rival_alerts"] in ("sound", "both"):
            app.play("rival_progress")

    def _alerts_action(self, app):
        self._alerts_adjust(app, 1)
        app.say(self.current().text())

    def on_escape(self, app):
        app.settings.save()
        super().on_escape(app)


class LoadMenu(Menu):
    """Cargar partida: 5 ranuras (Enter o pulsar 1 a 5). Una partida guardada solo se carga una vez."""

    def __init__(self):
        super().__init__(lambda: self.tr("menu.load.title"), [])
        self.items = [Item(self._label(n), self._load(n)) for n in range(1, SLOTS + 1)]

    def _label(self, n):
        return lambda: slot_text(self.app, n) if self.app else str(n)

    @staticmethod
    def _load(n):
        def action(app):
            try:
                game, cursor = app.saves.load(n)
            except SaveError as e:
                app.play("invalid")
                app.say(app.t("load." + e.reason))
                return
            app.replace(GameScreen(game.difficulty, game=game, cursor=cursor, loaded=True))
        return action

    def on_key(self, app, key):
        if key.char in tuple("12345"):
            self.index = int(key.char) - 1
            self.items[self.index].action(app)
            return True
        return super().on_key(app, key)


class ScoresMenu(Menu):
    """Elegir una dificultad para ver sus récords locales."""

    def __init__(self):
        super().__init__(lambda: self.tr("menu.scores.title"), [])
        self.items = [Item(lambda d=d: self.tr("difficulty." + d), self._open(d)) for d in DIFFICULTY_ORDER]

    @staticmethod
    def _open(d):
        return lambda app: app.push(RecordsList(d))

    def on_enter(self, app):
        super().on_enter(app)
        if app.records.tampered:
            app.say(app.t("scores.tampered"), interrupt=False)


class RecordsList(Menu):
    def __init__(self, difficulty):
        super().__init__(lambda: self.tr("scores.title", difficulty=self.tr("difficulty." + difficulty)), [])
        self.difficulty = difficulty

    def on_enter(self, app):
        self.app = app
        rows = app.records.top(self.difficulty)
        if rows:
            self.items = [Item(app.t("scores.entry", rank=i, name=r["name"], score=r["score"],
                                     time=format_duration(app, r["time"])))
                          for i, r in enumerate(rows, 1)]
        else:
            self.items = [Item(lambda: self.tr("scores.none"))]
        super().on_enter(app)

class LearnSounds(Menu):
    """Aprender los sonidos del juego: permite oír cada uno con su nombre."""

    def __init__(self):
        super().__init__(lambda: self.tr("menu.soundtest.title"), [])
        self.music = None            # esta pantalla no fuerza la música de menú
        self.items = [Item(self._label(e), self._play(e)) for e in EVENTS]
        for track in ("menu", "game", "pause"):
            self.items.append(Item(lambda tr=track: self.tr("soundtest.music_" + tr), self._music(track)))
        self.items.append(Item(lambda: self.tr("soundtest.stop"), self._stop))

    def _label(self, event):
        return lambda: self.tr("sound." + event)

    @staticmethod
    def _play(event):
        def action(app):
            app.audio.stop_effects()
            if not app.audio.play_event(event):
                app.say(app.t("soundtest.missing", label=app.t("sound." + event)))
        return action

    @staticmethod
    def _music(track):
        def action(app):
            if app.audio.play_music(track):
                app.current_music = track
            else:
                app.say(app.t("soundtest.missing", label=app.t("soundtest.music_" + track)))
        return action

    @staticmethod
    def _stop(app):
        app.audio.stop_effects()
        app.audio.stop_music()
        app.current_music = None

    def on_escape(self, app):
        app.audio.stop_effects()
        super().on_escape(app)
