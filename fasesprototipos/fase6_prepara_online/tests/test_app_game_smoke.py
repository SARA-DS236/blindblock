"""Prueba de humo con la aplicación real: ventana ficticia, audio OpenAL real y teclado simulado."""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ["SDL_VIDEODRIVER"] = "dummy"

import pygame  # noqa: E402

from blindblock.core.game import Game  # noqa: E402
from blindblock.game.play import GameScreen, LeaveGameMenu  # noqa: E402
from blindblock.game.screens import ConfirmQuit, MainMenu  # noqa: E402


def make_app():
    import atexit
    import shutil
    import tempfile
    from blindblock.engine.app import App
    tmp = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, tmp, True)
    try:
        app = App(userdata_dir=tmp)
    except Exception as e:
        raise unittest.SkipTest(f"sin audio: {e}")
    app.settings.path = None
    app.quit_screen = ConfirmQuit
    app.running = True
    return app


def frame(app):
    app.process_events()
    app.top.update(app)
    app.top.draw(app, app.surface)
    pygame.display.flip()
    app.audio.update()


def press(app, *keycodes, mod=0, char=""):
    for k in keycodes:
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, unicode=char, mod=mod))
    frame(app)


class RealGameSmoke(unittest.TestCase):
    def tearDown(self):
        self.app.audio.close()
        pygame.quit()

    def test_play_through_menus_and_game(self):
        self.app = app = make_app()
        app.push(MainMenu())
        press(app, pygame.K_RETURN)                       # Empezar partida
        press(app, pygame.K_RETURN)                       # Principiante
        self.assertIsInstance(app.top, GameScreen)
        self.assertEqual(app.top.state, "loading")
        for _ in range(900):                              # espera la carga real (unos 5 s)
            frame(app)
            time.sleep(0.01)
            if app.top.state == "playing":
                break
        screen = app.top
        self.assertEqual(screen.state, "playing")
        self.assertEqual(app.current_music, "game")
        start = screen.cursor
        self.assertTrue(screen.game.board.is_empty(*start))      # aparece sobre el hueco
        for key in (pygame.K_RIGHT, pygame.K_LEFT, pygame.K_UP, pygame.K_DOWN, pygame.K_SPACE, pygame.K_SPACE):
            press(app, key)
        press(app, pygame.K_RIGHT, mod=pygame.KMOD_CTRL)
        press(app, pygame.K_RETURN)                       # sin puntos: debe sonar inválido
        self.assertEqual(screen.state, "playing")
        for k in (pygame.K_p, pygame.K_r, pygame.K_c, pygame.K_p):
            press(app, k)
        for _ in range(60):
            frame(app)
        press(app, pygame.K_ESCAPE)                       # pregunta si salir
        self.assertIsInstance(app.top, LeaveGameMenu)
        press(app, pygame.K_n, char="n")                  # salir sin guardar
        self.assertNotIsInstance(app.top, GameScreen)
        self.assertNotIsInstance(app.top, LeaveGameMenu)

    def test_large_boards_draw_with_scrolling_viewport(self):
        self.app = app = make_app()
        app.push(MainMenu())
        for difficulty in ("expert", "master"):
            game = Game(difficulty, seed=7)
            screen = GameScreen(difficulty, game=game)
            app.push(screen)
            n = game.board.size
            for cursor in ((1, 1), (n, n), (n // 2, n // 2)):
                screen.cursor = cursor
                game.selected = cursor if game.board.has_piece(*cursor) else None
                frame(app)
            app.pop(resume=False)

    def test_save_leave_and_load_with_the_real_app(self):
        self.app = app = make_app()
        app.push(MainMenu())
        game = Game("beginner", seed=3)
        app.push(GameScreen("beginner", game=game))
        frame(app)
        before = (game.pieces, game.score, app.top.cursor)
        press(app, pygame.K_F5)
        press(app, pygame.K_1, char="1")                  # guarda en la ranura 1
        self.assertIsInstance(app.top, GameScreen)
        self.assertEqual(app.saves.summary(1)["status"], "ok")
        press(app, pygame.K_ESCAPE)
        press(app, pygame.K_n, char="n")                  # salir sin guardar otra vez
        self.assertIsInstance(app.top, MainMenu)
        press(app, pygame.K_DOWN)
        press(app, pygame.K_DOWN)                         # Jugar en línea, Cargar partida
        press(app, pygame.K_RETURN)
        press(app, pygame.K_1, char="1")                  # carga la ranura 1
        self.assertIsInstance(app.top, GameScreen)
        self.assertTrue(app.top.loaded)
        self.assertEqual((app.top.game.pieces, app.top.game.score, app.top.cursor), before)
        self.assertEqual(app.saves.summary(1)["status"], "empty")      # una sola vez
        press(app, pygame.K_F5)                                        # y no se puede volver a guardar igual
        self.assertIsInstance(app.top, GameScreen)
        self.assertEqual(app.saves.summary(1)["status"], "empty")
        for _ in range(30):
            frame(app)

    def test_visual_mode_off_still_runs(self):
        self.app = app = make_app()
        app.settings["visual_mode"] = False
        app.push(MainMenu())
        screen = GameScreen("beginner", game=Game("beginner", seed=3))
        app.push(screen)
        frame(app)


if __name__ == "__main__":
    unittest.main()
