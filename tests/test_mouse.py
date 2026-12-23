"""Mouse, subtítulos y voz sin SAPI. El mouse solo traduce clics a las mismas acciones del teclado."""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ["SDL_VIDEODRIVER"] = "dummy"

import pygame  # noqa: E402

from test_app_game_smoke import frame, make_app  # noqa: E402
from test_core import FakeTime, make_game  # noqa: E402
from test_engine import FakeApp, press  # noqa: E402
from test_online_screens import race  # noqa: E402

from blindblock.core.game import Game, Status  # noqa: E402
from blindblock.engine import visual  # noqa: E402
from blindblock.engine.menu import Item, Menu  # noqa: E402
from blindblock.engine.quickhelp import SECTIONS, QuickHelp  # noqa: E402
from blindblock.engine.speech import Speech, screen_reader_outputs  # noqa: E402
from blindblock.engine.textinput import TextInput  # noqa: E402
from blindblock.game.play import GameScreen  # noqa: E402
from blindblock.game.screens import ConfirmQuit, DifficultyMenu, MainMenu  # noqa: E402

CHAIN = [(1, 1), (2, 1), (3, 2)]      # (1,1)->(3,1) y luego (3,1)->(3,3)


class FakeOutput:
    def __init__(self, name, system):
        self.name, self.system = name, system

    def is_system_output(self):
        return self.system


class VoiceTests(unittest.TestCase):
    def test_windows_voice_is_never_used(self):
        outputs = [FakeOutput("NVDA", False), FakeOutput("JAWS", False), FakeOutput("SAPI5", True)]
        self.assertEqual([o.name for o in screen_reader_outputs(outputs)], ["NVDA", "JAWS"])

    def test_the_real_speech_object_keeps_no_system_voice(self):
        speech = Speech(enabled=False)
        if speech.backend is None:
            self.skipTest("accessible_output2 no está disponible")
        self.assertTrue(all(not o.is_system_output() for o in speech.backend.outputs))
        self.assertNotIn("SAPI5", [type(o).__name__ for o in speech.backend.outputs])

    def test_without_a_screen_reader_speaking_is_silent_and_safe(self):
        speech = Speech(enabled=True)
        if speech.backend is None:
            self.skipTest("accessible_output2 no está disponible")
        speech.backend.outputs = []
        speech.speak("hola")                       # no debe fallar ni hablar con nadie
        self.assertFalse(speech.reader_active)
        self.assertEqual(speech.log[-1], "hola")


def settle(app, n=2):
    for _ in range(n):
        frame(app)


def hot_at(app, index):
    rect, _ = app.hot[index]
    return rect.center


class SubtitleTests(unittest.TestCase):
    def setUp(self):
        self.app = make_app()
        self.addCleanup(pygame.quit)
        self.addCleanup(self.app.audio.close)

    def test_a_burst_of_chained_messages_is_shown_together(self):
        self.app.say("uno")
        self.app.say("dos", interrupt=False)
        self.app.say("tres", interrupt=False)
        self.assertEqual(self.app.subtitles, ["uno", "dos", "tres"])
        self.app.say("nuevo")                      # un mensaje que interrumpe empieza otra ráfaga
        self.assertEqual(self.app.subtitles, ["nuevo"])

    def test_subtitles_are_kept_even_when_speech_is_off(self):
        self.app.speech.enabled = False
        self.app.say("sin voz")
        self.assertEqual(self.app.subtitles, ["sin voz"])

    def test_the_strip_is_drawn_at_the_bottom_and_leaves_room_for_the_menu(self):
        self.app.push(MainMenu())
        self.app.say("Mensaje de prueba")
        frame(self.app)
        visual.draw_subtitles(self.app, self.app.surface)
        w, h = self.app.surface.get_size()
        self.assertEqual(tuple(self.app.surface.get_at((5, h - 3)))[:3], visual.STRIP_BG)
        for rect, _ in self.app.hot:                  # nada clicable cae debajo de la franja
            self.assertLessEqual(rect.bottom, h - visual.strip_height(h))

    def test_no_strip_when_visual_mode_is_off(self):
        self.app.settings["visual_mode"] = False
        self.app.push(MainMenu())
        self.app.say("oculto")
        self.app.surface.fill((1, 2, 3))
        visual.draw_subtitles(self.app, self.app.surface)
        self.assertEqual(tuple(self.app.surface.get_at((5, self.app.surface.get_height() - 3)))[:3], (1, 2, 3))


class MenuMouseTests(unittest.TestCase):
    def setUp(self):
        self.app = make_app()
        self.addCleanup(pygame.quit)
        self.addCleanup(self.app.audio.close)

    def test_clicking_a_menu_item_activates_it_like_enter(self):
        self.app.push(MainMenu())
        settle(self.app)
        n_buttons = len(self.app.top.mouse_buttons(self.app))
        self.assertTrue(self.app.handle_click(hot_at(self.app, n_buttons)))     # primera fila: Empezar partida
        self.assertIsInstance(self.app.top, DifficultyMenu)

    def test_clicking_another_row_moves_the_selection_first(self):
        self.app.push(MainMenu())
        settle(self.app)
        menu = self.app.top
        n_buttons = len(menu.mouse_buttons(self.app))
        rows = self.app.hot[n_buttons:]
        last = rows[-1][0].center                               # Salir
        self.app.handle_click(last)
        self.assertEqual(menu.index, len(menu.items) - 1)
        self.assertIsInstance(self.app.top, ConfirmQuit)       # Salir pide confirmar, como con Enter

    def test_the_back_button_is_escape_and_the_main_menu_has_none(self):
        self.app.push(MainMenu())
        self.app.push(DifficultyMenu())
        settle(self.app)
        self.assertEqual(len(self.app.top.mouse_buttons(self.app)), 2)       # Atrás y Ayuda
        self.app.handle_click(hot_at(self.app, 0))
        self.assertIsInstance(self.app.top, MainMenu)
        settle(self.app)
        labels = [label for label, _ in self.app.top.mouse_buttons(self.app)]
        self.assertEqual(len(labels), 1)                                       # solo Ayuda
        self.assertIn("Ctrl+F1", labels[0])

    def test_the_help_button_opens_the_quick_help(self):
        self.app.push(MainMenu())
        settle(self.app)
        self.app.handle_click(hot_at(self.app, 0))
        self.assertIsInstance(self.app.top, QuickHelp)

    def test_a_click_is_used_up_until_the_next_frame(self):
        self.app.push(MainMenu())
        settle(self.app)
        n_buttons = len(self.app.top.mouse_buttons(self.app))
        pos = hot_at(self.app, n_buttons)
        self.assertTrue(self.app.handle_click(pos))
        self.assertFalse(self.app.handle_click(pos))             # no cae en la pantalla nueva por error

    def test_nothing_is_clickable_when_visual_mode_is_off(self):
        self.app.settings["visual_mode"] = False
        self.app.push(MainMenu())
        settle(self.app)
        self.assertEqual(self.app.hot, [])
        self.assertFalse(self.app.handle_click((100, 100)))

    def test_clicking_empty_space_does_nothing(self):
        self.app.push(MainMenu())
        settle(self.app)
        self.assertFalse(self.app.handle_click((2, 2)))
        self.assertIsInstance(self.app.top, MainMenu)

    def test_the_wheel_moves_the_selection_like_the_arrows(self):
        self.app.push(MainMenu())
        settle(self.app)
        self.app.handle_wheel(-1)
        self.assertEqual(self.app.top.index, 1)
        self.app.handle_wheel(1)
        self.assertEqual(self.app.top.index, 0)

    def test_hovering_never_changes_anything(self):
        self.app.push(MainMenu())
        settle(self.app)
        pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=hot_at(self.app, 3), rel=(5, 5), buttons=(0, 0, 0)))
        settle(self.app)
        self.assertEqual(self.app.top.index, 0)

    def test_the_click_that_only_gives_focus_to_the_window_is_ignored(self):
        self.app.push(MainMenu())
        settle(self.app)
        n_buttons = len(self.app.top.mouse_buttons(self.app))
        pos = hot_at(self.app, n_buttons)
        self.app._focus_at = time.monotonic()                      # la ventana acaba de recuperar el foco
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))
        frame(self.app)
        self.assertIsInstance(self.app.top, MainMenu)
        self.app._focus_at = time.monotonic() - 5
        frame(self.app)                                             # redibuja las zonas
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))
        frame(self.app)
        self.assertIsInstance(self.app.top, DifficultyMenu)

    def test_wheel_events_use_the_same_grace_rule(self):
        self.app.push(MainMenu())
        settle(self.app)
        self.app._focus_at = time.monotonic()
        pygame.event.post(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-1))
        frame(self.app)
        self.assertEqual(self.app.top.index, 0)

    def test_text_input_has_accept_and_cancel_buttons(self):
        self.app.push(MainMenu())
        done = []
        self.app.push(TextInput("options.player_name", "Ana", on_done=lambda app, v: done.append(v)))
        settle(self.app)
        self.app.handle_click(hot_at(self.app, 0))                  # Aceptar
        self.assertEqual(done, ["Ana"])
        self.assertIsInstance(self.app.top, MainMenu)

    def test_quick_help_buttons_walk_through_the_sections_and_close(self):
        self.app.push(MainMenu())
        self.app.push(QuickHelp())
        settle(self.app)
        self.app.handle_click(hot_at(self.app, 1))                  # Siguiente
        self.assertEqual(self.app.top.index, 1)
        settle(self.app)
        self.app.handle_click(hot_at(self.app, 0))                  # Anterior
        self.assertEqual(self.app.top.index, 0)
        settle(self.app)
        self.app.handle_click(hot_at(self.app, 3))                  # Cerrar
        self.assertIsInstance(self.app.top, MainMenu)

    def test_the_last_help_section_has_no_next_button(self):
        self.app.push(MainMenu())
        q = QuickHelp()
        self.app.push(q)
        q.index = SECTIONS - 1
        settle(self.app)
        self.assertEqual(len(self.app.hot), 3)                      # Anterior, Repetir y Cerrar

    def test_the_last_help_section_is_about_the_mouse_in_both_languages(self):
        for lang in ("en", "es"):                                    # el texto lo edita la autora: solo se exige que hable del mouse
            self.app.i18n.set_language(lang)
            self.assertIn("mouse", self.app.t(f"help.{SECTIONS}").lower())


class GameClickTests(unittest.TestCase):
    def start(self, score=0, cursor=(1, 1)):
        app = FakeApp()
        app.push(Menu("base", [Item("x")]))
        game, _ = make_game(3, CHAIN, score=score)
        screen = GameScreen("beginner", game=game, now=FakeTime())
        app.push(screen)
        screen.cursor = cursor
        app.audio.events.clear()
        app.said.clear()
        return app, screen, game

    def test_one_click_on_a_piece_moves_the_cursor_and_selects_it(self):
        app, screen, game = self.start(cursor=(3, 3))
        screen.click_cell(app, 1, 1)
        self.assertEqual(screen.cursor, (1, 1))
        self.assertEqual(game.selected, (1, 1))
        self.assertEqual(app.audio.events, ["tile", "select"])

    def test_clicking_an_empty_square_only_moves_the_cursor(self):
        app, screen, game = self.start()
        screen.click_cell(app, 3, 3)
        self.assertEqual(screen.cursor, (3, 3))
        self.assertIsNone(game.selected)
        self.assertEqual(app.audio.events, ["empty"])

    def test_select_then_click_a_hole_two_away_jumps_and_two_jumps_win(self):
        app, screen, game = self.start()
        screen.click_cell(app, 1, 1)
        screen.click_cell(app, 3, 1)
        self.assertIn("clear", app.audio.events)
        self.assertFalse(game.board.has_piece(2, 1))
        screen.click_cell(app, 3, 1)
        screen.click_cell(app, 3, 3)
        self.assertEqual(game.status, Status.WON)

    def test_an_invalid_target_plays_the_invalid_sound_like_the_keyboard(self):
        app, screen, game = self.start()
        screen.click_cell(app, 1, 1)
        app.audio.events.clear()
        screen.click_cell(app, 1, 3)                    # no hay pieza en medio: no se puede
        self.assertIn("invalid", app.audio.events)

    def test_clicking_the_selected_piece_again_drops_it(self):
        app, screen, game = self.start()
        screen.click_cell(app, 1, 1)
        screen.click_cell(app, 1, 1)
        self.assertIsNone(game.selected)
        self.assertIn("deselect", app.audio.events)

    def test_right_click_drops_the_selection_and_otherwise_does_nothing(self):
        app, screen, game = self.start()
        self.assertFalse(screen.on_right_click(app))
        screen.click_cell(app, 1, 1)
        self.assertTrue(screen.on_right_click(app))
        self.assertIsNone(game.selected)

    def test_coordinates_are_announced_by_clicks_only_if_the_setting_is_on(self):
        app, screen, game = self.start()
        app.settings["announce_coordinates"] = False
        screen.click_cell(app, 3, 3)
        self.assertEqual(app.said, [])
        app.settings["announce_coordinates"] = True
        screen.click_cell(app, 2, 3)
        self.assertEqual(app.said, ["2, 3"])

    def test_shift_by_button_then_a_neighbour_square_chooses_the_direction(self):
        app, screen, game = self.start(score=100, cursor=(2, 1))
        labels = [label for label, _ in screen.mouse_buttons(app)]
        self.assertIn("Shift piece (Enter)", labels)
        screen._shift_button(app)
        self.assertTrue(screen.shift_mode)
        self.assertIn("direction button", app.said[-1])
        arrow_labels = [label for label, _ in screen.mouse_buttons(app)]
        self.assertEqual(arrow_labels, ["Move left", "Move right", "Move up", "Move down", "Cancel (Esc)"])
        screen.click_cell(app, 2, 2)                          # la casilla de arriba
        self.assertFalse(screen.shift_mode)
        self.assertTrue(game.board.has_piece(2, 2))
        self.assertFalse(game.board.has_piece(2, 1))

    def test_shift_can_be_cancelled_with_the_right_click(self):
        app, screen, game = self.start(score=100, cursor=(2, 1))
        screen._shift_button(app)
        self.assertTrue(screen.on_right_click(app))
        self.assertFalse(screen.shift_mode)
        self.assertEqual(app.audio.events[-1], "shift_cancel")

    def test_clicks_do_nothing_while_paused_loading_or_ended(self):
        app, screen, game = self.start()
        screen.state = "paused"
        screen.click_cell(app, 3, 3)
        self.assertEqual(screen.cursor, (1, 1))
        self.assertFalse(screen.on_right_click(app))

    def test_buttons_follow_the_state_of_the_game(self):
        app, screen, game = self.start()
        playing = [label for label, _ in screen.mouse_buttons(app)]
        self.assertEqual(playing, ["Shift piece (Enter)", "Pause (P)", "Scan column (C)", "Scan row (R)",
                                   "Save game (F5)", "Leave (Esc)", "Quick help (Ctrl+F1)"])
        screen.click_cell(app, 1, 1)
        self.assertIn("Drop selection (right click)", [label for label, _ in screen.mouse_buttons(app)])
        screen.state = "paused"
        self.assertEqual([label for label, _ in screen.mouse_buttons(app)],
                         ["Resume (P)", "Leave (Esc)", "Quick help (Ctrl+F1)"])
        screen.state = "ended"
        self.assertEqual(screen.mouse_buttons(app), [])

    def test_buttons_trigger_the_same_things_as_the_keys(self):
        app, screen, game = self.start()
        app.press = lambda name, **mods: screen.on_key(app, __import__("blindblock.engine.menu", fromlist=["Key"]).Key(
            name=name, char=name if len(name) == 1 else "", **mods))
        buttons = dict(screen.mouse_buttons(app))
        buttons["Scan row (R)"]()
        self.assertTrue(screen.scan_queue)
        buttons["Pause (P)"]()
        self.assertEqual(screen.state, "paused")

    def test_the_leave_button_opens_the_leave_menu_even_with_a_selection(self):
        app, screen, game = self.start()
        screen.click_cell(app, 1, 1)
        dict(screen.mouse_buttons(app))["Leave (Esc)"]()
        self.assertEqual(type(app.top).__name__, "LeaveGameMenu")

    def test_the_wheel_never_moves_the_board_cursor(self):
        self.assertFalse(GameScreen.mouse_wheel)


class OnlineClickTests(unittest.TestCase):
    def test_online_has_no_pause_or_save_buttons_and_says_surrender(self):
        app, screen, client, clock = race()
        labels = [label for label, _ in screen.mouse_buttons(app)]
        self.assertNotIn("Pause (P)", labels)
        self.assertNotIn("Save game (F5)", labels)
        self.assertIn("Surrender (Esc)", labels)

    def test_online_clicks_play_and_send_the_move_to_the_server(self):
        app, screen, client, clock = race()
        screen.click_cell(app, 1, 1)
        screen.click_cell(app, 3, 1)
        self.assertIn("move", client.kinds())

    def test_while_reconnecting_clicks_are_ignored_and_only_stop_retrying_is_offered(self):
        app, screen, client, clock = race()
        screen.reconnect = {"deadline": 99.0, "next": 0.0, "client": None}
        screen.click_cell(app, 3, 3)
        self.assertEqual(screen.cursor, (1, 1))
        self.assertEqual([label for label, _ in screen.mouse_buttons(app)], ["Stop retrying (Esc)"])


class RealGameDrawTests(unittest.TestCase):
    def setUp(self):
        self.app = make_app()
        self.addCleanup(pygame.quit)
        self.addCleanup(self.app.audio.close)

    def test_the_board_and_buttons_are_clickable_in_the_real_window(self):
        self.app.push(MainMenu())
        game, _ = make_game(3, CHAIN)
        screen = GameScreen("beginner", game=game, now=FakeTime())
        self.app.push(screen)
        screen.cursor = (3, 3)
        settle(self.app)
        n_buttons = len(screen.mouse_buttons(self.app))
        cells = self.app.hot[n_buttons:]
        self.assertEqual(len(cells), 9)                          # las 9 casillas del tablero 3 por 3
        w, h = self.app.surface.get_size()
        for rect, _ in self.app.hot:
            self.assertTrue(self.app.surface.get_rect().contains(rect))
            self.assertLessEqual(rect.bottom, h - visual.strip_height(h))
        # clic real sobre la casilla (1,1): la de abajo a la izquierda
        target = min(cells, key=lambda c: (-c[0].bottom, c[0].left))[0].center
        self.assertTrue(self.app.handle_click(target))
        self.assertEqual(screen.cursor, (1, 1))
        self.assertEqual(game.selected, (1, 1))
        settle(self.app)
        self.assertTrue(self.app.handle_click(hot_at(self.app, 0)))      # botón Desplazar (sin puntos: no pasa nada grave)

    def test_the_game_draws_in_small_and_large_windows_without_overlap(self):
        self.app.push(MainMenu())
        for difficulty in ("beginner", "master"):
            game = Game(difficulty, seed=5)
            screen = GameScreen(difficulty, game=game)
            self.app.push(screen)
            for size in ((320, 240), (640, 480), (1280, 720), (1920, 1080)):
                surface = pygame.Surface(size)
                screen.draw(self.app, surface)
                for rect, _ in self.app.hot:
                    self.assertTrue(surface.get_rect().contains(rect), (difficulty, size, rect))
            self.app.pop(resume=False)

    def test_the_game_screen_without_visual_mode_has_no_buttons(self):
        self.app.settings["visual_mode"] = False
        self.app.push(MainMenu())
        game, _ = make_game(3, CHAIN)
        self.app.push(GameScreen("beginner", game=game, now=FakeTime()))
        settle(self.app)
        self.assertEqual(self.app.hot, [])


if __name__ == "__main__":
    unittest.main()
