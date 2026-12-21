import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from blindblock.core.board import Board  # noqa: E402
from blindblock.core.config import DIFFICULTIES, SCORING, Scoring  # noqa: E402
from blindblock.core.game import Clock, Game, Result, Status  # noqa: E402


class FakeTime:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def make_board(size, pieces):
    """Tablero con solo las piezas dadas (lista de (x, y))."""
    b = Board(size)
    for x in range(1, size + 1):
        for y in range(1, size + 1):
            b.set_piece(x, y, False)
    for x, y in pieces:
        b.set_piece(x, y, True)
    return b


# Para probar las reglas sueltas se desactiva el bono por líneas; tiene sus propias pruebas.
NO_BONUS = Scoring(line_bonus_percent=0, line_bonus_min=0)


def make_game(size, pieces, score=0, ft=None, difficulty="beginner", scoring=NO_BONUS):
    ft = ft or FakeTime()
    g = Game(difficulty, board=make_board(size, pieces), clock=Clock(ft), scoring=scoring)
    # Forzamos el estado de juego activo para probar reglas sueltas; el chequeo de fin
    # se prueba aparte llamando a _check_end().
    g.score = score
    g.status = Status.PLAYING
    g.final_time = None
    g.final_score = None
    g.clock.start()
    return g, ft


class BoardTests(unittest.TestCase):
    def test_sizes_and_single_hole(self):
        for name, size in DIFFICULTIES.items():
            b, _ = Board.generate(size, seed=1)
            self.assertEqual(b.count_pieces(), size * size - 1, name)

    def test_same_seed_same_board(self):
        a, _ = Board.generate(9, seed=42)
        b, _ = Board.generate(9, seed=42)
        self.assertEqual(a.grid, b.grid)

    def test_hole_is_random(self):
        holes = set()
        for seed in range(60):
            b, _ = Board.generate(3, seed=seed)
            holes.add([(x, y) for x in range(1, 4) for y in range(1, 4) if b.is_empty(x, y)][0])
        self.assertGreater(len(holes), 5)

    def test_generated_board_always_has_a_jump(self):
        for size in (3, 9, 12):
            for seed in range(300):
                b, _ = Board.generate(size, seed=seed)
                self.assertTrue(b.has_any_jump(), (size, seed))

    def test_new_game_never_starts_stuck(self):
        for seed in range(300):
            self.assertEqual(Game('beginner', seed=seed).status, Status.PLAYING)

    def test_avoid_recent_holes(self):
        recent = []
        for _ in range(8):
            b, _ = Board.generate(3, avoid=recent[-5:])
            h = b.hole()
            self.assertNotIn(h, recent[-5:])
            recent.append(h)

    def test_avoid_ignored_when_nothing_else_left(self):
        b, _ = Board.generate(3, seed=1)
        everything = [(x, y) for x in range(1, 4) for y in range(1, 4)]
        c, _ = Board.generate(3, seed=1, avoid=everything)
        self.assertIsNotNone(c.hole())

    def test_unseeded_returns_seed(self):
        b, seed = Board.generate(3)
        c, _ = Board.generate(3, seed=seed)
        self.assertEqual(b.grid, c.grid)

    def test_origin_is_bottom_left(self):
        b = make_board(3, [(1, 1)])
        self.assertTrue(b.has_piece(1, 1))
        self.assertEqual(b.scan_row(1), [1])
        self.assertEqual(b.scan_column(1), [1])

    def test_out_of_bounds(self):
        b = Board(3)
        self.assertFalse(b.has_piece(0, 1))
        self.assertFalse(b.is_empty(4, 1))


class JumpTests(unittest.TestCase):
    def test_valid_jump_right(self):
        g, _ = make_game(3, [(1, 1), (2, 1), (1, 3)])
        self.assertEqual(g.press_space(1, 1).kind, Result.SELECTED)
        r = g.press_space(3, 1)
        self.assertEqual(r.kind, Result.CLEARED)
        self.assertEqual(r.removed, (2, 1))
        self.assertTrue(g.board.has_piece(3, 1))
        self.assertFalse(g.board.has_piece(1, 1))
        self.assertFalse(g.board.has_piece(2, 1))
        self.assertEqual(g.score, SCORING.points_per_clear)

    def test_valid_jump_all_directions(self):
        for start, mid, end in [((3, 3), (2, 3), (1, 3)), ((1, 1), (1, 2), (1, 3)),
                                ((1, 3), (1, 2), (1, 1)), ((1, 1), (2, 1), (3, 1))]:
            g, _ = make_game(3, [start, mid, (3, 2)])
            g.press_space(*start)
            self.assertEqual(g.press_space(*end).kind, Result.CLEARED, (start, end))

    def test_diagonal_jump_invalid(self):
        g, _ = make_game(3, [(1, 1), (2, 2), (1, 3)])
        g.press_space(1, 1)
        r = g.press_space(3, 3)
        self.assertEqual(r.kind, Result.INVALID)
        self.assertEqual(r.return_to, (1, 1))
        self.assertIsNone(g.selected)

    def test_too_far_invalid(self):
        g, _ = make_game(4, [(1, 1), (2, 1), (3, 1)])
        g.press_space(1, 1)
        self.assertEqual(g.press_space(4, 1).kind, Result.INVALID)

    def test_middle_empty_invalid(self):
        g, _ = make_game(3, [(1, 1), (3, 3)])
        g.press_space(1, 1)
        self.assertEqual(g.press_space(3, 1).kind, Result.INVALID)

    def test_target_occupied_changes_selection(self):
        g, _ = make_game(3, [(1, 1), (2, 1), (3, 1)])
        g.press_space(1, 1)
        self.assertEqual(g.press_space(3, 1).kind, Result.RESELECTED)
        self.assertEqual(g.selected, (3, 1))

    def test_adjacent_drop_invalid(self):
        g, _ = make_game(3, [(1, 1), (2, 3)])
        g.press_space(1, 1)
        self.assertEqual(g.press_space(2, 1).kind, Result.INVALID)

    def test_space_on_empty_is_invalid(self):
        g, _ = make_game(3, [(1, 1), (2, 3)])
        self.assertEqual(g.press_space(3, 3).kind, Result.INVALID)

    def test_same_square_deselects(self):
        g, _ = make_game(3, [(1, 1), (2, 3)])
        g.press_space(1, 1)
        self.assertEqual(g.press_space(1, 1).kind, Result.DESELECTED)
        self.assertIsNone(g.selected)


class ShiftTests(unittest.TestCase):
    def test_shift_costs_points(self):
        g, _ = make_game(3, [(1, 1), (3, 3), (2, 3)], score=40)
        r = g.shift(1, 1, "right")
        self.assertEqual(r.kind, Result.SHIFTED)
        self.assertEqual(g.score, 40 - g.shift_base)
        self.assertTrue(g.board.has_piece(2, 1))
        self.assertFalse(g.board.has_piece(1, 1))

    def test_shift_without_points(self):
        g, _ = make_game(3, [(1, 1), (3, 3), (2, 3)], score=5)
        r = g.shift(1, 1, "right")
        self.assertEqual(r.kind, Result.NO_POINTS)
        self.assertEqual(g.score, 5)
        self.assertTrue(g.board.has_piece(1, 1))

    def test_shift_into_piece_or_wall_invalid(self):
        g, _ = make_game(3, [(1, 1), (2, 1), (3, 3)], score=100)
        self.assertEqual(g.shift(1, 1, "right").kind, Result.INVALID)
        self.assertEqual(g.shift(1, 1, "left").kind, Result.INVALID)
        self.assertEqual(g.shift(1, 1, "down").kind, Result.INVALID)
        self.assertEqual(g.score, 100)

    def test_shift_directions_use_y_up(self):
        g, _ = make_game(3, [(2, 2), (3, 3)], score=100)
        g.shift(2, 2, "up")
        self.assertTrue(g.board.has_piece(2, 3))

    def test_shift_cost_per_difficulty(self):
        expected = {"beginner": 10, "intermediate": 40, "advanced": 40, "expert": 50, "master": 60}
        for d, cost in expected.items():
            self.assertEqual(Game(d, seed=1).shift_cost, cost, d)

    def test_shift_keeps_selection_of_other_piece(self):
        g, _ = make_game(3, [(1, 1), (2, 1), (3, 3)], score=100)
        g.press_space(1, 1)
        g.shift(3, 3, "left")
        self.assertEqual(g.selected, (1, 1))

    def test_shift_moves_selection_with_selected_piece(self):
        g, _ = make_game(3, [(1, 1), (3, 3)], score=100)
        g.press_space(1, 1)
        g.shift(1, 1, "up")
        self.assertEqual(g.selected, (1, 2))


    def test_shift_cost_escalates(self):
        g, _ = make_game(5, [(1, 1), (1, 2), (5, 5)], score=1000)
        self.assertEqual(g.shift_cost, 10)
        g.shift(5, 5, "left")
        self.assertEqual(g.score, 990)
        self.assertEqual(g.shift_cost, 20)      # principiante: 10 + 100 % de 10
        g.shift(4, 5, "left")
        self.assertEqual(g.score, 970)
        self.assertEqual(g.shift_cost, 30)      # 10 + 200 % de 10

    def test_other_difficulties_escalate_25_percent(self):
        g, _ = make_game(5, [(1, 1), (1, 2), (5, 5)], score=1000, difficulty="intermediate")
        self.assertEqual(g.shift_cost, 40)
        g.shift(5, 5, "left")
        self.assertEqual(g.shift_cost, 50)      # 40 + 25 % de 40

    def test_invalid_shift_does_not_escalate(self):
        g, _ = make_game(5, [(1, 1), (1, 2), (5, 5)], score=1000)
        g.shift(1, 1, "left")
        g.shift(1, 1, "up")
        self.assertEqual(g.shifts_done, 0)
        self.assertEqual(g.shift_cost, 10)


class SelectionTests(unittest.TestCase):
    def test_cursor_can_wander_selection_stays(self):
        g, _ = make_game(3, [(1, 1), (2, 1), (3, 2)])
        g.press_space(1, 1)
        # El cursor es cosa de la interfaz; la selección no cambia por moverse.
        self.assertEqual(g.selected, (1, 1))
        self.assertEqual(g.board.has_piece(3, 2), True)
        self.assertEqual(g.selected, (1, 1))

    def test_space_on_another_piece_changes_selection(self):
        g, _ = make_game(3, [(1, 1), (2, 1), (3, 2)])
        g.press_space(1, 1)
        r = g.press_space(3, 2)
        self.assertEqual(r.kind, Result.RESELECTED)
        self.assertEqual(g.selected, (3, 2))
        self.assertEqual(g.score, 0)

    def test_deselect_method(self):
        g, _ = make_game(3, [(1, 1), (2, 1), (3, 2)])
        self.assertEqual(g.deselect().kind, Result.INVALID)
        g.press_space(1, 1)
        r = g.deselect()
        self.assertEqual(r.kind, Result.DESELECTED)
        self.assertEqual(r.return_to, (1, 1))
        self.assertIsNone(g.selected)

    def test_reselect_then_jump_works(self):
        g, _ = make_game(3, [(1, 1), (2, 1), (3, 2)])
        g.press_space(3, 2)
        g.press_space(1, 1)
        self.assertEqual(g.press_space(3, 1).kind, Result.CLEARED)

class EndTests(unittest.TestCase):
    def test_win_score_and_time_bonus(self):
        g, ft = make_game(3, [(1, 1), (2, 1), (3, 2)])
        # Reconstruimos con 4 piezas iniciales; las puntuaciones usan initial_pieces.
        self.assertEqual(g.initial_pieces, 3)
        g.press_space(1, 1)
        g.press_space(3, 1)
        self.assertEqual(g.status, Status.PLAYING)
        g.press_space(3, 1)
        ft.t = 12
        r = g.press_space(3, 3)
        self.assertEqual(r.kind, Result.CLEARED)
        self.assertEqual(g.status, Status.WON)
        self.assertEqual(g.pieces, 1)
        # 2 saltos = 20, victoria 5*3 = 15, bonus de tiempo 2*3 - 12//5 = 4
        self.assertEqual(g.final_score, 20 + 15 + 4)

    def test_time_bonus_never_negative(self):
        g, ft = make_game(3, [(1, 1), (2, 1), (3, 2)])
        ft.t = 100000
        self.assertEqual(g.time_bonus_now(), 0)

    def test_stuck_detected(self):
        # Dos piezas aisladas, sin saltos y sin puntos para desplazar.
        g, _ = make_game(5, [(1, 1), (5, 5), (1, 5)])
        g._check_end()
        self.assertEqual(g.status, Status.STUCK)

    def test_not_stuck_with_points_for_shift(self):
        g, _ = make_game(5, [(1, 1), (5, 5), (1, 5)], score=100)
        g._check_end()
        self.assertEqual(g.status, Status.PLAYING)

    def test_stuck_after_last_jump_spends_points(self):
        # Un salto deja piezas sin conexión y solo 10 puntos, menos que un desplazamiento: bloqueo.
        g, _ = make_game(5, [(1, 1), (2, 1), (5, 5), (1, 5)], difficulty="intermediate")
        g.press_space(1, 1)
        r = g.press_space(3, 1)
        self.assertEqual(r.status, Status.STUCK)

    def test_dead_board_always_means_not_enough_points(self):
        # Hay piezas y huecos, así que algún desplazamiento es físicamente posible; solo faltan puntos.
        g, _ = make_game(5, [(1, 1), (5, 5), (1, 5)])
        g._check_end()
        self.assertEqual(g.status, Status.STUCK)
        self.assertTrue(g.board.has_any_shift())
        self.assertLess(g.score, g.shift_cost)

    def test_actions_blocked_after_end(self):
        g, _ = make_game(3, [(1, 1), (2, 1), (3, 2)])
        for pos in [(1, 1), (3, 1), (3, 1), (3, 3)]:
            g.press_space(*pos)
        self.assertEqual(g.status, Status.WON)
        self.assertEqual(g.press_space(1, 1).kind, Result.GAME_ENDED)
        self.assertEqual(g.shift(1, 1, "up").kind, Result.GAME_ENDED)

    def test_final_time_frozen(self):
        g, ft = make_game(3, [(1, 1), (2, 1), (3, 2)])
        for pos in [(1, 1), (3, 1), (3, 1), (3, 3)]:
            g.press_space(*pos)
        t = g.elapsed()
        ft.t += 500
        self.assertEqual(g.elapsed(), t)


class LineBonusTests(unittest.TestCase):
    BONUS7 = Scoring(line_bonus_percent=0, line_bonus_min=7)

    def chain(self):
        return make_game(3, [(1, 1), (2, 1), (3, 2)], scoring=self.BONUS7)

    def test_columns_emptied_by_a_jump_pay_once_each(self):
        g, _ = self.chain()
        g.press_space(1, 1)
        r = g.press_space(3, 1)
        self.assertEqual(r.lines, [("column", 1), ("column", 2)])
        self.assertEqual(r.line_points, 14)
        self.assertEqual(r.points, 10 + 14)
        self.assertEqual(g.score, 24)

    def test_rows_and_columns_are_worth_the_same(self):
        g, _ = self.chain()
        g.press_space(1, 1)
        g.press_space(3, 1)
        g.press_space(3, 1)
        r = g.press_space(3, 3)
        self.assertEqual(r.lines, [("row", 1), ("row", 2)])
        self.assertEqual(r.line_points, 14)
        self.assertEqual(g.line_bonus, 7)

    def test_a_line_is_never_paid_twice(self):
        g, _ = self.chain()
        g.press_space(1, 1)
        g.press_space(3, 1)
        self.assertEqual(g._award_lines([(1, 1), (2, 1)]), ([], 0))

    def test_shifting_the_last_piece_out_of_a_line_pays_the_bonus(self):
        g, _ = make_game(3, [(1, 1), (3, 3)], score=100, scoring=self.BONUS7)
        r = g.shift(1, 1, "right")
        self.assertEqual(r.lines, [("column", 1)])
        self.assertEqual(r.points, 7 - g.shift_base)
        self.assertEqual(g.score, 100 + 7 - g.shift_base)

    def test_lines_empty_from_the_start_do_not_pay(self):
        g, _ = make_game(3, [(1, 1), (2, 1), (3, 1)], scoring=self.BONUS7, score=100)
        self.assertEqual(g.lines_awarded, set())
        g.shift(2, 1, "up")
        self.assertEqual(g.lines_awarded, set())     # filas 2 y 3 ya estaban vacías al empezar

    def test_bonus_can_save_the_game_from_a_dead_board(self):
        # Sin bonus esto sería un tablero muerto (10 puntos < 40 de un desplazamiento).
        scoring = Scoring(line_bonus_percent=0, line_bonus_min=40)
        g, _ = make_game(5, [(1, 1), (2, 1), (5, 5), (1, 5)], difficulty="intermediate", scoring=scoring)
        g.press_space(1, 1)
        r = g.press_space(3, 1)
        self.assertEqual(r.status, Status.PLAYING)

    def test_default_bonus_scales_with_the_board(self):
        s = SCORING
        values = {d: s.line_bonus(n, n * n - 1) for d, n in DIFFICULTIES.items()}
        self.assertEqual(values["beginner"], 5)             # el mínimo evita un bono mezquino
        self.assertEqual(values["intermediate"], 5)
        self.assertGreater(values["advanced"], values["intermediate"])
        self.assertGreater(values["expert"], values["advanced"])
        self.assertGreater(values["master"], values["expert"])
        # En conjunto, el bono de todas las líneas ronda el 10 % de los puntos del tablero.
        for d in ("advanced", "expert", "master"):
            n = DIFFICULTIES[d]
            total_lines = values[d] * (2 * n - 2)
            clear_points = s.points_per_clear * (n * n - 2)
            self.assertAlmostEqual(total_lines / clear_points, 0.10, delta=0.02, msg=d)


class MoveCounterTests(unittest.TestCase):
    def test_only_real_moves_count(self):
        g, _ = make_game(3, [(1, 1), (2, 1), (3, 2)], score=100)
        g.press_space(1, 1)
        g.deselect()
        g.press_space(1, 1)
        g.press_space(2, 3)                               # inválido
        self.assertEqual(g.moves_done, 0)
        g.press_space(1, 1)
        g.press_space(3, 1)                               # salto
        self.assertEqual(g.moves_done, 1)
        g.shift(3, 1, "left")                             # desplazamiento
        self.assertEqual(g.moves_done, 2)

    def test_run_id_and_moves_survive_save_and_load(self):
        g, _ = make_game(3, [(1, 1), (2, 1), (3, 2)])
        g.press_space(1, 1)
        g.press_space(3, 1)
        h = Game.from_dict(g.to_dict())
        self.assertEqual((h.run_id, h.moves_done), (g.run_id, 1))

    def test_each_game_has_its_own_run_id(self):
        self.assertNotEqual(Game("beginner", seed=1).run_id, Game("beginner", seed=1).run_id)


class PauseAndStatsTests(unittest.TestCase):
    def test_pause_stops_clock_and_blocks_moves(self):
        g, ft = make_game(3, [(1, 1), (2, 1), (3, 3)], score=0)
        ft.t = 10
        g.pause()
        ft.t = 50
        self.assertEqual(round(g.elapsed()), 10)
        self.assertEqual(g.press_space(1, 1).kind, Result.PAUSED)
        g.resume()
        ft.t = 55
        self.assertEqual(round(g.elapsed()), 15)

    def test_percent_cleared(self):
        g, _ = make_game(3, [(1, 1), (2, 1), (3, 2)])
        self.assertEqual(g.percent_cleared(), 0)
        g.press_space(1, 1)
        g.press_space(3, 1)
        self.assertEqual(g.percent_cleared(), 50)


class RandomPlayTests(unittest.TestCase):
    def test_random_games_keep_invariants(self):
        rng = random.Random(7)
        for difficulty in ("beginner", "intermediate", "advanced"):
            for seed in range(25):
                ft = FakeTime()
                g = Game(difficulty, seed=seed, clock=Clock(ft))
                size = g.board.size
                for _ in range(4000):
                    if g.status != Status.PLAYING:
                        break
                    before = g.pieces
                    x, y = rng.randint(1, size), rng.randint(1, size)
                    if rng.random() < 0.7 and g.board.jumps_from(x, y):
                        g.press_space(x, y)
                        dx, dy = rng.choice(g.board.jumps_from(x, y) or [(x, y)])
                        r = g.press_space(dx, dy)
                        if r.kind == Result.CLEARED:
                            self.assertEqual(g.pieces, before - 1)
                    else:
                        g.shift(x, y, rng.choice(["left", "right", "up", "down"]))
                        self.assertEqual(g.pieces, before)
                    self.assertGreaterEqual(g.score, 0)
                    ft.t += 1
                if g.status == Status.WON:
                    self.assertEqual(g.pieces, 1)
                if g.status == Status.STUCK:
                    self.assertFalse(g.board.has_any_jump())
                    self.assertFalse(g.can_shift_now())


if __name__ == "__main__":
    unittest.main()





