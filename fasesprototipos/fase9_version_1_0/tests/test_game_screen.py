import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from test_core import FakeTime, make_game  # noqa: E402
from test_engine import FakeApp, press  # noqa: E402

from blindblock.core.game import Status  # noqa: E402
from blindblock.engine.menu import Item, Key, Menu  # noqa: E402
from blindblock.game.play import EndMenu, GameScreen, LeaveGameMenu, SaveSlotMenu  # noqa: E402

CHAIN = [(1, 1), (2, 1), (3, 2)]      # dos saltos ganan: (1,1)->(3,1) y luego (3,1)->(3,3)


class Base(Menu):
    """Pantalla de abajo en la pila, para comprobar a dónde se vuelve."""

    def __init__(self):
        super().__init__("base", [Item("x")])


def start(pieces=CHAIN, score=0, size=3, cursor=(1, 1), difficulty="beginner", scoring=None):
    app = FakeApp()
    app.push(Base())
    kwargs = {"scoring": scoring} if scoring else {}
    game, _ = make_game(size, pieces, score=score, difficulty=difficulty, **kwargs)
    clock = FakeTime()
    screen = GameScreen("beginner", game=game, now=clock)
    app.push(screen)
    screen.cursor = cursor
    app.audio.events.clear()
    app.said.clear()
    return app, screen, game, clock


def keys(app, *seq):
    for item in seq:
        if isinstance(item, Key):
            app.top.on_key(app, item)
        else:
            press(app, item)


class SpawnAndLoadingTests(unittest.TestCase):
    def test_player_spawns_on_the_hole(self):
        for _ in range(30):
            app = FakeApp()
            clock = FakeTime()
            screen = GameScreen("beginner", now=clock)
            app.push(screen)
            self.assertEqual(screen.state, "loading")
            self.assertIn("loading", app.audio.events)
            clock.t += 5
            screen.update(app)
            self.assertEqual(screen.state, "playing")
            board = screen.game.board
            holes = [(x, y) for x in range(1, 4) for y in range(1, 4) if board.is_empty(x, y)]
            self.assertEqual(holes, [screen.cursor])
            self.assertIn(("ensure", "game"), app.audio.music_calls)

    def test_start_message_has_size_pieces_and_position(self):
        app = FakeApp()
        clock = FakeTime()
        screen = GameScreen("intermediate", now=clock)
        app.push(screen)
        clock.t += 5
        screen.update(app)
        x, y = screen.cursor
        self.assertEqual(app.said[-1], f"9 by 9 board, 80 pieces. You start at {x}, {y}.")

    def test_input_blocked_while_loading_and_escape_leaves(self):
        app = FakeApp()
        app.push(Base())
        screen = GameScreen("beginner", now=FakeTime())
        app.push(screen)
        before = screen.cursor
        press(app, "right", "space", "enter")
        self.assertEqual(screen.cursor, before)
        press(app, "escape")
        self.assertIsInstance(app.top, Base)

    def test_hole_history_avoids_recent_holes(self):
        app = FakeApp()
        seen = []
        for _ in range(5):
            clock = FakeTime()
            screen = GameScreen("beginner", now=clock)
            app.push(screen)
            clock.t += 5
            screen.update(app)
            seen.append(screen.cursor)
            app.stack.pop()
        self.assertEqual(len(set(seen)), 5)


class MovementTests(unittest.TestCase):
    def test_step_sounds(self):
        app, screen, g, _ = start()
        keys(app, "right")
        self.assertEqual(app.audio.events[-1], "tile")        # (2,1) tiene pieza
        keys(app, "up")
        self.assertEqual(app.audio.events[-1], "empty")       # (2,2) está vacío
        keys(app, "left", "left")
        self.assertEqual(app.audio.events[-1], "border")      # fuera del tablero
        self.assertEqual(screen.cursor, (1, 2))

    def test_up_increases_y(self):
        app, screen, g, _ = start()
        keys(app, "up")
        self.assertEqual(screen.cursor, (1, 2))
        keys(app, "down", "down")
        self.assertEqual(app.audio.events[-1], "border")
        self.assertEqual(screen.cursor, (1, 1))

    def test_ctrl_arrows_go_to_edges(self):
        app, screen, g, _ = start(cursor=(2, 2))
        keys(app, Key("right", ctrl=True))
        self.assertEqual(screen.cursor, (3, 2))
        keys(app, Key("right", ctrl=True))
        self.assertEqual(app.audio.events[-1], "border")
        keys(app, Key("up", ctrl=True), Key("left", ctrl=True))
        self.assertEqual(screen.cursor, (1, 3))
        keys(app, Key("down", ctrl=True))
        self.assertEqual(screen.cursor, (1, 1))

    def test_coordinates_announced_only_when_enabled(self):
        app, screen, g, _ = start()
        keys(app, "right")
        self.assertEqual(app.said, [])
        keys(app, "v")
        self.assertEqual(app.said[-1], "Coordinate announcements on")
        keys(app, "right")
        self.assertEqual(app.said[-1], "3, 1")
        keys(app, "o")
        self.assertEqual(app.said[-1], "3, 1")
        keys(app, "v")
        self.assertEqual(app.said[-1], "Coordinate announcements off")


class SelectionTests(unittest.TestCase):
    def test_selection_persists_and_special_step_sound(self):
        app, screen, g, _ = start()
        keys(app, "space")
        self.assertEqual(app.audio.events[-1], "select")
        keys(app, "right", "right", "up", "down", "left", "left")
        self.assertEqual(g.selected, (1, 1))
        self.assertEqual(app.audio.events[-1], "selected_step")

    def test_x_and_g_find_the_selected_piece(self):
        app, screen, g, _ = start()
        keys(app, "x")
        self.assertEqual(app.said[-1], "No piece selected")
        keys(app, "space", "right", "right", "x")
        self.assertEqual(app.said[-1], "Selected piece at 1, 1")
        keys(app, "g")
        self.assertEqual(screen.cursor, (1, 1))

    def test_space_on_other_piece_changes_selection(self):
        app, screen, g, _ = start()
        keys(app, "space", "right", "space")
        self.assertEqual(g.selected, (2, 1))
        self.assertEqual(app.audio.events[-1], "select")

    def test_escape_deselects_before_quit_prompt(self):
        app, screen, g, _ = start()
        keys(app, "space", "escape")
        self.assertIsNone(g.selected)
        self.assertEqual(app.audio.events[-1], "deselect")
        self.assertIs(app.top, screen)
        keys(app, "escape")
        self.assertIsInstance(app.top, LeaveGameMenu)


class MoveTests(unittest.TestCase):
    def test_jump_clears_piece_and_scores(self):
        app, screen, g, _ = start()
        keys(app, "space", "right", "right", "space")
        self.assertEqual(app.audio.events[-1], "clear")
        self.assertEqual(g.score, 10)
        self.assertFalse(g.board.has_piece(2, 1))

    def test_invalid_drop_returns_cursor_to_selected_piece(self):
        app, screen, g, _ = start()
        keys(app, "space", "up", "up", "space")
        self.assertEqual(app.audio.events[-1], "invalid")
        self.assertEqual(screen.cursor, (1, 1))
        self.assertIsNone(g.selected)

    def test_shift_prompt_and_move(self):
        app, screen, g, _ = start(pieces=[(1, 1), (3, 3)], score=100)
        keys(app, "enter")
        self.assertEqual(app.audio.events[-1], "shift_warn")
        self.assertEqual(app.said[-1], "Move piece to:")
        keys(app, "up")
        self.assertEqual(app.audio.events[-1], "shift")
        self.assertEqual(screen.cursor, (1, 2))
        self.assertEqual(g.score, 100 - g.shift_base)
        self.assertFalse(screen.shift_mode)

    def test_shift_announces_direction_for_every_arrow(self):
        for name, end_cell in (("up", (2, 3)), ("down", (2, 1)), ("left", (1, 2)), ("right", (3, 2))):
            app, screen, g, _ = start(pieces=[(2, 2), (3, 3)], score=100, cursor=(2, 2))
            keys(app, "enter", name)
            self.assertEqual(app.audio.events[-1], "shift", name)
            self.assertEqual(app.said[-1], name)
            self.assertEqual(screen.cursor, end_cell)

    def test_direction_then_coordinates_when_enabled(self):
        app, screen, g, _ = start(pieces=[(2, 2), (3, 3)], score=100, cursor=(2, 2))
        keys(app, "v", "enter", "left")
        self.assertEqual(app.said[-2:], ["left", "1, 2"])

    def test_invalid_shift_does_not_announce_direction(self):
        app, screen, g, _ = start(pieces=[(1, 1), (1, 2), (3, 3)], score=100)
        keys(app, "enter", "up")
        self.assertNotEqual(app.said[-1], "up")

    def test_shift_into_a_piece_is_invalid(self):
        app, screen, g, _ = start(pieces=[(1, 1), (1, 2), (3, 3)], score=100)
        keys(app, "enter", "up")
        self.assertEqual(app.audio.events[-1], "invalid")
        self.assertEqual(g.score, 100)
        self.assertEqual(screen.cursor, (1, 1))

    def test_shift_without_points_explains_cost(self):
        app, screen, g, _ = start(pieces=[(1, 1), (3, 3)], score=0)
        keys(app, "enter")
        self.assertEqual(app.audio.events[-1], "invalid")
        self.assertEqual(app.said[-1], "Not enough points. Moving a piece costs 10.")
        self.assertFalse(screen.shift_mode)

    def test_shift_prompt_escape_cancels(self):
        app, screen, g, _ = start(pieces=[(1, 1), (3, 3)], score=100)
        keys(app, "enter", "escape")
        self.assertEqual(app.audio.events[-1], "shift_cancel")
        self.assertFalse(screen.shift_mode)
        self.assertIs(app.top, screen)

    def test_enter_on_empty_square_is_invalid(self):
        app, screen, g, _ = start(pieces=[(1, 1), (3, 3)], score=100, cursor=(2, 2))
        keys(app, "enter")
        self.assertEqual(app.audio.events[-1], "invalid")
        self.assertFalse(screen.shift_mode)

    def test_other_keys_ignored_inside_shift_prompt(self):
        app, screen, g, _ = start(pieces=[(1, 1), (3, 3)], score=100)
        keys(app, "enter", "space", "p", "o")
        self.assertTrue(screen.shift_mode)
        self.assertEqual(screen.state, "playing")


class InfoKeyTests(unittest.TestCase):
    def test_time_score_progress(self):
        app, screen, g, _ = start()
        g.score = 20
        g.clock.source.t = 65
        keys(app, "t")
        self.assertEqual(app.said[-1], "1 minute and 5 seconds")
        keys(app, "s")
        self.assertEqual(app.said[-1], "20 points")
        keys(app, "b")
        self.assertEqual(app.said[-1], "0 percent cleared, 3 pieces left")

    def test_time_plurals(self):
        app, screen, g, _ = start()
        g.clock.source.t = 1
        keys(app, "t")
        self.assertEqual(app.said[-1], "1 second")
        g.clock.source.t = 120
        keys(app, "t")
        self.assertEqual(app.said[-1], "2 minutes")

    def test_scan_row_plays_every_square_in_order(self):
        app, screen, g, clock = start(cursor=(1, 1))
        keys(app, "r")
        for _ in range(5):
            clock.t += 1
            screen.update(app)
        self.assertEqual(app.audio.events, ["tile", "tile", "empty"])      # (1,1) (2,1) (3,1)
        self.assertEqual(screen.scan_queue, [])

    def test_scan_column_and_cancel_on_move(self):
        app, screen, g, clock = start(cursor=(3, 1))
        keys(app, "c")
        self.assertEqual(len(screen.scan_queue), 3)
        keys(app, "left")
        self.assertEqual(screen.scan_queue, [])

    def test_scan_announces_counts_when_enabled(self):
        app, screen, g, clock = start(cursor=(1, 1))
        keys(app, "v", "r")
        self.assertEqual(app.said[-1], "Row 1, 2 pieces")


class LineAnnouncementTests(unittest.TestCase):
    def test_cleared_columns_are_announced_with_points(self):
        from blindblock.core.config import Scoring
        app, screen, g, _ = start(scoring=Scoring(line_bonus_percent=0, line_bonus_min=5))
        keys(app, "space", "right", "right", "space")
        self.assertEqual(app.audio.events[-1], "clear")
        self.assertEqual(app.said[-2:], ["Column 1 cleared, plus 5 points", "Column 2 cleared, plus 5 points"])
        self.assertEqual(g.score, 20)

    def test_no_announcement_without_cleared_lines(self):
        app, screen, g, _ = start()
        keys(app, "space", "right", "right", "space")
        self.assertEqual(app.said, [])


class PauseTests(unittest.TestCase):
    def test_pause_blocks_play_and_resume_restores(self):
        app, screen, g, clock = start()
        g.clock.source.t = 10
        keys(app, "p")
        self.assertEqual(screen.state, "paused")
        self.assertEqual(app.audio.events[-1], "pause")
        self.assertIn(("pause", "game"), app.audio.music_calls)
        g.clock.source.t = 50
        self.assertEqual(round(g.elapsed()), 10)
        keys(app, "right", "space")
        self.assertEqual(screen.cursor, (1, 1))
        self.assertIsNone(g.selected)
        clock.t += 3
        screen.update(app)
        self.assertIn(("play", "pause"), app.audio.music_calls)
        keys(app, "t")
        self.assertEqual(app.said[-1], "10 seconds")
        keys(app, "p")
        self.assertEqual(screen.state, "playing")
        self.assertEqual(app.audio.events[-1], "resume")
        self.assertIn(("stop", "pause"), app.audio.music_calls)
        self.assertIn(("resume", "game"), app.audio.music_calls)
        keys(app, "right")
        self.assertEqual(screen.cursor, (2, 1))

    def test_pause_music_waits_for_the_pause_sound(self):
        app, screen, g, clock = start()
        keys(app, "p")
        screen.update(app)
        self.assertNotIn(("play", "pause"), app.audio.music_calls)
        keys(app, "p")
        clock.t += 10
        screen.update(app)
        self.assertNotIn(("play", "pause"), app.audio.music_calls)


class QuitTests(unittest.TestCase):
    def test_escape_again_keeps_playing_and_resumes_the_clock(self):
        app, screen, g, _ = start()
        g.clock.source.t = 10
        keys(app, "escape")
        self.assertIsInstance(app.top, LeaveGameMenu)
        self.assertEqual(app.top.current().text(), "Keep playing")
        self.assertFalse(g.clock.running)                  # el reloj se detiene mientras hay un menú encima
        g.clock.source.t = 100
        keys(app, "escape")
        self.assertIs(app.top, screen)
        self.assertEqual(app.said[-1], "Back in the game")
        self.assertTrue(g.clock.running)
        self.assertEqual(round(g.elapsed()), 10)           # los 90 segundos del menú no cuentan

    def test_n_leaves_without_saving(self):
        app, screen, g, _ = start()
        keys(app, "escape", "n")
        self.assertIsInstance(app.top, Base)
        self.assertEqual(app.saves.summary(1)["status"], "empty")

    def test_leave_menu_offers_saving_first(self):
        app, screen, g, _ = start()
        keys(app, "escape", "y")
        self.assertIsInstance(app.top, SaveSlotMenu)
        self.assertEqual(app.said[-1].split(".")[0], "Save game")

    def test_save_and_leave(self):
        app, screen, g, _ = start()
        g.score = 30
        keys(app, "right", "escape", "y", "2")
        self.assertIsInstance(app.top, Base)
        self.assertEqual(app.audio.events[-1], "save_ok")
        self.assertIn("Game saved in slot 2", app.said)
        s = app.saves.summary(2)
        self.assertEqual((s["status"], s["score"], s["pieces"]), ("ok", 30, 3))

    def test_f5_quick_save_returns_to_the_game(self):
        app, screen, g, _ = start()
        keys(app, "right", "f5")
        self.assertIsInstance(app.top, SaveSlotMenu)
        keys(app, "3")
        self.assertIs(app.top, screen)
        self.assertEqual(app.saves.summary(3)["status"], "ok")
        keys(app, "right")
        self.assertEqual(screen.cursor, (3, 1))             # se puede seguir jugando

    def test_save_slot_menu_navigation_and_enter(self):
        app, screen, g, _ = start()
        keys(app, "f5", "down", "down", "enter")
        self.assertEqual(app.saves.summary(3)["status"], "ok")
        self.assertEqual(app.saves.summary(1)["status"], "empty")

    def test_escape_in_slot_menu_goes_back_to_the_game(self):
        app, screen, g, _ = start()
        keys(app, "escape", "y", "escape")
        self.assertIs(app.top, screen)

    def test_slot_text_describes_existing_saves(self):
        app, screen, g, _ = start()
        keys(app, "f5", "2")
        keys(app, "f5")
        self.assertEqual(app.top.items[0].text(), "Slot 1, empty")
        self.assertIn("Slot 2, Beginner, 0 seconds, 3 pieces, 0 points", app.top.items[1].text())

    def test_pause_state_is_kept_through_the_save_menu(self):
        app, screen, g, _ = start()
        keys(app, "p", "f5", "1")
        self.assertEqual(screen.state, "paused")
        self.assertFalse(g.clock.running)

    def test_h_reports_the_record(self):
        app, screen, g, _ = start()
        keys(app, "h")
        self.assertEqual(app.said[-1], "No record yet")
        app.records.add("beginner", "Ana", 120, 30.0)
        keys(app, "h")
        self.assertEqual(app.said[-1], "Record: 120 points, by Ana")

class EndTests(unittest.TestCase):
    def win(self, app):
        keys(app, "space", "right", "right", "space")          # (1,1) -> (3,1)
        keys(app, "space", "up", "up", "space")                # (3,1) -> (3,3)

    def test_win_flow(self):
        app, screen, g, clock = start()
        g.clock.source.t = 12
        self.win(app)
        self.assertEqual(g.status, Status.WON)
        self.assertEqual(screen.state, "ended")
        self.assertIn("win", app.audio.events)
        self.assertIsInstance(app.top, EndMenu)
        self.assertTrue(app.said[-1].startswith("You won! Score 39."), app.said[-1])
        self.assertIn("12 seconds", app.said[-1])

    def test_result_sound_is_cut_on_the_first_key_in_the_end_menu(self):
        app, screen, g, _ = start()
        self.win(app)
        before = getattr(app.audio, "effects_stopped", 0)
        keys(app, "down")
        after_first = app.audio.effects_stopped
        self.assertEqual(after_first, before + 1)
        keys(app, "up", "down")
        self.assertEqual(app.audio.effects_stopped, after_first)       # solo la primera tecla lo corta

    def test_win_then_play_again(self):
        app, screen, g, _ = start()
        self.win(app)
        keys(app, "enter")
        self.assertIsInstance(app.top, GameScreen)
        self.assertIsNot(app.top, screen)
        self.assertEqual(app.top.difficulty, "beginner")
        self.assertEqual(len(app.stack), 2)

    def test_win_then_main_menu(self):
        app, screen, g, _ = start()
        self.win(app)
        keys(app, "down", "enter")
        self.assertEqual(len(app.stack), 1)
        self.assertIsInstance(app.top, Base)

    def test_stuck_ends_with_no_moves_sound(self):
        app, screen, g, _ = start(pieces=[(1, 1), (2, 1), (5, 5), (1, 5)], size=5, difficulty="intermediate")
        keys(app, "space", "right", "right", "space")
        self.assertEqual(g.status, Status.STUCK)
        self.assertIn("no_moves", app.audio.events)
        self.assertTrue(app.said[-1].startswith("Dead board."), app.said[-1])
        self.assertIn("not enough points", app.said[-1])

    def test_input_ignored_after_end(self):
        app, screen, g, _ = start()
        self.win(app)
        score = g.score
        screen.on_key(app, Key("space", char=""))
        self.assertEqual(g.score, score)


if __name__ == "__main__":
    unittest.main()
