"""Garantías de la economía de puntos: ningún inicio de principiante debe ser imposible ni morir a la primera."""
import copy
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import solver  # noqa: E402

from blindblock.core.game import Game, Status  # noqa: E402


class BeginnerEconomyTests(unittest.TestCase):
    def test_every_start_hole_is_winnable_with_the_real_points(self):
        holes = solver.valid_holes("beginner")
        self.assertEqual(len(holes), 8)
        for hole in holes:
            self.assertTrue(solver.can_win(solver.new_game("beginner", hole)), hole)

    def test_every_start_needs_at_least_two_shifts(self):
        # Es la razón de ser de los puntos iniciales: sin desplazamientos no se gana en 3x3.
        for hole in solver.valid_holes("beginner"):
            self.assertGreaterEqual(solver.min_shifts_to_win("beginner", hole), 2, hole)

    def test_first_three_jumps_never_end_the_game_or_ruin_it(self):
        def explore(game, depth):
            if depth == 3 or game.status != Status.PLAYING:
                self.assertNotEqual(game.status, Status.STUCK)
                self.assertTrue(solver.can_win(copy.deepcopy(game)))
                return
            n = game.board.size
            jumps = [((x, y), t) for x in range(1, n + 1) for y in range(1, n + 1)
                     for t in game.board.jumps_from(x, y)]
            if not jumps:
                self.assertTrue(game.can_shift_now())
                return
            for (x, y), (tx, ty) in jumps:
                g = copy.deepcopy(game)
                g.press_space(x, y)
                g.press_space(tx, ty)
                explore(g, depth + 1)

        for hole in solver.valid_holes("beginner"):
            explore(solver.new_game("beginner", hole), 0)

    def test_mistakes_can_ruin_a_beginner_game(self):
        # Con un desplazamiento barato todo se perdonaba. Ahora algunas secuencias sí arruinan la partida.
        ruined, total = solver.ruin_stats(solver.new_game("beginner", (1, 1)), 3)
        self.assertGreater(ruined / total, 0.15, (ruined, total))
        ruined, total = solver.ruin_stats(solver.new_game("beginner", (2, 1)), 3)
        self.assertGreater(ruined / total, 0.30, (ruined, total))

    def test_everyone_starts_with_zero_points(self):
        for d in ("beginner", "intermediate", "advanced", "expert", "master"):
            self.assertEqual(Game(d, seed=1).score, 0, d)


if __name__ == "__main__":
    unittest.main()
