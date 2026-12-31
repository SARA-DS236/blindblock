import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ["SDL_VIDEODRIVER"] = "dummy"

from test_core import FakeTime, make_game  # noqa: E402
from test_engine import FakeApp, press  # noqa: E402

from blindblock.engine.menu import Key  # noqa: E402
from blindblock.engine.quickhelp import QuickHelp, SECTIONS  # noqa: E402
from blindblock.game.play import GameScreen  # noqa: E402
from blindblock.game.screens import MainMenu  # noqa: E402


def game_app():
    app = FakeApp()
    app.push(MainMenu())
    game, _ = make_game(3, [(1, 1), (2, 1), (3, 2)], ft=FakeTime())
    screen = GameScreen("beginner", game=game, now=FakeTime())
    app.push(screen)
    app.said.clear()
    return app, screen, game


class QuickHelpTests(unittest.TestCase):
    def setUp(self):
        self.app = FakeApp()
        self.app.push(MainMenu())
        self.app.push(QuickHelp())

    def test_title_and_first_section_are_spoken(self):
        self.assertTrue(self.app.said[-2].startswith("Quick help."))
        self.assertTrue(self.app.said[-1].startswith("Goal."))

    def test_only_enter_advances_through_every_section(self):
        for _ in range(SECTIONS - 4):
            press(self.app, "enter")
        self.assertTrue(self.app.said[-1].startswith("Losing."))
        press(self.app, "enter")
        self.assertIn("mouse", self.app.said[-1].lower())            # la sección 9 explica el mouse
        press(self.app, "enter")
        self.assertIn("control, shift and a", self.app.said[-1].lower())   # la 10 explica la tecla de rescate
        press(self.app, "enter")
        self.assertIn("check for updates", self.app.said[-1].lower())      # la última explica las actualizaciones
        self.assertIsInstance(self.app.top, QuickHelp)
        press(self.app, "enter")                                   # pasada la última, se cierra
        self.assertIsInstance(self.app.top, MainMenu)
        self.assertIn("End of the quick help.", self.app.said)

    def test_space_and_ctrl_do_not_advance(self):
        # NVDA usa Ctrl para callar la voz: pulsarlo no debe cambiar de sección.
        spoken = len(self.app.said)
        for name in ("space", "left ctrl", "right ctrl"):
            self.assertFalse(self.app.top.on_key(self.app, Key(name)))
        self.assertEqual(len(self.app.said), spoken)
        self.assertEqual(self.app.top.index, 0)

    def test_changing_section_plays_the_discreet_wood_click(self):
        press(self.app, "enter")
        self.assertEqual(self.app.audio.events[-1], "help_next")
        press(self.app, "backspace")
        self.assertEqual(self.app.audio.events[-1], "help_next")

    def test_backspace_goes_back_and_r_repeats(self):
        press(self.app, "enter", "enter")
        self.assertTrue(self.app.said[-1].startswith("Jumping."))
        press(self.app, "backspace")
        self.assertTrue(self.app.said[-1].startswith("Moving."))
        press(self.app, "r")
        self.assertTrue(self.app.said[-1].startswith("Moving."))
        press(self.app, "backspace", "backspace")
        self.assertEqual(self.app.audio.events[-1], "border")

    def test_escape_exits(self):
        press(self.app, "escape")
        self.assertIsInstance(self.app.top, MainMenu)
        self.assertEqual(self.app.said[-1], "Quick help closed.")

    def test_every_section_exists_in_both_languages(self):
        for lang in ("en", "es"):
            app = FakeApp(lang)
            for i in range(1, SECTIONS + 1):
                self.assertNotEqual(app.t(f"help.{i}"), f"help.{i}", (lang, i))


class QuickHelpInGameTests(unittest.TestCase):
    def test_game_clock_stops_while_the_help_is_open(self):
        app, screen, game = game_app()
        game.clock.source.t = 10
        screen.open_help(app)
        self.assertIsInstance(app.top, QuickHelp)
        self.assertFalse(game.clock.running)
        game.clock.source.t = 200
        press(app, "escape")
        self.assertIs(app.top, screen)
        self.assertTrue(game.clock.running)
        self.assertEqual(round(game.elapsed()), 10)

    def test_a_paused_game_stays_paused_after_the_help(self):
        app, screen, game = game_app()
        press(app, "p")
        screen.open_help(app)
        press(app, "escape")
        self.assertEqual(screen.state, "paused")
        self.assertFalse(game.clock.running)


class RealAppHelpTests(unittest.TestCase):
    def make(self, anticheat=True):
        from blindblock.engine.app import App
        try:
            app = App(userdata_dir=tempfile.mkdtemp(), anticheat=anticheat)
        except Exception as e:
            raise unittest.SkipTest(f"sin audio: {e}")
        app.speech.enabled = False
        app.running = True
        return app

    def tearDown(self):
        import pygame
        self.app.audio.close()
        pygame.quit()

    def test_ctrl_f1_works_from_the_menu_and_plain_f1_still_mutes(self):
        self.app = app = self.make()
        app.push(MainMenu())
        app.handle_key(Key("f1", ctrl=True))
        self.assertIsInstance(app.top, QuickHelp)
        app.handle_key(Key("f1", ctrl=True))                       # no se abre dos veces
        self.assertEqual(sum(isinstance(s, QuickHelp) for s in app.screens), 1)
        app.handle_key(Key("escape"))
        app.settings["music_volume"] = 50
        app.handle_key(Key("f1"))
        self.assertEqual(app.settings["music_volume"], 0)

    def test_ctrl_f1_in_a_game_uses_the_games_own_opener(self):
        self.app = app = self.make()
        from blindblock.core.game import Game
        app.push(MainMenu())
        screen = GameScreen("beginner", game=Game("beginner", seed=2))
        app.push(screen)
        app.handle_key(Key("f1", ctrl=True))
        self.assertIsInstance(app.top, QuickHelp)
        self.assertFalse(screen.game.clock.running)

    def test_losing_window_focus_never_pauses_the_game(self):
        import pygame
        from blindblock.core.game import Game
        self.app = app = self.make()
        app.push(MainMenu())
        screen = GameScreen("beginner", game=Game("beginner", seed=3))
        app.push(screen)
        pygame.event.post(pygame.event.Event(pygame.WINDOWFOCUSLOST))
        app.process_events()
        self.assertEqual(screen.state, "playing")             # cambiar de ventana no pausa: para eso está P

    def test_the_anticheat_is_on_by_default(self):
        self.app = app = self.make()
        self.assertTrue(app.anticheat.enabled)


if __name__ == "__main__":
    unittest.main()
