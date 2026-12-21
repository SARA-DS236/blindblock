import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

from blindblock.core.game import Game, Status  # noqa: E402
from blindblock.data import signing  # noqa: E402
from blindblock.data.history import load_history, save_history  # noqa: E402
from blindblock.data.records import Records, TOP  # noqa: E402
from blindblock.data.saves import SaveError, SaveManager  # noqa: E402


def played_game(seed=5, jumps=3):
    g = Game("intermediate", seed=seed)
    for _ in range(jumps):
        n = g.board.size
        for x in range(1, n + 1):
            for y in range(1, n + 1):
                targets = g.board.jumps_from(x, y)
                if targets:
                    g.press_space(x, y)
                    g.press_space(*targets[0])
                    break
            else:
                continue
            break
    return g


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)

    def path(self, *parts):
        return os.path.join(self.dir, *parts)


class SigningTests(TempDirCase):
    def test_roundtrip_and_tamper(self):
        p = self.path("a.json")
        signing.write_signed(p, {"x": [1, 2, 3], "name": "Ñandú"})
        self.assertEqual(signing.read_signed(p), {"x": [1, 2, 3], "name": "Ñandú"})
        with open(p, encoding="utf-8") as f:
            obj = json.load(f)
        obj["data"]["x"] = [9]
        with open(p, "w", encoding="utf-8") as f:
            json.dump(obj, f)
        with self.assertRaises(signing.IntegrityError):
            signing.read_signed(p)

    def test_garbage_is_integrity_error(self):
        for text in ("", "{", "[]", '{"data": 1}', '{"data": 1, "sig": 5}'):
            with self.assertRaises(signing.IntegrityError):
                signing.loads_signed(text)

    def test_no_temp_file_left_behind(self):
        signing.write_signed(self.path("b.json"), {"ok": True})
        self.assertEqual(os.listdir(self.dir), ["b.json"])


class RecordsTests(TempDirCase):
    def test_ranking_order_and_persistence(self):
        r = Records(self.path("records.json"))
        self.assertIsNone(r.best("beginner"))
        self.assertEqual(r.add("beginner", "Ana", 100, 50.0), 1)
        self.assertEqual(r.add("beginner", "Beto", 150, 60.0), 1)
        self.assertEqual(r.add("beginner", "Cris", 100, 40.0), 2)     # mismo puntaje, menos tiempo
        self.assertEqual([e["name"] for e in r.top("beginner")], ["Beto", "Cris", "Ana"])
        again = Records(self.path("records.json"))
        self.assertEqual(again.best("beginner")["name"], "Beto")
        self.assertFalse(again.tampered)

    def test_only_top_ten_are_kept(self):
        r = Records(self.path("records.json"))
        for i in range(12):
            r.add("master", f"P{i}", 100 + i, 10.0)
        self.assertEqual(len(r.top("master")), TOP)
        self.assertIsNone(r.add("master", "Peor", 1, 10.0))
        self.assertEqual(len(r.top("master")), TOP)

    def test_difficulties_are_separate(self):
        r = Records()
        r.add("beginner", "A", 10, 1.0)
        self.assertIsNone(r.best("expert"))

    def test_edited_file_is_ignored_and_flagged(self):
        p = self.path("records.json")
        r = Records(p)
        r.add("beginner", "Ana", 100, 50.0)
        with open(p, encoding="utf-8") as f:
            obj = json.load(f)
        obj["data"]["beginner"][0]["score"] = 99999
        with open(p, "w", encoding="utf-8") as f:
            json.dump(obj, f)
        bad = Records(p)
        self.assertTrue(bad.tampered)
        self.assertEqual(bad.top("beginner"), [])


class SavesTests(TempDirCase):
    def setUp(self):
        super().setUp()
        self.saves = SaveManager(self.path("saves"))

    def test_empty_slot(self):
        self.assertEqual(self.saves.summary(1), {"status": "empty"})
        with self.assertRaises(SaveError) as ctx:
            self.saves.load(1)
        self.assertEqual(ctx.exception.reason, "empty")

    def test_save_and_load_restores_the_game(self):
        g = played_game()
        self.saves.save(3, g, (4, 2))
        s = self.saves.summary(3)
        self.assertEqual((s["status"], s["difficulty"], s["pieces"], s["score"]),
                         ("ok", "intermediate", g.pieces, g.score))
        loaded, cursor = self.saves.load(3)
        self.assertEqual(cursor, (4, 2))
        self.assertEqual(loaded.board.to_rows(), g.board.to_rows())
        self.assertEqual((loaded.score, loaded.shifts_done, loaded.lines_awarded),
                         (g.score, g.shifts_done, g.lines_awarded))
        self.assertEqual(loaded.status, Status.PLAYING)

    def test_a_save_can_only_be_loaded_once(self):
        self.saves.save(1, played_game(), (1, 1))
        self.saves.load(1)
        self.assertEqual(self.saves.summary(1), {"status": "empty"})
        with self.assertRaises(SaveError):
            self.saves.load(1)

    def test_restoring_a_copy_of_the_file_does_not_work(self):
        self.saves.save(2, played_game(), (1, 1))
        backup = self.path("backup.json")
        shutil.copy(self.path("saves", "slot2.json"), backup)
        self.saves.load(2)
        shutil.copy(backup, self.path("saves", "slot2.json"))           # el truco
        self.assertEqual(self.saves.summary(2), {"status": "used"})
        with self.assertRaises(SaveError) as ctx:
            self.saves.load(2)
        self.assertEqual(ctx.exception.reason, "used")

    def test_saving_again_creates_a_new_loadable_save(self):
        self.saves.save(2, played_game(), (1, 1))
        self.saves.load(2)
        self.saves.save(2, played_game(seed=6), (1, 1))
        self.assertEqual(self.saves.summary(2)["status"], "ok")

    def test_edited_save_is_corrupt(self):
        self.saves.save(4, played_game(), (1, 1))
        p = self.path("saves", "slot4.json")
        with open(p, encoding="utf-8") as f:
            obj = json.load(f)
        obj["data"]["game"]["score"] = 99999
        with open(p, "w", encoding="utf-8") as f:
            json.dump(obj, f)
        self.assertEqual(self.saves.summary(4), {"status": "corrupt"})
        with self.assertRaises(SaveError) as ctx:
            self.saves.load(4)
        self.assertEqual(ctx.exception.reason, "corrupt")
        self.assertTrue(os.path.exists(p))                              # no se borra lo dañado

    def test_validly_signed_but_inconsistent_data_is_corrupt(self):
        g = played_game()
        data = g.to_dict()
        data["rows"] = data["rows"][:-1]
        signing.write_signed(self.path("saves", "slot5.json"), {"id": "x", "game": data, "cursor": [1, 1]})
        self.assertEqual(self.saves.summary(5), {"status": "corrupt"})

    def test_slot_numbers_are_validated(self):
        for n in (0, 6, -1):
            with self.assertRaises(ValueError):
                self.saves.summary(n)

    def test_clock_continues_from_saved_time(self):
        g = played_game()
        d = g.to_dict()
        d["elapsed"] = 125.0
        loaded = Game.from_dict(d, clock_source=lambda: 1000.0)
        self.assertAlmostEqual(loaded.elapsed(), 125.0, places=2)


def first_jump(game):
    n = game.board.size
    for x in range(1, n + 1):
        for y in range(1, n + 1):
            targets = game.board.jumps_from(x, y)
            if targets:
                return (x, y), targets[0]


def make_move(game):
    src, dst = first_jump(game)
    game.press_space(*src)
    game.press_space(*dst)


class ReloadForFreeTests(TempDirCase):
    """La trampa: guardar, cargar, volver a guardar la misma posición y repetir sin límite."""

    def setUp(self):
        super().setUp()
        self.saves = SaveManager(self.path("saves"))

    def test_loading_then_saving_the_same_position_is_refused(self):
        g = played_game()
        self.saves.save(1, g, (1, 1))
        loaded, cursor = self.saves.load(1)
        self.assertTrue(self.saves.state_used(loaded))
        for slot in (1, 2, 5):
            with self.assertRaises(SaveError) as ctx:
                self.saves.save(slot, loaded, cursor)
            self.assertEqual(ctx.exception.reason, "state_used")
            self.assertEqual(self.saves.summary(slot), {"status": "empty"})

    def test_the_loop_cannot_be_repeated(self):
        g = played_game()
        self.saves.save(1, g, (1, 1))
        loads = 0
        for _ in range(6):
            try:
                game, cursor = self.saves.load(1)
            except SaveError:
                break
            loads += 1
            try:
                self.saves.save(1, game, cursor)          # el intento de "recargar gratis"
            except SaveError:
                pass
        self.assertEqual(loads, 1)

    def test_after_a_new_move_saving_works_again(self):
        self.saves.save(1, played_game(), (1, 1))
        loaded, cursor = self.saves.load(1)
        make_move(loaded)
        self.assertFalse(self.saves.state_used(loaded))
        self.saves.save(1, loaded, cursor)
        self.assertEqual(self.saves.summary(1)["status"], "ok")
        again, _ = self.saves.load(1)                      # y esa nueva posición también se carga una sola vez
        with self.assertRaises(SaveError):
            self.saves.save(2, again, cursor)

    def test_a_position_cannot_be_hoarded_in_several_slots(self):
        g = played_game()
        for slot in range(1, 6):
            removed = self.saves.save(slot, g, (1, 1))
            self.assertEqual(removed, [slot - 1] if slot > 1 else [])
        statuses = [self.saves.summary(n)["status"] for n in range(1, 6)]
        self.assertEqual(statuses, ["empty"] * 4 + ["ok"])

    def test_saving_again_in_the_same_slot_replaces_quietly(self):
        g = played_game()
        self.saves.save(3, g, (1, 1))
        self.assertEqual(self.saves.save(3, g, (2, 2)), [])
        self.assertEqual(self.saves.summary(3)["status"], "ok")

    def test_different_positions_coexist(self):
        g = played_game()
        self.saves.save(1, g, (1, 1))
        make_move(g)
        self.assertEqual(self.saves.save(2, g, (1, 1)), [])
        self.assertEqual([self.saves.summary(n)["status"] for n in (1, 2)], ["ok", "ok"])

    def test_registry_survives_a_restart_and_the_old_list_format_is_read(self):
        g = played_game()
        self.saves.save(1, g, (1, 1))
        loaded, cursor = self.saves.load(1)
        restarted = SaveManager(self.path("saves"))
        self.assertTrue(restarted.state_used(loaded))
        signing.write_signed(self.path("saves", "consumed.json"), ["abc"])    # formato de la fase 4 inicial
        self.assertFalse(SaveManager(self.path("saves")).state_used(loaded))

    def test_other_games_are_not_affected(self):
        a = played_game(seed=5)
        self.saves.save(1, a, (1, 1))
        self.saves.load(1)
        b = played_game(seed=5)                            # misma semilla, otra partida (otro run_id)
        self.assertFalse(self.saves.state_used(b))
        self.saves.save(1, b, (1, 1))


class HistoryTests(TempDirCase):
    def test_roundtrip(self):
        p = self.path("h.json")
        save_history(p, {"beginner": [(1, 1), (3, 2)]})
        self.assertEqual(load_history(p), {"beginner": [(1, 1), (3, 2)]})
        self.assertEqual(load_history(self.path("missing.json")), {})
        with open(p, "w") as f:
            f.write("???")
        self.assertEqual(load_history(p), {})


if __name__ == "__main__":
    unittest.main()
