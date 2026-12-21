"""Pantallas de la fase 2: menú principal, dificultad, opciones, prueba de sonidos y salir."""
from ..core.config import DIFFICULTIES, DIFFICULTY_ORDER
from ..data.settings import RIVAL_ALERT_MODES
from ..engine.menu import Item, Menu, cycle
from ..engine.sounds import EVENTS


class ConfirmQuit(Menu):
    def __init__(self):
        super().__init__(lambda: self.tr("confirm.quit"), [])
        self.items = [Item(lambda: self.tr("common.yes"), lambda app: app.quit()),
                      Item(lambda: self.tr("common.no"), lambda app: app.pop())]
        self.index = 1                       # por seguridad, "No" queda preseleccionado

    def on_key(self, app, key):
        if key.char in ("y", "s"):           # y = yes, s = sí
            app.quit()
            return True
        if key.char == "n":
            self.on_escape(app)
            return True
        return super().on_key(app, key)


class MainMenu(Menu):
    def __init__(self):
        super().__init__(lambda: self.tr("menu.main.title"), [])
        self.items = [
            Item(lambda: self.tr("menu.main.start"), lambda app: app.push(DifficultyMenu())),
            Item(lambda: self.tr("menu.main.online"), self._online_soon),
            Item(lambda: self.tr("menu.main.load"), self._soon),
            Item(lambda: self.tr("menu.main.scores"), self._soon),
            Item(lambda: self.tr("menu.main.options"), lambda app: app.push(OptionsMenu())),
            Item(lambda: self.tr("menu.main.quit"), lambda app: app.push(ConfirmQuit())),
        ]

    @staticmethod
    def _online_soon(app):
        app.say(app.t("menu.online.soon"))

    @staticmethod
    def _soon(app):
        app.say(app.t("common.coming_soon"))

    def on_escape(self, app):
        app.play("menu_back")
        app.push(ConfirmQuit())


class DifficultyMenu(Menu):
    def __init__(self):
        super().__init__(lambda: self.tr("menu.difficulty.title"), [])
        self.items = [Item(self._label(d), self._pick(d)) for d in DIFFICULTY_ORDER]

    def _label(self, d):
        return lambda: self.tr("menu.difficulty.item", name=self.tr("difficulty." + d), size=DIFFICULTIES[d])

    @staticmethod
    def _pick(d):
        def action(app):
            # El tablero real llega en la fase 3; por ahora se comprueba el sonido de carga.
            app.play("loading")
            app.say(app.t("menu.difficulty.placeholder", name=app.t("difficulty." + d)), interrupt=False)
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
            self._toggle("options.visual", "visual_mode"),
            Item(lambda: self.tr("options.rival_alerts"), self._alerts_action,
                 lambda: self.tr("alerts." + self.app.settings["rival_alerts"]), self._alerts_adjust),
            Item(lambda: self.tr("options.sound_test"), lambda app: app.push(SoundTest())),
            Item(lambda: self.tr("common.back"), lambda app: self.on_escape(app)),
        ]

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
            app.speech.enabled = False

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


class SoundTest(Menu):
    """Permite oír cada sonido del juego, para comprobar el mapa de sonidos."""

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
