"""De punta a punta: la aplicación real (pantallas, audio, voz) aloja una sala con un servidor real y
otro cliente real se une por TCP en localhost. Es lo más parecido a jugar con otra persona en la misma
computadora, sin abrir ningún puerto a la red (el servidor escucha solo en 127.0.0.1)."""
import atexit
import os
import shutil
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ["SDL_VIDEODRIVER"] = "dummy"

import pygame  # noqa: E402

from test_server import Peer  # noqa: E402

from blindblock.engine.menu import Key  # noqa: E402
from blindblock.game import online  # noqa: E402
from blindblock.game.online import LobbyScreen, OnlineGameScreen, OnlineResultMenu  # noqa: E402
from blindblock.game.screens import MainMenu  # noqa: E402
from blindblock.net import protocol  # noqa: E402


class HostAppTests(unittest.TestCase):
    def setUp(self):
        from blindblock.engine.app import App
        tmp = tempfile.mkdtemp()
        atexit.register(shutil.rmtree, tmp, True)
        try:
            self.app = App(userdata_dir=tmp, anticheat=False)
        except Exception as e:
            raise unittest.SkipTest(f"sin audio: {e}")
        self.app.running = True
        self.app.speech.enabled = False                              # que no hable el lector real durante la prueba
        self.app.settings["language"] = "en"                         # el idioma del equipo (Windows) no debe importar
        self.app.i18n.set_language("en")
        self.app.settings["player_name"] = "Ana"
        self.old = (online.HOST_BIND, online.HOST_PORT)
        online.HOST_BIND, online.HOST_PORT = "127.0.0.1", 0          # nunca abrir el puerto a la red en pruebas
        self.app.push(MainMenu())
        self.app.push(MainMenu())                                    # debajo de la sala, como en el juego real

    def tearDown(self):
        online.HOST_BIND, online.HOST_PORT = self.old
        top = self.app.top
        session = getattr(top, "session", None)
        if session:
            session.close()
        self.app.audio.close()
        pygame.quit()

    def frame(self, n=1):
        for _ in range(n):
            self.app.process_events()
            self.app.top.update(self.app)
            self.app.top.draw(self.app, self.app.surface)
            pygame.display.flip()
            self.app.audio.update()
            time.sleep(0.005)

    def until(self, condition, timeout=8.0, what=""):
        end = time.time() + timeout
        while time.time() < end:
            self.frame()
            if condition():
                return
        self.fail(f"no se cumplió a tiempo: {what}; dicho: {self.app.speech.log[-6:]}")

    def key(self, name, **kw):
        self.app.handle_key(Key(name, **kw))
        self.frame()

    def host_with_guest(self):
        online.begin_host(self.app, "beginner")
        lobby = self.app.top
        self.assertIsInstance(lobby, LobbyScreen)
        self.until(lambda: lobby.session.room is not None, what="la sala del anfitrión")
        port = lobby.session.server.port
        guest = Peer(port, "Beto")
        self.addCleanup(guest.close)
        guest.expect("connected")
        guest.expect("welcome")
        guest.send({"t": "join", "room": ""})
        guest.expect("room")
        self.until(lambda: len(lobby.session.players()) == 2, what="el invitado entra")
        return lobby, guest

    def test_the_host_sees_the_guest_join_and_both_get_the_same_board(self):
        lobby, guest = self.host_with_guest()
        self.assertTrue(any("Beto joined the room." in s for s in self.app.speech.log))
        guest.send({"t": "ready", "ready": True})
        self.until(lambda: lobby.session.rival() and lobby.session.rival()["ready"], what="el rival listo")
        self.assertTrue(any("Beto is ready." in s for s in self.app.speech.log))
        self.key("enter")                                            # el anfitrión también está listo
        self.assertEqual([guest.expect("countdown", timeout=6)["n"] for _ in range(3)], [3, 2, 1])
        go = guest.expect("go", timeout=6)
        self.until(lambda: isinstance(self.app.top, OnlineGameScreen), what="empieza la carrera")
        race = self.app.top
        self.assertEqual(race.game.board.to_rows(), go["rows"])
        self.assertEqual(sum(r.count(".") for r in go["rows"]), 1)
        hole = race.cursor
        self.assertEqual(go["rows"][hole[1] - 1][hole[0] - 1], ".")        # el anfitrión aparece sobre el hueco
        return lobby, guest, race, go

    def first_jump(self, game):
        n = game.board.size
        for x in range(1, n + 1):
            for y in range(1, n + 1):
                targets = game.board.jumps_from(x, y)
                if targets:
                    return (x, y), targets[0]

    def test_a_move_by_the_host_reaches_the_guest_and_a_surrender_ends_the_match(self):
        lobby, guest, race, go = self.test_the_host_sees_the_guest_join_and_both_get_the_same_board()
        (sx, sy), (tx, ty) = self.first_jump(race.game)
        race.cursor = (sx, sy)
        self.key("space")
        race.cursor = (tx, ty)
        self.key("space")
        self.assertEqual(race.game.pieces, sum(r.count("#") for r in go["rows"]) - 1)
        rival = guest.expect("rival", timeout=4)
        self.assertEqual(rival["pieces"], race.game.pieces)
        guest.send({"t": "surrender"})
        self.until(lambda: isinstance(self.app.top, OnlineResultMenu), what="la pantalla de resultado")
        self.assertTrue(any(s.startswith("You won! Your rival surrendered.") for s in self.app.speech.log))
        self.assertEqual(self.app.records.top("beginner"), [])

    def test_a_dropped_connection_is_recovered_and_the_race_goes_on(self):
        lobby, guest, race, go = self.test_the_host_sees_the_guest_join_and_both_get_the_same_board()
        (sx, sy), (tx, ty) = self.first_jump(race.game)
        old_client = race.session.client
        old_client._loop.call_soon_threadsafe(old_client._writer.close)       # se corta la red de la anfitriona
        self.until(lambda: race.reconnect is not None or race.session.client is not old_client,
                   what="empieza a reconectar")
        self.assertTrue(guest.expect("rival_status", timeout=4)["away"])
        self.until(lambda: race.reconnect is None and race.session.client is not old_client, timeout=10,
                   what="se reconecta")
        self.assertFalse(guest.expect("rival_status", timeout=4)["away"])
        self.assertTrue(any("Reconnected" in x for x in self.app.speech.log))
        self.assertIs(self.app.top, race)                                      # sigue en la misma carrera
        self.frame(10)                                                         # llegan la sala y el estado reenviados
        race.cursor = (sx, sy)
        self.key("space")
        race.cursor = (tx, ty)
        self.key("space")
        self.assertEqual(guest.expect("rival", timeout=4)["pieces"], race.game.pieces)   # el servidor la reconoce

    def test_rematch_goes_back_to_the_room_and_a_second_game_starts(self):
        lobby, guest, race, go = self.test_the_host_sees_the_guest_join_and_both_get_the_same_board()
        guest.send({"t": "surrender"})
        self.until(lambda: isinstance(self.app.top, OnlineResultMenu), what="resultado")
        guest.expect("finish")
        self.key("enter")                                           # Revancha
        guest.send({"t": "rematch"})
        self.until(lambda: self.app.top is lobby, what="de vuelta en la sala")
        self.assertTrue(all(not p["ready"] for p in lobby.session.players()))
        guest.send({"t": "ready", "ready": True})
        self.until(lambda: lobby.session.rival() and lobby.session.rival()["ready"], what="rival listo otra vez")
        self.key("enter")
        guest.expect("go", timeout=6)
        self.until(lambda: isinstance(self.app.top, OnlineGameScreen) and self.app.top is not race,
                   what="segunda partida")

    def test_the_guest_leaving_the_room_is_announced(self):
        lobby, guest = self.host_with_guest()
        guest.close()
        self.until(lambda: len(lobby.session.players()) == 1, what="el invitado sale")
        self.assertTrue(any("Beto left the room." in s for s in self.app.speech.log))

    def test_the_host_leaving_closes_the_guests_connection(self):
        lobby, guest = self.host_with_guest()
        self.key("escape")
        self.assertIsInstance(self.app.top, MainMenu)
        self.assertEqual(guest.expect("closed", timeout=4)["reason"], "lost")


if __name__ == "__main__":
    unittest.main()
