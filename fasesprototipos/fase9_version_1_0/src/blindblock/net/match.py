"""Reglas de una partida 1 contra 1, sin red. El servidor usa esto como autoridad:
guarda su propia copia de cada tablero, aplica cada jugada con las reglas del núcleo y mide el
tiempo con su reloj. Lo que diga un cliente sobre su puntaje o su tiempo no cuenta.

La clase no conoce sockets: recibe llamadas y deja mensajes en una cola de eventos
(destinatario, mensaje) que la capa de red entrega. Así se prueba entera sin abrir un puerto."""
import hmac
import random
import secrets
import time

from ..core.board import Board
from ..core.config import DIFFICULTIES
from ..core.game import Clock, Game, Result, Status

COUNTDOWN_SECONDS = 3
ALERT_THRESHOLDS = (75, 50, 25, 10, 5, 1)     # % de piezas que le quedan al rival
ALL = "*"                                     # destinatario: los dos jugadores
RECONNECT_GRACE = 60.0                        # segundos que se espera a quien perdió la conexión en plena carrera


class MatchError(Exception):
    """Una acción no permitida en este momento. 'code' es estable (para el cliente); 'msg' es para depurar."""

    def __init__(self, code, msg=""):
        super().__init__(code)
        self.code = code
        self.msg = msg or code


class Player:
    def __init__(self, pid, name):
        self.id = pid
        self.name = name
        self.ready = False
        self.game = None
        self.alerted = set()                  # umbrales de aviso ya enviados al rival
        self.final = None                     # resultado al terminar la partida
        self.token = secrets.token_hex(16)    # secreto para reconectarse; solo lo recibe este jugador
        self.away_since = None                # cuándo se perdió su conexión (None = conectado)


class Match:
    def __init__(self, difficulty="beginner", clock=time.monotonic, rng=None, avoid=(), room="LOCAL",
                 board_rows=None, grace=RECONNECT_GRACE):
        if difficulty not in DIFFICULTIES:
            raise MatchError("bad_difficulty")
        self.difficulty = difficulty
        self.clock = clock
        self.rng = rng or random.SystemRandom()
        self.avoid = list(avoid)
        self.board_rows = board_rows            # tablero fijo para pruebas; normalmente None (se sortea)
        self.grace = grace
        self.last_finish = None                 # el mensaje de fin, para reenviarlo a quien vuelve
        self.rematch_votes = set()
        self.room = room
        self.state = "lobby"                  # lobby, countdown, running, finished, closed
        self.players = {}
        self.events = []
        self.winner = None
        self.reason = None
        self.seed = None
        self.start_rows = None
        self._count = 0
        self._next_tick = 0.0

    # ---------- consulta ----------
    @property
    def host_id(self):
        return next(iter(self.players), None)

    def other(self, pid):
        return next((p for p in self.players if p != pid), None)

    def _player(self, pid):
        if pid not in self.players:
            raise MatchError("unknown_player")
        return self.players[pid]

    def drain(self):
        events, self.events = self.events, []
        return events

    def _emit(self, target, message):
        self.events.append((target, message))

    def _room_message(self, pid):
        return {"t": "room", "room": self.room, "difficulty": self.difficulty, "you": pid,
                "players": [{"id": p.id, "name": p.name, "ready": p.ready, "host": p.id == self.host_id}
                            for p in self.players.values()]}

    def _broadcast_room(self):
        for pid in self.players:
            self._emit(pid, self._room_message(pid))

    # ---------- sala ----------
    def join(self, pid, name):
        if self.state != "lobby":
            raise MatchError("in_progress", "la partida ya empezó")
        if pid in self.players:
            raise MatchError("already_in")
        if len(self.players) >= 2:
            raise MatchError("room_full")
        player = self.players[pid] = Player(pid, name)
        self._emit(pid, {"t": "session", "token": player.token})
        self._broadcast_room()

    def leave(self, pid):
        """Un jugador sale o se desconecta."""
        if pid not in self.players:
            return
        if self.state == "running":
            self._finish(self.other(pid), "disconnect")
        if self.state == "countdown":
            self._cancel_countdown()
        del self.players[pid]
        self.rematch_votes.discard(pid)
        for p in self.players.values():
            p.ready = False
        if not self.players:
            self.state = "closed"
        elif self.state != "finished":
            self.state = "lobby"
            self._broadcast_room()
        else:
            self._broadcast_room()              # tras terminar, el que se queda se entera de que el otro salió

    def disconnect(self, pid):
        """Se perdió la conexión de un jugador (no es lo mismo que salir a propósito). En plena carrera se le
        espera un rato: el rival sigue jugando y, si no vuelve a tiempo, pierde. En otros momentos sale ya."""
        player = self.players.get(pid)
        if player is None:
            return
        if self.state != "running":
            self.leave(pid)
            return
        player.away_since = self.clock()
        rival = self.other(pid)
        if rival is not None:
            self._emit(rival, {"t": "rival_status", "away": True, "seconds": int(self.grace)})

    def resume(self, token):
        """Un jugador vuelve con su secreto. Devuelve su id; se le reenvía todo lo que se perdió.
        Vale aunque el servidor aún no se haya dado cuenta de que la conexión vieja murió (un corte de wifi
        puede tardar en notarse): el secreto demuestra quién es."""
        player = next((p for p in self.players.values() if hmac.compare_digest(p.token, token)), None)
        if player is None:
            raise MatchError("resume_failed", "no hay ninguna partida a la que volver")
        was_away = player.away_since is not None
        player.away_since = None
        pid = player.id
        self._emit(pid, {"t": "resumed", "id": pid})
        self._emit(pid, self._room_message(pid))
        if player.game is not None:
            self.sync(pid)
        if self.state == "finished" and self.last_finish is not None:
            self._emit(pid, self.last_finish)
        rival = self.other(pid)
        if rival is not None and self.state == "running" and was_away:
            self._emit(rival, {"t": "rival_status", "away": False, "seconds": 0})
        return pid

    def set_difficulty(self, pid, difficulty):
        self._player(pid)
        if pid != self.host_id:
            raise MatchError("not_host", "solo quien creó la sala elige el tamaño")
        if self.state != "lobby":
            raise MatchError("in_progress")
        if difficulty not in DIFFICULTIES:
            raise MatchError("bad_difficulty")
        self.difficulty = difficulty
        for p in self.players.values():
            p.ready = False
        self._broadcast_room()

    def set_ready(self, pid, ready):
        player = self._player(pid)
        if self.state == "countdown" and not ready:          # arrepentirse durante la cuenta la cancela
            player.ready = False
            self._cancel_countdown()
            self._broadcast_room()
            return
        if self.state != "lobby":
            raise MatchError("in_progress")
        if len(self.players) < 2:
            raise MatchError("need_opponent", "el botón de listo aparece cuando entra el segundo jugador")
        player.ready = bool(ready)
        self._broadcast_room()
        if all(p.ready for p in self.players.values()):
            self._start_countdown()

    # ---------- cuenta regresiva ----------
    def _start_countdown(self):
        self.state = "countdown"
        self._count = COUNTDOWN_SECONDS
        self._next_tick = self.clock() + 1.0
        self._emit(ALL, {"t": "countdown", "n": self._count})

    def _cancel_countdown(self):
        self.state = "lobby"
        self._emit(ALL, {"t": "countdown", "n": 0})          # 0 = cancelada

    def tick(self):
        """Avanza la cuenta regresiva según el reloj. La capa de red la llama con frecuencia."""
        for p in list(self.players.values()):               # a quien no vuelve a tiempo se le da por salido
            if p.away_since is not None and self.clock() - p.away_since >= self.grace:
                self.leave(p.id)
        while self.state == "countdown" and self.clock() >= self._next_tick:
            self._count -= 1
            self._next_tick += 1.0
            if self._count > 0:
                self._emit(ALL, {"t": "countdown", "n": self._count})
            else:
                self._start_game()

    def _start_game(self):
        size = DIFFICULTIES[self.difficulty]
        self.seed = self.rng.getrandbits(32)
        if self.board_rows is not None:
            board = Board.from_rows(self.board_rows)
        else:
            board, self.seed = Board.generate(size, self.seed, avoid=self.avoid)
            self.avoid.append(board.hole())                  # las revanchas no repiten el hueco
            del self.avoid[:-8]
        self.start_rows = board.to_rows()
        for p in self.players.values():                      # los dos reciben exactamente el mismo tablero
            p.game = Game(self.difficulty, seed=self.seed, board=Board.from_rows(self.start_rows),
                          clock=Clock(self.clock))
            p.alerted = set()
            p.ready = False
        self.state = "running"
        self._emit(ALL, {"t": "go", "rows": self.start_rows, "difficulty": self.difficulty, "seed": self.seed})

    # ---------- jugadas ----------
    def move(self, pid, message):
        """Aplica una jugada. Devuelve True si fue válida; si no, avisa al jugador y le reenvía su estado."""
        player = self._player(pid)
        if self.state != "running":
            raise MatchError("not_running")
        game = player.game
        game.selected = None
        kind = message["kind"]
        if kind == "jump":
            result = self._jump(game, message)
        else:
            result = game.shift(message["x"], message["y"], message["dir"])
        ok = result.kind in (Result.CLEARED, Result.SHIFTED)
        if not ok:
            game.selected = None
            self._emit(pid, {"t": "move_result", "ok": False, "reason": result.kind.value,
                             "score": game.score, "pieces": game.pieces})
            self.sync(pid)
            return False
        self._emit(pid, {"t": "move_result", "ok": True, "kind": kind, "score": game.score,
                         "pieces": game.pieces, "moves_done": game.moves_done, "points": result.points,
                         "lines": [list(line) for line in result.lines]})
        self._rival_progress(player)
        if game.status == Status.WON:
            self._finish(pid, "cleared")
        elif game.status == Status.STUCK:
            self._finish(self.other(pid), "dead")             # un tablero muerto es una derrota
        return True

    @staticmethod
    def _jump(game, message):
        first = game.press_space(message["x"], message["y"])
        if first.kind != Result.SELECTED:
            return first
        return game.press_space(message["tx"], message["ty"])

    def _rival_progress(self, mover):
        rival = self.other(mover.id)
        if rival is None:
            return
        g = mover.game
        remaining = g.percent_remaining()
        crossed = [t for t in ALERT_THRESHOLDS if remaining <= t and t not in mover.alerted]
        mover.alerted.update(crossed)
        alert = min(crossed) if crossed and g.status == Status.PLAYING else None   # un solo aviso por jugada
        self._emit(rival, {"t": "rival", "pieces": g.pieces, "percent_remaining": remaining, "alert": alert})

    def sync(self, pid):
        """Reenvía el estado autoritativo de un jugador (por desincronización o reconexión)."""
        g = self._player(pid).game
        if g is None:
            raise MatchError("not_running")
        self._emit(pid, {"t": "state", "rows": g.board.to_rows(), "score": g.score,
                         "shifts_done": g.shifts_done, "moves_done": g.moves_done})

    def surrender(self, pid):
        self._player(pid)
        if self.state != "running":
            raise MatchError("not_running")
        self._finish(self.other(pid), "surrender")

    # ---------- revancha ----------
    def rematch(self, pid):
        """Cuando los dos la piden, la sala vuelve al estado de espera (sin estar listos)."""
        self._player(pid)
        if self.state != "finished":
            raise MatchError("not_finished")
        if len(self.players) < 2:
            raise MatchError("need_opponent")
        self.rematch_votes.add(pid)
        if len(self.rematch_votes) == len(self.players):
            self.rematch_votes.clear()
            self.state = "lobby"
            self.winner = self.reason = self.last_finish = None
            for p in self.players.values():
                p.ready, p.game, p.final = False, None, None
            self._broadcast_room()

    # ---------- fin ----------
    def _finish(self, winner, reason):
        if self.state in ("finished", "closed"):
            return
        self.state = "finished"
        self.winner, self.reason = winner, reason
        results = {}
        for p in self.players.values():
            g = p.game
            results[p.id] = {"name": p.name, "time": round(g.elapsed(), 2) if g else 0.0,
                             "score": g.score if g else 0, "pieces": g.pieces if g else 0}
            p.final = results[p.id]
        self.last_finish = {"t": "finish", "winner": winner, "reason": reason, "results": results}
        self._emit(ALL, self.last_finish)
