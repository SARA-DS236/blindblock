"""Pantallas del modo en línea con un cliente falso (sin red): se prueba qué se oye y qué se envía."""
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from test_core import FakeTime, make_board  # noqa: E402
from test_engine import FakeApp, press  # noqa: E402

from blindblock.engine.menu import Item, Key, Menu  # noqa: E402
from blindblock.game import online  # noqa: E402
from blindblock.game.online import (FirewallWizard, LobbyScreen, OnlineGameScreen, OnlineMenu,  # noqa: E402
                                    OnlineResultMenu, OnlineSession, SurrenderMenu)
from blindblock.game.screens import MainMenu  # noqa: E402
from blindblock.net import protocol  # noqa: E402

CHAIN = [(1, 1), (2, 1), (3, 2)]
ROWS = make_board(3, CHAIN).to_rows()


class FakeClient:
    def __init__(self):
        self.inbox, self.sent, self.closed = [], [], False

    def poll(self):
        out, self.inbox = self.inbox, []
        return out

    def send(self, message):
        self.sent.append(message)
        return True

    def close(self):
        self.closed = True

    def kinds(self):
        return [m["t"] for m in self.sent]


class FakeServer:
    stopped = False

    def stop(self):
        self.stopped = True


def room(players, difficulty="beginner", you="me"):
    return {"t": "room", "room": "LOCAL", "difficulty": difficulty, "you": you, "players": players}


def player(pid, name, ready=False, host=False):
    return {"id": pid, "name": name, "ready": ready, "host": host}


def lobby(host=True):
    app = FakeApp()
    app.push(MainMenu())
    client = FakeClient()
    session = OnlineSession(client, FakeServer() if host else None, address="192.168.1.5:7777")
    screen = LobbyScreen(session)
    app.push(screen)
    app.said.clear()
    return app, screen, session, client


def feed(app, screen, client, *messages):
    client.inbox.extend(messages)
    screen.update(app)


def joined(app, screen, client, host=True):
    """Deja la sala con los dos jugadores dentro."""
    feed(app, screen, client, {"t": "welcome", "v": 1, "id": "me"},
         room([player("me", "Ana", host=host), player("rv", "Beto", host=not host)]))
    app.said.clear()
    app.audio.events.clear()


class LobbyTests(unittest.TestCase):
    def test_welcome_triggers_join_and_first_room_is_announced(self):
        app, screen, session, client = lobby()
        with mock.patch("blindblock.game.online.addresses.local_addresses",
                        return_value=[("lan", "192.168.1.34"), ("radmin", "26.208.68.234")]):
            feed(app, screen, client, {"t": "welcome", "v": 1, "id": "me"})
            self.assertEqual(client.kinds(), ["join"])
            feed(app, screen, client, room([player("me", "Ana", host=True)]))
            self.assertTrue(app.said[0].startswith("Room. Ready, off"))
            self.assertEqual(app.said[1], "Address, local network 192.168.1.34, Radmin 26.208.68.234")

    def test_a_guest_hears_the_room_and_the_host_address_it_typed(self):
        app, screen, session, client = lobby(host=False)
        feed(app, screen, client, {"t": "welcome", "v": 1, "id": "me"},
             room([player("rv", "Beto", host=True), player("me", "Ana")]))
        self.assertEqual(len(app.said), 1)                          # sin avisos de "entró": ya estaban
        self.assertEqual(screen.items[3].text(), "Address, 192.168.1.5:7777")

    def test_second_player_joining_is_announced_with_a_sound(self):
        app, screen, session, client = lobby()
        feed(app, screen, client, {"t": "welcome", "v": 1, "id": "me"}, room([player("me", "Ana", host=True)]))
        app.said.clear()
        feed(app, screen, client, room([player("me", "Ana", host=True), player("rv", "Beto")]))
        self.assertEqual(app.audio.events[-1], "join_lobby")
        self.assertEqual(app.said[-1], "Beto joined the room.")
        feed(app, screen, client, room([player("me", "Ana", host=True)]))
        self.assertEqual(app.audio.events[-1], "leave_lobby")
        self.assertEqual(app.said[-1], "Beto left the room.")

    def test_ready_needs_the_rival(self):
        app, screen, session, client = lobby()
        feed(app, screen, client, {"t": "welcome", "v": 1, "id": "me"}, room([player("me", "Ana", host=True)]))
        client.sent.clear()
        press(app, "enter")
        self.assertEqual(client.sent, [])
        self.assertIn("Waiting for your rival", app.said[-1])
        self.assertEqual(app.audio.events[-1], "invalid")

    def test_ready_toggles_and_reflects_the_room(self):
        app, screen, session, client = lobby()
        joined(app, screen, client)
        client.sent.clear()
        press(app, "enter")
        self.assertEqual(client.sent, [{"t": "ready", "ready": True}])
        feed(app, screen, client, room([player("me", "Ana", ready=True, host=True), player("rv", "Beto")]))
        self.assertEqual(screen.items[0].text(), "Ready, on")
        press(app, "right")
        self.assertEqual(client.sent[-1], {"t": "ready", "ready": False})

    def test_rival_ready_and_unready_are_announced(self):
        app, screen, session, client = lobby()
        joined(app, screen, client)
        feed(app, screen, client, room([player("me", "Ana", host=True), player("rv", "Beto", ready=True)]))
        self.assertEqual(app.audio.events[-1], "player_ready")
        self.assertEqual(app.said[-1], "Beto is ready.")
        feed(app, screen, client, room([player("me", "Ana", host=True), player("rv", "Beto")]))
        self.assertEqual(app.said[-1], "Beto is not ready.")

    def test_only_the_host_changes_the_size(self):
        app, screen, session, client = lobby()
        joined(app, screen, client)
        press(app, "down", "right")
        self.assertEqual(client.sent[-1], {"t": "setdiff", "difficulty": "intermediate"})
        feed(app, screen, client, room([player("me", "Ana", host=True), player("rv", "Beto")], "intermediate"))
        self.assertEqual(app.said[-1], "Board size changed to Intermediate.")
        guest_app, gscreen, gsession, gclient = lobby(host=False)
        joined(guest_app, gscreen, gclient, host=False)
        press(guest_app, "down", "right")
        self.assertNotIn("setdiff", gclient.kinds())
        self.assertIn("Only whoever created the room", guest_app.said[-1])      # y nada lo tapa
        self.assertNotIn("setdiff", gclient.kinds())

    def test_countdown_sounds_and_go_starts_the_race_with_the_same_board(self):
        app, screen, session, client = lobby()
        joined(app, screen, client)
        feed(app, screen, client, {"t": "countdown", "n": 3}, {"t": "countdown", "n": 2}, {"t": "countdown", "n": 1})
        self.assertEqual(app.audio.events, ["countdown"] * 3)
        self.assertEqual(app.said[-3:], ["3", "2", "1"])
        feed(app, screen, client, {"t": "go", "rows": ROWS, "difficulty": "beginner", "seed": 5},
             {"t": "rival", "pieces": 2, "percent_remaining": 50, "alert": None})
        self.assertEqual(app.audio.events[-1], "countdown_go")
        self.assertIsInstance(app.top, OnlineGameScreen)
        self.assertEqual(app.top.game.board.to_rows(), ROWS)
        self.assertEqual(len(session.backlog), 1)                   # el mensaje de después de "go" no se pierde
        self.assertTrue(any("You start at" in s for s in app.said))

    def test_cancelled_countdown(self):
        app, screen, session, client = lobby()
        joined(app, screen, client)
        feed(app, screen, client, {"t": "countdown", "n": 2}, {"t": "countdown", "n": 0})
        self.assertEqual(app.said[-1], "Countdown cancelled.")
        press(app, "enter")                                          # y se puede volver a estar listo
        self.assertEqual(client.sent[-1]["t"], "ready")

    def test_escape_leaves_and_closes_the_session(self):
        app, screen, session, client = lobby()
        joined(app, screen, client)
        press(app, "escape")
        self.assertEqual(client.sent[-1], {"t": "leave"})
        self.assertTrue(client.closed)
        self.assertTrue(session.server.stopped)
        self.assertIsInstance(app.top, MainMenu)

    def test_connection_failure_explains_what_to_check(self):
        app, screen, session, client = lobby(host=False)
        feed(app, screen, client, {"t": "closed", "reason": "connect_failed"})
        self.assertTrue(any("Could not connect to 192.168.1.5:7777" in s for s in app.said))
        self.assertIsInstance(app.top, MainMenu)
        # El menú se anuncia DESPUÉS del aviso y sin cortarlo.
        i = [n for n, s in enumerate(app.said) if "Could not connect" in s][0]
        self.assertEqual(app.said[i + 1], "Main menu. Start game")
        self.assertFalse(app.interrupts[i + 1])

    def test_host_is_warned_about_a_third_party_firewall(self):
        app, screen, session, client = lobby()
        with mock.patch("blindblock.game.online.addresses.security_software", return_value=["Norton"]):
            feed(app, screen, client, {"t": "welcome", "v": 1, "id": "me"}, room([player("me", "Ana", host=True)]))
        self.assertTrue(app.said[-1].startswith("Notice: Norton is running on this computer."), app.said[-1])
        self.assertFalse(app.interrupts[-1])                         # no corta la dirección que se acaba de decir

    def test_no_warning_when_no_third_party_security_is_running(self):
        app, screen, session, client = lobby()
        with mock.patch("blindblock.game.online.addresses.security_software", return_value=[]):
            feed(app, screen, client, {"t": "welcome", "v": 1, "id": "me"}, room([player("me", "Ana", host=True)]))
        self.assertFalse(any("Notice:" in s for s in app.said))

    def test_connection_failure_names_the_security_software_when_found(self):
        app, screen, session, client = lobby(host=False)
        with mock.patch("blindblock.game.online.addresses.security_software", return_value=["Norton", "McAfee"]):
            feed(app, screen, client, {"t": "closed", "reason": "connect_failed"})
        said = [s for s in app.said if "Could not connect" in s][0]
        self.assertIn("Notice: Norton, McAfee is running", said)
        self.assertIn("antivirus or firewall from another brand", said)       # el aviso general siempre está

    def test_server_errors_are_spoken_in_plain_words(self):
        app, screen, session, client = lobby(host=False)
        feed(app, screen, client, {"t": "error", "code": "room_full", "msg": "x"})
        self.assertEqual(app.said[-1], "The room is full.")
        feed(app, screen, client, {"t": "error", "code": "algo_raro", "msg": "x"})
        self.assertEqual(app.said[-1], "The server refused that action (algo_raro).")


def race(settings=None):
    app = FakeApp()
    app.push(MainMenu())
    client, clock = FakeClient(), FakeTime()
    session = OnlineSession(client, None, address="x")
    session.my_id = "me"
    app.settings.values.update(settings or {})
    go = {"t": "go", "rows": ROWS, "difficulty": "beginner", "seed": 5}
    screen = OnlineGameScreen(session, go, now=clock)
    app.push(screen)
    screen.cursor = (1, 1)
    app.said.clear()
    app.audio.events.clear()
    return app, screen, client, clock


def play(app, *keys):
    for k in keys:
        press(app, k)


class RaceTests(unittest.TestCase):
    def test_a_valid_jump_is_applied_locally_and_sent(self):
        app, screen, client, _ = race()
        play(app, "space", "right", "right", "space")
        self.assertEqual(client.sent, [protocol.move_jump(1, 1, 3, 1)])
        self.assertEqual(screen.game.pieces, 2)
        self.assertEqual(app.audio.events[-1], "clear")

    def test_invalid_moves_are_never_sent(self):
        app, screen, client, _ = race()
        play(app, "space", "up", "up", "space", "enter")
        self.assertEqual(client.sent, [])

    def test_a_shift_is_sent_with_its_direction(self):
        app, screen, client, _ = race()
        screen.game.score = 100
        play(app, "enter", "up")
        self.assertEqual(client.sent, [protocol.move_shift(1, 1, "up")])
        self.assertEqual(app.said[-1], "up")

    def test_there_is_no_pause_and_no_saving_online(self):
        app, screen, client, _ = race()
        play(app, "p")
        self.assertEqual(screen.state, "playing")
        self.assertIn("no pause", app.said[-1])
        play(app, "f5")
        self.assertIs(app.top, screen)

    def test_escape_asks_to_surrender_and_the_clock_keeps_running(self):
        app, screen, client, _ = race()
        play(app, "escape")
        self.assertIsInstance(app.top, SurrenderMenu)
        self.assertTrue(screen.game.clock.running)
        play(app, "escape")
        self.assertIs(app.top, screen)
        self.assertNotIn("surrender", client.kinds())
        play(app, "escape", "y")
        self.assertEqual(client.sent[-1], {"t": "surrender"})
        self.assertIs(app.top, screen)

    def test_the_surrender_prompt_is_a_plain_yes_or_no_with_no_preselected(self):
        app, screen, client, _ = race()
        play(app, "escape")
        self.assertEqual(app.said[-1], "Are you sure you want to surrender? Press Y for yes or N for no. No")
        play(app, "enter")                                     # Enter sobre "No": se sigue jugando
        self.assertIs(app.top, screen)
        self.assertNotIn("surrender", client.kinds())
        play(app, "escape", "up", "enter")                     # subir a "Sí" y confirmar
        self.assertEqual(client.sent[-1], {"t": "surrender"})
        play(app, "escape", "n")
        self.assertIs(app.top, screen)
        self.assertEqual(client.kinds().count("surrender"), 1)

    def test_selection_is_cleared_with_escape_before_surrender(self):
        app, screen, client, _ = race()
        play(app, "space", "escape")
        self.assertIs(app.top, screen)
        self.assertIsNone(screen.game.selected)

    def test_rival_alert_modes(self):
        expectations = {"both": (True, True), "sound": (True, False), "speech": (False, True), "off": (False, False)}
        for mode, (sound, speech) in expectations.items():
            app, screen, client, _ = race({"rival_alerts": mode})
            client.inbox.append({"t": "rival", "pieces": 5, "percent_remaining": 50, "alert": 50})
            screen.update(app)
            self.assertEqual("rival_progress" in app.audio.events, sound, mode)
            self.assertEqual(any("50 percent" in s for s in app.said), speech, mode)

    def test_rival_messages_without_alert_are_silent_but_h_reports_progress(self):
        app, screen, client, _ = race()
        client.inbox.append({"t": "rival", "pieces": 6, "percent_remaining": 80, "alert": None})
        screen.update(app)
        self.assertEqual((app.said, app.audio.events), ([], []))
        play(app, "h")
        self.assertEqual(app.said[-1], "Your rival has 6 pieces left, 80 percent.")

    def test_a_refused_move_resyncs_the_board(self):
        app, screen, client, _ = race()
        play(app, "space", "right", "right", "space")
        client.inbox.extend([{"t": "move_result", "ok": False, "reason": "invalid", "score": 0, "pieces": 3},
                             {"t": "state", "rows": ROWS, "score": 0, "shifts_done": 0, "moves_done": 0}])
        screen.update(app)
        self.assertEqual(app.said[-1], "The server corrected your board.")
        self.assertEqual(screen.game.pieces, 3)
        self.assertEqual(screen.game.score, 0)

    def test_winning_locally_waits_for_the_server(self):
        app, screen, client, _ = race()
        play(app, "space", "right", "right", "space", "space", "up", "up", "space")
        self.assertEqual(screen.state, "waiting")
        self.assertIs(app.top, screen)                              # sin pantalla de resultado local
        self.assertEqual(app.records.top("beginner"), [])
        self.assertEqual(len(client.sent), 2)

    def finish(self, app, screen, client, clock, winner, reason, results=None):
        client.inbox.append({"t": "finish", "winner": winner, "reason": reason,
                             "results": results or {"me": {"name": "Ana", "time": 12.0, "score": 40, "pieces": 1},
                                                    "rv": {"name": "Beto", "time": 15.0, "score": 20, "pieces": 2}}})
        screen.update(app)

    def test_winning_plays_the_finish_sound_then_victory(self):
        app, screen, client, clock = race()
        self.finish(app, screen, client, clock, "me", "cleared")
        self.assertEqual(app.audio.events, ["finish"])
        self.assertIs(app.top, screen)
        clock.t += 3
        screen.update(app)
        self.assertEqual(app.audio.events, ["finish", "win"])
        self.assertIsInstance(app.top, OnlineResultMenu)
        self.assertTrue(app.said[-1].startswith("You won! Score 40. Time 12 seconds."), app.said[-1])
        self.assertEqual(app.records.top("beginner"), [])           # lo de en línea no entra a los récords locales

    def test_losing_a_race_plays_finish_then_defeat(self):
        app, screen, client, clock = race()
        self.finish(app, screen, client, clock, "rv", "cleared")
        clock.t += 3
        screen.update(app)
        self.assertEqual(app.audio.events, ["finish", "lose"])
        self.assertIn("Your rival cleared the board first.", app.said[-1])

    def test_dead_board_sounds_and_texts(self):
        app, screen, client, clock = race()
        self.finish(app, screen, client, clock, "rv", "dead")
        screen.update(app)
        self.assertEqual(app.audio.events, ["no_moves"])
        self.assertIn("Dead board.", app.said[-1])
        app2, screen2, client2, clock2 = race()
        self.finish(app2, screen2, client2, clock2, "me", "dead")
        screen2.update(app2)
        self.assertEqual(app2.audio.events, ["win"])
        self.assertIn("Your rival's board is dead", app2.said[-1])

    def test_surrender_and_disconnect_results(self):
        for me_wins, reason, text in ((True, "surrender", "Your rival surrendered."),
                                      (False, "surrender", "You surrendered."),
                                      (True, "disconnect", "Your rival disconnected.")):
            app, screen, client, clock = race()
            self.finish(app, screen, client, clock, "me" if me_wins else "rv", reason)
            screen.update(app)
            self.assertIn(text, app.said[-1])

    def test_losing_the_connection_returns_to_the_menu(self):
        app, screen, client, clock = race()
        client.inbox.append({"t": "closed", "reason": "lost"})
        screen.update(app)
        self.assertEqual(client.closed, True)
        self.assertIsInstance(app.top, MainMenu)

    # --- reconexión ---
    def reconnecting_race(self):
        app, screen, client, clock = race()
        screen.session.token, screen.session.endpoint, screen.session.name = "t" * 32, ("26.1.2.3", 7777), "Ana"
        self.attempts = []

        class Attempt(FakeClient):
            def start(inner, host, port, name, token=None):
                inner.args = (host, port, name, token)
                self.attempts.append(inner)

        patcher = mock.patch("blindblock.game.online.GameClient", Attempt)
        patcher.start()
        self.addCleanup(patcher.stop)
        client.inbox.append({"t": "closed", "reason": "lost"})
        screen.update(app)
        return app, screen, client, clock

    def test_losing_the_connection_in_a_race_starts_reconnecting_instead_of_leaving(self):
        app, screen, client, clock = self.reconnecting_race()
        self.assertIs(app.top, screen)
        self.assertIsNotNone(screen.reconnect)
        self.assertIn("Trying to reconnect", app.said[-1])
        self.assertEqual(app.audio.events[-1], "invalid")

    def test_it_retries_with_the_secret_until_the_server_answers(self):
        app, screen, client, clock = self.reconnecting_race()
        screen.update(app)
        self.assertEqual(self.attempts[0].args, ("26.1.2.3", 7777, "Ana", "t" * 32))
        self.attempts[0].inbox.append({"t": "closed", "reason": "connect_failed"})
        screen.update(app)
        screen.update(app)
        self.assertEqual(len(self.attempts), 1)                 # espera antes de reintentar
        clock.t += 2.1
        screen.update(app)
        screen.update(app)
        self.assertEqual(len(self.attempts), 2)

    def test_a_successful_resume_continues_the_race(self):
        app, screen, client, clock = self.reconnecting_race()
        screen.update(app)
        new = self.attempts[0]
        rows = ROWS
        new.inbox.extend([{"t": "connected"}, {"t": "welcome", "v": 1, "id": "tmp"},
                          {"t": "resumed", "id": "me"},
                          {"t": "state", "rows": rows, "score": 0, "shifts_done": 0, "moves_done": 0}])
        screen.update(app)
        self.assertIsNone(screen.reconnect)
        self.assertIs(screen.session.client, new)
        self.assertEqual(app.said[-1], "Reconnected. Keep playing.")
        screen.update(app)                                      # el estado que llegó detrás se procesa después
        self.assertEqual(screen.game.board.to_rows(), rows)
        play(app, "space", "right", "right", "space")
        self.assertEqual(new.sent, [protocol.move_jump(1, 1, 3, 1)])      # ahora las jugadas van por la conexión nueva

    def test_if_the_server_forgot_us_the_game_is_given_up(self):
        app, screen, client, clock = self.reconnecting_race()
        screen.update(app)
        self.attempts[0].inbox.append({"t": "error", "code": "resume_failed", "msg": "x"})
        screen.update(app)
        self.assertIsInstance(app.top, MainMenu)
        self.assertTrue(any("Could not reconnect in time" in s for s in app.said))

    def test_it_gives_up_after_the_time_window(self):
        app, screen, client, clock = self.reconnecting_race()
        clock.t += 56
        screen.update(app)
        self.assertIsInstance(app.top, MainMenu)
        self.assertTrue(any("Could not reconnect in time" in s for s in app.said))

    def test_escape_stops_reconnecting_and_other_keys_only_explain(self):
        app, screen, client, clock = self.reconnecting_race()
        play(app, "space")
        self.assertIn("Trying to reconnect", app.said[-1])
        self.assertIs(app.top, screen)
        play(app, "escape")
        self.assertIsInstance(app.top, MainMenu)
        self.assertTrue(any("You stopped reconnecting" in x for x in app.said))   # luego se anuncia el menú

    def test_the_rival_dropping_and_returning_is_announced(self):
        app, screen, client, clock = race()
        screen.session.room = room([player("me", "Ana"), player("rv", "Beto")])
        client.inbox.append({"t": "rival_status", "away": True, "seconds": 60})
        screen.update(app)
        self.assertIn("Beto lost the connection. They have 60 seconds", app.said[-1])
        self.assertEqual(app.audio.events[-1], "leave_lobby")
        client.inbox.append({"t": "rival_status", "away": False, "seconds": 0})
        screen.update(app)
        self.assertEqual(app.said[-1], "Beto is back.")

    def test_a_cheat_detection_tells_the_server_we_left(self):
        app, screen, client, clock = race()
        app.anticheat = mock.Mock(poll=mock.Mock(return_value=["cheatengine.exe"]))
        app.shutdown_in = mock.Mock()
        screen.update(app)
        self.assertIn("leave", client.kinds())
        app.shutdown_in.assert_called_once()

    def test_quick_help_can_be_opened_without_stopping_the_clock(self):
        from blindblock.engine.quickhelp import QuickHelp
        app, screen, client, clock = race()
        screen.open_help(app)
        self.assertIsInstance(app.top, QuickHelp)
        self.assertTrue(screen.game.clock.running)


class ResultMenuTests(unittest.TestCase):
    def setup(self):
        app, screen, client, clock = race()
        screen.state = "ended"
        session = screen.session
        menu = OnlineResultMenu(session, "You won!")
        app.push(menu)
        app.said.clear()
        return app, screen, client, menu

    def test_rematch_is_requested_and_both_accepting_returns_to_the_room(self):
        app, screen, client, menu = self.setup()
        press(app, "enter")
        self.assertEqual(client.sent[-1], {"t": "rematch"})
        self.assertIn("Waiting for your rival", app.said[-1])
        client.inbox.append(room([player("me", "Ana", host=True), player("rv", "Beto")]))
        menu.update(app)
        self.assertNotIsInstance(app.top, OnlineResultMenu)
        self.assertNotIsInstance(app.top, OnlineGameScreen)

    def test_rematch_is_refused_when_the_rival_left(self):
        app, screen, client, menu = self.setup()
        client.inbox.append(room([player("me", "Ana", host=True)]))
        menu.update(app)
        self.assertEqual(app.said[-1], "Your rival has left the room.")
        client.sent.clear()
        press(app, "enter")
        self.assertEqual(client.sent, [])

    def test_main_menu_leaves_for_good(self):
        app, screen, client, menu = self.setup()
        press(app, "down", "enter")
        self.assertEqual(client.sent[-1], {"t": "leave"})
        self.assertTrue(client.closed)
        self.assertIsInstance(app.top, MainMenu)


class MenuAndHostingTests(unittest.TestCase):
    def test_online_menu_items(self):
        app = FakeApp()
        app.push(MainMenu())
        press(app, "down", "enter")
        self.assertIsInstance(app.top, OnlineMenu)
        self.assertEqual([i.text() for i in app.top.items], ["Create a room", "Join a room", "Network permission", "Back"])
        press(app, "escape")
        self.assertIsInstance(app.top, MainMenu)

    def make_online_app(self):
        app = FakeApp()
        app.push(MainMenu())
        app.push(OnlineMenu())
        return app

    def test_hosting_opens_the_lobby_and_connects_to_its_own_server(self):
        app = self.make_online_app()
        started = {}

        class Server(FakeServer):
            port = 7777

            def __init__(self, *a, **k):
                started["args"], started["kw"] = a, k

            def start(self):
                started["started"] = True

        class Client(FakeClient):
            def start(self, host, port, name):
                started["client"] = (host, port, name)

        with mock.patch.object(online, "GameServer", Server), mock.patch.object(online, "GameClient", Client), \
                mock.patch.object(online.firewall, "available", return_value=False):
            press(app, "enter", "down", "enter")                         # Crear sala, Intermedio
        self.assertTrue(started["started"])
        self.assertEqual(started["args"], ("intermediate",))
        self.assertEqual(started["client"], ("127.0.0.1", 7777, "Player"))
        self.assertIsInstance(app.top, LobbyScreen)
        self.assertTrue(app.top.session.is_host)

    def test_a_busy_port_is_explained_and_no_lobby_opens(self):
        app = self.make_online_app()

        class Server:
            def __init__(self, *a, **k):
                pass

            def start(self):
                raise OSError("ocupado")

        with mock.patch.object(online, "GameServer", Server), mock.patch.object(online.firewall, "available",
                                                                                   return_value=False):
            online.begin_host(app, "beginner")
        self.assertIn("is busy", app.said[-1])
        self.assertIsInstance(app.top, OnlineMenu)

    def test_joining_validates_the_address_and_remembers_it(self):
        app = self.make_online_app()
        online.join_room(app, "no es una dirección")
        self.assertIn("not valid", app.said[-1])
        self.assertIsInstance(app.top, OnlineMenu)
        started = {}

        class Client(FakeClient):
            def start(self, host, port, name):
                started["to"] = (host, port, name)

        app.settings["player_name"] = "Ana"
        with mock.patch.object(online, "GameClient", Client):
            online.join_room(app, " 192.168.1.34:7790 ")
        self.assertEqual(started["to"], ("192.168.1.34", 7790, "Ana"))
        self.assertEqual(app.settings["last_address"], "192.168.1.34:7790")
        self.assertIsInstance(app.top, LobbyScreen)
        self.assertFalse(app.top.session.is_host)

    def test_the_address_box_starts_with_the_last_address(self):
        app = self.make_online_app()
        app.settings["last_address"] = "192.168.1.34"
        press(app, "down", "enter")
        self.assertIn("Current: 192.168.1.34", app.said[-1])


class FirewallWizardTests(unittest.TestCase):
    def wizard(self, adder=None, remover=None, mode="first"):
        app = FakeApp()
        app.push(MainMenu())
        calls = {"added": [], "done": 0}
        adder = adder or (lambda program, port, profile: calls["added"].append((program, port, profile)) or True)
        screen = FirewallWizard(mode=mode, on_done=lambda a: calls.__setitem__("done", calls["done"] + 1),
                                adder=adder, remover=remover or (lambda: True))
        app.push(screen)
        return app, screen, calls

    def wait(self, app, screen):
        for _ in range(200):
            screen.update(app)
            if screen.worker is None:
                return
            time.sleep(0.01)
        self.fail("el asistente no terminó")

    def test_it_explains_before_asking(self):
        app, screen, calls = self.wizard()
        self.assertIn("port 7777", app.said[-1])
        self.assertIn("only for this program", app.said[-1])
        self.assertIn("administrator permission", app.said[-1])
        self.assertEqual(calls["added"], [])                          # nada se ejecuta sin aceptar

    def test_allowing_runs_in_the_background_then_continues_and_never_asks_again(self):
        app, screen, calls = self.wizard()
        press(app, "enter")
        self.assertEqual(app.said[-1], "Working. Windows will ask for permission.")
        self.wait(app, screen)
        self.assertEqual(calls["added"][0][1:], (7777, "private"))
        self.assertEqual(calls["done"], 1)
        self.assertTrue(app.settings["firewall_asked"])
        self.assertTrue(any(s.startswith("Permission added.") for s in app.said), app.said)

    def test_allow_everywhere_uses_the_wider_profile(self):
        app, screen, calls = self.wizard()
        press(app, "down", "enter")
        self.wait(app, screen)
        self.assertEqual(calls["added"][0][2], "all")

    def test_not_now_continues_without_touching_anything_and_asks_again_later(self):
        app, screen, calls = self.wizard()
        press(app, "down", "down", "enter")
        self.assertEqual((calls["added"], calls["done"], app.settings["firewall_asked"]), ([], 1, False))

    def test_never_ask_again_is_remembered(self):
        app, screen, calls = self.wizard()
        press(app, "end", "enter")
        self.assertEqual((calls["added"], calls["done"], app.settings["firewall_asked"]), ([], 1, True))

    def test_a_refused_windows_prompt_is_reported_and_hosting_still_continues(self):
        app, screen, calls = self.wizard(adder=lambda *a: False)
        press(app, "enter")
        self.wait(app, screen)
        self.assertTrue(any(s.startswith("The permission was not changed.") for s in app.said), app.said)
        self.assertEqual(calls["done"], 1)
        self.assertFalse(app.settings["firewall_asked"])

    def test_escape_in_the_first_run_means_not_now(self):
        app, screen, calls = self.wizard()
        press(app, "escape")
        self.assertEqual((calls["done"], app.settings["firewall_asked"]), (1, False))

    def test_manage_mode_can_remove_the_rule_and_go_back(self):
        removed = []
        app, screen, calls = self.wizard(mode="manage", remover=lambda: removed.append(1) or True)
        self.assertEqual(len(screen.items), 4)
        press(app, "down", "down", "enter")
        self.wait(app, screen)
        self.assertEqual(removed, [1])
        self.assertTrue(any(s.startswith("Permission removed.") for s in app.said), app.said)
        press(app, "escape")
        self.assertIsInstance(app.top, MainMenu)

    def test_hosting_asks_only_the_first_time_and_only_if_there_is_no_rule(self):
        app = FakeApp()
        app.push(MainMenu())
        begun = []
        with mock.patch.object(online, "begin_host", lambda a, d: begun.append(d)), \
                mock.patch.object(online.firewall, "available", return_value=True), \
                mock.patch.object(online.firewall, "rule_exists", return_value=False):
            online.start_hosting(app, "beginner")
            self.assertIsInstance(app.top, FirewallWizard)
            self.assertEqual(begun, [])
            app.stack.pop()
            app.settings["firewall_asked"] = True
            online.start_hosting(app, "beginner")
            self.assertEqual(begun, ["beginner"])
        app.settings["firewall_asked"] = False
        with mock.patch.object(online, "begin_host", lambda a, d: begun.append(d)), \
                mock.patch.object(online.firewall, "available", return_value=True), \
                mock.patch.object(online.firewall, "rule_exists", return_value=True):
            online.start_hosting(app, "advanced")
        self.assertEqual(begun, ["beginner", "advanced"])


if __name__ == "__main__":
    unittest.main()
