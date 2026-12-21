"""Solucionador exacto para tableros pequeños. Usa el núcleo real del juego (Game), así que
comprueba las reglas y la economía de puntos tal como están configuradas.
Uso: python tools/solver.py [dificultad]      (por defecto, beginner)"""
import copy
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

from blindblock.core.board import Board, DIRECTIONS  # noqa: E402
from blindblock.core.config import DIFFICULTIES  # noqa: E402
from blindblock.core.game import Clock, Game, Status  # noqa: E402


def _frozen_clock():
    return Clock(lambda: 0.0)


def new_game(difficulty, hole):
    """Partida con el hueco en una casilla concreta y el reloj congelado."""
    size = DIFFICULTIES[difficulty]
    board = Board(size)
    board.set_piece(hole[0], hole[1], False)
    return Game(difficulty, board=board, seed=0, clock=_frozen_clock())


def valid_holes(difficulty):
    size = DIFFICULTIES[difficulty]
    out = []
    for x in range(1, size + 1):
        for y in range(1, size + 1):
            if new_game(difficulty, (x, y)).board.has_any_jump():
                out.append((x, y))
    return out


def _key(game):
    return (tuple(map(tuple, game.board.grid)), game.score, game.shifts_done)


def can_win(game):
    """Búsqueda exhaustiva: ¿existe alguna secuencia de jugadas que termine con una pieza?"""
    seen = set()

    def search(g):
        if g.status == Status.WON:
            return True
        if g.status == Status.STUCK:
            return False
        k = _key(g)
        if k in seen:
            return False
        seen.add(k)
        n = g.board.size
        for x in range(1, n + 1):
            for y in range(1, n + 1):
                if not g.board.has_piece(x, y):
                    continue
                for tx, ty in g.board.jumps_from(x, y):
                    c = copy.deepcopy(g)
                    c.press_space(x, y)
                    c.press_space(tx, ty)
                    if search(c):
                        return True
                for name, (dx, dy) in DIRECTIONS.items():
                    if g.board.is_empty(x + dx, y + dy) and g.score >= g.shift_cost:
                        c = copy.deepcopy(g)
                        c.shift(x, y, name)
                        if search(c):
                            return True
        return False

    return search(game)


def min_shifts_to_win(difficulty, hole, limit=6):
    """Menor cantidad de desplazamientos con la que se puede ganar, con puntos ilimitados."""
    for allowed in range(limit + 1):
        game = new_game(difficulty, hole)
        game.score = 10 ** 6
        if _can_win_with_shift_budget(game, allowed):
            return allowed
    return None


def _can_win_with_shift_budget(game, budget):
    seen = set()

    def search(g, left):
        if g.status == Status.WON:
            return True
        k = (_key(g)[0], left)
        if k in seen:
            return False
        seen.add(k)
        n = g.board.size
        for x in range(1, n + 1):
            for y in range(1, n + 1):
                if not g.board.has_piece(x, y):
                    continue
                for tx, ty in g.board.jumps_from(x, y):
                    c = copy.deepcopy(g)
                    c.press_space(x, y)
                    c.press_space(tx, ty)
                    if search(c, left):
                        return True
                if left > 0:
                    for name, (dx, dy) in DIRECTIONS.items():
                        if g.board.is_empty(x + dx, y + dy):
                            c = copy.deepcopy(g)
                            c.shift(x, y, name)
                            if search(c, left - 1):
                                return True
        return False

    return search(game, budget)


def _actions(g):
    """Todas las jugadas legales: saltos y desplazamientos que se puedan pagar."""
    n = g.board.size
    out = []
    for x in range(1, n + 1):
        for y in range(1, n + 1):
            for target in g.board.jumps_from(x, y):
                out.append(("jump", x, y, target))
            if g.board.has_piece(x, y) and g.score >= g.shift_cost:
                for name, (dx, dy) in DIRECTIONS.items():
                    if g.board.is_empty(x + dx, y + dy):
                        out.append(("shift", x, y, name))
    return out


def ruin_stats(game, depth):
    """Tras 'depth' jugadas cualesquiera (incluidos desplazamientos inútiles), cuántas partidas
    ya no se pueden ganar. Mide qué tan duros son los errores. Devuelve (arruinadas, total)."""
    leaves = []

    def walk(g, d):
        if d == 0 or g.status != Status.PLAYING:
            leaves.append(g)
            return
        for kind, x, y, extra in _actions(g):
            c = copy.deepcopy(g)
            if kind == "jump":
                c.press_space(x, y)
                c.press_space(*extra)
            else:
                c.shift(x, y, extra)
            walk(c, d - 1)

    walk(game, depth)
    ruined = sum(1 for g in leaves if g.status == Status.STUCK or not can_win(copy.deepcopy(g)))
    return ruined, len(leaves)

def main():
    difficulty = sys.argv[1] if len(sys.argv) > 1 else "beginner"
    if difficulty != "beginner":
        print("El solucionador exhaustivo solo es práctico en el tablero de 3x3 (beginner).")
        return
    for hole in valid_holes(difficulty):
        g = new_game(difficulty, hole)
        print(f"hueco {hole}: desplazamientos mínimos {min_shifts_to_win(difficulty, hole)}, "
              f"puntos iniciales {g.score}, costo del primer desplazamiento {g.shift_cost}, "
              f"ganable con los puntos reales: {'sí' if can_win(g) else 'NO'}, "
              f"errores: {{}}/{{}} secuencias de 3 jugadas ya no se pueden ganar".format(*ruin_stats(g, 3)))


if __name__ == "__main__":
    main()
