"""Pantalla de la partida offline: teclado, sonidos, pausa y fin de partida.
Toda la regla del juego vive en core.game; aquí solo se traducen teclas a jugadas y jugadas a sonidos."""
import time

from ..core.board import Board, DIRECTIONS
from ..core.config import DIFFICULTIES
from ..core.game import Game, Result, Status
from ..data.saves import SLOTS, SaveError
from ..engine.menu import Item, Menu, Screen
from ..engine.quickhelp import QuickHelp

SCAN_INTERVAL = 0.09         # segundos entre sonidos al escanear una fila o columna
MIN_LOADING = 1.0            # segundos de "cargando" si falta el sonido
ARROWS = ("left", "right", "up", "down")


def history_size(difficulty):
    return 5 if difficulty == "beginner" else 8


def format_duration(app, seconds):
    """Texto hablado de una duración, con plurales: '1 minuto y 5 segundos'."""
    minutes, secs = divmod(int(seconds), 60)

    def part(unit, n):
        return app.t(f"time.{unit}.{'one' if n == 1 else 'other'}", n=n)
    if minutes and secs:
        return app.t("time.and", a=part("minutes", minutes), b=part("seconds", secs))
    if minutes:
        return part("minutes", minutes)
    return part("seconds", secs)


class GameScreen(Screen):
    music = None             # la partida maneja su propia música (juego y pausa)
    mouse_wheel = False      # la rueda no mueve el cursor del tablero: solo se juega con teclado o con clics
    has_pause_and_save = True
    leave_label = "btn.leave"

    def __init__(self, difficulty, game=None, now=time.monotonic, cursor=None, loaded=False):
        self.difficulty = difficulty
        self.game = game
        self.now = now
        self.loaded = loaded                  # partida cargada de una ranura
        self.start_cursor = cursor            # dónde aparece el cursor (None: sobre el hueco)
        self.state = "loading" if game is None else "playing"
        self.cursor = (1, 1)
        self.shift_mode = False
        self.scan_queue = []
        self.next_scan = 0.0
        self.loading_end = 0.0
        self.pause_music_at = None
        self.app = None

    # ---------- ciclo de vida ----------
    def on_enter(self, app):
        self.app = app
        app.audio.stop_music()
        app.current_music = None
        if self.game is None:
            app.audio.stop_effects()
            app.play("loading")
            app.say(app.t("game.loading"))
            self.loading_end = self.now() + max(app.audio.duration("loading"), MIN_LOADING)
        else:
            self._begin_play(app)

    def on_resume(self, app):
        if self.state == "playing":
            self.game.resume()                # el reloj estuvo parado mientras había un menú encima
        app.say(app.t("game.back"))

    def can_save(self, app):
        """Una posición que ya se cargó de un guardado no se puede volver a guardar sin jugar antes."""
        if app.saves.state_used(self.game):
            app.play("invalid")
            app.say(app.t("game.save_blocked"))
            return False
        return True

    def _open_overlay(self, app, screen):
        """Abre un menú sobre la partida y detiene el reloj mientras tanto."""
        if self.state == "playing":
            self.game.pause()
        self.scan_queue.clear()
        app.push(screen)

    def _begin_play(self, app):
        if self.game is None:
            history = app.hole_history.setdefault(self.difficulty, [])
            board, seed = Board.generate(DIFFICULTIES[self.difficulty], avoid=history)
            self.game = Game(self.difficulty, seed=seed, board=board)
            history.append(board.hole())
            del history[:-history_size(self.difficulty)]
            app.save_history()
        self.state = "playing"
        # El jugador aparece sobre el hueco, salvo en una partida cargada (donde estaba al guardar).
        self.cursor = self.start_cursor or self.game.board.hole() or (1, 1)
        app.ensure_music("game")
        if self.loaded:
            app.say(app.t("game.loaded", pieces=self.game.pieces, score=self.game.score,
                          x=self.cursor[0], y=self.cursor[1]))
            app.say(app.t("game.loaded_hint"), interrupt=False)
        else:
            app.say(app.t("game.start", size=self.game.board.size, pieces=self.game.pieces,
                          x=self.cursor[0], y=self.cursor[1]))

    def open_help(self, app):
        if self.state in ("playing", "paused") and self.game is not None:
            self._open_overlay(app, QuickHelp())

    def _cheat_found(self, app):
        """Herramienta de trampas detectada o puntaje manipulado: se avisa y se cierra el juego."""
        if self.state == "cheat":
            return
        self.state = "cheat"
        app.audio.stop_music()
        app.audio.stop_effects()
        app.play("invalid")
        app.say(app.t("cheat.detected"))
        app.shutdown_in(5.0)

    def update(self, app):
        t = self.now()
        if self.state in ("playing", "paused") and self.game is not None:
            guard = getattr(app, "anticheat", None)
            if self.game.tampered or (guard and guard.poll()):
                self._cheat_found(app)
                return
        if self.state == "loading" and t >= self.loading_end:
            self._begin_play(app)
        if self.scan_queue and t >= self.next_scan:
            app.play(self.scan_queue.pop(0))
            self.next_scan = t + SCAN_INTERVAL
        if self.pause_music_at is not None and t >= self.pause_music_at:
            self.pause_music_at = None
            if self.state == "paused":
                app.audio.play_music("pause")

    # ---------- teclado ----------
    def on_key(self, app, key):
        name = key.name
        if self.state == "loading":
            if name == "escape":
                app.audio.stop_effects()
                app.play("menu_back")
                app.pop()
            return True
        if self.state in ("ended", "cheat"):
            return True
        if self.shift_mode:
            self._key_in_shift_prompt(app, name)
            return True
        if self.state == "paused":
            if name == "p":
                self._resume(app)
            elif name == "escape":
                self._open_overlay(app, self._leave_menu())
            else:
                self._info_key(app, key)
            return True
        if name in ARROWS:
            self.scan_queue.clear()
            self._move(app, name, key.ctrl)
        elif name == "space":
            self.scan_queue.clear()
            self._space(app)
        elif name == "enter":
            self._enter(app)
        elif name == "escape":
            if self.game.selected:
                self._deselect(app)
            else:
                self._open_overlay(app, self._leave_menu())
        elif name == "p":
            self._pause(app)
        else:
            return self._info_key(app, key)
        return True

    def _info_key(self, app, key):
        g, name = self.game, key.name
        if name == "o":
            app.say(app.t("game.coords", x=self.cursor[0], y=self.cursor[1]))
        elif name == "t":
            app.say(format_duration(app, g.elapsed()))
        elif name == "s":
            app.say(app.t("game.score", score=g.score))
        elif name == "b":
            app.say(app.t("game.progress", percent=g.percent_cleared(), pieces=g.pieces))
        elif name == "h":
            best = app.records.best(self.difficulty)
            app.say(app.t("game.record", score=best["score"], name=best["name"]) if best
                    else app.t("game.no_record"))
        elif name == "v":
            app.settings["announce_coordinates"] = not app.settings["announce_coordinates"]
            app.say(app.t("game.coords_on" if app.settings["announce_coordinates"] else "game.coords_off"))
        elif name == "x":
            if g.selected:
                app.say(app.t("game.selected", x=g.selected[0], y=g.selected[1]))
            else:
                app.say(app.t("game.none_selected"))
        elif name == "g":
            if g.selected:
                self.cursor = g.selected
                app.play("selected_step")
                app.say(app.t("game.goto_selected", x=g.selected[0], y=g.selected[1]))
            else:
                app.say(app.t("game.none_selected"))
        elif name == "c":
            self._scan(app, "column")
        elif name == "r":
            self._scan(app, "row")
        elif name == "f5":
            if self.can_save(app):
                self._open_overlay(app, SaveSlotMenu(self, leave=False))
        else:
            return False
        return True

    # ---------- movimiento del cursor ----------
    def _cell_event(self, x, y):
        g = self.game
        if g.selected == (x, y):
            return "selected_step"
        return "tile" if g.board.has_piece(x, y) else "empty"

    def _announce_position(self, app, interrupt=True):
        if app.settings["announce_coordinates"]:
            app.say(app.t("game.coords", x=self.cursor[0], y=self.cursor[1]), interrupt)

    def _move(self, app, name, ctrl):
        dx, dy = DIRECTIONS[name]
        x, y = self.cursor
        n = self.game.board.size
        if ctrl:
            nx = 1 if dx < 0 else n if dx > 0 else x
            ny = 1 if dy < 0 else n if dy > 0 else y
        else:
            nx, ny = x + dx, y + dy
        if (nx, ny) == (x, y) or not self.game.board.in_bounds(nx, ny):
            app.play("border")
            return
        self.cursor = (nx, ny)
        app.play(self._cell_event(nx, ny))
        self._announce_position(app)

    def _scan(self, app, kind):
        """Reproduce en secuencia el sonido de cada casilla de la fila o columna del cursor."""
        g, (x, y) = self.game, self.cursor
        n = g.board.size
        cells = [(i, y) for i in range(1, n + 1)] if kind == "row" else [(x, j) for j in range(1, n + 1)]
        self.scan_queue = [self._cell_event(cx, cy) for cx, cy in cells]
        self.next_scan = 0.0
        if app.settings["announce_coordinates"]:
            count = len(g.board.scan_row(y) if kind == "row" else g.board.scan_column(x))
            app.say(app.t("game.row_summary" if kind == "row" else "game.column_summary",
                          x=x, y=y, n=count))

    # ---------- jugadas ----------
    def _on_jump(self, app, src, dst):
        """Gancho: se llama tras un salto válido (el modo en línea lo envía al servidor)."""

    def _on_shift(self, app, src, direction):
        """Gancho: se llama tras un desplazamiento válido."""

    def _leave_menu(self):
        return LeaveGameMenu(self)

    def _space(self, app):
        x, y = self.cursor
        src = self.game.selected
        result = self.game.press_space(x, y)
        kind = result.kind
        if kind in (Result.SELECTED, Result.RESELECTED):
            app.play("select")
        elif kind == Result.DESELECTED:
            app.play("deselect")
        elif kind == Result.CLEARED:
            app.play("clear")
            self._announce_lines(app, result)
            self._on_jump(app, src, (x, y))
        elif kind == Result.INVALID:
            app.play("invalid")
            if result.return_to:
                self.cursor = result.return_to
                self._announce_position(app)
        self._check_end(app)

    def _announce_lines(self, app, result):
        """Dice qué fila o columna se vació y cuántos puntos dio, sin interrumpir lo anterior."""
        for kind, index in result.lines:
            app.say(app.t("game.line_" + kind, n=index, points=self.game.line_bonus), interrupt=False)

    def _deselect(self, app):
        result = self.game.deselect()
        if result.kind == Result.DESELECTED:
            app.play("deselect")

    def _enter(self, app):
        g = self.game
        x, y = self.cursor
        if not g.board.has_piece(x, y) or not any(
                g.board.is_empty(x + dx, y + dy) for dx, dy in DIRECTIONS.values()):
            app.play("invalid")
            return
        if g.score < g.shift_cost:
            app.play("invalid")
            app.say(app.t("game.shift_no_points", cost=g.shift_cost))
            return
        self.shift_mode = True
        app.play("shift_warn")
        app.say(app.t("game.shift_prompt"))

    def _key_in_shift_prompt(self, app, name):
        if name == "escape":
            self.shift_mode = False
            app.play("shift_cancel")
        elif name in ARROWS:
            self.shift_mode = False
            x, y = self.cursor
            result = self.game.shift(x, y, name)
            if result.kind == Result.SHIFTED:
                dx, dy = DIRECTIONS[name]
                self.cursor = (x + dx, y + dy)
                app.play("shift")
                app.say(app.t("game.dir." + name))          # dice hacia dónde se movió la pieza
                self._on_shift(app, (x, y), name)
                self._announce_lines(app, result)
                self._announce_position(app, interrupt=False)
            else:
                app.play("invalid")
                if result.kind == Result.NO_POINTS:
                    app.say(app.t("game.shift_no_points", cost=self.game.shift_cost))
            self._check_end(app)

    # ---------- pausa ----------
    def _pause(self, app):
        self.game.pause()
        self.state = "paused"
        self.scan_queue.clear()
        app.audio.stop_effects()
        app.play("pause")
        app.audio.pause_music("game")
        self.pause_music_at = self.now() + app.audio.duration("pause")
        app.say(app.t("game.paused"), interrupt=False)

    def _resume(self, app):
        self.game.resume()
        self.state = "playing"
        self.pause_music_at = None
        app.audio.stop_music("pause")
        app.audio.stop_effects()
        app.play("resume")
        app.audio.resume_music("game")
        app.say(app.t("game.resumed"), interrupt=False)

    # ---------- fin de partida ----------
    def _check_end(self, app):
        g = self.game
        if g.status == Status.PLAYING:
            return
        self.state = "ended"
        self.scan_queue.clear()
        app.audio.stop_music()
        app.current_music = None
        app.audio.stop_effects()
        won = g.status == Status.WON
        app.play("win" if won else "no_moves")
        duration = format_duration(app, g.final_time)
        if won:
            text = app.t("game.win", score=g.final_score, time=duration)
            name = app.settings["player_name"] or app.t("player.default")
            rank = None if g.tampered else app.records.add(self.difficulty, name, g.final_score, g.final_time)
            if rank == 1:
                text += " " + app.t("game.best_record")
            elif rank:
                text += " " + app.t("game.rank", rank=rank)
        else:
            text = app.t("game.dead", score=g.final_score, pieces=g.pieces, time=duration)
        app.push(EndMenu(self.difficulty, text))

    # ---------- mouse: cada clic hace lo mismo que su tecla; el teclado queda como siempre ----------
    def can_click_cells(self):
        return self.state == "playing"

    def click_cell(self, app, x, y):
        """Clic en una casilla. Con la jugada en curso de desplazar, una casilla vecina elige la dirección.
        Si no, el cursor va a la casilla y, si hay una pieza o ya había una seleccionada, se pulsa Espacio:
        así un clic selecciona una pieza y otro clic sobre un hueco a dos casillas salta."""
        if not self.can_click_cells():
            return
        if self.shift_mode:
            cx, cy = self.cursor
            for name in ARROWS:
                if (x - cx, y - cy) == DIRECTIONS[name]:
                    self._key_in_shift_prompt(app, name)
            return
        self.scan_queue.clear()
        if (x, y) != self.cursor:
            self.cursor = (x, y)
            app.play(self._cell_event(x, y))
            self._announce_position(app)
        if self.game.board.has_piece(x, y) or self.game.selected:
            self._space(app)

    def on_right_click(self, app):
        """Clic derecho: quita la selección, o cancela el desplazamiento si estaba a medias."""
        if not self.can_click_cells():
            return False
        if self.shift_mode:
            self._key_in_shift_prompt(app, "escape")
            return True
        if self.game.selected:
            self._deselect(app)
            return True
        return False

    def _shift_button(self, app):
        self._enter(app)
        if self.shift_mode:
            app.say(app.t("game.shift_prompt_mouse"), interrupt=False)

    def _leave_button(self, app):
        self._open_overlay(app, self._leave_menu())

    def mouse_buttons(self, app):
        t = app.t
        if self.state == "loading":
            return [(t("btn.cancel"), lambda: app.press("escape"))]
        if self.state not in ("playing", "paused") or self.game is None:
            return []
        if self.shift_mode:
            return [(t("btn.shift_" + name), lambda name=name: app.press(name)) for name in ARROWS] + \
                   [(t("btn.cancel"), lambda: app.press("escape"))]
        buttons = []
        if self.state == "paused":
            buttons.append((t("btn.resume"), lambda: app.press("p")))
        else:
            buttons.append((t("btn.shift"), lambda: self._shift_button(app)))
            if self.game.selected:
                buttons.append((t("btn.deselect"), lambda: self._deselect(app)))
            if self.has_pause_and_save:
                buttons.append((t("btn.pause"), lambda: app.press("p")))
            buttons.append((t("btn.scan_column"), lambda: app.press("c")))
            buttons.append((t("btn.scan_row"), lambda: app.press("r")))
            if self.has_pause_and_save:
                buttons.append((t("btn.save"), lambda: app.press("f5")))
        buttons.append((t(self.leave_label), lambda: self._leave_button(app)))
        buttons.append((t("btn.help"), lambda: app.press("f1", ctrl=True)))
        return buttons

    def draw(self, app, surface):
        from ..engine import visual
        visual.draw_game(app, surface, self)


def silence_result_sound(menu, app):
    """El sonido de victoria o derrota suena una sola vez y puede durar medio minuto. En cuanto la persona
    toca una tecla del menú de resultado, se corta, para que no tape los menús ni parezca un bucle."""
    if not getattr(menu, "_result_silenced", False):
        menu._result_silenced = True
        app.audio.stop_effects()


class EndMenu(Menu):
    """Resultado de la partida con las opciones de volver a jugar o ir al menú."""
    show_back = False
    music = None

    def __init__(self, difficulty, text):
        super().__init__(text, [])
        self.difficulty = difficulty
        self.items = [Item(lambda: self.tr("game.again"), self._again),
                      Item(lambda: self.tr("game.to_menu"), self._to_menu)]

    def on_key(self, app, key):
        silence_result_sound(self, app)
        return super().on_key(app, key)

    def _again(self, app):
        app.audio.stop_effects()
        app.pop(resume=False)           # este menú
        app.pop(resume=False)           # la partida terminada
        app.push(GameScreen(self.difficulty))

    @staticmethod
    def _to_menu(app):
        app.audio.stop_effects()
        app.pop_to_root()

    def on_escape(self, app):
        self._to_menu(app)


def slot_text(app, n):
    """Descripción hablada de una ranura de guardado."""
    s = app.saves.summary(n)
    if s["status"] != "ok":
        return app.t("slot." + s["status"], n=n)
    return app.t("slot.ok", n=n, difficulty=app.t("difficulty." + s["difficulty"]),
                 time=format_duration(app, s["elapsed"]), pieces=s["pieces"], score=s["score"])


class LeaveGameMenu(Menu):
    """Escape en la partida: guardar y salir, salir sin guardar o seguir jugando."""
    show_back = False
    music = None

    def __init__(self, screen):
        super().__init__(lambda: self.tr("menu.leave.title"), [])
        self.screen = screen
        self.items = [Item(lambda: self.tr("leave.save"), self._save),
                      Item(lambda: self.tr("leave.discard"), self._discard),
                      Item(lambda: self.tr("leave.keep"), lambda app: app.pop())]
        self.index = 2                                  # por seguridad, "seguir jugando" queda preseleccionado

    def _save(self, app):
        if self.screen.can_save(app):
            app.replace(SaveSlotMenu(self.screen, leave=True))

    @staticmethod
    def _discard(app):
        app.audio.stop_effects()
        app.pop(resume=False)                           # este menú
        app.pop()                                       # la partida: se vuelve al menú de abajo

    def on_key(self, app, key):
        if key.char in ("y", "s"):                      # y = yes, s = sí (y "save")
            self._save(app)
            return True
        if key.char == "n":
            self._discard(app)
            return True
        return super().on_key(app, key)


class SaveSlotMenu(Menu):
    """Elegir una de las 5 ranuras (con Enter o pulsando 1 a 5) para guardar la partida."""
    music = None

    def __init__(self, screen, leave):
        super().__init__(lambda: self.tr("menu.save.title"), [])
        self.screen = screen
        self.leave = leave
        self.items = [Item(self._label(n), self._save_in(n)) for n in range(1, SLOTS + 1)]

    def _label(self, n):
        return lambda: slot_text(self.app, n) if self.app else str(n)

    def _save_in(self, n):
        def action(app):
            try:
                replaced = app.saves.save(n, self.screen.game, self.screen.cursor)
            except SaveError:
                app.play("invalid")
                app.say(app.t("game.save_blocked"))
                return
            except OSError:
                app.play("invalid")
                app.say(app.t("game.save_failed"))
                return
            app.audio.stop_effects()
            app.play("save_ok")
            app.say(app.t("game.saved", n=n))
            if replaced:
                app.say(app.t("game.save_replaced", slots=", ".join(map(str, replaced))), interrupt=False)
            if self.leave:
                app.pop(resume=False)                   # este menú
                app.pop()                               # la partida
            else:
                app.pop()                               # vuelve a la partida
        return action

    def on_key(self, app, key):
        if key.char in tuple("12345"):
            self.index = int(key.char) - 1
            self.items[self.index].action(app)
            return True
        return super().on_key(app, key)