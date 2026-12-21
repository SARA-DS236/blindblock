"""Reproduce una lista de jugadas sobre un tablero inicial con las reglas del núcleo.

Sirve para dos cosas: comprobar que una partida entera fue legal (el servidor puede revisar un
registro completo) y repetir partidas. El tiempo de cada jugada se toma del registro, de modo
que el puntaje final, que depende del tiempo, sale exactamente igual que en la partida original."""
from .board import Board
from .config import SCORING
from .game import Clock, Game, Result, Status


class ReplayError(Exception):
    def __init__(self, index, reason):
        super().__init__(f"jugada {index}: {reason}")
        self.index = index
        self.reason = reason


def _direction(src, dst):
    delta = (dst[0] - src[0], dst[1] - src[1])
    for name, d in {"left": (-1, 0), "right": (1, 0), "up": (0, 1), "down": (0, -1)}.items():
        if d == delta:
            return name
    raise ValueError("un desplazamiento mueve una sola casilla en línea recta")


def moves_from_log(log):
    """Convierte Game.log en una lista de (segundos, jugada), solo con las jugadas efectivas."""
    moves = []
    for seconds, kind, data in log:
        if kind == "jump":
            (sx, sy), (tx, ty) = data
            moves.append((seconds, {"kind": "jump", "x": sx, "y": sy, "tx": tx, "ty": ty}))
        elif kind == "shift":
            src, dst = data
            moves.append((seconds, {"kind": "shift", "x": src[0], "y": src[1], "dir": _direction(src, dst)}))
    return moves


class _ManualTime:
    t = 0.0

    def __call__(self):
        return self.t


def replay(difficulty, rows, moves, scoring=SCORING):
    """Devuelve la partida resultante. Lanza ReplayError con el número de la primera jugada ilegal."""
    manual = _ManualTime()
    game = Game(difficulty, board=Board.from_rows(rows), clock=Clock(manual), scoring=scoring)
    for index, (seconds, move) in enumerate(moves):
        if game.status != Status.PLAYING:
            raise ReplayError(index, "la partida ya había terminado")
        manual.t = float(seconds)
        game.selected = None
        if move["kind"] == "jump":
            if game.press_space(move["x"], move["y"]).kind != Result.SELECTED:
                raise ReplayError(index, "no hay pieza en el origen")
            result = game.press_space(move["tx"], move["ty"])
            ok = result.kind == Result.CLEARED
        else:
            result = game.shift(move["x"], move["y"], move["dir"])
            ok = result.kind == Result.SHIFTED
        if not ok:
            raise ReplayError(index, result.kind.value)
    return game