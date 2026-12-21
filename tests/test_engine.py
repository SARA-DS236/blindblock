import atexit
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

from blindblock.data.records import Records  # noqa: E402
from blindblock.data.saves import SaveManager  # noqa: E402
from blindblock.data.settings import Settings, DEFAULTS  # noqa: E402
from blindblock.engine.i18n import I18n  # noqa: E402
from blindblock.engine.menu import Key  # noqa: E402
from blindblock.engine.sounds import EVENTS, MUSIC  # noqa: E402
from blindblock.game.screens import (ConfirmQuit, DifficultyMenu, MainMenu,  # noqa: E402
                                     OptionsMenu, LearnSounds)

LOCALES = os.path.join(ROOT, "locales")
SOUNDS = os.path.join(ROOT, "assets", "sounds")
MUSIC_DIR = os.path.join(ROOT, "assets", "music")


class FakeAudio:
    def __init__(self):
        self.streams, self.events, self.music_volume, self.effects_volume = {}, [], None, None
        self.music_calls = []

    def play_event(self, e, volume=1.0):
        self.events.append(e)
        return True

    def stop_effects(self):
        self.effects_stopped = getattr(self, "effects_stopped", 0) + 1

    def stop_music(self, track=None):
        self.music_calls.append(("stop", track))

    def play_music(self, track, restart=True):
        self.music_calls.append(("play", track))
        return True

    def pause_music(self, track):
        self.music_calls.append(("pause", track))

    def resume_music(self, track):
        self.music_calls.append(("resume", track))

    def duration(self, event):
        return 2.0

    def set_music_volume(self, v):
        self.music_volume = v

    def set_effects_volume(self, v):
        self.effects_volume = v


class FakeSpeech:
    enabled = True


class FakeApp:
    def __init__(self, language="en"):
        self.settings = Settings(None)
        self.settings["language"] = language
        self.i18n = I18n(LOCALES, language)
        self.audio = FakeAudio()
        self.speech = FakeSpeech()
        self.said, self.stack, self.quit_called, self.current_music = [], [], False, None
        self.hole_history = {}
        self.records = Records(None)
        tmp = tempfile.mkdtemp()
        atexit.register(shutil.rmtree, tmp, True)
        self.saves = SaveManager(os.path.join(tmp, "saves"))

    def t(self, key, **kw):
        return self.i18n.t(key, **kw)

    def say(self, text, interrupt=True):
        self.said.append(text)
        self.interrupts = getattr(self, "interrupts", [])
        self.interrupts.append(interrupt)

    def play(self, event, volume=1.0):
        self.audio.events.append(event)

    def push(self, screen):
        self.stack.append(screen)
        screen.on_enter(self)

    def pop(self, resume=True, message=None):
        self.stack.pop()
        if message is not None and self.stack:
            self.said.append(message)
            opener = getattr(self.stack[-1], "announce_open", None)
            if opener:
                opener(self, interrupt=False)
        elif resume and self.stack:
            self.stack[-1].on_resume(self)

    def replace(self, screen):
        self.stack.pop()
        self.push(screen)

    def save_history(self):
        pass

    def pop_to_root(self, message=None):
        del self.stack[1:]
        if message is not None:
            self.said.append(message)
            self.stack[-1].announce_open(self, interrupt=False)
        else:
            self.stack[-1].on_resume(self)

    def ensure_music(self, track):
        self.current_music = track
        self.audio.music_calls.append(("ensure", track))

    def quit(self):
        self.quit_called = True

    @property
    def top(self):
        return self.stack[-1]


def press(app, *names):
    for n in names:
        app.top.on_key(app, Key(name=n, char=n if len(n) == 1 else ""))


class I18nTests(unittest.TestCase):
    def test_languages_have_same_keys(self):
        tables = {}
        for code in ("en", "es"):
            with open(os.path.join(LOCALES, code + ".json"), encoding="utf-8") as f:
                tables[code] = json.load(f)
        self.assertEqual(set(tables["en"]), set(tables["es"]))

    def test_every_sound_event_has_a_label(self):
        i = I18n(LOCALES, "en")
        for e in EVENTS:
            self.assertNotEqual(i.t("sound." + e), "sound." + e, e)

    def test_translation_and_fallback(self):
        i = I18n(LOCALES, "es")
        self.assertEqual(i.t("menu.main.quit"), "Salir")
        self.assertEqual(i.t("no.such.key"), "no.such.key")
        i.set_language("zz")
        self.assertEqual(i.language, "en")
        self.assertEqual(i.t("menu.difficulty.item", name="Beginner", size=3), "Beginner, 3 by 3")


class AssetTests(unittest.TestCase):
    def test_all_sound_files_exist(self):
        missing = [n for n in EVENTS.values()
                   if not any(os.path.exists(os.path.join(SOUNDS, n + e)) for e in (".ogg", ".wav"))]
        self.assertEqual(missing, [])

    def test_all_music_files_exist(self):
        missing = [n for n in MUSIC.values()
                   if not any(os.path.exists(os.path.join(d, n + ".ogg")) for d in (MUSIC_DIR, SOUNDS))]
        self.assertEqual(missing, [])


class SettingsTests(unittest.TestCase):
    def test_roundtrip_and_unknown_keys(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.json")
            s = Settings(p)
            s["music_volume"] = 20
            s.save()
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
            data["junk"] = 1
            with open(p, "w", encoding="utf-8") as f:
                json.dump(data, f)
            s2 = Settings(p)
            self.assertEqual(s2["music_volume"], 20)
            self.assertNotIn("junk", s2.values)

    def test_corrupt_file_uses_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.json")
            with open(p, "w") as f:
                f.write("{no es json")
            self.assertEqual(Settings(p)["music_volume"], DEFAULTS["music_volume"])


class MenuTests(unittest.TestCase):
    def setUp(self):
        self.app = FakeApp()
        self.app.push(MainMenu())

    def test_open_announces_title_and_first_item(self):
        self.assertEqual(self.app.said[-1], "Main menu. Start game")

    def test_down_up_and_edges(self):
        press(self.app, "down")
        self.assertEqual(self.app.said[-1], "Play online")
        self.assertEqual(self.app.audio.events[-1], "menu_move")
        press(self.app, "up", "up")
        self.assertEqual(self.app.said[-1], "Start game")
        self.assertEqual(self.app.audio.events[-1], "border")
        press(self.app, "end")
        self.assertEqual(self.app.said[-1], "Quit")
        press(self.app, "down")
        self.assertEqual(self.app.audio.events[-1], "border")

    def test_enter_opens_difficulty_with_sizes(self):
        press(self.app, "enter")
        self.assertIsInstance(self.app.top, DifficultyMenu)
        press(self.app, "down", "down", "down", "down")
        self.assertEqual(self.app.said[-1], "Master, 32 by 32")

    def test_learn_game_sounds_is_in_main_menu_and_plays_every_event(self):
        press(self.app, "down", "down", "down", "down")
        self.assertEqual(self.app.said[-1], "Learn game sounds")
        press(self.app, "enter")
        self.assertIsInstance(self.app.top, LearnSounds)
        self.assertTrue(self.app.said[-1].startswith("Learn game sounds. Press Enter"))
        self.assertEqual(len(self.app.top.items), len(EVENTS) + 3 + 1)
        press(self.app, "enter")
        self.assertEqual(self.app.audio.events[-1], list(EVENTS)[0])
        press(self.app, "escape")
        self.assertIsInstance(self.app.top, MainMenu)

    def test_escape_goes_back_and_quit_flow(self):
        press(self.app, "enter", "escape")
        self.assertIsInstance(self.app.top, MainMenu)
        press(self.app, "escape")
        self.assertIsInstance(self.app.top, ConfirmQuit)
        press(self.app, "escape")
        self.assertIsInstance(self.app.top, MainMenu)
        self.assertFalse(self.app.quit_called)

    def test_quit_with_y_or_s_and_no_default(self):
        press(self.app, "escape")
        self.assertEqual(self.app.top.current().text(), "No")
        press(self.app, "enter")
        self.assertFalse(self.app.quit_called)
        press(self.app, "escape")
        press(self.app, "y")
        self.assertTrue(self.app.quit_called)

    def test_quit_chosen_from_the_menu_confirms_with_enter(self):
        press(self.app, "end", "enter")                      # el ítem "Salir"
        self.assertIsInstance(self.app.top, ConfirmQuit)
        self.assertEqual(self.app.top.current().text(), "Yes")
        press(self.app, "enter")
        self.assertTrue(self.app.quit_called)

    def test_quit_chosen_from_the_menu_can_be_cancelled_with_escape(self):
        press(self.app, "end", "enter", "escape")
        self.assertIsInstance(self.app.top, MainMenu)
        self.assertFalse(self.app.quit_called)

    def test_quit_by_escape_still_defaults_to_no(self):
        press(self.app, "escape", "enter")
        self.assertFalse(self.app.quit_called)

    def test_the_author_credit_is_in_the_main_menu_before_quit_and_does_nothing_for_now(self):
        press(self.app, "end", "up")
        self.assertEqual(self.app.said[-1], "This game was developed by Sara DS")
        self.assertEqual(self.app.top.items[-1].text(), "Quit")
        screens_before = len(self.app.stack)
        press(self.app, "enter")
        self.assertEqual(len(self.app.stack), screens_before)          # no abre nada ni cierra el juego
        self.assertFalse(self.app.quit_called)
        self.assertEqual(self.app.audio.events[-1], "menu_select")

    def test_the_author_credit_in_spanish(self):
        app = FakeApp("es")
        app.push(MainMenu())
        press(app, "end", "up")
        self.assertEqual(app.said[-1], "Este juego fue desarrollado por Sara DS")

    def test_spanish_labels(self):
        app = FakeApp("es")
        app.push(MainMenu())
        self.assertEqual(app.said[-1], "Menú principal. Empezar partida")


class OptionsTests(unittest.TestCase):
    def setUp(self):
        self.app = FakeApp()
        self.app.push(OptionsMenu())

    def goto(self, n):
        press(self.app, *(["down"] * n))

    def test_language_changes_labels_immediately(self):
        press(self.app, "right")
        self.assertEqual(self.app.settings["language"], "es")
        self.assertEqual(self.app.said[-1], "Idioma, Español")

    def test_speech_toggle_announces_before_silencing(self):
        self.goto(1)
        press(self.app, "enter")
        self.assertFalse(self.app.speech.enabled)
        self.assertEqual(self.app.said[-1], "Screen reader speech, off")
        press(self.app, "enter")
        self.assertTrue(self.app.speech.enabled)

    def test_volume_steps_and_limits(self):
        self.goto(3)
        press(self.app, "left")
        self.assertEqual(self.app.settings["music_volume"], 40)
        self.assertAlmostEqual(self.app.audio.music_volume, 0.4)
        for _ in range(10):
            press(self.app, "left")
        self.assertEqual(self.app.settings["music_volume"], 0)
        self.assertEqual(self.app.audio.events[-1], "border")

    def test_rival_alerts_cycle(self):
        self.goto(6)
        self.assertIn("sound and speech", self.app.said[-1])
        press(self.app, "right")
        self.assertEqual(self.app.settings["rival_alerts"], "off")

    def test_sound_lesson_is_not_in_options(self):
        texts = [i.text() for i in self.app.top.items]
        self.assertFalse(any("learn game sounds" in t.lower() or "sound test" in t.lower() for t in texts), texts)


class RealAudioTests(unittest.TestCase):
    """Usan OpenAL de verdad. Se omiten si no hay dispositivo de audio."""

    @classmethod
    def setUpClass(cls):
        from blindblock.engine.audio import Audio
        try:
            cls.audio = Audio(SOUNDS, MUSIC_DIR)
        except Exception as e:
            raise unittest.SkipTest(f"sin audio: {e}")

    @classmethod
    def tearDownClass(cls):
        cls.audio.close()

    def test_every_event_plays(self):
        for event in EVENTS:
            self.audio.stop_effects()
            self.assertTrue(self.audio.play_event(event), event)

    def test_event_gain_adjustments_are_applied(self):
        from blindblock.engine.sounds import GAIN
        a = self.audio
        a.set_effects_volume(1.0)
        for event, factor in GAIN.items():
            a.stop_effects()
            self.assertTrue(a.play_event(event))
            src = a.last_source[EVENTS[event]]
            self.assertAlmostEqual(a.al.get_gain(src), factor, places=3, msg=event)
        self.assertGreater(GAIN["tile"], 1.0)
        self.assertLess(GAIN["shift"], 1.0)

    def test_sources_allow_gain_above_one(self):
        import ctypes
        a = self.audio
        v = ctypes.c_float()
        a.al.lib.alGetSourcef(a.pool[0], 0x100E, ctypes.byref(v))      # AL_MAX_GAIN
        self.assertGreaterEqual(v.value, 1.6)

    def test_unknown_event_is_silent(self):
        self.assertFalse(self.audio.play_event("nope"))

    def test_music_stream_play_pause_resume_stop(self):
        a = self.audio
        self.assertTrue(a.play_music("menu"))
        for _ in range(30):
            a.update()
            time.sleep(0.01)
        self.assertTrue(a.al.is_playing(a.streams["menu"].src))
        a.pause_music("menu")
        self.assertFalse(a.al.is_playing(a.streams["menu"].src))
        a.resume_music("menu")
        self.assertTrue(a.al.is_playing(a.streams["menu"].src))
        a.stop_music()
        self.assertEqual(a.streams, {})

    def test_pause_music_found_in_sounds_folder(self):
        self.assertTrue(self.audio.play_music("pause"))
        self.audio.stop_music()


class VolumeKeysTests(unittest.TestCase):
    def test_f6_f7_music_and_shift_effects(self):
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        from blindblock.engine.app import App
        try:
            app = App(userdata_dir=tempfile.mkdtemp())
        except Exception as e:
            raise unittest.SkipTest(f"sin audio: {e}")
        app.settings.path = None
        app.settings["music_volume"], app.settings["effects_volume"] = 50, 100
        app.handle_key(Key("f6"))
        self.assertEqual(app.settings["music_volume"], 40)
        app.handle_key(Key("f7"))
        app.handle_key(Key("f7"))
        self.assertEqual(app.settings["music_volume"], 60)
        app.handle_key(Key("f6", shift=True))
        self.assertEqual(app.settings["effects_volume"], 90)
        self.assertAlmostEqual(app.audio.effects_volume, 0.9)
        for _ in range(12):
            app.handle_key(Key("f7", shift=True))
        self.assertEqual(app.settings["effects_volume"], 100)
        for _ in range(12):
            app.handle_key(Key("f6"))
        self.assertEqual(app.settings["music_volume"], 0)
        self.assertEqual(app.speech.log[-1], app.t("volume.muted"))
        app.audio.close()


class AppSmokeTests(unittest.TestCase):
    """Arranca la aplicación completa con vídeo ficticio y navega por los menús."""

    def test_app_runs_and_navigates(self):
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        import pygame
        from blindblock.engine.app import App
        try:
            app = App(userdata_dir=tempfile.mkdtemp())
        except Exception as e:
            raise unittest.SkipTest(f"sin audio: {e}")
        app.settings.path = None
        keys = [pygame.K_DOWN, pygame.K_UP, pygame.K_RETURN, pygame.K_ESCAPE,
                pygame.K_DOWN, pygame.K_DOWN, pygame.K_DOWN, pygame.K_DOWN, pygame.K_DOWN, pygame.K_RETURN,
                pygame.K_RIGHT, pygame.K_ESCAPE, pygame.K_F2, pygame.K_F1, pygame.K_F1]
        for k in keys:
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, unicode="", mod=0))
        from blindblock.game.screens import ConfirmQuit, MainMenu
        app.run(MainMenu(), quit_screen=ConfirmQuit, frames=40)
        self.assertTrue(any("Options" in s or "Opciones" in s for s in app.speech.log))


if __name__ == "__main__":
    unittest.main()
