"""Sistema de menús. La lógica no depende de pygame, así se prueba sin ventana ni audio."""
from dataclasses import dataclass


@dataclass
class Key:
    name: str              # up, down, left, right, enter, escape, space, home, end, f1..f12 o un carácter
    ctrl: bool = False
    shift: bool = False
    alt: bool = False
    char: str = ""         # carácter escrito, en minúscula, si lo hay
    text: str = ""         # carácter escrito tal cual (mayúsculas incluidas), para campos de texto


def _resolve(v):
    return v() if callable(v) else v


class Item:
    """Elemento de menú. 'label' y 'value' pueden ser texto o funciones (para traducir al vuelo)."""

    def __init__(self, label, action=None, value=None, adjust=None):
        self.label = label
        self.action = action        # action(app)
        self.value = value          # texto o función que devuelve el valor actual
        self.adjust = adjust        # adjust(app, delta) para opciones que cambian con izquierda/derecha

    def text(self):
        value = _resolve(self.value)
        label = _resolve(self.label)
        return f"{label}, {value}" if value not in (None, "") else label


class Screen:
    music = None                    # pista de música a mantener mientras esta pantalla está arriba

    def on_enter(self, app):
        pass

    def on_resume(self, app):
        pass

    def on_key(self, app, key):
        return False

    def update(self, app):
        pass

    def draw(self, app, surface):
        pass


class Menu(Screen):
    music = "menu"
    show_back = True                # botón "Atrás" para quien usa el mouse (los menús de sí o no no lo necesitan)

    def __init__(self, title, items):
        self.title = title
        self.items = items
        self.index = 0
        self.app = None

    def tr(self, key, **params):
        return self.app.t(key, **params) if self.app else key

    def title_text(self):
        return _resolve(self.title)

    def current(self):
        return self.items[self.index]

    def announce_open(self, app, interrupt=True):
        title = self.title_text()
        joiner = " " if title.rstrip()[-1:] in ".!?:" else ". "
        app.say(f"{title}{joiner}{self.current().text()}", interrupt)

    def on_enter(self, app):
        self.app = app
        self.announce_open(app)

    def on_resume(self, app):
        self.announce_open(app)

    def on_escape(self, app):
        app.play("menu_back")
        app.pop()

    def _go(self, app, new_index):
        new_index = max(0, min(len(self.items) - 1, new_index))
        if new_index == self.index:
            app.play("border")
            app.say(self.current().text())
            return
        self.index = new_index
        app.play("menu_move")
        app.say(self.current().text())

    def on_key(self, app, key):
        name = key.name
        if name == "up":
            self._go(app, self.index - 1)
        elif name == "down":
            self._go(app, self.index + 1)
        elif name == "home":
            self._go(app, 0)
        elif name == "end":
            self._go(app, len(self.items) - 1)
        elif name in ("enter", "space"):
            item = self.current()
            app.play("menu_select")
            if item.action:
                item.action(app)
        elif name in ("left", "right"):
            item = self.current()
            if item.adjust:
                # Si adjust devuelve False, ya dijo lo que tenía que decir (o lo dirá el servidor luego).
                if item.adjust(app, -1 if name == "left" else 1) is not False:
                    app.say(item.text())
        elif name == "escape":
            self.on_escape(app)
        else:
            return False
        return True

    # ---------- mouse: todo se traduce a las mismas teclas, así que el teclado no cambia ----------
    def click_item(self, app, i):
        if not 0 <= i < len(self.items):
            return
        if i != self.index:
            self.index = i
            app.play("menu_move")
        self.on_key(app, Key(name="enter"))

    def mouse_buttons(self, app):
        buttons = []
        if self.show_back:
            buttons.append((app.t("btn.back"), lambda: app.press("escape")))
        buttons.append((app.t("btn.help"), lambda: app.press("f1", ctrl=True)))
        return buttons

    def draw(self, app, surface):
        from . import visual
        visual.draw_menu(app, surface, self.title_text(), [i.text() for i in self.items], self.index,
                         on_click=lambda i: self.click_item(app, i), buttons=self.mouse_buttons(app))


def cycle(values, current, delta):
    """Siguiente valor de una lista circular."""
    i = values.index(current) if current in values else 0
    return values[(i + delta) % len(values)]
