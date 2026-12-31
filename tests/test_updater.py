"""Actualizador: reglas de seguridad, descarga, descompresión, reemplazo con vuelta atrás y pantalla.
Nada de esto toca la red: la API y la descarga se simulan."""
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from test_engine import FakeApp, press  # noqa: E402

from blindblock.engine import updater, updater_apply  # noqa: E402
from blindblock.engine.menu import Menu, Item  # noqa: E402
from blindblock.engine.updater import UpdateError, UpdateInfo  # noqa: E402
from blindblock.game.update import UpdateScreen  # noqa: E402

GOOD_URL = "https://github.com/SARA-DS236/blindblock/releases/download/v1.3.0/Blindblock.zip"
DIGEST = "sha256:" + "ab" * 32


def release(tag="v1.3.0", **over):
    data = {"tag_name": tag, "draft": False, "prerelease": False,
            "assets": [{"name": "Blindblock.zip", "size": 52_000_000, "digest": DIGEST, "browser_download_url": GOOD_URL}]}
    data.update(over)
    return data


def tmpdir(test):
    d = tempfile.mkdtemp()
    test.addCleanup(shutil.rmtree, d, True)
    return d


def make_zip(path, files, top="Blindblock"):
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in files.items():
            zf.writestr(f"{top}/{name}" if top else name, data)


class VersionTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(updater.parse_version("v1.2.0"), (1, 2, 0))
        self.assertEqual(updater.parse_version("1.10"), (1, 10, 0))
        for bad in (None, "", "latest", "1", "1.2.3.4", "v1.x", "1.2-beta"):
            self.assertIsNone(updater.parse_version(bad), bad)

    def test_versions_compare_as_numbers_not_text(self):
        self.assertGreater(updater.parse_version("1.10.0"), updater.parse_version("1.9.0"))

    def test_short_version(self):
        self.assertEqual(updater.short_version("1.3.0"), "1.3")
        self.assertEqual(updater.short_version("1.3.1"), "1.3.1")


class ParseReleaseTests(unittest.TestCase):
    def test_a_newer_release_gives_the_info(self):
        info = updater.parse_release(release(), "1.2.0")
        self.assertEqual((info.version, info.tag, info.url, info.size), ("1.3.0", "v1.3.0", GOOD_URL, 52_000_000))
        self.assertEqual(info.sha256, "ab" * 32)

    def test_nothing_newer_means_none(self):
        self.assertIsNone(updater.parse_release(release("v1.2.0"), "1.2.0"))
        self.assertIsNone(updater.parse_release(release("v1.1.0"), "1.2.0"))

    def test_drafts_and_prereleases_are_ignored(self):
        self.assertIsNone(updater.parse_release(release(draft=True), "1.2.0"))
        self.assertIsNone(updater.parse_release(release(prerelease=True), "1.2.0"))

    def code(self, data, current="1.2.0"):
        with self.assertRaises(UpdateError) as cm:
            updater.parse_release(data, current)
        return cm.exception.code

    def test_everything_unexpected_is_refused(self):
        self.assertEqual(self.code([]), "format")
        self.assertEqual(self.code(release("latest")), "format")
        self.assertEqual(self.code(release(assets=[])), "no_asset")
        self.assertEqual(self.code(release(assets=[{"name": "otra.zip"}])), "no_asset")

    def test_download_address_must_be_this_repository_over_https(self):
        for url in ("http://github.com/SARA-DS236/blindblock/releases/download/v1.3.0/Blindblock.zip",
                    "https://evil.example/Blindblock.zip",
                    "https://github.com/otro/blindblock/releases/download/v1.3.0/Blindblock.zip",
                    "https://github.com.evil.example/SARA-DS236/blindblock/releases/download/x/Blindblock.zip",
                    None):
            data = release()
            data["assets"][0]["browser_download_url"] = url
            self.assertEqual(self.code(data), "unsafe", url)

    def test_a_missing_or_malformed_digest_means_no_install(self):
        for digest in (None, "", "sha256:xyz", "md5:" + "a" * 32, "sha256:" + "AB" * 32, "ab" * 32):
            data = release()
            data["assets"][0]["digest"] = digest
            self.assertEqual(self.code(data), "no_digest", digest)

    def test_absurd_sizes_are_refused(self):
        for size in (0, -5, updater.MAX_ZIP + 1, "52", True, None):
            data = release()
            data["assets"][0]["size"] = size
            self.assertEqual(self.code(data), "format", size)

    def test_check_latest_uses_the_fetch_it_is_given(self):
        self.assertEqual(updater.check_latest("1.2.0", fetch=lambda: release()).version, "1.3.0")
        self.assertIsNone(updater.check_latest("1.3.0", fetch=lambda: release()))


class FetchTests(unittest.TestCase):
    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class Opener:
        def __init__(self, result):
            self.result = result

        def open(self, req, timeout=None):
            if isinstance(self.result, Exception):
                raise self.result
            return FetchTests.Resp(self.result)

    def test_reads_json(self):
        data = updater.fetch_json(opener=self.Opener(json.dumps({"a": 1}).encode()))
        self.assertEqual(data, {"a": 1})

    def test_errors_become_update_errors(self):
        import urllib.error
        cases = [(urllib.error.URLError("sin red"), "network"), (TimeoutError(), "network"),
                 (urllib.error.HTTPError("u", 403, "rate", {}, None), "rate_limit"),
                 (urllib.error.HTTPError("u", 500, "x", {}, None), "network"), (b"no es json", "format"),
                 (b"x" * (1024 * 1024 + 5), "format")]
        for result, code in cases:
            with self.assertRaises(UpdateError) as cm:
                updater.fetch_json(opener=self.Opener(result))
            self.assertEqual(cm.exception.code, code, result)

    def test_only_github_over_https(self):
        for url in ("http://api.github.com/x", "https://evil.example/x", "file:///c:/x"):
            with self.assertRaises(UpdateError):
                updater.fetch_json(url, opener=self.Opener(b"{}"))

    def test_redirects_must_stay_on_github_over_https(self):
        handler = updater._SafeRedirect()
        import urllib.request
        req = urllib.request.Request(GOOD_URL)
        for bad in ("http://github.com/x", "https://evil.example/x", "https://notgithub.com/x"):
            with self.assertRaises(UpdateError):
                handler.redirect_request(req, None, 302, "Found", {}, bad)
        good = handler.redirect_request(req, None, 302, "Found", {}, "https://release-assets.githubusercontent.com/x")
        self.assertIsNotNone(good)

    def test_allowed_hosts(self):
        self.assertTrue(updater._allowed_url("https://github.com/a"))
        self.assertTrue(updater._allowed_url("https://objects.githubusercontent.com/a"))
        self.assertFalse(updater._allowed_url("https://githubusercontent.com.evil.example/a"))
        self.assertFalse(updater._allowed_url("https://evilgithub.com/a"))


class BackgroundCheckTests(unittest.TestCase):
    def test_result_error_and_silence(self):
        ok = updater.BackgroundCheck("1.2.0", check=lambda v: UpdateInfo("1.3.0", "v1.3.0", GOOD_URL, 5, "a" * 64)).start()
        ok._thread.join(5)
        self.assertTrue(ok.done)
        self.assertEqual(ok.info.version, "1.3.0")

        def boom(v):
            raise UpdateError("network")
        bad = updater.BackgroundCheck("1.2.0", check=boom).start()
        bad._thread.join(5)
        self.assertTrue(bad.done)
        self.assertIsNone(bad.info)                       # el fallo no se propaga a nadie
        self.assertEqual(bad.error.code, "network")


class FakeNet:
    """Opener falso que sirve unos bytes en bloques."""

    def __init__(self, data):
        self.data = data

    def open(self, req, timeout=None):
        return FetchTests.Resp(self.data)


class DownloadTests(unittest.TestCase):
    def info_for(self, data, **over):
        fields = dict(version="1.3.0", tag="v1.3.0", url=GOOD_URL, size=len(data), sha256=hashlib.sha256(data).hexdigest())
        fields.update(over)
        return UpdateInfo(**fields)

    def test_good_download_is_verified_and_renamed(self):
        data = os.urandom(200_000)
        folder, seen = tmpdir(self), []
        path = updater.download(self.info_for(data), folder, progress=lambda d, t: seen.append((d, t)), opener=FakeNet(data))
        self.assertEqual(os.path.basename(path), "Blindblock.zip")
        self.assertEqual(open(path, "rb").read(), data)
        self.assertEqual(seen[-1], (len(data), len(data)))
        self.assertFalse(os.path.exists(path + ".part"))

    def test_a_wrong_hash_is_discarded(self):
        data = os.urandom(10_000)
        folder = tmpdir(self)
        with self.assertRaises(UpdateError) as cm:
            updater.download(self.info_for(data, sha256="0" * 64), folder, opener=FakeNet(data))
        self.assertEqual(cm.exception.code, "bad_hash")
        self.assertEqual(os.listdir(folder), [])

    def test_a_short_or_long_download_is_discarded(self):
        data = os.urandom(10_000)
        for served in (data[:-1], data + b"x"):
            folder = tmpdir(self)
            with self.assertRaises(UpdateError) as cm:
                updater.download(self.info_for(data), folder, opener=FakeNet(served))
            self.assertEqual(cm.exception.code, "bad_hash")
            self.assertEqual(os.listdir(folder), [])

    def test_cancel_stops_and_leaves_nothing(self):
        data = os.urandom(300_000)
        folder = tmpdir(self)
        with self.assertRaises(UpdateError) as cm:
            updater.download(self.info_for(data), folder, cancel=lambda: True, opener=FakeNet(data))
        self.assertEqual(cm.exception.code, "cancelled")
        self.assertEqual(os.listdir(folder), [])

    def test_not_enough_disk_space(self):
        data = b"x" * 1000
        with mock.patch("shutil.disk_usage", return_value=mock.Mock(free=100)):
            with self.assertRaises(UpdateError) as cm:
                updater.download(self.info_for(data), tmpdir(self), opener=FakeNet(data))
        self.assertEqual(cm.exception.code, "disk")

    def test_an_address_outside_the_repository_is_never_requested(self):
        data = b"x" * 1000
        opener = mock.Mock()
        with self.assertRaises(UpdateError):
            updater.download(self.info_for(data, url="https://evil.example/Blindblock.zip"), tmpdir(self), opener=opener)
        opener.open.assert_not_called()

    def test_an_old_partial_file_does_not_confuse_a_new_download(self):
        data = os.urandom(5_000)
        folder = tmpdir(self)
        open(os.path.join(folder, "Blindblock.zip.part"), "wb").write(b"basura")
        path = updater.download(self.info_for(data), folder, opener=FakeNet(data))
        self.assertEqual(open(path, "rb").read(), data)


class DownloadThenExtractTests(unittest.TestCase):
    """Con las carpetas reales que usa la pantalla: descomprimir no debe llevarse el zip recién descargado."""

    def test_the_downloaded_zip_survives_extraction_and_the_helper_finds_the_new_version(self):
        root = tmpdir(self)
        src = os.path.join(root, "origen.zip")
        make_zip(src, {"Blindblock.exe": b"exe nuevo", "assets/a.ogg": b"a"})
        data = open(src, "rb").read()
        info = UpdateInfo("1.3.0", "v1.3.0", GOOD_URL, len(data), hashlib.sha256(data).hexdigest())
        zip_path = updater.download(info, updater.download_dir(root), opener=FakeNet(data))
        new_root = updater.extract(zip_path, updater.staging_dir(root))
        self.assertTrue(os.path.isfile(zip_path))
        self.assertEqual(new_root, os.path.join(root, "_update", "nueva", "Blindblock"))
        build_install(root, {"Blindblock.exe": b"exe viejo", "userdata/settings.json": b"S"})
        self.assertTrue(updater_apply.run(0, root, "Blindblock.exe", "1.3.0", relaunch=False))
        self.assertEqual(read(os.path.join(root, "Blindblock.exe")), b"exe nuevo")
        self.assertEqual(read(os.path.join(root, "userdata", "settings.json")), b"S")


class ExtractTests(unittest.TestCase):
    def test_good_zip(self):
        folder = tmpdir(self)
        zip_path = os.path.join(folder, "a.zip")
        make_zip(zip_path, {"Blindblock.exe": b"exe", "assets/sounds/x.ogg": b"s", "lib/library.zip": b"l"})
        root = updater.extract(zip_path, os.path.join(folder, "_update"))
        self.assertEqual(open(os.path.join(root, "assets", "sounds", "x.ogg"), "rb").read(), b"s")
        self.assertTrue(os.path.isfile(os.path.join(root, "Blindblock.exe")))

    def bad(self, files, top="Blindblock", **kwargs):
        folder = tmpdir(self)
        zip_path = os.path.join(folder, "a.zip")
        make_zip(zip_path, files, top=top)
        stage = os.path.join(folder, "_update")
        with self.assertRaises(UpdateError) as cm:
            updater.extract(zip_path, stage, **kwargs)
        self.assertEqual(cm.exception.code, "unsafe")
        self.assertFalse(os.path.exists(stage))                       # no queda nada a medias
        self.assertFalse(os.path.exists(os.path.join(folder, "evil.txt")))

    def test_path_traversal_is_refused(self):
        self.bad({"Blindblock.exe": b"x", "../evil.txt": b"x"})
        self.bad({"Blindblock.exe": b"x", "assets/../../evil.txt": b"x"})
        self.bad({"Blindblock.exe": b"x", "..\\..\\evil.txt": b"x"})

    def test_absolute_and_drive_paths_are_refused(self):
        folder = tmpdir(self)
        for name in ("/evil.txt", "C:/evil.txt", "C:\\evil.txt"):
            zip_path = os.path.join(folder, "b.zip")
            with zipfile.ZipFile(zip_path, "w") as zf:
                zf.writestr(name, b"x")
            with self.assertRaises(UpdateError):
                updater.extract(zip_path, os.path.join(folder, "_update"))

    def test_everything_must_be_inside_the_blindblock_folder(self):
        self.bad({"Blindblock.exe": b"x"}, top="Otra")
        self.bad({"Blindblock.exe": b"x"}, top="")

    def test_the_zip_cannot_bring_userdata_or_the_working_folders(self):
        for forbidden in ("userdata/settings.json", "UserData/records.json", "_update/x", "_anterior/x"):
            self.bad({"Blindblock.exe": b"x", forbidden: b"x"})

    def test_a_zip_without_the_exe_is_refused(self):
        self.bad({"README.md": b"x"})

    def test_zip_bombs_are_refused(self):
        self.bad({"Blindblock.exe": b"x", "a": b"x", "b": b"x"}, max_files=2)
        self.bad({"Blindblock.exe": b"x" * 100}, max_unpacked=50)

    def test_a_broken_zip_is_refused(self):
        folder = tmpdir(self)
        zip_path = os.path.join(folder, "a.zip")
        open(zip_path, "wb").write(b"esto no es un zip")
        with self.assertRaises(UpdateError) as cm:
            updater.extract(zip_path, os.path.join(folder, "_update"))
        self.assertEqual(cm.exception.code, "unsafe")


def build_install(root, files):
    for rel, data in files.items():
        path = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)


def read(path):
    with open(path, "rb") as f:
        return f.read()


def snapshot(root):
    out = {}
    for folder, _d, names in os.walk(root):
        for n in names:
            p = os.path.join(folder, n)
            out[os.path.relpath(p, root).replace(os.sep, "/")] = read(p)
    return out


class SwapTests(unittest.TestCase):
    def setUp(self):
        self.base = tmpdir(self)
        self.install = os.path.join(self.base, "Blindblock")
        self.new = os.path.join(self.install, "_update", "nueva", "Blindblock")
        self.backup = os.path.join(self.install, "_anterior")
        build_install(self.install, {"Blindblock.exe": b"viejo", "Actualizador.exe": b"act-viejo", "lib/a.dll": b"a1",
                                     "lib/solo_viejo.dll": b"x", "assets/s.ogg": b"s1", "README.md": b"r1",
                                     "userdata/settings.json": b"MIS AJUSTES", "userdata/records.json": b"RECORDS"})
        build_install(self.new, {"Blindblock.exe": b"nuevo", "Actualizador.exe": b"act-nuevo", "lib/a.dll": b"a2",
                                 "lib/nuevo.dll": b"n", "assets/s.ogg": b"s2", "README.md": b"r2"})

    def test_swap_puts_the_new_version_and_keeps_userdata(self):
        updater_apply.apply_swap(self.new, self.install, self.backup)
        now = snapshot(self.install)
        self.assertEqual(now["Blindblock.exe"], b"nuevo")
        self.assertEqual(now["lib/a.dll"], b"a2")
        self.assertEqual(now["lib/nuevo.dll"], b"n")
        self.assertEqual(now["Actualizador.exe"], b"act-nuevo")
        self.assertNotIn("lib/solo_viejo.dll", now)                    # lo que ya no existe se aparta
        self.assertEqual(now["userdata/settings.json"], b"MIS AJUSTES")
        self.assertEqual(now["userdata/records.json"], b"RECORDS")
        self.assertEqual(read(os.path.join(self.backup, "Blindblock.exe")), b"viejo")
        self.assertEqual(read(os.path.join(self.backup, "lib", "solo_viejo.dll")), b"x")
        self.assertFalse(os.path.exists(os.path.join(self.backup, "userdata")))   # userdata no viaja a la copia

    def test_a_failure_in_the_middle_restores_exactly_the_old_version(self):
        before = snapshot(self.install)
        before = {k: v for k, v in before.items() if not k.startswith("_update/")}
        real = os.replace
        calls = {"n": 0}

        def flaky(src, dst):
            calls["n"] += 1
            if calls["n"] == 9:                                      # a mitad del reemplazo
                raise PermissionError("en uso")
            return real(src, dst)
        with mock.patch("os.replace", flaky):
            with self.assertRaises(PermissionError):
                updater_apply.apply_swap(self.new, self.install, self.backup)
        after = {k: v for k, v in snapshot(self.install).items() if not k.startswith("_update/")}
        self.assertEqual(after, before)

    def test_a_locked_file_makes_it_roll_back_for_real(self):
        before = {k: v for k, v in snapshot(self.install).items() if not k.startswith("_update/")}
        held = open(os.path.join(self.install, "lib", "a.dll"), "rb")       # un archivo abierto no se puede renombrar en Windows
        try:
            if os.name != "nt":
                self.skipTest("el bloqueo de archivos abiertos es de Windows")
            with self.assertRaises(OSError):
                updater_apply.apply_swap(self.new, self.install, self.backup)
        finally:
            held.close()
        after = {k: v for k, v in snapshot(self.install).items() if not k.startswith("_update/")}
        self.assertEqual(after, before)


class HelperRunTests(unittest.TestCase):
    def setUp(self):
        self.base = tmpdir(self)
        self.install = os.path.join(self.base, "Blindblock")
        build_install(self.install, {"Blindblock.exe": b"viejo", "assets/a": b"1", "userdata/settings.json": b"S"})
        build_install(os.path.join(self.install, "_update", "nueva", "Blindblock"), {"Blindblock.exe": b"nuevo", "assets/a": b"2"})

    def result(self):
        with open(os.path.join(self.install, "userdata", "update_result.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_full_run_without_reopening(self):
        ok = updater_apply.run(0, self.install, "Blindblock.exe", "1.3.0", relaunch=False)
        self.assertTrue(ok)
        self.assertEqual(open(os.path.join(self.install, "Blindblock.exe"), "rb").read(), b"nuevo")
        self.assertEqual(self.result(), {"ok": True, "version": "1.3.0", "error": ""})
        self.assertIn("actualización aplicada", open(os.path.join(self.install, "userdata", "actualizacion.log"), encoding="utf-8").read())

    def test_missing_staged_version_fails_cleanly_and_changes_nothing(self):
        shutil.rmtree(os.path.join(self.install, "_update"))
        ok = updater_apply.run(0, self.install, "Blindblock.exe", "1.3.0", relaunch=False)
        self.assertFalse(ok)
        self.assertEqual(open(os.path.join(self.install, "Blindblock.exe"), "rb").read(), b"viejo")
        self.assertFalse(self.result()["ok"])

    def test_the_game_is_reopened_after_the_swap(self):
        with mock.patch("subprocess.Popen") as popen:
            updater_apply.run(0, self.install, "Blindblock.exe", "1.3.0", relaunch=True)
        self.assertEqual(popen.call_args[0][0], [os.path.join(self.install, "Blindblock.exe")])

    def test_the_game_is_reopened_even_if_the_swap_failed(self):
        shutil.rmtree(os.path.join(self.install, "_update"))
        with mock.patch("subprocess.Popen") as popen:
            updater_apply.run(0, self.install, "Blindblock.exe", "1.3.0", relaunch=True)
        popen.assert_called_once()

    def test_it_waits_for_the_game_to_exit(self):
        with mock.patch.object(updater_apply, "wait_for_exit", return_value=False):
            ok = updater_apply.run(4242, self.install, "Blindblock.exe", "1.3.0", relaunch=False)
        self.assertFalse(ok)
        self.assertEqual(open(os.path.join(self.install, "Blindblock.exe"), "rb").read(), b"viejo")

    def test_main_parses_the_arguments(self):
        code = updater_apply.main(["--install", self.install, "--version", "1.3.0", "--sin-abrir"])
        self.assertEqual(code, 0)

    def test_wait_for_exit_returns_at_once_for_a_dead_process(self):
        self.assertTrue(updater_apply.wait_for_exit(2_000_000_000, timeout=2))


class ResultTests(unittest.TestCase):
    def setUp(self):
        self.root = tmpdir(self)
        os.makedirs(os.path.join(self.root, "userdata"))
        os.makedirs(os.path.join(self.root, "_update", "nueva", "x"))
        os.makedirs(os.path.join(self.root, "_anterior", "x"))

    def write(self, data):
        with open(os.path.join(self.root, "userdata", updater.RESULT_FILE), "w") as f:
            json.dump(data, f)

    def test_no_file_means_no_update_happened(self):
        self.assertIsNone(updater.take_result(self.root, "1.3.0"))

    def test_success_is_reported_once_and_cleans_up(self):
        self.write({"ok": True, "version": "1.3.0"})
        self.assertEqual(updater.take_result(self.root, "1.3.0"), ("ok", "1.3"))
        self.assertIsNone(updater.take_result(self.root, "1.3.0"))
        self.assertFalse(os.path.exists(os.path.join(self.root, "_update")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "_anterior")))

    def test_failure_keeps_the_backup_and_says_so(self):
        self.write({"ok": False, "version": None, "error": "PermissionError"})
        self.assertEqual(updater.take_result(self.root, "1.2.0"), ("failed", "PermissionError"))
        self.assertTrue(os.path.exists(os.path.join(self.root, "_anterior")))

    def test_ok_but_still_the_old_version_counts_as_failed(self):
        self.write({"ok": True, "version": "1.3.0"})
        self.assertEqual(updater.take_result(self.root, "1.2.0")[0], "failed")

    def test_a_corrupt_result_file_is_a_failure_not_a_crash(self):
        with open(os.path.join(self.root, "userdata", updater.RESULT_FILE), "w") as f:
            f.write("{no es json")
        self.assertEqual(updater.take_result(self.root, "1.2.0")[0], "failed")


class LaunchHelperTests(unittest.TestCase):
    def test_launch_passes_the_right_arguments(self):
        root = tmpdir(self)
        open(os.path.join(root, "Actualizador.exe"), "wb").write(b"x")
        popen = mock.Mock()
        updater.launch_helper(root, "1.3.0", pid=77, popen=popen)
        args = popen.call_args[0][0]
        self.assertEqual(args[0], os.path.join(root, "Actualizador.exe"))
        self.assertEqual(args[1:], ["--pid", "77", "--install", root, "--exe", "Blindblock.exe", "--version", "1.3.0"])

    def test_missing_helper(self):
        with self.assertRaises(UpdateError) as cm:
            updater.launch_helper(tmpdir(self), "1.3.0", popen=mock.Mock())
        self.assertEqual(cm.exception.code, "no_helper")

    def test_can_write(self):
        self.assertTrue(updater.can_write(tmpdir(self)))
        self.assertFalse(updater.can_write(os.path.join(tmpdir(self), "no", "existe")))


# ------------------------------------------------------------------ la pantalla

INFO = UpdateInfo("1.3.0", "v1.3.0", GOOD_URL, 52_000_000, "a" * 64)


class UpdateApp(FakeApp):
    def __init__(self):
        super().__init__("en")
        self.shutdown = []
        self.pressed = []

    def shutdown_in(self, seconds):
        self.shutdown.append(seconds)

    def press(self, name, **mods):
        self.pressed.append((name, mods))


def screen_app(**kw):
    app = UpdateApp()
    app.push(Menu("base", [Item("x")]))
    kw.setdefault("current", "1.2.0")
    kw.setdefault("frozen", True)
    kw.setdefault("install_root", tempfile.mkdtemp())
    kw.setdefault("writable", lambda root: True)
    screen = UpdateScreen(**kw)
    app.push(screen)
    return app, screen


def settle(app, screen):
    for _ in range(6):
        if screen._thread:
            screen._thread.join(5)
        screen.update(app)


class UpdateScreenTests(unittest.TestCase):
    def test_up_to_date(self):
        app, screen = screen_app(check=lambda v: None)
        self.assertEqual(app.said[-1], "Checking for updates. One moment.")
        settle(app, screen)
        self.assertEqual(app.said[-1], "You already have the latest version, 1.2.")
        self.assertEqual(screen.state, "uptodate")
        press(app, "enter")                                  # Volver
        self.assertEqual(app.top.title, "base")

    def test_found_asks_before_doing_anything(self):
        calls = []
        app, screen = screen_app(check=lambda v: INFO, download=lambda *a, **k: calls.append("download"))
        settle(app, screen)
        self.assertEqual(app.said[-1], "There is a new version, 1.3. The download is 50 megabytes.")
        self.assertEqual(screen.state, "found")
        self.assertEqual([i.text() for i in screen.items], ["Download and install now", "Not now"])
        self.assertEqual(calls, [])                           # no se descarga nada sin decirlo
        press(app, "down", "enter")                           # Ahora no
        self.assertEqual(calls, [])
        self.assertEqual(app.top.title, "base")

    def test_full_install_flow(self):
        launched, extracted = [], []
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)

        def fake_download(info, dest, progress=None, cancel=None):
            progress(info.size, info.size)
            return os.path.join(dest, "Blindblock.zip")

        def fake_extract(zip_path, stage):
            extracted.append((zip_path, stage))
            return os.path.join(stage, "Blindblock")
        app, screen = screen_app(check=lambda v: INFO, download=fake_download, extract=fake_extract,
                                 launch=lambda r, v: launched.append((r, v)), install_root=root)
        settle(app, screen)
        press(app, "enter")                                   # Descargar e instalar ahora
        self.assertEqual(screen.state, "downloading")
        self.assertEqual(app.said[-1], "Downloading version 1.3.")
        settle(app, screen)
        self.assertIn("Download verified. Getting ready to install.", app.said)
        self.assertIn("save_ok", app.audio.events)
        # el zip y lo descomprimido van en carpetas distintas: descomprimir vacía su destino
        self.assertEqual(extracted, [(os.path.join(root, "_update", "descarga", "Blindblock.zip"),
                                      os.path.join(root, "_update", "nueva"))])
        self.assertEqual(launched, [(root, "1.3.0")])
        self.assertEqual(app.said[-1], "Installing. The game will close and open again in a few seconds.")
        self.assertEqual(app.shutdown, [2.5])                 # el juego se cierra solo para dejar que lo reemplacen

    def test_progress_is_spoken_every_ten_percent_without_repeating(self):
        app, screen = screen_app(check=lambda v: INFO)
        settle(app, screen)                                   # termina primero la búsqueda
        screen.state, screen.last_percent = "downloading", 0
        for done, said in ((5, False), (12, True), (15, False), (31, True), (35, False), (99, True)):
            before = len(app.said)
            screen.progress = (done, 100)
            screen.update(app)
            self.assertEqual(len(app.said) > before, said, done)
        self.assertEqual(app.said[-1], "Downloading, 90 percent.")

    def test_escape_cancels_the_download_and_nothing_is_installed(self):
        launched = []

        def slow_download(info, dest, progress=None, cancel=None):
            while not cancel():
                pass
            raise UpdateError("cancelled")
        app, screen = screen_app(check=lambda v: INFO, download=slow_download, launch=lambda r, v: launched.append(1))
        settle(app, screen)
        press(app, "enter")
        press(app, "escape")
        self.assertEqual(app.said[-1], "Cancelling the download.")
        settle(app, screen)
        self.assertIn("Download cancelled. Nothing was installed.", app.said)
        self.assertEqual(launched, [])
        self.assertEqual(app.top.title, "base")

    def test_errors_are_spoken_and_offer_retry(self):
        errors = {"network": "Could not connect to GitHub. Check your internet connection.",
                  "bad_hash": "The download does not match its security fingerprint and was discarded. Nothing was installed.",
                  "no_digest": "The new version does not include its verification fingerprint, so it will not be installed.",
                  "unsafe": "The downloaded file is not safe and was discarded. Nothing was installed."}
        for code, text in errors.items():
            def check(v, code=code):
                raise UpdateError(code)
            app, screen = screen_app(check=check)
            settle(app, screen)
            self.assertEqual(app.said[-1], text, code)
            self.assertEqual(screen.state, "error")
            self.assertEqual([i.text() for i in screen.items], ["Try again", "Back"])
            self.assertIn("invalid", app.audio.events)

    def test_an_unexpected_exception_is_reported_not_raised(self):
        def check(v):
            raise ValueError("raro")
        app, screen = screen_app(check=check)
        settle(app, screen)
        self.assertEqual(app.said[-1], "An error happened while updating. Nothing was changed.")

    def test_retry_runs_the_check_again(self):
        results = [UpdateError("network"), None]

        def check(v):
            r = results.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        app, screen = screen_app(check=check)
        settle(app, screen)
        press(app, "enter")                                   # Reintentar
        settle(app, screen)
        self.assertEqual(screen.state, "uptodate")

    def test_not_the_downloaded_program_explains_and_does_not_install(self):
        app, screen = screen_app(check=lambda v: INFO, frozen=False)
        settle(app, screen)
        self.assertIn("only works with the downloaded program", app.said[-1])
        self.assertEqual([i.text() for i in screen.items], ["Back"])

    def test_a_folder_without_write_permission_is_explained(self):
        app, screen = screen_app(check=lambda v: INFO, writable=lambda r: False)
        settle(app, screen)
        press(app, "enter")
        self.assertIn("cannot be written to", app.said[-1])

    def test_missing_helper_is_reported_and_the_game_keeps_running(self):
        def fake_download(info, dest, progress=None, cancel=None):
            return os.path.join(dest, "Blindblock.zip")

        def launch(root, version):
            raise UpdateError("no_helper")
        app, screen = screen_app(check=lambda v: INFO, download=fake_download,
                                 extract=lambda z, s: s, launch=launch)
        settle(app, screen)
        press(app, "enter")
        settle(app, screen)
        self.assertIn("Updater program is missing", app.said[-1])
        self.assertEqual(app.shutdown, [])                    # no se cierra nada si no hay con qué reemplazar

    def test_escape_while_checking_just_leaves(self):
        gate = []

        def slow(v):
            while not gate:
                pass
            return None
        app, screen = screen_app(check=slow)
        press(app, "escape")
        self.assertEqual(app.top.title, "base")
        gate.append(1)

    def test_escape_cannot_cancel_the_last_step(self):
        app, screen = screen_app(check=lambda v: INFO)
        screen.state = "installing"
        screen._set_items()
        press(app, "escape")
        self.assertIsInstance(app.top, UpdateScreen)
        self.assertEqual(app.audio.events[-1], "invalid")

    def test_buttons_offer_help_and_the_items_work_with_the_mouse(self):
        app, screen = screen_app(check=lambda v: None)
        labels = [label for label, _ in screen.mouse_buttons(app)]
        self.assertEqual(labels, ["Quick help (Ctrl+F1)"])


class MainMenuIntegrationTests(unittest.TestCase):
    def test_menu_item_opens_the_update_screen_and_it_is_before_the_author_line(self):
        from blindblock.game.screens import MainMenu
        app = UpdateApp()
        app.push(MainMenu())
        texts = [i.text() for i in app.top.items]
        self.assertEqual(texts[-3:], ["Check for updates", "This game was developed by Sara DS", "Quit"])
        app.top.index = texts.index("Check for updates")
        with mock.patch("blindblock.game.update.updater.check_latest", return_value=None):
            press(app, "enter")
        self.assertIsInstance(app.top, UpdateScreen)

    def test_a_new_version_found_in_the_background_is_announced_once(self):
        from blindblock.game.screens import MainMenu
        app = UpdateApp()
        menu = MainMenu()
        app.push(menu)
        app.said.clear()
        check = updater.BackgroundCheck("1.2.0", check=lambda v: INFO)
        app.update_check = check
        menu.update(app)
        self.assertEqual(app.said, [])                        # todavía no terminó
        check.start()
        check._thread.join(5)
        menu.update(app)
        menu.update(app)
        self.assertEqual(app.said, ["There is a new version of Blindblock, 1.3. To install it, choose Check for updates "
                                    "in the main menu."])

    def test_nothing_is_said_when_there_is_nothing_new_or_the_check_failed(self):
        from blindblock.game.screens import MainMenu
        for check in (lambda v: None, lambda v: (_ for _ in ()).throw(UpdateError("network"))):
            app = UpdateApp()
            menu = MainMenu()
            app.push(menu)
            app.said.clear()
            app.update_check = updater.BackgroundCheck("1.2.0", check=check).start()
            app.update_check._thread.join(5)
            menu.update(app)
            self.assertEqual(app.said, [])

    def test_the_option_exists_and_is_on_by_default(self):
        from blindblock.game.screens import OptionsMenu
        app = UpdateApp()
        app.push(OptionsMenu())
        self.assertTrue(app.settings["auto_update_check"])
        texts = [i.text() for i in app.top.items]
        self.assertIn("Check for updates at startup, on", texts)
        app.top.index = texts.index("Check for updates at startup, on")
        press(app, "enter")
        self.assertFalse(app.settings["auto_update_check"])


class AppStartupTests(unittest.TestCase):
    def test_background_check_only_in_the_downloaded_program_and_only_if_enabled(self):
        sys.path.insert(0, os.path.dirname(__file__))
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        from test_app_game_smoke import make_app
        import pygame
        app = make_app()
        self.addCleanup(pygame.quit)
        self.addCleanup(app.audio.close)
        with mock.patch.object(updater, "can_update", return_value=False):
            app._start_update_check()
        self.assertIsNone(app.update_check)                    # desde el código no hay búsqueda
        with mock.patch.object(updater, "can_update", return_value=True), \
                mock.patch.object(updater.BackgroundCheck, "start", lambda self: self):
            app.settings["auto_update_check"] = False
            app._start_update_check()
            self.assertIsNone(app.update_check)
            app.settings["auto_update_check"] = True
            app._start_update_check()
            self.assertIsNotNone(app.update_check)

    def test_the_result_of_an_update_is_announced_once_after_restart(self):
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        from test_app_game_smoke import make_app
        import pygame
        app = make_app()
        self.addCleanup(pygame.quit)
        self.addCleanup(app.audio.close)
        app.i18n.set_language("en")
        with mock.patch.object(updater, "can_update", return_value=True), \
                mock.patch.object(updater, "take_result", return_value=("ok", "1.3")):
            app._after_update_notice()
        self.assertEqual(app.subtitles[-1], "Blindblock was updated to version 1.3.")
        with mock.patch.object(updater, "can_update", return_value=True), \
                mock.patch.object(updater, "take_result", return_value=("failed", "x")):
            app._after_update_notice()
        self.assertIn("previous version was restored", app.subtitles[-1])


class PackagingFilesTests(unittest.TestCase):
    def test_the_helper_entry_point_and_the_build_include_it(self):
        root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        self.assertTrue(os.path.isfile(os.path.join(root, "actualizador.py")))
        build = open(os.path.join(root, "tools", "build_cxfreeze.py"), encoding="utf-8").read()
        self.assertIn("Actualizador.exe", build)


if __name__ == "__main__":
    unittest.main()
