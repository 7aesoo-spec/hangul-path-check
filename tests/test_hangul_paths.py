"""Run from the project root with python -m unittest discover -s tests."""

import json
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path

from hangul_paths import inspect_paths


SCRIPT = Path(__file__).resolve().parents[1] / "hangul_paths.py"
GIT = shutil.which("git")


class PathTests(unittest.TestCase):
    def test_safe_names_and_repeated_paths(self):
        paths = [
            "문서/설치 방법.md",
            "문서/설치 방법.md",
            "다른 폴더/설치 방법.md",
            "docs/.config",
            "examples/COM10.txt",
            "examples/auxiliary",
            "CONSOLE.md",
        ]
        self.assertEqual(inspect_paths(iter(paths)), [])
        self.assertEqual(inspect_paths([]), [])

    def test_unicode_normalization(self):
        for composed in ("한글/설명서.md", "notes/café.txt"):
            decomposed = unicodedata.normalize("NFD", composed)
            with self.subTest(path=composed):
                findings = inspect_paths([decomposed])
                self.assertIn("non-nfc", {item["code"] for item in findings})
                self.assertNotIn("collision", {item["code"] for item in findings})

    def test_equivalent_filenames_report_one_collision(self):
        pairs = [
            ("src/README.md", "src/Readme.md"),
            ("문서/한글.txt", "문서/" + unicodedata.normalize("NFD", "한글.txt")),
            ("notes/CAFÉ", "notes/cafe\u0301"),
            ("Straße.txt", "STRASSE.TXT"),
            ("assets/logo.png", "assets/Logo.png. "),
            ("Docs/Logo.PNG", "docs/logo.png"),
            ("docs", "DOCS/index.md"),
        ]
        for left, right in pairs:
            with self.subTest(left=left, right=right):
                findings = inspect_paths([left, right, left])
                collisions = [item for item in findings if item["code"] == "collision"]
                self.assertEqual(len(collisions), 1)
                self.assertCountEqual(collisions[0]["paths"], [left, right])

    def test_directory_aliases_with_different_children(self):
        for left, right in [
            ("src/Docs/a.md", "src/docs/b.md"),
            ("한글/a.md", unicodedata.normalize("NFD", "한글") + "/b.md"),
        ]:
            with self.subTest(left=left, right=right):
                codes = {item["code"] for item in inspect_paths([left, right])}
                self.assertIn("collision", codes)

    def test_windows_restrictions_apply_to_every_component(self):
        groups = {
            "windows-name": ["NUL", "aux.log", "COM¹.txt", "con .txt", "LPT9.tar.gz"],
            "windows-chars": ["a:b", "a|b", "a\nb", "a?b", "a\\b", "a*b", 'a"b'],
            "trailing-dot-space": ["name.", "space ", "both. "],
        }
        for code, components in groups.items():
            for component in components:
                for path in (component, f"one/{component}/two.txt"):
                    with self.subTest(path=path):
                        codes = {item["code"] for item in inspect_paths([path])}
                        self.assertIn(code, codes)

    def test_order_and_duplicates_do_not_change_report(self):
        paths = ["foo", "FOO", "Foo", "a.", "NUL", "bad?", "cafe\u0301", "café"]
        expected = inspect_paths(paths)
        self.assertEqual(inspect_paths(reversed(paths)), expected)
        self.assertEqual(inspect_paths(paths * 2), expected)


class CommandTests(unittest.TestCase):
    def run_cli(self, *args, data=b""):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            input=data,
            capture_output=True,
            timeout=20,
        )

    def test_clean_stdin_and_empty_input(self):
        for data, unique in [(b"", 0), ("설치 방법.md\0설치 방법.md\0".encode(), 1)]:
            with self.subTest(data=data):
                result = self.run_cli("--stdin0", "--json", data=data)
                self.assertEqual(result.returncode, 0, result.stderr)
                report = json.loads(result.stdout)
                self.assertEqual(report["checked"], unique)
                self.assertEqual(report["findings"], [])

    def test_nul_delimiters_keep_newlines_and_invalid_bytes_inside_paths(self):
        data = b"one\nline.md\0bad-\xff.txt\0"
        result = self.run_cli("--stdin0", "--lang", "ko", "--json", data=data)
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["checked"], 2)
        codes = {item["code"] for item in report["findings"]}
        self.assertIn("non-utf8", codes)
        self.assertIn("windows-chars", codes)

    def test_incorrect_language_is_a_usage_error(self):
        result = self.run_cli("--stdin0", "--lang", "unknown")
        self.assertEqual(result.returncode, 2)

    def test_demo_in_korean(self):
        result = self.run_cli("--demo", "--lang", "ko")
        self.assertEqual(result.returncode, 1)
        text = result.stdout.decode("utf-8")
        self.assertIn("경로 3개 검사", text)
        self.assertIn("[collision]", text)
        self.assertIn("한글.md", text)
        self.assertIn("[windows-name]", text)

    def test_malformed_input(self):
        for data in [b"a.txt\nb.txt", b"x\0\0", b"../wrong\0", b"/abs\0"]:
            with self.subTest(data=data):
                result = self.run_cli("--stdin0", data=data)
                self.assertEqual(result.returncode, 2)
                self.assertNotIn(b"Traceback", result.stderr)

    def test_reports_paths_safely(self):
        result = self.run_cli("--stdin0", data=b"hi\x1b[31m\nred.txt\0")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn(b"\x1b", result.stdout)
        self.assertIn(br"\x1b[31m\n", result.stdout)

    def test_missing_directory_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_cli(str(Path(tmp) / "missing"))
            self.assertEqual(result.returncode, 2, result.stderr)

    @unittest.skipUnless(GIT, "Git is unavailable")
    def test_git_index_excludes_untracked_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo with spaces"
            root.mkdir()
            subprocess.run([GIT, "init", "-q"], cwd=root, check=True, timeout=20)
            (root / "tracked.md").write_text("example\n", encoding="utf-8")
            (root / "untracked.md").touch()
            subprocess.run(
                [GIT, "add", "-f", "--", "tracked.md"], cwd=root, check=True, timeout=20
            )
            result = self.run_cli("--json", str(root))
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["checked"], 1)
            self.assertEqual(report["findings"], [])


if __name__ == "__main__":
    unittest.main()
