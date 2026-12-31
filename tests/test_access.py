"""Teclas de rescate (Ctrl+Mayús+V y Ctrl+Mayús+A): deben funcionar en cualquier pantalla y avisar con sonido,
porque quien las necesita puede estar sin voz o sin imagen."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ["SDL_VIDEODRIVER"] = "dummy"

import pygame  # noqa: E402

from test_app_game_smoke import frame, make_app  # noqa: E402
from test_core import FakeTime, make_game  # noqa: E402

from blindblock.engine.menu import Key  # noqa: E402
from blindblock.engine.textinput import TextInput  # noqa: E402
from blindblock.game.play import GameScreen  # noqa: E402
from blindblock.game.screens import MainMenu, OptionsMenu  # noqa: E402


class FakeReader:
    """Un lector de pantalla falso: anota lo que se le manda hablar."""

    def __init__(self):
        self.spoken = []

    def get_first_available_output(self):
        return self

    def speak(self, text, interrupt=True):
        self.spoken.append(text)

    def silence(self):
        pass


def combo(name):
    return Key(name=name, ctrl=True, shift=True)


class RescueKeyTests(unittest.TestCase):
    def setUp(self):
        self.app = make_app()
        self.saved = []
        self.app.settings.save = lambda: self.saved.append(True)
        self.reader = FakeReader()
        self.app.speech.backend = self.reader
        self.app.i18n.set_language("en")
        self.addCleanup(pygame.quit)
        self.addCleanup(self.app.audio.close)

    def test_ctrl_shift_a_turns_on_speech_and_visual_mode_and_saves(self):
        self.app.push(MainMenu())
        self.app.settings["speech"] = False
        self.app.settings["visual_mode"] = False
        self.app.speech.enabled = False
        self.app.handle_key(combo("a"))
        self.assertTrue(self.app.settings["speech"])
        self.assertTrue(self.app.settings["visual_mode"])
        self.assertTrue(self.app.speech.enabled)
        self.assertEqual(self.reader.spoken[-1], "Screen reader speech and visual mode turned on.")
        self.assertTrue(self.saved)

    def test_it_never_switches_things_off_so_pressing_it_twice_is_safe(self):
        self.app.push(MainMenu())
        self.app.handle_key(combo("a"))                              # ya estaba todo activo
        self.assertEqual(self.reader.spoken[-1], "Screen reader speech and visual mode were already on.")
        self.app.handle_key(combo("a"))
        self.assertTrue(self.app.settings["speech"])
        self.assertTrue(self.app.settings["visual_mode"])

    def test_it_fixes_only_the_part_that_was_broken(self):
        self.app.push(MainMenu())
        self.app.settings["speech"] = False                          # el caso de la voz muda
        self.app.speech.enabled = False
        self.app.handle_key(combo("a"))
        self.assertTrue(self.app.speech.enabled)
        self.assertTrue(self.reader.spoken)                          # y se oye el aviso en el mismo momento
        self.app.settings["visual_mode"] = False                     # el caso de la pantalla apagada
        self.app.handle_key(combo("a"))
        self.assertTrue(self.app.settings["visual_mode"])

    def test_it_plays_a_sound_so_it_can_be_noticed_without_speech(self):
        self.app.push(MainMenu())
        played = []
        self.app.play = played.append
        self.app.settings["speech"] = False
        self.app.speech.enabled = False
        self.app.handle_key(combo("a"))
        self.assertEqual(played, ["menu_select"])

    def test_it_works_in_a_game_and_in_a_text_field_without_typing_anything(self):
        self.app.push(MainMenu())
        game, _ = make_game(3, [(1, 1), (2, 1), (3, 2)])
        self.app.push(GameScreen("beginner", game=game, now=FakeTime()))
        self.app.settings["visual_mode"] = False
        before = game.selected
        self.app.handle_key(combo("a"))
        self.assertTrue(self.app.settings["visual_mode"])
        self.assertEqual(game.selected, before)
        self.app.pop(resume=False)
        self.app.push(TextInput("options.player_name", "Ana"))
        self.app.settings["speech"] = False
        self.app.handle_key(combo("a"))
        self.assertEqual(self.app.top.value, "Ana")                  # no escribió ninguna letra
        self.assertTrue(self.app.settings["speech"])

    def test_the_plain_letter_a_and_shift_a_alone_do_not_trigger_it(self):
        self.app.push(MainMenu())
        self.app.settings["visual_mode"] = False
        self.app.handle_key(Key(name="a", char="a"))
        self.app.handle_key(Key(name="a", char="a", shift=True))
        self.assertFalse(self.app.settings["visual_mode"])

    def test_with_visual_mode_off_the_screen_tells_how_to_turn_it_back_on(self):
        self.assertIn("Control, Shift and A", self.app.t("visual.off_text"))
        self.app.i18n.set_language("es")
        self.assertIn("Control, Mayús y A", self.app.t("visual.off_text"))

    def test_turning_speech_or_visual_off_from_options_says_how_to_turn_them_on(self):
        self.app.push(MainMenu())
        self.app.push(OptionsMenu())
        self.app.top.index = 1                                       # Voz del lector de pantalla
        self.app.handle_key(Key(name="enter"))
        self.assertFalse(self.app.settings["speech"])
        self.assertIn("Control, Shift and A", " ".join(self.reader.spoken))
        self.reader.spoken.clear()
        self.app.settings["speech"] = True
        self.app.speech.enabled = True
        self.app.top.index = 5                                       # Modo visual
        self.app.handle_key(Key(name="enter"))
        self.assertFalse(self.app.settings["visual_mode"])
        self.assertIn("Control, Shift and A", " ".join(self.reader.spoken))


class MutedReaderHintTests(unittest.TestCase):
    def setUp(self):
        self.app = make_app()
        self.reader = FakeReader()
        self.app.speech.backend = self.reader
        self.app.i18n.set_language("en")
        self.addCleanup(pygame.quit)
        self.addCleanup(self.app.audio.close)

    def test_a_running_reader_with_the_game_muted_hears_the_hint_once_on_start(self):
        self.app.settings["speech"] = False
        self.app.speech.enabled = False
        self.app.run(MainMenu(), frames=2)
        hints = [s for s in self.reader.spoken if "turned off in the game" in s]
        self.assertEqual(len(hints), 1)
        self.assertNotIn("Main menu", " ".join(self.reader.spoken))      # lo demás sí respeta el silencio

    def test_no_hint_when_speech_is_on_or_when_there_is_no_reader(self):
        self.app.run(MainMenu(), frames=2)
        self.assertFalse([s for s in self.reader.spoken if "turned off" in s])
        app2 = make_app()
        self.addCleanup(app2.audio.close)
        app2.settings["speech"] = False
        app2.speech.enabled = False
        app2.speech.backend = None
        app2.run(MainMenu(), frames=2)                                    # no falla ni habla con nadie
        self.assertFalse(app2.speech.reader_active)


if __name__ == "__main__":
    unittest.main()
