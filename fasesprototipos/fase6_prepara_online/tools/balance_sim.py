"""Simulador de balance de puntos. Un bot juega muchas partidas y se miden los desplazamientos.
Uso: python tools/balance_sim.py [escalada_porcentaje ...]
El bot salta al azar y, cuando no hay saltos, paga un desplazamiento que cree un salto.
No juega como una persona experta: sirve para comparar configuraciones, no para medir dificultad real."""
import os
import random
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

from blindblock.core.board import DIRECTIONS  # noqa: E402
from blindblock.core.config import Scoring  # noqa: E402
from blindblock.core.game import Game, Status  # noqa: E402

GAMES = {"beginner": 400, "intermediate": 150, "advanced": 60, "expert": 12, "master": 4}


def all_jumps(board):
    n = board.size
    return [((x, y), d) for x in range(1, n + 1) for y in range(1, n + 1)
            for d in board.jumps_from(x, y)]


def useful_shifts(game, rng, limit=80):
    """Desplazamientos que dejan al menos un salto disponible."""
    b, n, found = game.board, game.board.size, []
    options = [(x, y, name) for x in range(1, n + 1) for y in range(1, n + 1)
               if b.has_piece(x, y) for name, (dx, dy) in DIRECTIONS.items()
               if b.is_empty(x + dx, y + dy)]
    rng.shuffle(options)
    for x, y, name in options[:limit]:
        dx, dy = DIRECTIONS[name]
        c = b.copy()
        c.set_piece(x, y, False)
        c.set_piece(x + dx, y + dy, True)
        if c.has_any_jump():
            found.append((x, y, name))
    return found


def play(difficulty, rng, scoring):
    g = Game(difficulty, seed=rng.getrandbits(32), scoring=scoring)
    reason = "victoria"
    while g.status == Status.PLAYING:
        jumps = all_jumps(g.board)
        if jumps:
            a, d = rng.choice(jumps)
            g.press_space(*a)
            g.press_space(*d)
            continue
        useful = useful_shifts(g, rng)
        if not useful:
            reason = "sin salida"
            break
        if g.score < g.shift_cost:
            reason = "sin puntos"
            break
        g.shift(*useful[0])
    if g.status == Status.WON:
        reason = "victoria"
    elif g.status == Status.STUCK and reason == "victoria":
        reason = "sin puntos"
    return g, reason


def main():
    escalations = [int(a) for a in sys.argv[1:]] or [0]
    for esc in escalations:
        scoring = Scoring(shift_escalation_percent=esc)
        print(f"=== Escalada {esc} % por desplazamiento ===")
        rng = random.Random(5)
        for diff, n in GAMES.items():
            t = time.time()
            shifts, left, score, reasons = [], [], [], {}
            for _ in range(n):
                g, reason = play(diff, rng, scoring)
                shifts.append(g.shifts_done)
                left.append(g.pieces)
                score.append(g.score)
                reasons[reason] = reasons.get(reason, 0) + 1
            print(f"{diff}: costo base {g.shift_base}, partidas {n}, "
                  f"desplazamientos medios {sum(shifts) / n:.1f}, piezas finales medias {sum(left) / n:.1f}, "
                  f"puntos sobrantes medios {sum(score) / n:.0f}, finales {reasons} ({time.time() - t:.0f}s)",
                  flush=True)


if __name__ == "__main__":
    main()
