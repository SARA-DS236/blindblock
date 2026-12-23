"""Pantalla para escribir un texto corto (por ejemplo, el nombre del jugador).
Dice cada carácter que se escribe o se borra, para que se pueda usar solo con el lector de pantalla."""
from .menu import Screen


class TextInput(Screen):
    music = "menu"

    def __init__(self, prompt_key, value="", max_len=16, on_done=None):
        self.prompt_key = prompt_key
        self.value = value
        self.max_len = max_len
        self.on_done = on_done
        self.app = None

    def _spoken_value(self, app):
        return self.value or app.t("input.empty")

    def on_enter(self, app):
        self.app = app
        app.say(app.t("input.prompt", prompt=app.t(self.prompt_key), value=self._spoken_value(app)))

    def on_resume(self, app):
        pass

    def _char_name(self, app, ch):
        return app.t("input.space") if ch == " " else ch

    def on_key(self, app, key):
        name = key.name
        if name == "enter":
            app.play("menu_select")
            app.pop(resume=False)
            if self.on_done:
                self.on_done(app, self.value.strip())
            app.top.on_resume(app)
        elif name == "escape":
            app.play("menu_back")
            app.pop()
        elif name == "backspace":
            if self.value:
                gone, self.value = self.value[-1], self.value[:-1]
                app.say(app.t("input.deleted", char=self._char_name(app, gone)))
            else:
                app.play("border")
        elif key.text and key.text.isprintable() and not key.ctrl and not key.alt:
            if len(self.value) >= self.max_len:
                app.play("border")
            else:
                self.value += key.text
                app.say(self._char_name(app, key.text))
        else:
            return False
        return True

    def draw(self, app, surface):
        from . import visual
        buttons = [(app.t("btn.accept"), lambda: app.press("enter")),
                   (app.t("btn.cancel"), lambda: app.press("escape"))]
        visual.draw_menu(app, surface, app.t(self.prompt_key), [self.value + "_"], 0, buttons=buttons)
