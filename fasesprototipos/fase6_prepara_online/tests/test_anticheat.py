import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ["SDL_VIDEODRIVER"] = "dummy"

from test_core import FakeTime, make_game  # noqa: E402
from test_engine import FakeApp, press  # noqa: E402

from blindblock.core.game import Game  # noqa: E402
from blindblock.engine.anticheat import AntiCheat, find_cheat_tools  # noqa: E402
from blindblock.game.play import GameScreen  # noqa: E402


class DetectorTests(unittest.TestCase):
    def test_known_tools_are_found_by_process_name(self):
        for exe in ("cheatengine-x86_64.exe", "CheatEngine-x86_64-SSE4-AVX2.exe", "ArtMoney.exe", "WeMod.exe"):
            self.assertEqual(find_cheat_tools([exe], []), [exe])

    def test_ordinary_programs_are_not_flagged(self):
        names = ["chrome.exe", "nvda.exe", "Code.exe", "python.exe", "claude.exe", "explorer.exe"]
        self.assertEqual(find_cheat_tools(names, ["Claude", "Documento - Word", "Terminal"]), [])

    def test_renamed_cheat_engine_is_found_by_its_window_title(self):
        self.assertEqual(find_cheat_tools(["x.exe"], ["Cheat Engine 7.5"]), ["Cheat Engine 7.5"])

    def test_a_browser_tab_about_the_topic_is_not_a_false_positive(self):
        titles = ["Cheat Engine - Wikipedia - Google Chrome", "descargar cheat engine", "Cheat Engine tutorial"]
        self.assertEqual(find_cheat_tools([], titles), [])

    def test_the_real_scan_runs_and_finds_nothing_here(self):
        self.assertIsInstance(find_cheat_tools(), list)


class AntiCheatPollingTests(unittest.TestCase):
    def test_polls_only_every_interval(self):
        clock, calls = FakeTime(), []
        guard = AntiCheat(interval=5, scanner=lambda: calls.append(1) or ["cheatengine.exe"], now=clock)
        self.assertEqual(guard.poll(), ["cheatengine.exe"])
        self.assertEqual(guard.poll(), [])
        clock.t = 4.9
        self.assertEqual(guard.poll(), [])
        clock.t = 5.1
        self.assertEqual(guard.poll(), ["cheatengine.exe"])
        self.assertEqual(len(calls), 2)

    def test_disabled_never_scans(self):
        guard = AntiCheat(enabled=False, scanner=lambda: self.fail("no debía escanear"))
        self.assertEqual(guard.poll(force=True), [])


class ProtectedScoreTests(unittest.TestCase):
    def test_score_behaves_like_a_normal_number(self):
        g = Game("beginner", seed=1)
        g.score += 10
        g.score -= 3
        self.assertEqual(g.score, 7)
        self.assertFalse(g.tampered)

    def test_the_score_is_not_stored_as_is(self):
        g = Game("beginner", seed=1)
        g.score = 1234
        self.assertNotIn(1234, (g._s1, g._s2))

    def test_editing_one_copy_is_noticed(self):
        g = Game("beginner", seed=1)
        g.score = 50
        g._s1 ^= 0x55                                     # lo que haría quien edite la memoria
        g.score
        self.assertTrue(g.tampered)

    def test_roundtrip_keeps_a_valid_score(self):
        g, _ = make_game(3, [(1, 1), (2, 1), (3, 2)], score=77)
        self.assertEqual(Game.from_dict(g.to_dict()).score, 77)


class GuardStub:
    def __init__(self, found=None):
        self.found, self.polls = found or [], 0

    def poll(self, force=False):
        self.polls += 1
        return self.found


def playing_screen(guard):
    app = FakeApp()
    app.anticheat = guard
    app.shutdown = []
    app.shutdown_in = lambda s: app.shutdown.append(s)
    game, _ = make_game(3, [(1, 1), (2, 1), (3, 2)])
    screen = GameScreen("beginner", game=game, now=FakeTime())
    app.push(screen)
    app.said.clear()
    return app, screen, game


class GameReactionTests(unittest.TestCase):
    def test_a_detected_tool_stops_the_game_and_schedules_the_exit(self):
        app, screen, game = playing_screen(GuardStub(["cheatengine-x86_64.exe"]))
        screen.update(app)
        self.assertEqual(screen.state, "cheat")
        self.assertEqual(app.said[-1], "A cheating tool was detected, so the game will close now.")
        self.assertEqual(app.shutdown, [5.0])
        screen.update(app)
        self.assertEqual(app.shutdown, [5.0])               # solo una vez

    def test_input_is_ignored_after_detection(self):
        app, screen, game = playing_screen(GuardStub(["artmoney.exe"]))
        screen.update(app)
        score, cursor = game.score, screen.cursor
        press(app, "space", "right", "enter")
        self.assertEqual((game.score, screen.cursor), (score, cursor))

    def test_a_clean_machine_keeps_playing(self):
        guard = GuardStub()
        app, screen, game = playing_screen(guard)
        screen.update(app)
        self.assertEqual(screen.state, "playing")
        self.assertGreaterEqual(guard.polls, 1)

    def test_a_tampered_score_triggers_the_same_reaction(self):
        app, screen, game = playing_screen(GuardStub())
        game._s1 ^= 1
        game.score
        screen.update(app)
        self.assertEqual(screen.state, "cheat")

    def test_a_tampered_win_is_not_recorded(self):
        app, screen, game = playing_screen(GuardStub())
        press(app, "space", "right", "right", "space")
        game._s1 ^= 1
        game.score
        press(app, "space", "up", "up", "space")
        self.assertEqual(app.records.top("beginner"), [])


class FocusAndCrashTests(unittest.TestCase):
    def test_losing_focus_pauses_the_game(self):
        app, screen, game = playing_screen(GuardStub())
        screen.on_focus_lost(app)
        self.assertEqual(screen.state, "paused")
        self.assertFalse(game.clock.running)
        self.assertIn("The window lost focus, so the game was paused. Press P to resume.", app.said)

    def test_losing_focus_does_nothing_when_already_paused_or_in_a_prompt(self):
        app, screen, game = playing_screen(GuardStub())
        press(app, "p")
        app.audio.events.clear()
        screen.on_focus_lost(app)
        self.assertEqual(app.audio.events, [])

    def test_a_crash_is_logged_spoken_and_closes_cleanly(self):
        from blindblock.engine.app import App
        from blindblock.engine.menu import Menu, Item
        try:
            app = App(userdata_dir=tempfile.mkdtemp(), dev=True)
        except Exception as e:
            raise unittest.SkipTest(f"sin audio: {e}")
        app.speech.enabled = False

        class Boom(Menu):
            def update(self, app):
                raise RuntimeError("fallo de prueba")

        app.run(Boom("t", [Item("x")]), frames=5, crash_pause=0)
        self.assertIsNotNone(app.crashed)
        self.assertIn("fallo de prueba", app.crashed)
        self.assertEqual(app.speech.log[-1], app.t("error.crash"))
        with open(os.path.join(app.history_path.rsplit(os.sep, 1)[0], "crash.log"), encoding="utf-8") as f:
            self.assertIn("RuntimeError: fallo de prueba", f.read())


if __name__ == "__main__":
    unittest.main()