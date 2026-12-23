"""Pantallas del modo en línea: menú, asistente del cortafuegos, sala, carrera y resultado."""
import threading
import time

from ..core.board import Board
from ..core.config import DIFFICULTY_ORDER
from ..core.game import Clock, Game
from ..engine.menu import Item, Menu, cycle
from ..engine.quickhelp import QuickHelp
from ..engine.textinput import TextInput
from ..net import addresses, firewall, protocol
from ..net.client import GameClient, parse_address
from ..net.server import GameServer
from .play import GameScreen, format_duration, silence_result_sound


# Dónde se abre la sala del anfitrión. Las pruebas lo cambian a localhost para no abrir el puerto a la red.
HOST_BIND = "0.0.0.0"
HOST_PORT = protocol.DEFAULT_PORT


# ---------- sesión ----------
class OnlineSession:
    """Une el cliente de red, el servidor (si somos el anfitrión) y lo que sabemos de la sala."""

    def __init__(self, client, server=None, address="", endpoint=None, name=""):
        self.client = client
        self.server = server
        self.address = address
        self.endpoint = endpoint          # (anfitrión, puerto) para poder reconectarse
        self.name = name
        self.token = None                 # secreto de reconexión que da el servidor
        self.my_id = None
        self.room = None
        self.backlog = []
        self.rival_last = None            # último mensaje "rival" recibido

    @property
    def is_host(self):
        return self.server is not None

    def poll(self):
        messages, self.backlog = self.backlog + self.client.poll(), []
        for m in messages:
            if m["t"] == "welcome":
                self.my_id = m["id"]
            elif m["t"] == "session":
                self.token = m["token"]
            elif m["t"] == "resumed":
                self.my_id = m["id"]
            elif m["t"] == "room":
                self.room = m
            elif m["t"] == "rival":
                self.rival_last = m
        return messages

    def requeue(self, messages):
        self.backlog = list(messages) + self.backlog

    def send(self, message):
        return self.client.send(message)

    def players(self):
        return (self.room or {}).get("players", [])

    def me(self):
        return next((p for p in self.players() if p["id"] == self.my_id), None)

    def rival(self):
        return next((p for p in self.players() if p["id"] != self.my_id), None)

    def close(self):
        self.client.close()
        if self.server:
            self.server.stop()


def player_name(app):
    return app.settings["player_name"] or app.t("player.default")


def difficulty_name(app, difficulty):
    return app.t("difficulty." + difficulty)


# ---------- menú ----------
class OnlineMenu(Menu):
    def __init__(self):
        super().__init__(lambda: self.tr("online.title"), [])
        self.items = [
            Item(lambda: self.tr("online.host"), lambda app: app.push(HostSizeMenu())),
            Item(lambda: self.tr("online.join"), self._join),
            Item(lambda: self.tr("online.firewall"), lambda app: app.push(FirewallWizard(mode="manage"))),
            Item(lambda: self.tr("common.back"), lambda app: self.on_escape(app)),
        ]

    @staticmethod
    def _join(app):
        def done(app, text):
            join_room(app, text)
        app.push(TextInput("online.address_prompt", app.settings["last_address"], max_len=60, on_done=done))


class HostSizeMenu(Menu):
    def __init__(self):
        super().__init__(lambda: self.tr("online.size_title"), [])
        self.items = [Item(lambda d=d: self.tr("difficulty." + d), self._pick(d)) for d in DIFFICULTY_ORDER]
        self.items.append(Item(lambda: self.tr("common.back"), lambda app: self.on_escape(app)))

    @staticmethod
    def _pick(difficulty):
        return lambda app: start_hosting(app, difficulty)


def start_hosting(app, difficulty):
    """Pide el permiso del cortafuegos la primera vez (con el asistente) y luego abre la sala."""
    if (firewall.available() and not app.settings["firewall_asked"] and not firewall.rule_exists()):
        app.push(FirewallWizard(mode="first", on_done=lambda app: begin_host(app, difficulty)))
    else:
        begin_host(app, difficulty)


def begin_host(app, difficulty):
    avoid = list(app.hole_history.get(difficulty, []))
    server = GameServer(difficulty, port=HOST_PORT, bind=HOST_BIND, avoid=avoid)
    try:
        server.start()
    except OSError:
        app.play("invalid")
        app.say(app.t("online.err.port_busy", port=HOST_PORT))
        return
    client = GameClient()
    client.start("127.0.0.1", server.port, player_name(app))
    session = OnlineSession(client, server, address=f"127.0.0.1:{server.port}",
                            endpoint=("127.0.0.1", server.port), name=player_name(app))
    app.replace(LobbyScreen(session))


def join_room(app, text):
    try:
        host, port = parse_address(text)
    except ValueError:
        app.play("invalid")
        app.say(app.t("online.err.bad_address"))
        return
    app.settings["last_address"] = text.strip()
    app.settings.save()
    client = GameClient()
    client.start(host, port, player_name(app))
    session = OnlineSession(client, address=f"{host}:{port}", endpoint=(host, port), name=player_name(app))
    app.push(LobbyScreen(session))


# ---------- asistente del cortafuegos ----------
class FirewallWizard(Menu):
    """Explica para qué sirve la regla y, solo si la persona acepta, la crea en segundo plano."""

    def __init__(self, mode="first", on_done=None, adder=firewall.add_rule, remover=firewall.remove_rule):
        super().__init__(lambda: self.tr("fw.title_" + mode, port=protocol.DEFAULT_PORT), [])
        self.mode, self.on_done = mode, on_done
        self.adder, self.remover = adder, remover
        self.worker = None
        self.outcome = None
        self.items = [Item(lambda: self.tr("fw.allow_private"), lambda app: self._add(app, "private")),
                      Item(lambda: self.tr("fw.allow_all"), lambda app: self._add(app, "all"))]
        if mode == "first":
            self.items += [Item(lambda: self.tr("fw.not_now"), lambda app: self._finish(app, None)),
                           Item(lambda: self.tr("fw.never"), lambda app: self._finish(app, "never"))]
        else:
            self.items += [Item(lambda: self.tr("fw.remove"), self._remove),
                           Item(lambda: self.tr("common.back"), lambda app: self.on_escape(app))]

    # --- acciones ---
    def _background(self, app, job, ok_key, fail_key):
        if self.worker:
            return
        app.say(app.t("fw.working"))

        def run():
            self.outcome = ok_key if job() else fail_key

        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()

    def _add(self, app, profile):
        self._background(app, lambda: self.adder(firewall.current_program(), protocol.DEFAULT_PORT, profile),
                         "fw.done", "fw.failed")

    def _remove(self, app):
        self._background(app, self.remover, "fw.removed", "fw.failed")

    def _finish(self, app, how):
        if how in ("never", "done"):
            app.settings["firewall_asked"] = True
            app.settings.save()
        app.pop(resume=False)
        if self.on_done:
            self.on_done(app)
        else:
            app.top.on_resume(app)

    def update(self, app):
        if self.worker and not self.worker.is_alive() and self.outcome:
            outcome, self.outcome, self.worker = self.outcome, None, None
            app.play("save_ok" if outcome != "fw.failed" else "invalid")
            app.say(app.t(outcome))
            if self.mode == "first":
                self._finish(app, "done" if outcome == "fw.done" else None)

    def on_escape(self, app):
        if self.worker:
            return
        app.play("menu_back")
        if self.mode == "first":
            self._finish(app, None)
        else:
            app.pop()


# ---------- sala ----------
class LobbyScreen(Menu):
    def __init__(self, session):
        super().__init__(lambda: self.tr("online.lobby"), [])
        self.session = session
        self.known = {}
        self.countdown = None
        self.items = [
            Item(lambda: self.tr("online.ready"), self._toggle_ready, self._ready_value, self._toggle_ready_adjust),
            Item(lambda: self.tr("online.size"), self._size_action, self._size_value, self._size_adjust),
            Item(lambda: self.tr("online.who"), self._say_players, self._players_value),
            Item(lambda: self.tr("online.address"), self._say_address, self._address_value),
            Item(lambda: self.tr("online.leave"), lambda app: self.on_escape(app)),
        ]

    # --- textos ---
    def _ready_value(self):
        me = self.session.me()
        return self.tr("common.on" if me and me["ready"] else "common.off")

    def _size_value(self):
        return difficulty_name(self.app, (self.session.room or {}).get("difficulty", "beginner"))

    def _players_value(self):
        parts = []
        for p in self.session.players():
            tag = self.tr("online.you") if p["id"] == self.session.my_id else ""
            host = self.tr("online.host_tag") if p["host"] else ""
            parts.append(" ".join(x for x in (p["name"], tag, host) if x))
        return ", ".join(parts) or self.tr("online.connecting")

    def _address_value(self):
        if not self.session.is_host:
            return self.session.address
        found = addresses.local_addresses()
        if not found:
            return "127.0.0.1"
        return ", ".join(f"{self.tr('online.net.' + kind)} {ip}" for kind, ip in found)

    # --- acciones ---
    def _toggle_ready(self, app):
        if self.countdown:
            return
        if len(self.session.players()) < 2:
            app.play("invalid")
            app.say(app.t("online.wait_rival"))
            return
        me = self.session.me()
        self.session.send({"t": "ready", "ready": not (me and me["ready"])})

    def _toggle_ready_adjust(self, app, delta):
        self._toggle_ready(app)
        return False                                 # el cambio se anuncia cuando el servidor lo confirma

    def _size_action(self, app):
        app.say(self.current().text())

    def _size_adjust(self, app, delta):
        if not self.session.is_host:
            app.play("invalid")
            app.say(app.t("online.only_host_size"))
            return False
        current = (self.session.room or {}).get("difficulty", "beginner")
        self.session.send({"t": "setdiff", "difficulty": cycle(list(DIFFICULTY_ORDER), current, delta)})
        return False                                 # el servidor confirma el cambio y se anuncia entonces

    def _say_players(self, app):
        app.say(self.current().text())

    def _say_address(self, app):
        app.say(self.current().text())

    def on_key(self, app, key):
        if key.name in ("left", "right") and self.index == 0:
            self._toggle_ready(app)                  # Enter, izquierda y derecha alternan "listo"
            return True
        return super().on_key(app, key)

    # --- ciclo de vida ---
    def on_enter(self, app):
        self.app = app
        app.say(app.t("online.connecting"), interrupt=False)

    def on_resume(self, app):
        self.countdown = None
        self.announce_open(app)

    def on_escape(self, app):
        app.play("menu_back")
        self.session.send({"t": "leave"})
        self.session.close()
        app.pop()

    def update(self, app):
        messages = self.session.poll()
        for i, m in enumerate(messages):
            kind = m["t"]
            if kind == "welcome":
                self.session.send({"t": "join", "room": ""})
            elif kind == "room":
                self._room_changed(app)
            elif kind == "countdown":
                self._countdown(app, m["n"])
            elif kind == "go":
                self.session.requeue(messages[i + 1:])
                self._start_race(app, m)
                return
            elif kind == "error":
                app.play("invalid")
                app.say(self._error_text(app, m))
            elif kind == "closed":
                self._closed(app, m["reason"])
                return

    def _error_text(self, app, m):
        key = "online.err." + m["code"]
        text = app.t(key)
        return text if text != key else app.t("online.err.generic", code=m["code"])

    def _room_changed(self, app):
        players = {p["id"]: p for p in self.session.players()}
        first = not self.known
        for pid, p in players.items():
            old = self.known.get(pid)
            if pid == self.session.my_id:
                old_me = self.known.get(pid)
                if old_me is not None and p["ready"] != old_me["ready"]:
                    app.say(app.t("online.you_ready" if p["ready"] else "online.you_not_ready"))
                continue
            if old is None and not first:
                app.play("join_lobby")
                app.say(app.t("online.joined", name=p["name"]))
            elif old is not None and p["ready"] and not old["ready"]:
                app.play("player_ready")
                app.say(app.t("online.rival_ready", name=p["name"]))
            elif old is not None and not p["ready"] and old["ready"]:
                app.say(app.t("online.rival_not_ready", name=p["name"]))
        for pid, old in self.known.items():
            if pid not in players and pid != self.session.my_id:
                app.play("leave_lobby")
                app.say(app.t("online.left", name=old["name"]))
        previous_size = getattr(self, "_size", None)
        size = (self.session.room or {}).get("difficulty")
        if previous_size and size != previous_size:
            app.say(app.t("online.size_changed", size=difficulty_name(app, size)))
        self._size = size
        if first:
            app.say(f"{self.title_text()}. {self.current().text()}")
            if self.session.is_host:
                app.say(self.items[3].text(), interrupt=False)
                found = addresses.security_software()
                if found:                                # un antivirus de otra marca puede bloquear a quien se une
                    app.say(app.t("online.security_host", name=", ".join(found)), interrupt=False)
        self.known = players

    def _countdown(self, app, n):
        if n > 0:
            self.countdown = n
            app.play("countdown")
            app.say(str(n))
        else:
            self.countdown = None
            app.say(app.t("online.countdown_cancelled"))

    def _start_race(self, app, go):
        app.play("countdown_go")
        app.say(app.t("online.go"))
        app.push(OnlineGameScreen(self.session, go))

    def _closed(self, app, reason):
        self.session.close()
        app.play("invalid")
        key = "online.closed." + reason
        text = app.t(key, address=self.session.address)
        text = text if text != key else app.t("online.closed.lost")
        if reason == "connect_failed":
            found = addresses.security_software()
            if found:
                text += " " + app.t("online.security_join", name=", ".join(found))
        app.pop(message=text)


# ---------- carrera ----------
class SurrenderMenu(Menu):
    show_back = False
    music = None

    def __init__(self, screen):
        super().__init__(lambda: self.tr("online.surrender_title"), [])
        self.screen = screen
        self.items = [Item(lambda: self.tr("common.yes"), self._surrender),
                      Item(lambda: self.tr("common.no"), lambda app: app.pop())]
        self.index = 1                                   # por seguridad, "No" queda preseleccionado

    def _surrender(self, app):
        self.screen.session.send({"t": "surrender"})
        app.pop()

    def on_key(self, app, key):
        if key.char in ("y", "s"):
            self._surrender(app)
            return True
        if key.char == "n":
            self.on_escape(app)
            return True
        return super().on_key(app, key)


RECONNECT_WINDOW = 55.0        # segundos que se intenta volver (el servidor espera 60)
RECONNECT_RETRY = 2.0          # segundos entre intentos


class OnlineGameScreen(GameScreen):
    """La partida en línea: el juego local da respuesta inmediata y el servidor decide.
    Sin pausa, sin guardar y sin récords. Escape abre la rendición."""

    has_pause_and_save = False
    leave_label = "btn.surrender"

    def __init__(self, session, go, now=time.monotonic):
        game = Game(go["difficulty"], seed=go["seed"], board=Board.from_rows(go["rows"]), clock=Clock())
        super().__init__(go["difficulty"], game=game, now=now)
        self.session = session
        self.outcome_at = None
        self.outcome_event = None
        self.result_text = None
        self.reconnect = None             # mientras se intenta volver: {"deadline", "next", "client"}

    # --- ajustes respecto a la partida local ---
    def _leave_menu(self):
        return SurrenderMenu(self)

    def _open_overlay(self, app, screen):
        app.push(screen)                              # el reloj no se detiene en línea

    def can_click_cells(self):
        return super().can_click_cells() and self.reconnect is None

    def mouse_buttons(self, app):
        if self.reconnect is not None:
            return [(app.t("btn.stop_reconnect"), lambda: app.press("escape"))]
        return super().mouse_buttons(app)

    def _on_jump(self, app, src, dst):
        self.session.send(protocol.move_jump(src[0], src[1], dst[0], dst[1]))

    def _on_shift(self, app, src, direction):
        self.session.send(protocol.move_shift(src[0], src[1], direction))

    def _check_end(self, app):
        if self.game.status.value != "playing" and self.state == "playing":
            self.state = "waiting"                    # la victoria o derrota la confirma el servidor

    def _cheat_found(self, app):
        self.session.send({"t": "leave"})
        super()._cheat_found(app)

    def on_key(self, app, key):
        if self.reconnect is not None:
            if key.name == "escape":
                self._give_up(app, "online.reconnect_cancelled")
            else:
                app.say(app.t("online.reconnecting"))
            return True
        if key.name in ("p", "f5") and self.state in ("playing", "waiting"):
            app.play("invalid")
            app.say(app.t("online.no_pause"))
            return True
        if key.name == "h" and self.state in ("playing", "waiting"):
            rival = self.session.rival_last
            app.say(app.t("online.rival_status", pieces=rival["pieces"], percent=rival["percent_remaining"])
                    if rival else app.t("online.rival_status_none"))
            return True
        return super().on_key(app, key)

    # --- mensajes del servidor ---
    def update(self, app):
        super().update(app)
        if self.outcome_at is not None and self.now() >= self.outcome_at:
            app.play(self.outcome_event)
            self.outcome_at = None
            app.push(OnlineResultMenu(self.session, self.result_text))
        if self.state in ("ended", "cheat"):
            return
        if self.reconnect is not None:
            self._reconnect_update(app)
            return
        for m in self.session.poll():
            self._handle(app, m)
            if self.reconnect is not None:
                break

    # --- reconexión ---
    def _start_reconnect(self, app):
        self.scan_queue.clear()
        self.session.client.close()
        self.reconnect = {"deadline": self.now() + RECONNECT_WINDOW, "next": self.now(), "client": None}
        app.play("invalid")
        app.say(app.t("online.reconnecting"))

    def _reconnect_update(self, app):
        r, t = self.reconnect, self.now()
        if t >= r["deadline"]:
            self._give_up(app, "online.reconnect_failed")
            return
        client = r["client"]
        if client is None:
            if t >= r["next"]:
                client = r["client"] = GameClient()
                host, port = self.session.endpoint
                client.start(host, port, self.session.name, token=self.session.token)
            return
        messages = client.poll()
        for i, m in enumerate(messages):
            if m["t"] == "resumed":
                self.session.client = client
                self.session.my_id = m["id"]
                self.session.requeue(messages[i + 1:])        # la sala, el estado y quizá el fin de la partida
                self.reconnect = None
                app.play("join_lobby")
                app.say(app.t("online.reconnected"))
                return
            if m["t"] == "error" and m.get("code") == "resume_failed":
                client.close()
                self._give_up(app, "online.reconnect_failed")
                return
            if m["t"] == "closed":                             # este intento falló: se vuelve a probar en un rato
                r["client"], r["next"] = None, t + RECONNECT_RETRY
                return

    def _give_up(self, app, key):
        current = self.reconnect["client"] if self.reconnect else None
        self.reconnect = None
        if current is not None:
            current.close()
        self.session.send({"t": "leave"})
        self.session.close()
        app.play("invalid")
        app.pop_to_root(message=app.t(key))

    def _handle(self, app, m):
        kind = m["t"]
        if kind == "move_result" and not m["ok"]:
            app.say(app.t("online.desync"))
        elif kind == "state":
            self._resync(m)
        elif kind == "rival":
            self._rival_alert(app, m)
        elif kind == "finish":
            self._finished(app, m)
        elif kind == "error":
            app.play("invalid")
        elif kind == "rival_status":
            self._rival_status(app, m)
        elif kind == "closed":
            if m["reason"] == "lost" and self.session.token and self.session.endpoint:
                self._start_reconnect(app)                    # en plena carrera se intenta volver
            else:
                self.session.close()
                app.play("invalid")
                app.pop_to_root(message=app.t("online.closed.lost"))

    def _rival_status(self, app, m):
        rival = self.session.rival()
        name = rival["name"] if rival else ""
        if m["away"]:
            app.play("leave_lobby")
            app.say(app.t("online.rival_away", name=name, seconds=m["seconds"]), interrupt=False)
        else:
            app.play("join_lobby")
            app.say(app.t("online.rival_back", name=name), interrupt=False)

    def _resync(self, m):
        g = self.game
        g.board = Board.from_rows(m["rows"])
        g.score, g.shifts_done, g.moves_done = m["score"], m["shifts_done"], m["moves_done"]
        g.selected = None
        self.shift_mode = False
        if not g.board.in_bounds(*self.cursor):
            self.cursor = (1, 1)

    def _rival_alert(self, app, m):
        if m.get("alert") is None:
            return
        mode = app.settings["rival_alerts"]
        if mode in ("sound", "both"):
            app.play("rival_progress")
        if mode in ("speech", "both"):
            app.say(app.t("online.rival_alert", percent=m["alert"]), interrupt=False)

    def _finished(self, app, m):
        self.state = "ended"
        self.scan_queue.clear()
        app.audio.stop_music()
        app.current_music = None
        app.audio.stop_effects()
        me = self.session.my_id
        won = m["winner"] == me
        results = m.get("results", {})
        mine = results.get(me, {})
        duration = format_duration(app, mine.get("time", 0))
        reason = m["reason"]
        if won:
            text = app.t("online.win_" + reason, score=mine.get("score", 0), time=duration)
        else:
            text = app.t("online.lose_" + reason, score=mine.get("score", 0), time=duration)
        self.result_text = text
        self.outcome_event = "win" if won else ("no_moves" if reason == "dead" else "lose")
        if reason == "cleared":
            app.play("finish")                       # suena antes de la victoria o la derrota
            self.outcome_at = self.now() + app.audio.duration("finish")
        else:
            self.outcome_at = self.now()


class OnlineResultMenu(Menu):
    show_back = False
    music = None

    def __init__(self, session, text):
        super().__init__(text, [])
        self.session = session
        self.rival_here = True
        self.items = [Item(lambda: self.tr("online.rematch"), self._rematch),
                      Item(lambda: self.tr("game.to_menu"), self._to_menu)]

    def on_key(self, app, key):
        silence_result_sound(self, app)
        return super().on_key(app, key)

    def _rematch(self, app):
        if not self.rival_here:
            app.play("invalid")
            app.say(app.t("online.rival_gone"))
            return
        self.session.send({"t": "rematch"})
        app.say(app.t("online.rematch_waiting"))

    def _to_menu(self, app):
        app.audio.stop_effects()
        self.session.send({"t": "leave"})
        self.session.close()
        app.pop_to_root()

    def on_escape(self, app):
        self._to_menu(app)

    def update(self, app):
        for m in self.session.poll():
            if m["t"] == "room":
                if len(m["players"]) < 2:
                    self.rival_here = False
                    app.play("leave_lobby")
                    app.say(app.t("online.rival_gone"))
                elif not any(p["ready"] for p in m["players"]) and self.rival_here:
                    # los dos aceptaron la revancha: se vuelve a la sala (debajo está la carrera)
                    app.audio.stop_effects()
                    app.pop(resume=False)             # este menú
                    app.pop()                          # la carrera; la sala se anuncia sola
                    return
            elif m["t"] == "closed":
                self.session.close()
                app.pop_to_root(message=app.t("online.closed.lost"))
                return
