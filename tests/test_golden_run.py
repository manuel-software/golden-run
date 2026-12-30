from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "golden_run.py"

FOLDERS = """
[run]
cases = tests/cases
command = {python} {root}/{group}/main.py {args}
cwd = temp
"""

TABLE = """
[run]
table = tests/cases.txt
recordings = tests/out
command = {python} {args}
cwd = group
"""


class ToolTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)

    def write(self, path: str, text: str | bytes) -> Path:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text if isinstance(text, bytes) else text.encode())
        return target

    def program(self, code: str, group: str = "ex00") -> None:
        self.write(f"{group}/main.py", textwrap.dedent(code))

    def read(self, path: str) -> str:
        return (self.root / path).read_bytes().decode()

    def run_tool(self, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(TOOL), *args],
            cwd=self.root,
            env={**os.environ, **(env or {})},
            capture_output=True,
            text=True,
            timeout=60,
        )

    def check(self, code: int, *args: str, says: str = "", env: dict[str, str] | None = None) -> str:
        result = self.run_tool(*args, env=env)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, code, output)
        self.assertIn(says, output)
        self.assertNotIn('Traceback (most recent call last):\n  File "' + str(TOOL), output)

        return output


class FolderCases(ToolTest):
    def setUp(self) -> None:
        super().setUp()
        self.write("golden.cfg", FOLDERS)

    def test_passes_when_the_output_matches(self) -> None:
        self.program("print('hi')")
        self.write("tests/cases/ex00/hello/stdout", "hi\n")
        self.check(0, says="1 passed, 0 failed")

    def test_shows_a_diff_when_it_does_not(self) -> None:
        self.program("print('bye')")
        self.write("tests/cases/ex00/hello/stdout", "hi\n")
        output = self.check(1, says="ex00/hello: stdout differs")
        self.assertIn("-hi", output)
        self.assertIn("+bye", output)

    def test_feeds_args_stdin_and_files(self) -> None:
        self.program("""
            import sys
            print(sys.argv[1:], sys.stdin.read(), open('in.txt').read())
        """)
        self.write("tests/cases/ex00/all/args", "two words\n\n$HOME {root}\n")
        self.write("tests/cases/ex00/all/stdin", "typed")
        self.write("tests/cases/ex00/all/files/in.txt", "file")
        self.write("tests/cases/ex00/all/stdout", "['two words', '', '$HOME {root}'] typed file\n")
        self.check(0)

    def test_an_empty_args_file_means_no_arguments(self) -> None:
        self.program("import sys; print(len(sys.argv))")
        self.write("tests/cases/ex00/none/args", "")
        self.write("tests/cases/ex00/none/stdout", "1\n")
        self.check(0)

    def test_checks_the_exit_code(self) -> None:
        self.program("raise SystemExit(3)")
        self.write("tests/cases/ex00/exit/stdout", "")
        self.check(1, says="exit 3, want 0")
        self.write("tests/cases/ex00/exit/status", "3\n")
        self.check(0)

    def test_unexpected_stderr_fails(self) -> None:
        self.program("import sys; print('warning', file=sys.stderr)")
        self.write("tests/cases/ex00/err/stdout", "")
        self.check(1, says="stderr differs")
        self.write("tests/cases/ex00/err/stderr.expected", "warning\n")
        self.check(0)

    def test_compares_files_the_program_writes(self) -> None:
        self.program("open('out.bin', 'wb').write(bytes([0, 255]))")
        self.write("tests/cases/ex00/file/stdout", "")
        self.write("tests/cases/ex00/file/produces/out.bin", bytes([0, 1]))
        self.check(1, says="out.bin differs")
        self.write("tests/cases/ex00/file/produces/out.bin", bytes([0, 255]))
        self.check(0)
        self.write("tests/cases/ex00/file/produces/sub/other.txt", "x")
        self.check(1, says="sub/other.txt was not written")

    def test_a_case_nobody_recorded_fails(self) -> None:
        self.program("print('hi')")
        self.write("tests/cases/ex00/new/args", "")
        self.check(1, says="not recorded")

    def test_a_program_that_hangs_is_stopped_with_its_children(self) -> None:
        self.write("golden.cfg", FOLDERS + "timeout = 1\n")
        self.program("""
            import subprocess, sys
            subprocess.run([sys.executable, '-c', 'import time; time.sleep(30)'])
        """)
        self.write("tests/cases/ex00/slow/stdout", "")
        start = time.monotonic()
        self.check(1, says="still running after 1 s")
        self.assertLess(time.monotonic() - start, 10)

    def test_output_that_is_not_text_does_not_break_it(self) -> None:
        self.program("import sys; sys.stdout.buffer.write(bytes([255, 10, 13, 10]))")
        self.write("tests/cases/ex00/raw/stdout", bytes([255, 10, 13, 10]))
        self.check(0)
        self.write("tests/cases/ex00/raw/stdout", bytes([254, 10, 13, 10]))
        self.check(1)

    def test_a_missing_program_is_a_failed_case(self) -> None:
        self.write("golden.cfg", FOLDERS.replace("{python}", "./no-such-program"))
        self.write("tests/cases/ex00/x/stdout", "")
        self.check(1, says="could not start")

    def test_filter_is_a_sed_script(self) -> None:
        self.program("print('[20260101_101010] ok')")
        self.write("tests/cases/ex00/log/filter", "s/^\\[[0-9]\\{8\\}_[0-9]\\{6\\}\\]/[TIME]/\n")
        self.write("tests/cases/ex00/log/stdout", "[TIME] ok\n")
        self.check(0)
        self.write("tests/cases/ex00/log/filter", "s/broken\n")
        self.check(1, says="filter")


class Choosing(ToolTest):
    def setUp(self) -> None:
        super().setUp()
        self.write("golden.cfg", FOLDERS)
        for group in ("ex00", "ex01"):
            self.program("print('hi')", group)
            self.write(f"tests/cases/{group}/a/stdout", "hi\n")
            self.write(f"tests/cases/{group}/b/stdout", "hi\n")

    def test_by_group_case_or_both(self) -> None:
        self.check(0, "ex00", says="2 passed")
        self.check(0, "a", says="2 passed")
        self.check(0, "ex01/b", says="1 passed")
        self.check(0, "ex01/b", "ex00", says="3 passed")

    def test_a_name_that_matches_nothing_is_an_error(self) -> None:
        self.check(2, "ex00", "ex99", says='nothing is called "ex99"')

    def test_no_cases_at_all_is_an_error(self) -> None:
        shutil.rmtree(self.root / "tests")
        self.check(2, says="no cases")

    def test_list(self) -> None:
        self.assertEqual(self.check(0, "--list", "ex01"), "ex01/a\nex01/b\n")


class Updating(ToolTest):
    def setUp(self) -> None:
        super().setUp()
        self.write("golden.cfg", FOLDERS)

    def test_records_everything_then_passes(self) -> None:
        self.program("""
            import sys
            print('new'); print('oops', file=sys.stderr); open('f', 'w').write('made'); sys.exit(4)
        """)
        self.write("tests/cases/ex00/c/stdout", "old\n")
        self.write("tests/cases/ex00/c/produces/f", "old")
        self.check(0, "--update", says="recorded")
        self.assertEqual(self.read("tests/cases/ex00/c/stdout"), "new\n")
        self.assertEqual(self.read("tests/cases/ex00/c/stderr.expected"), "oops\n")
        self.assertEqual(self.read("tests/cases/ex00/c/status"), "4\n")
        self.assertEqual(self.read("tests/cases/ex00/c/produces/f"), "made")
        self.check(0, says="1 passed")
        self.check(0, "--update", says="unchanged")

    def test_removes_recordings_that_no_longer_apply(self) -> None:
        self.program("print('fine')")
        self.write("tests/cases/ex00/c/stdout", "old\n")
        self.write("tests/cases/ex00/c/stderr.expected", "old\n")
        self.write("tests/cases/ex00/c/status", "1\n")
        self.check(0, "--update")
        self.assertEqual(sorted(p.name for p in (self.root / "tests/cases/ex00/c").iterdir()), ["stdout"])

    def test_never_records_a_refused_run(self) -> None:
        self.write("golden.cfg", FOLDERS + "refuse = Sanitizer|runtime error:\n")
        self.program("import sys; print('x'); print('AddressSanitizer: leak', file=sys.stderr)")
        self.write("tests/cases/ex00/c/stdout", "old\n")
        self.check(1, "--update", says="not recorded: stderr matches")
        self.assertEqual(self.read("tests/cases/ex00/c/stdout"), "old\n")

    def test_a_refused_run_fails_even_when_stderr_is_ignored(self) -> None:
        self.write("golden.cfg", FOLDERS + "refuse = Sanitizer\nstderr = ignore\n")
        self.program("import sys; print('AddressSanitizer: leak', file=sys.stderr)")
        self.write("tests/cases/ex00/c/stdout", "")
        self.check(1, says="stderr matches Sanitizer")

    def test_never_records_a_run_that_hung(self) -> None:
        self.write("golden.cfg", FOLDERS + "timeout = 1\n")
        self.program("import time; print('x', flush=True); time.sleep(30)")
        self.write("tests/cases/ex00/c/stdout", "old\n")
        self.check(1, "--update", says="still running")
        self.assertEqual(self.read("tests/cases/ex00/c/stdout"), "old\n")


class Variants(ToolTest):
    def setUp(self) -> None:
        super().setUp()
        self.write("golden.cfg", FOLDERS + "variant = echo $FLAVOUR\n")
        self.program("import os; print(os.environ.get('SAY', 'base'))")
        self.write("tests/cases/ex00/c/stdout", "base\n")

    def test_a_variant_has_its_own_recording(self) -> None:
        self.write("tests/cases/ex00/c/stdout.clang", "other\n")
        self.check(0, env={"FLAVOUR": ""})
        self.check(1, env={"FLAVOUR": "clang"})
        self.check(0, env={"FLAVOUR": "clang", "SAY": "other"})
        self.check(0, env={"FLAVOUR": "gcc"})

    def test_updating_a_variant_leaves_the_base_alone(self) -> None:
        clang = {"FLAVOUR": "clang"}
        self.check(0, "--update", env={**clang, "SAY": "other"})
        self.assertEqual(self.read("tests/cases/ex00/c/stdout"), "base\n")
        self.assertEqual(self.read("tests/cases/ex00/c/stdout.clang"), "other\n")
        self.check(0, "--update", env=clang)
        self.assertFalse((self.root / "tests/cases/ex00/c/stdout.clang").exists())


class Building(ToolTest):
    def test_builds_each_group_once_and_cleans_up(self) -> None:
        self.write(
            "golden.cfg",
            "[build]\ncommand = echo built >> ../log; cp source app.py\nclean = rm -f app.py\n"
            + "[vars]\nprogram = echo app.py\n"
            + FOLDERS.replace("main.py", "{program}"),
        )
        self.write("ex00/source", "print('hi')")
        self.write("tests/cases/ex00/a/stdout", "hi\n")
        self.write("tests/cases/ex00/b/stdout", "hi\n")
        self.check(0, says="2 passed")
        self.assertEqual(self.read("log"), "built\n")
        self.assertFalse((self.root / "ex00/app.py").exists())

    def test_a_broken_build_fails_and_the_rest_still_runs(self) -> None:
        self.write("golden.cfg", "[build]\ncommand = test {group} = ex01 || { echo no rule; exit 2; }\n" + FOLDERS)
        self.program("print('hi')")
        self.program("print('hi')", "ex01")
        self.write("tests/cases/ex00/a/stdout", "hi\n")
        self.write("tests/cases/ex01/a/stdout", "hi\n")
        output = self.check(1, says="1 passed, 1 failed")
        self.assertIn("ex00: build failed", output)
        self.assertIn("no rule", output)


class Tables(ToolTest):
    def setUp(self) -> None:
        super().setUp()
        self.write("golden.cfg", TABLE)
        self.program("import sys; print(sys.argv[1:]); sys.exit(len(sys.argv) - 1)")

    def test_one_line_per_case(self) -> None:
        self.write(
            "tests/cases.txt", '# comment\n\nplain | ex00 | main.py | nothing\nquoted | ex00 | main.py "a b" | a | b\n'
        )
        self.write("tests/out/plain.txt", "[]\n")
        self.write("tests/out/quoted.txt", "['a b']\n[exit 1]\n")
        self.check(0, says="2 passed")
        self.check(0, "quoted", says="1 passed")

    def test_update_and_ignored_stderr(self) -> None:
        self.write("golden.cfg", TABLE + "stderr = ignore\n")
        self.program("import sys; print('x'); print('noise', file=sys.stderr); sys.exit(2)")
        self.write("tests/cases.txt", "c | ex00 | main.py | about\n")
        self.check(1, says="not recorded")
        self.check(0, "--update")
        self.assertEqual(self.read("tests/out/c.txt"), "x\n[exit 2]\n")
        self.check(0)

    def test_stderr_counts_unless_ignored(self) -> None:
        self.program("import sys; print('noise', file=sys.stderr)")
        self.write("tests/cases.txt", "c | ex00 | main.py | about\n")
        self.write("tests/out/c.txt", "")
        self.check(1, says="stderr differs")
        self.check(1, "--update", says="stderr")

    def test_bad_lines_are_named(self) -> None:
        self.write("tests/cases.txt", "c | ex00\n")
        self.check(2, says="cases.txt:1")
        self.write("tests/cases.txt", "c | ex00 | a | b\nc | ex00 | a | b\n")
        self.check(2, says='"c" is there twice')


class Rules(ToolTest):
    def rules(self, code: str, rules: str, want: str) -> None:
        self.write(
            "golden.cfg", FOLDERS + "[rules]\nstdout =\n" + textwrap.indent(textwrap.dedent(rules).strip(), "    ")
        )
        self.program(code)
        self.write("tests/cases/ex00/c/stdout", want)
        self.check(0)

    def test_addresses(self) -> None:
        self.rules("print('0x7ffee4b2c9 0xff')", "addresses", "0xADDRESS 0xff\n")

    def test_progress_bars_keep_their_last_state(self) -> None:
        self.rules("import sys; sys.stdout.write('1%\\r50%\\r100%\\nend\\n')", "progress", "100%\nend\n")

    def test_python_sets_are_sorted(self) -> None:
        self.rules("print(\"{'b', 'a'}\"); print(\"{'k': 'v'}\")", "sets", "{'a', 'b'}\n{'k': 'v'}\n")

    def test_the_repo_path(self) -> None:
        self.rules("print(__file__)", "root", "<repo>/ex00/main.py\n")

    def test_substitutions_run_in_order(self) -> None:
        self.rules(
            "print('took 1.25s / 3'); print('A'); print('a')",
            r"""
            s/took ([\d.]+)s/took Ns/
            s|Ns / \d|N of N|
            s/^a$/letter/mi
            """,
            "took N of N\nletter\nletter\n",
        )

    def test_a_bad_rule_is_an_error(self) -> None:
        self.write("tests/cases/ex00/c/stdout", "")
        for rule, says in (("s/(/x/", "s/(/x/"), ("s/a/b", "s/a/b"), ("s/a/b/q", "s/a/b/q"), ("colours", "colours")):
            self.write("golden.cfg", FOLDERS + f"[rules]\nstdout = {rule}\n")
            self.check(2, says=says)


class Version(ToolTest):
    def test_is_the_same_everywhere(self) -> None:
        version = (TOOL.parent / "VERSION").read_text().strip()
        self.assertEqual(self.check(0, "--version"), f"{version}\n")


class Settings(ToolTest):
    def test_mistakes_are_explained(self) -> None:
        self.check(2, says="golden.cfg")
        for text, says in (
            ("[run]\ncases = tests/cases\n", "command"),
            ("[run]\ncommand = x\n", "cases"),
            (FOLDERS + "comand = x\n", "comand"),
            (FOLDERS + "[rune]\na = b\n", "rune"),
            (FOLDERS + "timeout = soon\n", "timeout"),
            (FOLDERS.replace("{group}", "{gruop}"), "{gruop}"),
            (FOLDERS.replace("cwd = temp", "cwd = nowhere"), "cwd"),
        ):
            self.write("tests/cases/ex00/c/stdout", "")
            self.write("golden.cfg", text)
            self.check(2, says=says)

    def test_env_and_config_in_another_folder(self) -> None:
        self.write("golden.cfg", "")
        self.write("sub/golden.cfg", FOLDERS + "[env]\nWHO = {name} in {group}\n")
        self.write("sub/ex00/main.py", "import os; print(os.environ['WHO'])")
        self.write("sub/tests/cases/ex00/c/stdout", "c in ex00\n")
        self.check(0, "--config", "sub/golden.cfg")


if __name__ == "__main__":
    unittest.main()
