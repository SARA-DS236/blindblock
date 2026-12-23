"""Pruebas de las partes puras del asistente de publicación (no toca git ni GitHub)."""
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import publicar  # noqa: E402

CHANGES = """Blindblock - Changelog

Version 1.1 - December 21, 2026

New:
- Something new.
- Another.

Changed:
- A change.


Version 1.0 - December 2026

First complete version.
"""


class SectionTests(unittest.TestCase):
    def test_extracts_only_the_requested_version(self):
        section = publicar.extract_section(CHANGES, "1.1")
        self.assertIn("Something new", section)
        self.assertIn("A change", section)
        self.assertNotIn("First complete version", section)

    def test_older_version_and_missing_version(self):
        self.assertEqual(publicar.extract_section(CHANGES, "1.0"), "First complete version.")
        self.assertIsNone(publicar.extract_section(CHANGES, "2.0"))

    def test_spanish_header_with_accent_and_crlf(self):
        text = "Versión 1.2 - hoy\r\n\r\nNovedades:\r\n- Algo.\r\n\r\nVersión 1.1 - ayer\r\n- Viejo.\r\n"
        self.assertEqual(publicar.extract_section(text, "1.2"), "Novedades:\n- Algo.")

    def test_headings_become_bold_markdown(self):
        md = publicar.to_markdown("New:\n- One.\n- Two.\n\nChanged:\n- Three.")
        self.assertIn("**New:**", md)
        self.assertIn("**Changed:**", md)
        self.assertIn("- One.", md)


class VersionTests(unittest.TestCase):
    def test_short_version(self):
        self.assertEqual(publicar.short_version("1.1.0"), "1.1")
        self.assertEqual(publicar.short_version("1.2.3"), "1.2.3")

    def test_project_files_are_consistent(self):
        version = publicar.read_version()
        self.assertEqual(publicar.build_script_version(), version)
        notes = publicar.build_notes(ROOT, version)   # las dos secciones existen
        self.assertIn("## Español", notes)
        self.assertIn("## English", notes)

    def test_zip_name_is_fixed(self):
        self.assertEqual(os.path.basename(publicar.ZIP), "Blindblock.zip")


class AskTests(unittest.TestCase):
    def answer(self, replies, default):
        it = iter(replies)
        return publicar.ask("¿?", default, lambda prompt: next(it))

    def test_enter_uses_default(self):
        self.assertTrue(self.answer([""], True))
        self.assertFalse(self.answer([""], False))

    def test_yes_and_no_variants(self):
        for yes in ("s", "S", "sí", "si", "y"):
            self.assertTrue(self.answer([yes], False))
        for no in ("n", "N", "no"):
            self.assertFalse(self.answer([no], True))

    def test_invalid_answer_asks_again(self):
        self.assertTrue(self.answer(["quizás", "s"], False))


class SafetyTests(unittest.TestCase):
    def test_sensitive_names_are_flagged(self):
        paths = ["src/blindblock/game/play.py", "userdata/settings.json", ".env", "dist_cx/crash.log"]
        self.assertEqual(publicar.sensitive_paths(paths), ["userdata/settings.json", ".env", "dist_cx/crash.log"])

    def test_normal_project_files_are_not_flagged(self):
        self.assertEqual(publicar.sensitive_paths(["README.md", "tools/publicar.py", "assets/sounds/win1.ogg"]), [])


if __name__ == "__main__":
    unittest.main()
