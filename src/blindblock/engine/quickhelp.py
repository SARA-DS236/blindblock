"""Ayuda rápida (Ctrl+F1): lee por secciones lo esencial del juego.
Solo Enter pasa a la siguiente sección (Ctrl y Espacio no, porque NVDA usa Ctrl para callar la voz);
Retroceso vuelve a la anterior; R repite; Escape sale. Con el mouse hay un botón por cada una de esas acciones."""
from .menu import Screen

SECTIONS = 11


class QuickHelp(Screen):
    music = None                      # no toca la música

    def __init__(self):
        self.index = 0
        self.app = None

    def _text(self, app):
        return app.t(f"help.{self.index + 1}")

    def on_enter(self, app):
        self.app = app
        app.say(app.t("help.title"))
        app.say(self._text(app), interrupt=False)

    def on_resume(self, app):
        pass

    def _exit(self, app, message):
        app.play("menu_back")
        app.pop()
        app.say(app.t(message), interrupt=False)

    def on_key(self, app, key):
        name = key.name
        if name == "enter":
            if self.index >= SECTIONS - 1:
                self._exit(app, "help.end")
            else:
                self.index += 1
                app.play("help_next")
                app.say(self._text(app))
        elif name == "backspace":
            if self.index == 0:
                app.play("border")
            else:
                self.index -= 1
                app.play("help_next")
                app.say(self._text(app))
        elif name == "r":
            app.say(self._text(app))
        elif name == "escape":
            self._exit(app, "help.exit")
        else:
            return False
        return True

    def draw(self, app, surface):
        from . import visual
        buttons = [(app.t("btn.prev"), lambda: app.press("backspace"))]
        if self.index < SECTIONS - 1:
            buttons.append((app.t("btn.next"), lambda: app.press("enter")))
        buttons += [(app.t("btn.repeat"), lambda: app.press("r")),
                    (app.t("btn.close"), lambda: app.press("escape"))]
        visual.draw_text_page(app, surface, app.t("help.title"), self._text(app),
                              f"{self.index + 1} / {SECTIONS}", buttons=buttons)