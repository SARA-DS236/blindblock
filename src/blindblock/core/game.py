"""Reglas de la partida. Sin audio, sin teclado, sin red: lógica pura."""
import random
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum

from .board import Board, DIRECTIONS
from .config import DIFFICULTIES, SCORING, Scoring


class Status(Enum):
    PLAYING = "playing"
    WON = "won"
    STUCK = "stuck"


class Result(Enum):
    SELECTED = "selected"          # pieza seleccionada
    DESELECTED = "deselected"      # se quitó la selección
    RESELECTED = "reselected"      # se cambió la selección a otra pieza
    CLEARED = "cleared"            # salto válido, pieza eliminada
    SHIFTED = "shifted"            # desplazamiento de 1 casilla
    INVALID = "invalid"            # movimiento inválido
    NO_POINTS = "no_points"        # desplazamiento sin puntos suficientes
    GAME_ENDED = "game_ended"      # la partida ya terminó
    PAUSED = "paused"              # la partida está en pausa


@dataclass
class MoveResult:
    kind: Result
    status: Status
    removed: tuple = None          # casilla eliminada en un salto
    points: int = 0                # puntos ganados (positivo) o gastados (negativo)
    return_to: tuple = None        # casilla a la que vuelve el cursor tras un error
    lines: list = field(default_factory=list)   # [('row', y) o ('column', x)] vaciadas con esta jugada
    line_points: int = 0           # puntos de bono que dieron esas líneas


class Clock:
    """Reloj con pausa. 'source' se puede reemplazar en pruebas."""

    def __init__(self, source=time.monotonic, elapsed=0.0):
        self.source = source
        self._acc = float(elapsed)
        self._started = None

    def start(self):
        if self._started is None:
            self._started = self.source()

    def pause(self):
        if self._started is not None:
            self._acc += self.source() - self._started
            self._started = None

    @property
    def running(self):
        return self._started is not None

    def elapsed(self):
        extra = self.source() - self._started if self._started is not None else 0.0
        return self._acc + extra


class Game:
    def __init__(self, difficulty="beginner", seed=None, scoring: Scoring = SCORING,
                 clock: Clock = None, board: Board = None):
        self.difficulty = difficulty
        self.scoring = scoring
        self.shift_base = scoring.shift_cost(difficulty)
        self.shifts_done = 0
        self.run_id = uuid.uuid4().hex     # identifica esta partida aunque se guarde y se cargue
        self.moves_done = 0                # saltos y desplazamientos hechos: el avance real de la partida
        if board is None:
            board, seed = Board.generate(DIFFICULTIES[difficulty], seed)
        self.seed = seed
        self.board = board
        self.initial_pieces = board.count_pieces()
        # El puntaje no se guarda tal cual en memoria: se ofusca y se verifica con una segunda copia.
        # Así una búsqueda del número en la memoria (Cheat Engine) no lo encuentra, y si se edita una
        # de las copias el juego lo nota (tampered).
        rng = random.SystemRandom()
        self._k1, self._k2, self._k3 = (rng.getrandbits(30) | 1 for _ in range(3))
        self.tampered = False
        self.score = 0
        self.line_bonus = scoring.line_bonus(board.size, self.initial_pieces)
        self.lines_awarded = set()
        self.status = Status.PLAYING
        self.selected = None
        self.clock = clock or Clock()
        self.clock.start()
        self.log = []              # [(segundos, tipo, datos)]
        self.final_score = None
        self.final_time = None
        self._check_end()

    # ---------- puntaje protegido ----------
    @property
    def score(self):
        value = self._s1 ^ self._k1
        if ((value * 31 + self._k2) ^ self._k3) != self._s2:
            self.tampered = True
        return value

    @score.setter
    def score(self, value):
        self._s1 = value ^ self._k1
        self._s2 = (value * 31 + self._k2) ^ self._k3

    # ---------- consulta ----------
    @property
    def shift_cost(self):
        """Costo del próximo desplazamiento: sube un porcentaje fijo del costo base por
        cada desplazamiento ya hecho, para que los puntos acumulados no lo vuelvan gratis."""
        step = self.scoring.escalation(self.difficulty)
        return self.shift_base * (100 + step * self.shifts_done) // 100

    @property
    def pieces(self):
        return self.board.count_pieces()

    def elapsed(self):
        return self.final_time if self.final_time is not None else self.clock.elapsed()

    def percent_cleared(self):
        total = self.initial_pieces - 1
        if total <= 0:
            return 100
        return int((self.initial_pieces - self.pieces) * 100 / total)

    def percent_remaining(self):
        return 100 - self.percent_cleared()

    def time_bonus_now(self):
        start = self.scoring.time_bonus_per_piece * self.initial_pieces
        lost = int(self.elapsed() // self.scoring.seconds_per_time_point)
        return max(0, start - lost)

    @property
    def paused(self):
        return self.status == Status.PLAYING and not self.clock.running

    # ---------- control ----------
    def pause(self):
        self.clock.pause()

    def resume(self):
        if self.status == Status.PLAYING:
            self.clock.start()

    # ---------- acciones ----------
    def _guard(self):
        if self.status != Status.PLAYING:
            return MoveResult(Result.GAME_ENDED, self.status)
        if self.paused:
            return MoveResult(Result.PAUSED, self.status)
        return None

    def _award_lines(self, cells):
        """Bono por cada fila o columna que ha quedado vacía por primera vez tras mover 'cells'."""
        if self.line_bonus <= 0:                       # bono desactivado: no hay nada que anunciar
            return [], 0
        lines = []
        for y in sorted({c[1] for c in cells}):
            if ("row", y) not in self.lines_awarded and not self.board.scan_row(y):
                self.lines_awarded.add(("row", y))
                lines.append(("row", y))
        for x in sorted({c[0] for c in cells}):
            if ("column", x) not in self.lines_awarded and not self.board.scan_column(x):
                self.lines_awarded.add(("column", x))
                lines.append(("column", x))
        return lines, len(lines) * self.line_bonus

    def _record(self, kind, data):
        self.log.append((round(self.clock.elapsed(), 3), kind, data))

    def press_space(self, x, y):
        """Espacio sobre una casilla: selecciona una pieza o suelta la seleccionada."""
        blocked = self._guard()
        if blocked:
            return blocked
        if self.selected is None:
            if self.board.has_piece(x, y):
                self.selected = (x, y)
                self._record("select", (x, y))
                return MoveResult(Result.SELECTED, self.status)
            return MoveResult(Result.INVALID, self.status)
        return self._drop(x, y)

    def deselect(self):
        """Quita la selección sin hacer ninguna jugada (para corregir un error)."""
        blocked = self._guard()
        if blocked:
            return blocked
        if self.selected is None:
            return MoveResult(Result.INVALID, self.status)
        pos, self.selected = self.selected, None
        self._record("deselect", pos)
        return MoveResult(Result.DESELECTED, self.status, return_to=pos)

    def _drop(self, x, y):
        sx, sy = self.selected
        if (x, y) == (sx, sy):
            return self.deselect()
        if self.board.has_piece(x, y):
            # Soltar sobre otra pieza nunca es un salto válido: se interpreta como
            # "quiero elegir esta otra pieza".
            self.selected = (x, y)
            self._record("reselect", ((sx, sy), (x, y)))
            return MoveResult(Result.RESELECTED, self.status)
        self.selected = None
        mx, my = (sx + x) // 2, (sy + y) // 2
        straight = (x == sx and abs(y - sy) == 2) or (y == sy and abs(x - sx) == 2)
        if not (straight and self.board.is_empty(x, y) and self.board.has_piece(mx, my)):
            self._record("invalid", ((sx, sy), (x, y)))
            return MoveResult(Result.INVALID, self.status, return_to=(sx, sy))
        self.board.set_piece(sx, sy, False)
        self.board.set_piece(mx, my, False)
        self.board.set_piece(x, y, True)
        lines, bonus = self._award_lines([(sx, sy), (mx, my)])
        gained = self.scoring.points_per_clear + bonus
        self.score += gained
        self.moves_done += 1
        self._record("jump", ((sx, sy), (x, y)))
        self._check_end()
        return MoveResult(Result.CLEARED, self.status, removed=(mx, my), points=gained,
                          lines=lines, line_points=bonus)

    def shift(self, x, y, direction):
        """Enter + flecha: mueve una pieza 1 casilla a un hueco vecino. Cuesta puntos."""
        blocked = self._guard()
        if blocked:
            return blocked
        dx, dy = DIRECTIONS[direction]
        tx, ty = x + dx, y + dy
        if not (self.board.has_piece(x, y) and self.board.is_empty(tx, ty)):
            self._record("invalid_shift", ((x, y), direction))
            return MoveResult(Result.INVALID, self.status, return_to=(x, y))
        if self.score < self.shift_cost:
            self._record("no_points", ((x, y), direction))
            return MoveResult(Result.NO_POINTS, self.status, return_to=(x, y))
        self.board.set_piece(x, y, False)
        self.board.set_piece(tx, ty, True)
        cost = self.shift_cost
        lines, bonus = self._award_lines([(x, y)])
        self.score += bonus - cost
        self.shifts_done += 1
        self.moves_done += 1
        # La selección se conserva; si se movió la pieza seleccionada, la selección la sigue.
        if self.selected == (x, y):
            self.selected = (tx, ty)
        self._record("shift", ((x, y), (tx, ty)))
        self._check_end()
        return MoveResult(Result.SHIFTED, self.status, points=bonus - cost, lines=lines, line_points=bonus)

    def can_shift_now(self):
        return self.score >= self.shift_cost and self.board.has_any_shift()

    # ---------- fin de partida ----------
    def _check_end(self):
        if self.status != Status.PLAYING:
            return
        if self.pieces == 1:
            self.status = Status.WON
            self.final_time = self.clock.elapsed()
            self.score += (self.scoring.win_bonus_per_piece * self.initial_pieces
                           + self.time_bonus_now())
            self.final_score = self.score
            self.clock.pause()
        elif not self.board.has_any_jump() and not self.can_shift_now():
            # Tablero muerto: no hay saltos y el jugador no puede pagar un desplazamiento.
            # (Mientras haya piezas y huecos siempre existe algún desplazamiento físico, así que
            # el único motivo posible es la falta de puntos.)
            self.status = Status.STUCK
            self.final_time = self.clock.elapsed()
            self.final_score = self.score
            self.clock.pause()

    # ---------- guardar y cargar ----------
    def to_dict(self):
        """Estado completo de una partida en curso, listo para guardarse como JSON."""
        return {
            "version": 1,
            "difficulty": self.difficulty,
            "seed": self.seed,
            "rows": self.board.to_rows(),
            "initial_pieces": self.initial_pieces,
            "score": self.score,
            "shifts_done": self.shifts_done,
            "run_id": self.run_id,
            "moves_done": self.moves_done,
            "lines_awarded": sorted([k, i] for k, i in self.lines_awarded),
            "selected": list(self.selected) if self.selected else None,
            "elapsed": round(self.elapsed(), 3),
            "log": [[t, kind, data] for t, kind, data in self.log],
        }

    @classmethod
    def from_dict(cls, data, scoring: Scoring = SCORING, clock_source=time.monotonic):
        """Reconstruye una partida guardada. Lanza ValueError si los datos no son coherentes."""
        try:
            difficulty = data["difficulty"]
            if difficulty not in DIFFICULTIES:
                raise ValueError("dificultad desconocida")
            board = Board.from_rows(data["rows"])
            if board.size != DIFFICULTIES[difficulty]:
                raise ValueError("el tablero no corresponde a la dificultad")
            score, shifts = int(data["score"]), int(data["shifts_done"])
            elapsed, initial = float(data["elapsed"]), int(data["initial_pieces"])
            if score < 0 or shifts < 0 or elapsed < 0 or not board.count_pieces() <= initial <= board.size ** 2:
                raise ValueError("valores fuera de rango")
            game = cls(difficulty, seed=data.get("seed"), scoring=scoring, board=board,
                       clock=Clock(clock_source, elapsed=elapsed))
            game.initial_pieces = initial
            game.line_bonus = scoring.line_bonus(board.size, initial)
            game.score, game.shifts_done = score, shifts
            game.lines_awarded = {(k, int(i)) for k, i in data["lines_awarded"]}
            sel = data.get("selected")
            game.selected = tuple(sel) if sel and board.has_piece(*sel) else None
            game.log = [(t, kind, d) for t, kind, d in data.get("log", [])]
            game.run_id = str(data.get("run_id") or uuid.uuid4().hex)
            game.moves_done = int(data.get("moves_done", sum(1 for e in game.log if e[1] in ("jump", "shift"))))
        except (KeyError, TypeError, ValueError) as e:
            raise ValueError(f"partida guardada no válida: {e}") from e
        game.status, game.final_score, game.final_time = Status.PLAYING, None, None
        game.clock.start()
        game._check_end()
        return game
