import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from test_core import FakeTime, make_board, make_game  # noqa: E402

from blindblock.core.board import Board  # noqa: E402
from blindblock.core.game import Clock, Game, Status  # noqa: E402
from blindblock.core.replay import ReplayError, moves_from_log, replay  # noqa: E402
from blindblock.net import protocol  # noqa: E402
from blindblock.net.match import ALERT_THRESHOLDS, Match, MatchError  # noqa: E402

CHAIN = [(1, 1), (2, 1), (3, 2)]            # dos saltos ganan en 3x3


class FixedRng:
    def __init__(self, value=12345):
        self.value = value

    def getrandbits(self, n):
        return self.value


# ============ protocolo ============
class ProtocolTests(unittest.TestCase):
    def test_roundtrip_of_every_client_message(self):
        messages = [protocol.hello("Ana"), {"t": "create", "difficulty": "expert"}, {"t": "join", "room": "ab12"},
                    {"t": "setdiff", "difficulty": "master"}, {"t": "ready", "ready": True},
                    protocol.move_jump(1, 1, 3, 1), protocol.move_shift(2, 2, "up"),
                    {"t": "sync"}, {"t": "surrender"}, {"t": "leave"}, {"t": "ping", "n": 4}]
        for m in messages:
            decoded = protocol.decode_client(protocol.encode(m))
            self.assertEqual(decoded["t"], m["t"])

    def test_encoding_is_one_line(self):
        data = protocol.encode({"t": "ping", "n": 1})
        self.assertTrue(data.endswith(b"\n"))
        self.assertEqual(data.count(b"\n"), 1)

    def test_rejects_garbage(self):
        bad = [b"", b"nope", b"[]", b"123", b'{"v": 1}', b'{"t": 5}', b'{"t": "inventado"}',
               b'{"t": "ready"}', b'{"t": "ready", "ready": "yes"}', b"\xff\xfe", b'{"t": "ping", "n": true}',
               b'{"t": "ping", "n": 1.5}', b'{"t": "ping", "n": "1"}']
        for data in bad:
            with self.assertRaises(protocol.ProtocolError, msg=data):
                protocol.decode_client(data)

    def test_rejects_oversized_messages(self):
        with self.assertRaises(protocol.ProtocolError):
            protocol.decode_client(b'{"t":"hello","v":1,"name":"' + b"x" * protocol.MAX_LINE + b'"}')
        with self.assertRaises(protocol.ProtocolError):
            protocol.encode({"t": "ping", "n": 1, "pad": "x" * protocol.MAX_LINE})

    def test_hello_checks_version_and_cleans_the_name(self):
        with self.assertRaises(protocol.ProtocolError):
            protocol.decode_client(protocol.encode({"t": "hello", "v": 99, "name": "x"}))
        m = protocol.decode_client(protocol.encode({"t": "hello", "v": 1, "name": "  \x07Ana\n" + "z" * 40}))
        self.assertTrue(m["name"].startswith("Ana"))
        self.assertLessEqual(len(m["name"]), protocol.MAX_NAME)
        self.assertEqual(protocol.clean_name("\x00\x01"), "Player")

    def test_difficulty_and_room_validation(self):
        with self.assertRaises(protocol.ProtocolError):
            protocol.decode_client(protocol.encode({"t": "create", "difficulty": "imposible"}))
        self.assertEqual(protocol.clean_room("ab-12 !c9d8e7f6x"), "AB12C9D8")

    def test_move_validation(self):
        ok = protocol.decode_client(protocol.encode(protocol.move_jump(1, 1, 3, 1)))
        self.assertEqual(ok["tx"], 3)
        bad = [{"t": "move", "kind": "teleport", "x": 1, "y": 1},
               {"t": "move", "kind": "jump", "x": 1, "y": 1},
               {"t": "move", "kind": "jump", "x": 1, "y": 1, "tx": "3", "ty": 1},
               {"t": "move", "kind": "shift", "x": 1, "y": 1},
               {"t": "move", "kind": "shift", "x": 1, "y": 1, "dir": "diagonal"},
               {"t": "move", "kind": "jump", "x": 0, "y": 1, "tx": 2, "ty": 1},
               {"t": "move", "kind": "jump", "x": 1, "y": 1, "tx": 99, "ty": 1},
               {"t": "move", "kind": "jump", "x": True, "y": 1, "tx": 3, "ty": 1}]
        for m in bad:
            with self.assertRaises(protocol.ProtocolError, msg=m):
                protocol.decode_client(json.dumps(m).encode())

    def test_server_messages_are_validated_by_the_client_too(self):
        go = {"t": "go", "rows": ["###", "#.#", "###"], "difficulty": "beginner", "seed": 5}
        self.assertEqual(protocol.decode_server(protocol.encode(go))["seed"], 5)
        for rows in ([], ["##", "#"], ["#x#", "###", "###"], "###"):
            with self.assertRaises(protocol.ProtocolError):
                protocol.decode_server(protocol.encode(dict(go, rows=rows)))
        with self.assertRaises(protocol.ProtocolError):
            protocol.decode_server(protocol.encode({"t": "finish", "winner": "a", "reason": "magia"}))


# ============ partida ============
def lobby(difficulty="beginner", clock=None, rng=None):
    clock = clock or FakeTime()
    m = Match(difficulty, clock=clock, rng=rng or FixedRng())
    m.join("a", "Ana")
    m.join("b", "Beto")
    m.drain()
    return m, clock


def start(difficulty="beginner", clock=None):
    m, clock = lobby(difficulty, clock)
    m.set_ready("a", True)
    m.set_ready("b", True)
    for _ in range(3):
        clock.t += 1.0
        m.tick()
    return m, clock


def give_chain(m, clock, pid="a"):
    """Sustituye el tablero de un jugador por uno que se gana en dos saltos (para probar reglas sueltas)."""
    m.players[pid].game = Game("beginner", board=make_board(3, CHAIN), clock=Clock(clock))


def types(events):
    return [(t, e["t"]) for t, e in events]


class RoomTests(unittest.TestCase):
    def test_joining_announces_the_room_to_everyone(self):
        m = Match(clock=FakeTime())
        m.join("a", "Ana")
        ev = m.drain()
        self.assertEqual(types(ev), [("a", "session"), ("a", "room")])    # la clave de reconexión es solo de ella
        self.assertEqual(ev[1][1]["players"][0]["host"], True)
        m.join("b", "Beto")
        self.assertEqual(sorted(types(m.drain())), [("a", "room"), ("b", "room"), ("b", "session")])

    def test_ready_button_needs_the_second_player(self):
        m = Match(clock=FakeTime())
        m.join("a", "Ana")
        with self.assertRaises(MatchError) as ctx:
            m.set_ready("a", True)
        self.assertEqual(ctx.exception.code, "need_opponent")

    def test_only_two_players_and_no_joining_midgame(self):
        m, _ = lobby()
        with self.assertRaises(MatchError) as ctx:
            m.join("c", "Cris")
        self.assertEqual(ctx.exception.code, "room_full")
        m2, _ = start()
        m2.leave("b")
        with self.assertRaises(MatchError):
            m2.join("c", "Cris")

    def test_only_the_host_chooses_the_size_and_it_resets_ready(self):
        m, _ = lobby()
        with self.assertRaises(MatchError) as ctx:
            m.set_difficulty("b", "master")
        self.assertEqual(ctx.exception.code, "not_host")
        m.set_ready("b", True)
        m.set_difficulty("a", "expert")
        self.assertEqual(m.difficulty, "expert")
        self.assertFalse(any(p.ready for p in m.players.values()))

    def test_host_leaving_passes_the_room_to_the_other_player(self):
        m, _ = lobby()
        m.set_ready("b", True)
        m.leave("a")
        self.assertEqual(m.host_id, "b")
        self.assertEqual(m.state, "lobby")
        self.assertFalse(m.players["b"].ready)
        m.leave("b")
        self.assertEqual(m.state, "closed")


class CountdownAndBoardTests(unittest.TestCase):
    def test_countdown_then_go_with_one_identical_board(self):
        m, clock = lobby()
        m.set_ready("a", True)
        self.assertEqual(m.state, "lobby")
        m.set_ready("b", True)
        self.assertEqual(m.state, "countdown")
        seen = [e["n"] for _, e in m.drain() if e["t"] == "countdown"]
        for _ in range(3):
            clock.t += 1.0
            m.tick()
        events = m.drain()
        seen += [e["n"] for _, e in events if e["t"] == "countdown"]
        self.assertEqual(seen, [3, 2, 1])
        go = [(t, e) for t, e in events if e["t"] == "go"]
        self.assertEqual([t for t, _ in go], ["*"])
        rows = go[0][1]["rows"]
        self.assertEqual(m.players["a"].game.board.to_rows(), rows)
        self.assertEqual(m.players["b"].game.board.to_rows(), rows)
        self.assertEqual(rows, Board.generate(3, go[0][1]["seed"])[0].to_rows())
        self.assertEqual(sum(r.count(".") for r in rows), 1)              # un solo hueco
        self.assertEqual(m.state, "running")

    def test_boards_are_independent_copies(self):
        m, _ = start()
        a, b = m.players["a"].game, m.players["b"].game
        self.assertIsNot(a.board, b.board)
        a.board.set_piece(1, 1, False)
        self.assertNotEqual(a.board.to_rows(), b.board.to_rows())

    def test_a_late_tick_catches_up_in_order(self):
        m, clock = lobby()
        m.set_ready("a", True)
        m.set_ready("b", True)
        m.drain()
        clock.t += 10.0
        m.tick()
        kinds = [e["t"] for _, e in m.drain()]
        self.assertEqual(kinds, ["countdown", "countdown", "go"])         # 2, 1, go
        self.assertEqual(m.state, "running")

    def test_changing_your_mind_cancels_the_countdown(self):
        m, clock = lobby()
        m.set_ready("a", True)
        m.set_ready("b", True)
        m.drain()
        m.set_ready("b", False)
        self.assertEqual(m.state, "lobby")
        self.assertIn(("*", "countdown"), types(m.drain()))
        clock.t += 5
        m.tick()
        self.assertEqual(m.state, "lobby")                                # no arranca sola

    def test_different_difficulties_use_the_right_size(self):
        for d, n in (("intermediate", 9), ("advanced", 12)):
            m, _ = start(d)
            self.assertEqual(len(m.start_rows), n)


class MoveTests(unittest.TestCase):
    def setUp(self):
        self.m, self.clock = start()
        give_chain(self.m, self.clock, "a")
        give_chain(self.m, self.clock, "b")
        self.m.drain()

    def test_valid_jump_updates_the_player_and_informs_the_rival(self):
        self.assertTrue(self.m.move("a", protocol.move_jump(1, 1, 3, 1)))
        ev = self.m.drain()
        mine = [e for t, e in ev if t == "a"][0]
        # 10 por la pieza y 5 por cada una de las dos columnas que el salto deja vacías.
        self.assertEqual((mine["t"], mine["ok"], mine["score"], mine["pieces"]), ("move_result", True, 20, 2))
        self.assertEqual(mine["lines"], [["column", 1], ["column", 2]])
        rival = [e for t, e in ev if t == "b"][0]
        self.assertEqual((rival["t"], rival["pieces"]), ("rival", 2))
        self.assertEqual(self.m.players["b"].game.pieces, 3)              # el otro tablero no cambia

    def test_invalid_moves_are_refused_and_the_state_is_resent(self):
        bad = [protocol.move_jump(1, 1, 3, 3), protocol.move_jump(2, 2, 2, 2), protocol.move_jump(3, 3, 1, 3),
               protocol.move_jump(1, 1, 2, 1), protocol.move_shift(3, 3, "up")]
        for message in bad:
            self.assertFalse(self.m.move("a", message), message)
            ev = self.m.drain()
            self.assertEqual([e["t"] for t, e in ev if t == "a"], ["move_result", "state"])
            self.assertFalse([e for t, e in ev if e["t"] == "move_result"][0]["ok"])
        self.assertEqual(self.m.players["a"].game.score, 0)

    def test_a_shift_without_points_is_refused(self):
        self.assertFalse(self.m.move("a", protocol.move_shift(1, 1, "up")))
        self.assertEqual(self.m.drain()[0][1]["reason"], "no_points")

    def test_a_client_cannot_claim_a_score(self):
        self.m.move("a", dict(protocol.move_jump(1, 1, 3, 1), score=99999, time=0.1))
        self.assertEqual(self.m.players["a"].game.score, 20)         # lo que dan las reglas, no lo que diga el cliente

    def test_moves_outside_a_running_match_are_rejected(self):
        m, _ = lobby()
        with self.assertRaises(MatchError) as ctx:
            m.move("a", protocol.move_jump(1, 1, 3, 1))
        self.assertEqual(ctx.exception.code, "not_running")

    def test_sync_returns_the_authoritative_state(self):
        self.m.move("a", protocol.move_jump(1, 1, 3, 1))
        self.m.drain()
        self.m.sync("a")
        state = self.m.drain()[0][1]
        self.assertEqual((state["t"], state["score"], state["moves_done"]), ("state", 20, 1))
        self.assertEqual(state["rows"], self.m.players["a"].game.board.to_rows())


class EndingTests(unittest.TestCase):
    def setUp(self):
        self.m, self.clock = start()
        give_chain(self.m, self.clock, "a")
        give_chain(self.m, self.clock, "b")
        self.m.drain()

    def finish_events(self):
        return [e for _, e in self.m.drain() if e["t"] == "finish"]

    def test_first_to_clear_wins_and_the_loser_is_locked_out(self):
        self.clock.t += 12
        self.m.move("a", protocol.move_jump(1, 1, 3, 1))
        self.m.move("b", protocol.move_jump(1, 1, 3, 1))
        self.m.move("a", protocol.move_jump(3, 1, 3, 3))
        self.assertEqual((self.m.state, self.m.winner, self.m.reason), ("finished", "a", "cleared"))
        fin = self.finish_events()
        self.assertEqual(len(fin), 1)
        self.assertEqual(fin[0]["results"]["a"]["time"], 12.0)
        self.assertGreater(fin[0]["results"]["a"]["score"], fin[0]["results"]["b"]["score"])
        with self.assertRaises(MatchError):
            self.m.move("b", protocol.move_jump(3, 1, 3, 3))              # el tablero del perdedor se cerró
        self.assertEqual(self.m.players["b"].game.pieces, 2)

    def test_server_time_is_what_counts(self):
        self.clock.t += 7.5
        self.m.move("a", protocol.move_jump(1, 1, 3, 1))
        self.clock.t += 2.5
        self.m.move("a", protocol.move_jump(3, 1, 3, 3))
        self.assertEqual(self.finish_events()[0]["results"]["a"]["time"], 10.0)

    def test_a_dead_board_loses_and_the_rival_wins_without_finishing(self):
        m, clock = start()
        # Tablero 5x5 que queda sin saltos y sin puntos tras un salto.
        m.players["a"].game = Game("intermediate", board=make_board(5, [(1, 1), (2, 1), (5, 5), (1, 5)]),
                                   clock=Clock(clock))
        m.drain()
        m.move("a", protocol.move_jump(1, 1, 3, 1))
        self.assertEqual((m.state, m.winner, m.reason), ("finished", "b", "dead"))
        fin = [e for _, e in m.drain() if e["t"] == "finish"][0]
        self.assertEqual(fin["results"]["b"]["pieces"], m.players["b"].game.pieces)

    def test_dead_board_wins_even_with_fewer_pieces_left(self):
        # Quien llega a un tablero muerto con pocas piezas no gana por eso (anti trampas).
        m, clock = start()
        m.players["a"].game = Game("intermediate", board=make_board(5, [(1, 1), (2, 1), (5, 5)]),
                                   clock=Clock(clock))
        m.drain()
        m.move("a", protocol.move_jump(1, 1, 3, 1))
        self.assertEqual(m.winner, "b")

    def test_surrender_and_disconnect_give_the_win_to_the_rival(self):
        self.m.surrender("a")
        self.assertEqual((self.m.winner, self.m.reason), ("b", "surrender"))
        m, _ = start()
        m.leave("b")
        self.assertEqual((m.winner, m.reason), ("a", "disconnect"))

    def test_nothing_happens_twice_after_the_end(self):
        self.m.surrender("a")
        self.m.drain()
        with self.assertRaises(MatchError):
            self.m.surrender("b")
        self.m.leave("a")
        self.assertEqual(self.m.winner, "b")
        self.assertEqual(self.finish_events(), [])


class ReconnectTests(unittest.TestCase):
    def setUp(self):
        self.m, self.clock = start()
        give_chain(self.m, self.clock, "a")
        give_chain(self.m, self.clock, "b")
        self.token = self.m.players["b"].token
        self.m.drain()

    def kinds(self):
        return [(t, e["t"]) for t, e in self.m.drain()]

    def test_each_player_gets_a_different_secret_and_nobody_else_sees_it(self):
        self.assertNotEqual(self.m.players["a"].token, self.m.players["b"].token)
        self.assertEqual(len(self.token), 32)
        for p in self.m.players:
            self.assertNotIn("token", self.m._room_message(p))

    def test_a_dropped_player_is_waited_for_and_the_rival_is_told(self):
        self.m.disconnect("b")
        self.assertEqual(self.m.state, "running")
        ev = self.m.drain()
        self.assertEqual(ev, [("a", {"t": "rival_status", "away": True, "seconds": 60})])

    def test_the_rival_keeps_playing_and_can_win_while_the_other_is_away(self):
        self.m.disconnect("b")
        self.m.drain()
        self.clock.t += 10
        self.m.move("a", protocol.move_jump(1, 1, 3, 1))
        self.m.move("a", protocol.move_jump(3, 1, 3, 3))
        self.assertEqual((self.m.state, self.m.winner, self.m.reason), ("finished", "a", "cleared"))

    def test_not_coming_back_in_time_loses_by_disconnect(self):
        self.m.disconnect("b")
        self.m.drain()
        self.clock.t += 59
        self.m.tick()
        self.assertEqual(self.m.state, "running")
        self.clock.t += 2
        self.m.tick()
        self.assertEqual((self.m.state, self.m.winner, self.m.reason), ("finished", "a", "disconnect"))

    def test_coming_back_in_time_restores_the_board_and_tells_the_rival(self):
        self.m.move("b", protocol.move_jump(1, 1, 3, 1))
        self.m.disconnect("b")
        self.m.drain()
        self.clock.t += 30
        self.assertEqual(self.m.resume(self.token), "b")
        kinds = self.kinds()
        self.assertEqual([k for k in kinds if k[0] == "b"], [("b", "resumed"), ("b", "room"), ("b", "state")])
        self.assertIn(("a", "rival_status"), kinds)
        self.clock.t += 100                                   # ya no hay nada que caducar
        self.m.tick()
        self.assertEqual(self.m.state, "running")
        self.assertEqual(self.m.players["b"].game.moves_done, 1)

    def test_a_wrong_secret_is_refused_and_the_rivals_secret_gives_the_rivals_seat(self):
        self.m.disconnect("b")
        with self.assertRaises(MatchError) as ctx:
            self.m.resume("0" * 32)
        self.assertEqual(ctx.exception.code, "resume_failed")
        self.assertEqual(self.m.resume(self.m.players["a"].token), "a")   # cada secreto abre solo su propio asiento

    def test_resuming_before_the_server_noticed_the_drop_is_allowed_and_silent_for_the_rival(self):
        self.assertEqual(self.m.resume(self.token), "b")      # b nunca fue marcado como ausente
        self.assertNotIn(("a", "rival_status"), self.kinds())

    def test_coming_back_after_the_rival_won_delivers_the_result(self):
        self.m.disconnect("b")
        self.m.move("a", protocol.move_jump(1, 1, 3, 1))
        self.m.move("a", protocol.move_jump(3, 1, 3, 3))
        self.m.drain()
        self.m.resume(self.token)
        kinds = self.kinds()
        self.assertIn(("b", "finish"), kinds)

    def test_dropping_outside_a_race_leaves_immediately(self):
        m, _ = lobby()
        m.disconnect("b")
        self.assertEqual(list(m.players), ["a"])
        self.assertEqual(m.state, "lobby")

    def test_leaving_on_purpose_during_a_race_still_loses_at_once(self):
        self.m.leave("b")
        self.assertEqual((self.m.state, self.m.winner, self.m.reason), ("finished", "a", "disconnect"))


class RivalAlertTests(unittest.TestCase):
    def test_alerts_fire_once_each_in_order_and_never_more_than_one_per_move(self):
        m, clock = start("intermediate")
        m.drain()
        alerts, moves = [], 0
        game = m.players["a"].game
        while game.status == Status.PLAYING and moves < 200:
            found = None
            n = game.board.size
            for x in range(1, n + 1):
                for y in range(1, n + 1):
                    t = game.board.jumps_from(x, y)
                    if t:
                        found = (x, y, t[0])
                        break
                if found:
                    break
            if not found:
                break
            m.move("a", protocol.move_jump(found[0], found[1], found[2][0], found[2][1]))
            moves += 1
            for target, e in m.drain():
                if e["t"] == "rival":
                    self.assertEqual(target, "b")
                    if e["alert"] is not None:
                        alerts.append(e["alert"])
        self.assertGreater(moves, 30)
        self.assertEqual(alerts, sorted(set(alerts), reverse=True))        # descendentes y sin repetir
        self.assertTrue(set(alerts) <= set(ALERT_THRESHOLDS))
        self.assertIn(75, alerts)
        self.assertIn(50, alerts)

    def test_rival_message_always_reports_progress(self):
        m, clock = start()
        give_chain(m, clock, "a")
        m.drain()
        m.move("a", protocol.move_jump(1, 1, 3, 1))
        rival = [e for t, e in m.drain() if t == "b"][0]
        self.assertEqual((rival["pieces"], rival["percent_remaining"]), (2, 50))


class RematchTests(unittest.TestCase):
    def finished(self):
        m, clock = start()
        m.surrender("a")
        m.drain()
        return m, clock

    def test_rematch_needs_a_finished_game(self):
        m, _ = start()
        with self.assertRaises(MatchError) as ctx:
            m.rematch("a")
        self.assertEqual(ctx.exception.code, "not_finished")

    def test_one_vote_is_not_enough_and_two_reset_the_room(self):
        m, _ = self.finished()
        m.rematch("a")
        self.assertEqual(m.state, "finished")
        m.rematch("b")
        self.assertEqual(m.state, "lobby")
        self.assertIsNone(m.winner)
        rooms = [e for t, e in m.drain() if e["t"] == "room"]
        self.assertEqual(len(rooms), 2)
        self.assertFalse(any(p["ready"] for p in rooms[0]["players"]))

    def test_a_new_game_gets_a_new_board_that_avoids_the_last_hole(self):
        m, clock = start()
        first = m.start_rows
        m.surrender("a")
        m.rematch("a")
        m.rematch("b")
        m.set_ready("a", True)
        m.set_ready("b", True)
        for _ in range(3):
            clock.t += 1.0
            m.tick()
        self.assertEqual(m.state, "running")
        self.assertNotEqual(m.start_rows, first)                        # el hueco no se repite en la revancha

    def test_a_player_who_left_cancels_the_rematch(self):
        m, _ = self.finished()
        m.rematch("a")
        m.leave("b")
        with self.assertRaises(MatchError) as ctx:
            m.rematch("a")
        self.assertEqual(ctx.exception.code, "need_opponent")
        rooms = [e for t, e in m.drain() if e["t"] == "room"]
        self.assertEqual(len(rooms[-1]["players"]), 1)                 # el que se queda se entera

    def test_a_fixed_board_is_used_as_given(self):
        m = Match(clock=FakeTime(), board_rows=ROWS_FIXED)
        m.join("a", "A")
        m.join("b", "B")
        m.set_ready("a", True)
        m.set_ready("b", True)
        m.clock.t += 5
        m.tick()
        self.assertEqual(m.start_rows, ROWS_FIXED)


ROWS_FIXED = make_board(3, CHAIN).to_rows()


# ============ repetición ============
class ReplayTests(unittest.TestCase):
    def play(self):
        ft = FakeTime()
        g = Game("beginner", board=make_board(3, CHAIN), clock=Clock(ft))
        rows = g.board.to_rows()
        ft.t = 4
        g.press_space(1, 1)
        g.press_space(3, 1)
        ft.t = 13
        g.press_space(3, 1)
        g.press_space(3, 3)
        return g, rows

    def test_replaying_a_log_gives_the_same_result(self):
        g, rows = self.play()
        again = replay("beginner", rows, moves_from_log(g.log))
        self.assertEqual((again.status, again.final_score, again.final_time, again.pieces),
                         (g.status, g.final_score, g.final_time, g.pieces))
        self.assertEqual(again.status, Status.WON)

    def test_only_effective_moves_are_replayed(self):
        g, rows = self.play()
        kinds = [m["kind"] for _, m in moves_from_log(g.log)]
        self.assertEqual(kinds, ["jump", "jump"])

    def test_shift_moves_are_converted_to_directions(self):
        g, _ = make_game(3, [(1, 1), (3, 3)], score=100)
        g.shift(1, 1, "right")
        moves = moves_from_log(g.log)
        self.assertEqual(moves[0][1], {"kind": "shift", "x": 1, "y": 1, "dir": "right"})

    def test_an_illegal_move_is_reported_with_its_position(self):
        rows = make_board(3, CHAIN).to_rows()
        moves = [(1.0, protocol.move_jump(1, 1, 3, 1)), (2.0, protocol.move_jump(1, 1, 3, 1))]
        with self.assertRaises(ReplayError) as ctx:
            replay("beginner", rows, moves)
        self.assertEqual(ctx.exception.index, 1)

    def test_moves_after_the_game_ended_are_illegal(self):
        rows = make_board(3, CHAIN).to_rows()
        moves = [(1.0, protocol.move_jump(1, 1, 3, 1)), (2.0, protocol.move_jump(3, 1, 3, 3)),
                 (3.0, protocol.move_jump(3, 3, 3, 1))]
        with self.assertRaises(ReplayError) as ctx:
            replay("beginner", rows, moves)
        self.assertEqual(ctx.exception.index, 2)

    def test_a_match_result_can_be_verified_by_replaying_its_moves(self):
        m, clock = start()
        give_chain(m, clock, "a")
        rows = m.players["a"].game.board.to_rows()
        clock.t += 6
        m.move("a", protocol.move_jump(1, 1, 3, 1))
        clock.t += 3
        m.move("a", protocol.move_jump(3, 1, 3, 3))
        moves = moves_from_log(m.players["a"].game.log)
        again = replay("beginner", rows, moves)
        self.assertEqual(again.final_score, m.players["a"].final["score"])


if __name__ == "__main__":
    unittest.main()
