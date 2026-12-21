import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from test_core import FakeTime, make_game  # noqa: E402
from test_engine import FakeApp, press  # noqa: E402

from blindblock.core.game import Game  # noqa: E402
from blindblock.engine.menu import Key  # noqa: E402
from blindblock.engine.textinput import TextInput  # noqa: E402
from blindblock.game.play import EndMenu, GameScreen  # noqa: E402
from blindblock.game.screens import LoadMenu, MainMenu, OptionsMenu, RecordsList, ScoresMenu  # noqa: E402


def typed(app, text):
    for ch in text:
        name = "space" if ch == " " else ch.lower()
        app.top.on_key(app, Key(name=name, char=ch.lower(), text=ch))


def saved_game(app, slot=1, cursor=(2, 2), difficulty="intermediate", jumps=2):
    g = Game(difficulty, seed=4, clock=None)
    n = g.board.size
    done = 0
    while done < jumps:
        for x in range(1, n + 1):
            for y in range(1, n + 1):
                targets = g.board.jumps_from(x, y)
                if targets:
                    g.press_space(x, y)
                    g.press_space(*targets[0])
                    done += 1
                    break
            else:
                continue
            break
    app.saves.save(slot, g, cursor)
    return g


class MainMenuKeysTests(unittest.TestCase):
    def test_h_speaks_records_and_v_the_version(self):
        app = FakeApp()
        app.push(MainMenu())
        press(app, "h")
        self.assertEqual(app.said[-1], "No records yet")
        app.records.add("beginner", "Ana", 120, 30.0)
        app.records.add("expert", "Beto", 900, 300.0)
        app.top.on_key(app, Key("h", char="h"))
        self.assertEqual(app.said[-1], "Beginner: 120, Expert: 900")
        app.top.on_key(app, Key("v", char="v"))
        self.assertRegex(app.said[-1], r"^Blindblock version \d+\.\d+\.\d+$")


class LoadMenuTests(unittest.TestCase):
    def setUp(self):
        self.app = FakeApp()
        self.app.push(MainMenu())
        self.app.push(LoadMenu())

    def test_lists_five_slots_with_their_state(self):
        self.assertEqual(len(self.app.top.items), 5)
        self.assertEqual(self.app.said[-1].split(". ")[-1], "Slot 1, empty")
        saved_game(self.app, slot=2)
        self.assertIn("Slot 2, Intermediate", self.app.top.items[1].text())

    def test_loading_an_empty_slot_says_so(self):
        press(self.app, "enter")
        self.assertEqual(self.app.said[-1], "That slot is empty.")
        self.assertEqual(self.app.audio.events[-1], "invalid")
        self.assertIsInstance(self.app.top, LoadMenu)

    def test_number_key_loads_the_slot_and_resumes_where_you_were(self):
        g = saved_game(self.app, slot=3, cursor=(4, 5))
        self.app.top.on_key(self.app, Key("3", char="3", text="3"))
        screen = self.app.top
        self.assertIsInstance(screen, GameScreen)
        self.assertTrue(screen.loaded)
        self.assertEqual(screen.cursor, (4, 5))
        self.assertEqual(screen.game.pieces, g.pieces)
        self.assertEqual(screen.game.score, g.score)
        self.assertEqual(screen.state, "playing")
        self.assertIn(f"Game loaded. {g.pieces} pieces, {g.score} points. You are at 4, 5.", self.app.said)
        self.assertEqual(self.app.said[-1], "This saved game is now used. Make a move before saving again.")
        self.assertEqual(len(self.app.stack), 2)            # la partida reemplazó al menú de carga

    def test_a_saved_game_loads_only_once(self):
        saved_game(self.app, slot=1)
        press(self.app, "enter")
        self.assertIsInstance(self.app.top, GameScreen)
        self.assertEqual(self.app.saves.summary(1)["status"], "empty")
        self.app.stack.pop()
        self.app.push(LoadMenu())
        press(self.app, "enter")
        self.assertEqual(self.app.said[-1], "That slot is empty.")

    def test_restored_copy_is_refused(self):
        import shutil
        saved_game(self.app, slot=1)
        path = os.path.join(self.app.saves.folder, "slot1.json")
        shutil.copy(path, path + ".bak")
        press(self.app, "enter")
        shutil.copy(path + ".bak", path)
        self.app.stack.pop()
        self.app.push(LoadMenu())
        self.assertIn("already loaded", self.app.top.items[0].text())
        press(self.app, "enter")
        self.assertEqual(self.app.said[-1], "That saved game was already loaded and cannot be loaded again.")

    def test_damaged_save_is_reported(self):
        saved_game(self.app, slot=1)
        path = os.path.join(self.app.saves.folder, "slot1.json")
        with open(path, "a", encoding="utf-8") as f:
            f.write("basura")
        self.assertEqual(self.app.top.items[0].text(), "Slot 1, damaged")
        press(self.app, "enter")
        self.assertEqual(self.app.said[-1], "That saved game is damaged and cannot be loaded.")

    def test_saving_then_loading_keeps_the_elapsed_time(self):
        app = FakeApp()
        app.push(MainMenu())
        ft = FakeTime()
        game, _ = make_game(9, [(1, 1), (2, 1), (5, 5)], ft=ft)
        game.difficulty = "intermediate"
        ft.t = 75
        app.saves.save(4, game, (1, 1))
        app.push(LoadMenu())
        app.top.on_key(app, Key("4", char="4", text="4"))
        self.assertAlmostEqual(app.top.game.elapsed(), 75, delta=1)


class ReloadForFreeScreenTests(unittest.TestCase):
    def setUp(self):
        self.app = FakeApp()
        self.app.push(MainMenu())
        saved_game(self.app, slot=1, cursor=(4, 5))
        self.app.push(LoadMenu())
        press(self.app, "enter")
        self.screen = self.app.top
        self.assertIsInstance(self.screen, GameScreen)

    def play_one_move(self):
        g = self.screen.game
        n = g.board.size
        for x in range(1, n + 1):
            for y in range(1, n + 1):
                targets = g.board.jumps_from(x, y)
                if targets:
                    g.press_space(x, y)
                    g.press_space(*targets[0])
                    return

    def test_f5_right_after_loading_is_refused_with_an_explanation(self):
        press(self.app, "f5")
        self.assertIs(self.app.top, self.screen)
        self.assertEqual(self.app.said[-1], "This position was already loaded from a save, so it can't be saved again. Make a move first.")
        self.assertEqual(self.app.audio.events[-1], "invalid")

    def test_f5_works_after_making_a_move(self):
        self.play_one_move()
        press(self.app, "f5")
        self.assertEqual(type(self.app.top).__name__, "SaveSlotMenu")

    def test_save_and_leave_is_refused_too_but_you_can_still_leave(self):
        press(self.app, "escape", "y")
        self.assertEqual(type(self.app.top).__name__, "LeaveGameMenu")
        self.assertIn("can't be saved again", self.app.said[-1])
        press(self.app, "n")
        self.assertIsInstance(self.app.top, MainMenu)

    def test_saving_the_same_position_twice_reports_the_replaced_copy(self):
        self.play_one_move()
        press(self.app, "f5", "2")
        press(self.app, "f5", "4")
        self.assertIn("Replaced the copy of this same position in slot 2.", self.app.said)
        self.assertEqual([self.app.saves.summary(n)["status"] for n in (2, 4)], ["empty", "ok"])


class ScoresTests(unittest.TestCase):
    def test_choose_difficulty_and_read_records(self):
        app = FakeApp()
        app.records.add("advanced", "Ana", 500, 125.0)
        app.records.add("advanced", "Beto", 700, 90.0)
        app.push(MainMenu())
        app.push(ScoresMenu())
        press(app, "down", "down", "enter")
        self.assertIsInstance(app.top, RecordsList)
        self.assertEqual(app.top.items[0].text(), "1. Beto, 700 points, 1 minute and 30 seconds")
        self.assertEqual(app.top.items[1].text(), "2. Ana, 500 points, 2 minutes and 5 seconds")
        self.assertTrue(app.said[-1].startswith("Advanced records"))

    def test_empty_difficulty(self):
        app = FakeApp()
        app.push(MainMenu())
        app.push(ScoresMenu())
        press(app, "enter")
        self.assertEqual(app.top.items[0].text(), "No records yet")

    def test_tampered_records_are_announced(self):
        app = FakeApp()
        app.records.tampered = True
        app.push(MainMenu())
        app.push(ScoresMenu())
        self.assertIn("edited or damaged", app.said[-1])


class PlayerNameTests(unittest.TestCase):
    def setUp(self):
        self.app = FakeApp()
        self.app.push(MainMenu())
        self.app.push(OptionsMenu())
        press(self.app, "end", "up")                        # "Player name" va justo antes de "Back"

    def test_option_shows_not_set_then_the_name(self):
        self.assertEqual(self.app.said[-1], "Player name, not set")

    def test_type_a_name_and_confirm(self):
        press(self.app, "enter")
        self.assertIsInstance(self.app.top, TextInput)
        self.assertIn("Current: empty", self.app.said[-1])
        typed(self.app, "Ana M")
        self.assertEqual(self.app.said[-2:], ["space", "M"])
        press(self.app, "enter")
        self.assertIsInstance(self.app.top, OptionsMenu)
        self.assertEqual(self.app.settings["player_name"], "Ana M")
        self.assertTrue(self.app.said[-1].endswith("Player name, Ana M"), self.app.said[-1])

    def test_backspace_says_what_was_deleted_and_escape_cancels(self):
        press(self.app, "enter")
        typed(self.app, "Zoe")
        press(self.app, "backspace")
        self.assertEqual(self.app.said[-1], "Deleted e")
        press(self.app, "escape")
        self.assertEqual(self.app.settings["player_name"], "")

    def test_names_have_a_length_limit(self):
        press(self.app, "enter")
        typed(self.app, "x" * 40)
        press(self.app, "enter")
        self.assertEqual(len(self.app.settings["player_name"]), 16)

    def test_control_keys_do_not_type(self):
        press(self.app, "enter")
        self.app.top.on_key(self.app, Key("c", ctrl=True, char="c", text="\x03"))
        press(self.app, "enter")
        self.assertEqual(self.app.settings["player_name"], "")


class RecordFlowTests(unittest.TestCase):
    WIN = ("space", "right", "right", "space", "space", "up", "up", "space")

    def win(self, name="", seed=None):
        from test_game_screen import keys, start
        app, screen, g, _ = start()
        app.settings["player_name"] = name
        if seed:
            seed(app)
        keys(app, *self.WIN)
        return app, g

    def test_a_win_is_recorded_with_the_default_name(self):
        app, g = self.win()
        self.assertIsInstance(app.top, EndMenu)
        best = app.records.best("beginner")
        self.assertEqual((best["name"], best["score"]), ("Player", g.final_score))
        self.assertIn("New record!", app.said[-1])

    def test_a_win_uses_the_player_name_and_reports_the_rank(self):
        app, g = self.win(name="Ana", seed=lambda a: a.records.add("beginner", "Champ", 10_000, 5.0))
        self.assertEqual([r["name"] for r in app.records.top("beginner")], ["Champ", "Ana"])
        self.assertIn("You are number 2 in the records.", app.said[-1])

    def test_a_dead_board_is_not_recorded(self):
        from test_game_screen import keys, start
        app, screen, g, _ = start(pieces=[(1, 1), (2, 1), (5, 5), (1, 5)], size=5, difficulty="intermediate")
        keys(app, "space", "right", "right", "space")
        self.assertEqual(app.records.top("intermediate"), [])

if __name__ == "__main__":
    unittest.main()
