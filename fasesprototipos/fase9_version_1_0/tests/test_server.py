"""Pruebas con conexiones TCP reales en localhost: servidor y clientes de verdad, sin simulaciones de red."""
import os
import socket
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from test_core import make_board  # noqa: E402

from blindblock.net import addresses, firewall, protocol  # noqa: E402
from blindblock.net.client import GameClient, parse_address  # noqa: E402
from blindblock.net.server import GameServer  # noqa: E402

CHAIN = [(1, 1), (2, 1), (3, 2)]
FAST = lambda: time.monotonic() * 30            # noqa: E731 - la cuenta de 3 segundos dura 0,1 s


class Peer:
    """Un cliente real con una bandeja de mensajes para esperar tipos concretos."""

    def __init__(self, port, name, token=None):
        self.client = GameClient()
        self.log = []
        self.pos = 0
        self.client.start("127.0.0.1", port, name, token=token)

    def token(self):
        self.pump()
        return next(m["token"] for m in self.log if m["t"] == "session")

    def pump(self):
        self.log.extend(self.client.poll())

    def expect(self, kind, timeout=4.0, **fields):
        end = time.time() + timeout
        while True:
            self.pump()
            for i in range(self.pos, len(self.log)):
                m = self.log[i]
                if m["t"] == kind and all(m.get(k) == v for k, v in fields.items()):
                    self.pos = i + 1
                    return m
            if time.time() > end:
                raise AssertionError(f"no llegó {kind} {fields}; recibido: {self.log[self.pos:]}")
            time.sleep(0.01)

    def send(self, message):
        assert self.client.send(message)

    def join(self, room_players=None):
        self.expect("connected")
        self.expect("welcome")
        self.send({"t": "join", "room": ""})
        return self.expect("room")

    def close(self):
        self.client.close()


class ServerCase(unittest.TestCase):
    def serve(self, **kw):
        kw.setdefault("bind", "127.0.0.1")
        kw.setdefault("port", 0)
        kw.setdefault("clock", FAST)
        server = GameServer(**kw)
        server.start()
        self.addCleanup(server.stop)
        return server

    def peer(self, server, name, token=None):
        p = Peer(server.port, name, token)
        self.addCleanup(p.close)
        return p

    def two_ready(self, server):
        a, b = self.peer(server, "Ana"), self.peer(server, "Beto")
        a.join()
        b.join()
        return a, b


class ConnectionTests(ServerCase):
    def test_hello_gets_a_welcome_and_join_gets_the_room(self):
        server = self.serve()
        a = self.peer(server, "Ana")
        a.expect("connected")
        w = a.expect("welcome")
        self.assertEqual(w["v"], protocol.PROTOCOL_VERSION)
        a.send({"t": "join", "room": ""})
        room = a.expect("room")
        self.assertEqual([p["name"] for p in room["players"]], ["Ana"])
        self.assertTrue(room["players"][0]["host"])

    def test_the_second_player_triggers_a_room_update_for_both(self):
        server = self.serve()
        a, b = self.peer(server, "Ana"), self.peer(server, "Beto")
        a.join()
        b.join()
        room = a.expect("room")
        self.assertEqual([p["name"] for p in room["players"]], ["Ana", "Beto"])

    def test_nothing_works_before_hello(self):
        server = self.serve()
        s = socket.create_connection(("127.0.0.1", server.port), timeout=3)
        s.sendall(protocol.encode({"t": "join", "room": ""}))
        self.assertIn(b"no_hello", s.recv(4096))
        s.close()

    def test_garbage_gets_errors_and_then_a_disconnect(self):
        server = self.serve()
        s = socket.create_connection(("127.0.0.1", server.port), timeout=3)
        for _ in range(3):
            s.sendall(b"esto no es json\n")
        data = b""
        end = time.time() + 3
        while time.time() < end:
            chunk = s.recv(4096)
            if not chunk:
                break
            data += chunk
        self.assertEqual(data.count(b"bad_message"), 3)
        self.assertEqual(s.recv(10), b"")                        # el servidor cortó
        s.close()

    def test_an_oversized_line_is_cut_off(self):
        server = self.serve()
        s = socket.create_connection(("127.0.0.1", server.port), timeout=3)
        try:
            s.sendall(b"x" * (protocol.MAX_LINE * 3))
        except OSError:
            pass
        s.settimeout(3)
        try:
            self.assertEqual(s.recv(4096), b"")
        except ConnectionError:
            pass
        s.close()
        self.assertEqual(len(server.connections), 0)

    def test_a_third_player_is_refused(self):
        server = self.serve()
        a, b, c = (self.peer(server, n) for n in ("A", "B", "C"))
        a.join()
        b.join()
        c.expect("welcome")
        c.send({"t": "join", "room": ""})
        self.assertEqual(c.expect("error")["code"], "room_full")

    def test_two_hosts_run_independent_rooms_at_the_same_time(self):
        """Cuatro personas en la misma red de Radmin: dos salas, cada una en la computadora de su anfitrión."""
        s1, s2 = self.serve(), self.serve()
        self.assertNotEqual(s1.port, s2.port)
        ana, beto = self.peer(s1, "Ana"), self.peer(s1, "Beto")
        cris, dani = self.peer(s2, "Cris"), self.peer(s2, "Dani")
        for p in (ana, beto, cris, dani):
            p.join()
        room1 = ana.expect("room", timeout=2.0)
        while len(room1["players"]) < 2:
            room1 = ana.expect("room")
        room2 = cris.expect("room", timeout=2.0)
        while len(room2["players"]) < 2:
            room2 = cris.expect("room")
        self.assertEqual({p["name"] for p in room1["players"]}, {"Ana", "Beto"})
        self.assertEqual({p["name"] for p in room2["players"]}, {"Cris", "Dani"})
        ana.send({"t": "ready", "ready": True})                       # lo que pasa en una sala no toca la otra
        ana.expect("room", timeout=2.0)
        cris.pump()
        self.assertFalse(any(p["ready"] for m in cris.log if m["t"] == "room" for p in m["players"]))

    def test_idle_connections_are_dropped(self):
        server = self.serve(idle_timeout=0.4)
        a = self.peer(server, "Ana")
        a.expect("connected")
        self.assertEqual(a.expect("closed", timeout=3)["reason"], "lost")

    def test_connecting_to_nothing_fails_fast(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        p = Peer(port, "Ana")
        self.addCleanup(p.close)
        self.assertEqual(p.expect("closed")["reason"], "connect_failed")

    def test_a_busy_port_raises(self):
        server = self.serve()
        with self.assertRaises(OSError):
            GameServer(bind="127.0.0.1", port=server.port).start()

    def test_ping_gets_a_pong(self):
        server = self.serve()
        a = self.peer(server, "Ana")
        a.expect("welcome")
        a.send({"t": "ping", "n": 7})
        self.assertEqual(a.expect("pong")["n"], 7)


class FullMatchTests(ServerCase):
    def start_match(self):
        server = self.serve(board_rows=make_board(3, CHAIN).to_rows())
        a, b = self.peer(server, "Ana"), self.peer(server, "Beto")
        a.join()
        b.join()
        a.expect("room")
        a.send({"t": "ready", "ready": True})
        b.send({"t": "ready", "ready": True})
        for p in (a, b):
            self.assertEqual([p.expect("countdown")["n"] for _ in range(3)], [3, 2, 1])
        return server, a, b, a.expect("go"), b.expect("go")

    def test_ready_needs_an_opponent(self):
        server = self.serve()
        a = self.peer(server, "Ana")
        a.join()
        a.send({"t": "ready", "ready": True})
        self.assertEqual(a.expect("error")["code"], "need_opponent")

    def test_countdown_then_the_same_board_for_both(self):
        server, a, b, go_a, go_b = self.start_match()
        self.assertEqual(go_a["rows"], go_b["rows"])
        self.assertEqual(go_a["rows"], make_board(3, CHAIN).to_rows())

    def test_a_full_race_first_to_clear_wins(self):
        server, a, b, go, _ = self.start_match()
        a.send(protocol.move_jump(1, 1, 3, 1))
        res = a.expect("move_result")
        self.assertTrue(res["ok"])
        self.assertEqual(b.expect("rival")["pieces"], 2)
        a.send(protocol.move_jump(3, 1, 3, 3))
        fin_a, fin_b = a.expect("finish"), b.expect("finish")
        self.assertEqual((fin_a["winner"], fin_a["reason"]), (fin_b["winner"], "cleared"))
        names = {r["name"]: r for r in fin_a["results"].values()}
        self.assertGreater(names["Ana"]["score"], names["Beto"]["score"])
        b.send(protocol.move_jump(1, 1, 3, 1))                   # el tablero del perdedor ya está cerrado
        self.assertEqual(b.expect("error")["code"], "not_running")

    def test_an_invalid_move_is_refused_and_resynced(self):
        server, a, b, go, _ = self.start_match()
        a.send(protocol.move_jump(1, 1, 3, 3))
        self.assertFalse(a.expect("move_result")["ok"])
        self.assertEqual(a.expect("state")["rows"], go["rows"])

    def test_disconnecting_gives_the_rival_the_win(self):
        server, a, b, go, _ = self.start_match()
        b.close()
        fin = a.expect("finish")
        self.assertEqual(fin["reason"], "disconnect")
        self.assertEqual(fin["winner"], a.log[[m["t"] for m in a.log].index("welcome")]["id"])

    def test_a_player_who_drops_can_come_back_and_keep_racing(self):
        server, a, b, go, _ = self.start_match()
        token = b.token()
        b_id = b.log[[m["t"] for m in b.log].index("welcome")]["id"]
        b.send(protocol.move_jump(1, 1, 3, 1))
        b.expect("move_result")
        b.close()                                              # se cae la conexión (sin avisar)
        away = a.expect("rival_status")
        self.assertEqual((away["away"], away["seconds"]), (True, 60))
        b2 = self.peer(server, "Beto", token=token)            # vuelve con su secreto
        self.assertEqual(b2.expect("resumed")["id"], b_id)     # es el mismo jugador de antes
        state = b2.expect("state")
        self.assertEqual(state["moves_done"], 1)               # conserva lo que ya había jugado
        self.assertEqual(sum(r.count("#") for r in state["rows"]), 2)
        self.assertFalse(a.expect("rival_status")["away"])
        b2.send(protocol.move_jump(3, 1, 3, 3))                # y puede terminar la carrera
        fin = b2.expect("finish")
        self.assertEqual((fin["winner"], fin["reason"]), (b_id, "cleared"))
        self.assertEqual(a.expect("finish")["winner"], b_id)

    def test_coming_back_before_the_server_noticed_replaces_the_old_connection(self):
        server, a, b, go, _ = self.start_match()
        token = b.token()
        b2 = self.peer(server, "Beto", token=token)            # b sigue "conectado" a medias
        b2.expect("resumed")
        b2.expect("state")
        b2.send(protocol.move_jump(1, 1, 3, 1))
        self.assertTrue(b2.expect("move_result")["ok"])
        self.assertEqual(b.expect("closed")["reason"], "lost")  # el servidor cerró la conexión vieja
        self.assertEqual(len([c for c in server.connections.values() if c.in_match]), 2)

    def test_a_wrong_secret_gets_resume_failed(self):
        server, a, b, go, _ = self.start_match()
        ghost = self.peer(server, "Intruso", token="a" * 32)
        self.assertEqual(ghost.expect("error")["code"], "resume_failed")

    def test_a_player_who_never_returns_loses_after_the_wait(self):
        server, a, b, go, _ = self.start_match()
        b.close()
        self.assertTrue(a.expect("rival_status")["away"])
        fin = a.expect("finish", timeout=6.0)                 # el reloj de estas pruebas va 30 veces más rápido
        self.assertEqual(fin["reason"], "disconnect")

    def test_surrender(self):
        server, a, b, go, _ = self.start_match()
        b.send({"t": "surrender"})
        self.assertEqual(a.expect("finish")["reason"], "surrender")

    def test_rematch_returns_both_to_the_room_and_a_new_game_can_start(self):
        server, a, b, go, _ = self.start_match()
        a.send({"t": "surrender"})
        a.expect("finish")
        b.expect("finish")
        a.send({"t": "rematch"})
        b.send({"t": "rematch"})
        room = a.expect("room")
        self.assertFalse(any(p["ready"] for p in room["players"]))
        a.send({"t": "ready", "ready": True})
        b.send({"t": "ready", "ready": True})
        self.assertEqual(a.expect("go")["rows"], go["rows"])

    def test_the_board_is_random_with_a_single_hole_when_not_fixed(self):
        server = self.serve()
        a, b = self.peer(server, "Ana"), self.peer(server, "Beto")
        a.join()
        b.join()
        a.send({"t": "ready", "ready": True})
        b.send({"t": "ready", "ready": True})
        go = a.expect("go")
        self.assertEqual(sum(r.count(".") for r in go["rows"]), 1)
        self.assertEqual(go["rows"], b.expect("go")["rows"])


class AddressParsingTests(unittest.TestCase):
    def test_valid_addresses(self):
        self.assertEqual(parse_address("192.168.1.5"), ("192.168.1.5", 7777))
        self.assertEqual(parse_address(" 26.1.2.3:7800 "), ("26.1.2.3", 7800))
        self.assertEqual(parse_address("localhost"), ("localhost", 7777))

    def test_invalid_addresses(self):
        for text in ("", "   ", "1.2.3.4:", "1.2.3.4:abc", "1.2.3.4:0", "1.2.3.4:70000", "a:b:c", ":7777", "a b"):
            with self.assertRaises(ValueError, msg=text):
                parse_address(text)


class AddressListTests(unittest.TestCase):
    def test_classification(self):
        self.assertEqual(addresses.classify("192.168.1.20"), "lan")
        self.assertEqual(addresses.classify("10.0.0.7"), "lan")
        self.assertEqual(addresses.classify("172.20.1.1"), "lan")
        self.assertEqual(addresses.classify("26.208.68.234"), "radmin")
        self.assertEqual(addresses.classify("100.100.1.1"), "vpn")
        for ip in ("127.0.0.1", "169.254.3.4", "8.8.8.8", "0.0.0.0", "::1", "basura"):
            self.assertEqual(addresses.classify(ip), "skip", ip)

    def test_list_is_sorted_and_deduplicated(self):
        found = addresses.local_addresses({"Radmin": ["26.1.1.1"], "Wi-Fi": ["192.168.1.9", "169.254.1.1"],
                                           "Ethernet": ["192.168.1.9"], "Loopback": ["127.0.0.1"]})
        self.assertEqual(found, [("lan", "192.168.1.9"), ("radmin", "26.1.1.1")])

    def test_real_machine_never_fails(self):
        self.assertIsInstance(addresses.local_addresses(), list)
        self.assertIsInstance(addresses.security_software(), list)

    def test_third_party_security_is_recognised_by_process_name(self):
        found = addresses.security_software(["explorer.exe", "NortonSvc.exe", "NortonUI.exe", "AVP.EXE", "python.exe"])
        self.assertEqual(found, ["Kaspersky", "Norton"])                 # sin repetir, ordenado
        self.assertEqual(addresses.security_software(["explorer.exe", "MsMpEng.exe"]), [])   # Defender no cuenta


class FirewallTests(unittest.TestCase):
    """Nunca tocan el cortafuegos real: todo pasa por ejecutores falsos."""

    def test_rule_arguments_are_narrow(self):
        args = firewall.add_rule_args(r"C:\Juegos\Blindblock.exe", 7777, "private")
        self.assertIn("dir=in", args)
        self.assertIn("action=allow", args)
        self.assertIn("protocol=TCP", args)
        self.assertIn("localport=7777", args)
        self.assertIn("profile=private", args)
        self.assertIn(r"program=C:\Juegos\Blindblock.exe", args)
        self.assertIn("name=Blindblock", args)

    def test_dangerous_values_are_refused(self):
        with self.assertRaises(ValueError):
            firewall.add_rule_args("x.exe", 7777, "any")
        for port in (0, 80, 70000, "7777"):
            with self.assertRaises(ValueError):
                firewall.add_rule_args("x.exe", port, "private")
        with self.assertRaises(ValueError):
            firewall.add_rule_args('x.exe" & calc', 7777, "private")

    def test_add_rule_goes_through_the_elevated_runner_only(self):
        calls = []
        ok = firewall.add_rule(r"C:\a\b.exe", 7777, "all", elevated=lambda args: calls.append(args) or True)
        if firewall.available():
            self.assertTrue(ok)
            self.assertEqual(len(calls), 1)
            self.assertIn("profile=private,public,domain", calls[0])

    def test_elevated_command_is_a_single_powershell_runas(self):
        seen = []
        firewall.run_elevated(firewall.add_rule_args(r"C:\Program Files\B.exe", 7777, "private"),
                              runner=lambda a: seen.append(a) or (0, ""))
        command = seen[0]
        self.assertEqual(command[0], "powershell")
        script = command[-1]
        self.assertIn("-Verb RunAs", script)
        self.assertIn('program="C:\\Program Files\\B.exe"', script)
        self.assertEqual(script.count("Start-Process"), 1)

    def test_declined_permission_means_failure(self):
        self.assertFalse(firewall.run_elevated(["x"], runner=lambda a: (1, "")))

    def test_rule_exists_reads_the_exit_code(self):
        if firewall.available():
            self.assertTrue(firewall.rule_exists(runner=lambda a: (0, "")))
            self.assertFalse(firewall.rule_exists(runner=lambda a: (1, "")))

    def test_remove_args_only_target_our_rule(self):
        self.assertEqual(firewall.remove_rule_args()[-1], "name=Blindblock")


if __name__ == "__main__":
    unittest.main()
