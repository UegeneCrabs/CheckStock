import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import venv
from pathlib import Path

FIXTURE_RUNNER = """\
import json
import os
import sys

command, *args = sys.argv[1:]
if command == "ruff":
    command = "ruff " + args[0]
if command == "npm":
    command = "npm " + " ".join(args)
    if os.path.basename(os.getcwd()) != "frontend":
        raise SystemExit("npm was not run from frontend")
with open(os.environ["CHECKSTOCK_TEST_LOG"], "a", encoding="utf-8") as log:
    print(json.dumps([command, *args]), file=log)
print("controlled runner:", command, *args, flush=True)
if command == os.environ.get("CHECKSTOCK_TEST_FAILURE"):
    print(os.environ["CHECKSTOCK_TEST_DIAGNOSTIC"], file=sys.stderr)
    raise SystemExit(7)
"""


class PrePushHookTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="checkstock-hook-")))
        self.checkout = self.directory / "work"
        self.remote = self.directory / "bare remote"
        self.bin = self.directory / "bin"
        self.bin.mkdir()
        self.log = self.directory / "calls.jsonl"
        runner = self.directory / "runner.py"
        runner.write_text(FIXTURE_RUNNER, encoding="utf-8")
        self.git_exe = shutil.which("git") or "git"
        git_env_keys = subprocess.check_output(
            [self.git_exe, "rev-parse", "--local-env-vars"], text=True
        ).splitlines()
        self.environment = {key: value for key, value in os.environ.items() if key not in git_env_keys}
        self.environment.update(
            CHECKSTOCK_TEST_LOG=str(self.log),
            CHECKSTOCK_TEST_PYTHON=sys._base_executable,
            CHECKSTOCK_TEST_RUNNER=str(runner),
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            PYTHONPATH=str(self.directory),
            PYTHONDONTWRITEBYTECODE="1",
        )
        self.executable(self.bin / "node", "#!/bin/sh\nexit 0\n")
        self.executable(
            self.bin / "npm",
            '#!/bin/sh\nexec "$CHECKSTOCK_TEST_PYTHON" "$CHECKSTOCK_TEST_RUNNER" npm "$@"\n',
        )
        self.environment["PATH"] = str(self.bin) + os.pathsep + os.environ["PATH"]

        self.git("init", "--bare", "--initial-branch=main", str(self.remote), cwd=self.directory)
        self.git("init", "--initial-branch=main", str(self.checkout), cwd=self.directory)
        self.git("config", "user.name", "CheckStock hook tests")
        self.git("config", "user.email", "hook-tests@example.invalid")
        self.git("remote", "add", "origin", self.remote.as_posix())
        self.base = self.commit(
            {
                "app/example.py": "value = 1\n",
                "app/legacy.py": "legacy=1\n",
                "scripts/old.py": "old = 1\n",
                "run.py": "pass\n",
                "frontend/package.json": "{}\n",
            }
        )
        self.git("push", "origin", "main", "HEAD:refs/heads/topic")
        self.git("switch", "-c", "topic")
        source = Path(__file__).resolve().parents[1] / ".githooks"
        shutil.copytree(source, self.checkout / ".githooks")
        self.git("config", "core.hooksPath", ".githooks")
        self.module("ruff")
        self.module("unittest")

    @staticmethod
    def executable(path: Path, source: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8", newline="\n")
        path.chmod(0o755)

    def python_environment(self, *, windows: bool = False) -> None:
        environment = self.checkout / ".venv"
        if windows:
            venv.EnvBuilder().create(environment)
        else:
            self.executable(
                environment / "bin" / "python", '#!/bin/sh\nexec "$CHECKSTOCK_TEST_PYTHON" -S "$@"\n'
            )

    def module(self, name: str) -> None:
        package = self.directory / name
        package.mkdir()
        (package / "__init__.py").touch()
        (package / "__main__.py").write_text(
            f"import sys\nsys.argv.insert(1, {name!r})\n" + FIXTURE_RUNNER, encoding="utf-8"
        )

    def git(
        self, *args: str, cwd: Path | None = None, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            [
                self.git_exe,
                "-c",
                f"safe.directory={self.checkout.as_posix()}",
                "-c",
                f"safe.directory={self.remote.as_posix()}",
                *args,
            ],
            cwd=cwd or self.checkout,
            env=self.environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
        if check:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def commit(self, files: dict[str, str | None], *, check_hook: bool = False) -> str:
        for name, content in files.items():
            path = self.checkout / name
            if content is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8", newline="\n")
            self.git("add", "--", name)
        options = () if check_hook else ("--no-verify",)
        self.git("commit", *options, "-m", "Fixture change")
        return self.git("rev-parse", "HEAD").stdout.strip()

    def remote_tip(self, branch: str = "topic") -> str | None:
        result = self.git("rev-parse", "--verify", f"refs/heads/{branch}", cwd=self.remote, check=False)
        return result.stdout.strip() if result.returncode == 0 else None

    def calls(self) -> list[list[str]]:
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def format_paths(self) -> list[str]:
        calls = [args for command, *args in self.calls() if command == "ruff format"]
        self.assertEqual(len(calls), 1)
        self.assertIn("--check", calls[0])
        return [arg for arg in calls[0][1:] if not arg.startswith("--")]

    def assert_full_checks(self, paths: list[str]) -> None:
        calls = self.calls()
        self.assertEqual(
            [call[0] for call in calls], ["ruff check", "ruff format", "npm run lint", "unittest"]
        )
        self.assertTrue({"app", "scripts", "run.py"}.issubset(calls[0]))
        self.assertEqual(self.format_paths(), paths)
        self.assertEqual(calls[-1][1:], ["discover", "-s", "tests", "-v"])

    def push(self, *refspecs: str) -> subprocess.CompletedProcess[str]:
        return self.git("push", "origin", *(refspecs or ("topic",)), check=False)

    def assert_blocked(
        self, result: subprocess.CompletedProcess[str], diagnostic: str, *, branch: str = "topic"
    ) -> None:
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn(diagnostic, output)
        expected = self.base if branch == "topic" else None
        self.assertEqual(self.remote_tip(branch), expected)

    def fail_command(self, command: str, diagnostic: str) -> None:
        self.environment["CHECKSTOCK_TEST_FAILURE"] = command
        self.environment["CHECKSTOCK_TEST_DIAGNOSTIC"] = diagnostic

    def isolate_path(self) -> None:
        # Keep Git available without inheriting an installed Node/npm from the host.
        git = Path(self.git_exe)
        if os.name == "nt":
            directories = [str(self.bin), str(git.parent)]
            for executable in ("sh", "git-receive-pack"):
                binary = shutil.which(executable)
                if binary:
                    directories.append(str(Path(binary).parent))
            self.environment["PATH"] = os.pathsep.join(directories)
        else:
            (self.bin / "git").symlink_to(git)
            self.environment["PATH"] = str(self.bin)

    # Тест-кейс: успешные проверки разрешают push через .venv/bin/python.
    # allureid: 9c6e8d7f-7c32-4e51-8a13-c679e63eb284
    def test_successful_posix_push(self) -> None:
        """Тест-кейс: запуск через POSIX-путь Python.

        Ожидается обновление ссылки и один полный набор проверок.
        """
        # Given
        self.python_environment()
        tip = self.commit({"app/example.py": "value = 2\n"})
        # When
        result = self.push()
        # Then
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.remote_tip(), tip)
        self.assert_full_checks(["app/example.py"])

    # Тест-кейс: успешные проверки разрешают push в Windows.
    # allureid: f0f26e1a-79e5-4476-a742-5291a483edfa
    @unittest.skipUnless(os.name == "nt", "requires Git for Windows")
    def test_successful_windows_push(self) -> None:
        """Тест-кейс: запуск с настоящей .venv/Scripts/python.exe.

        Ожидается обновление ссылки и один полный набор проверок.
        """
        # Given
        self.python_environment(windows=True)
        tip = self.commit({"scripts/example.py": "value = 2\n"})
        # When
        result = self.push()
        # Then
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.remote_tip(), tip)
        self.assert_full_checks(["scripts/example.py"])

    # Тест-кейс: локальный коммит обходится без перенесённых проверок.
    # allureid: d9c98c4b-540c-4d8e-aa5c-b4e7c3d5fc97
    def test_commit_does_not_run_checks(self) -> None:
        """Тест-кейс: контролируемый unittest завершился бы ошибкой.

        Ожидается успешный коммит и пустой журнал.
        """
        # Given
        self.python_environment()
        self.fail_command("unittest", "unittest failed")
        # When
        tip = self.commit({"app/example.py": "value = 2\n"}, check_hook=True)
        # Then
        self.assertNotEqual(tip, self.base)
        self.assertEqual(self.calls(), [])

    # Тест-кейс: ошибка пробелов блокирует push.
    # allureid: 493bac37-6522-47fe-82ef-a63b9b8ca47f
    def test_whitespace_error_blocks_push(self) -> None:
        """Тест-кейс: новая строка заканчивается пробелом.

        Ожидается отказ с диагностикой git diff --check.
        """
        # Given
        self.python_environment()
        self.commit({"notes.txt": "trailing space \n"})
        # When
        result = self.push()
        # Then
        self.assert_blocked(result, "trailing whitespace")
        self.assertIn("notes.txt", result.stdout + result.stderr)

    # Тест-кейс: ошибка Ruff в изменённом Python-тесте блокирует push.
    # allureid: af1859cd-a68c-4879-869c-ce9a03ac46c8
    def test_changed_python_tests_are_linted(self) -> None:
        """Тест-кейс: Ruff получает изменённый тест с нарушением.

        Ожидается отказ с выводом Ruff и путём теста.
        """
        # Given
        self.python_environment()
        path = "tests/test_example.py"
        self.commit({path: "import sys\n"})
        self.fail_command("ruff check", f"{path}: F401 unused import")
        # When
        result = self.push()
        # Then
        self.assert_blocked(result, "F401")
        self.assertIn(path, self.calls()[0])

    # Тест-кейс: ошибка форматирования блокирует push без изменения файла.
    # allureid: b7120dcf-9692-4b8e-af8f-dad8eb049054
    def test_format_error_blocks_push(self) -> None:
        """Тест-кейс: отправляемый Python-файл требует форматирования.

        Ожидается отказ и сохранение содержимого файла.
        """
        # Given
        self.python_environment()
        path = "app/example.py"
        self.commit({path: "value=2\n"})
        before = (self.checkout / path).read_bytes()
        self.fail_command("ruff format", f"Would reformat: {path}")
        # When
        result = self.push()
        # Then
        self.assert_blocked(result, f"Would reformat: {path}")
        self.assertEqual(self.format_paths(), [path])
        self.assertEqual((self.checkout / path).read_bytes(), before)

    # Тест-кейс: ошибка frontend-линтера блокирует push.
    # allureid: 3d98f52e-0ff2-4ff8-a534-6e102f849de3
    def test_frontend_lint_failure_blocks_push(self) -> None:
        """Тест-кейс: npm run lint завершается ошибкой.

        Ожидается отказ с выводом frontend-линтера.
        """
        # Given
        self.python_environment()
        self.commit({"frontend/example.ts": "export const example = 1;\n"})
        self.fail_command("npm run lint", "frontend lint failed")
        # When
        result = self.push()
        # Then
        self.assert_blocked(result, "frontend lint failed")
        self.assertIn(["npm run lint", "run", "lint"], self.calls())

    # Тест-кейс: ошибка полного unittest блокирует push.
    # allureid: e4023cd9-f10d-4c65-a5a2-f3b1bc2c0f95
    def test_unittest_failure_blocks_push(self) -> None:
        """Тест-кейс: полный unittest завершается ошибкой.

        Ожидается отказ с сохранением вывода тестов.
        """
        # Given
        self.python_environment()
        self.commit({"app/example.py": "value = 2\n"})
        self.fail_command("unittest", "unittest failed")
        # When
        result = self.push()
        # Then
        self.assert_blocked(result, "unittest failed")
        self.assert_full_checks(["app/example.py"])

    # Тест-кейс: отсутствующее виртуальное окружение блокирует push.
    # allureid: 188ff396-26d9-4ad3-8059-85a016d98507
    def test_missing_venv_blocks_push(self) -> None:
        """Тест-кейс: рабочая копия без .venv.

        Ожидается отказ с диагностикой .venv и пустой журнал.
        """
        # Given
        self.commit({"app/example.py": "value = 2\n"})
        # When
        result = self.push()
        # Then
        self.assert_blocked(result, ".venv")
        self.assertEqual(self.calls(), [])

    # Тест-кейс: отсутствие Node.js блокирует push.
    # allureid: 5af12b3e-77cc-4576-bd27-100107ff2232
    def test_missing_node_blocks_push(self) -> None:
        """Тест-кейс: node отсутствует в PATH.

        Ожидается отказ с диагностикой Node.js.
        """
        # Given
        self.python_environment()
        self.commit({"app/example.py": "value = 2\n"})
        (self.bin / "node").unlink()
        self.isolate_path()
        # When
        result = self.push()
        # Then
        self.assert_blocked(result, "Node.js")

    # Тест-кейс: отсутствие npm блокирует push.
    # allureid: 90140e6f-d3a8-48c5-b7d6-d9e60ae592f7
    def test_missing_npm_blocks_push(self) -> None:
        """Тест-кейс: node доступен, npm отсутствует в PATH.

        Ожидается отказ с диагностикой npm.
        """
        # Given
        self.python_environment()
        self.commit({"app/example.py": "value = 2\n"})
        (self.bin / "npm").unlink()
        self.isolate_path()
        # When
        result = self.push()
        # Then
        self.assert_blocked(result, "npm")

    # Тест-кейс: отсутствие Ruff блокирует push.
    # allureid: fbdc5b05-6dd3-4ebf-8465-0b02bae08948
    def test_missing_ruff_blocks_push(self) -> None:
        """Тест-кейс: в окружении Python нет Ruff.

        Ожидается отказ с именем Ruff и указанием на requirements-dev.txt.
        """
        # Given
        self.python_environment()
        self.commit({"app/example.py": "value = 2\n"})
        (self.directory / "ruff").rename(self.directory / "inactive_ruff")
        # When
        result = self.push()
        # Then
        self.assert_blocked(result, "Ruff")
        self.assertIn("requirements-dev.txt", result.stdout + result.stderr)
        self.assertEqual(self.calls(), [])

    # Тест-кейс: отсутствующая зависимость frontend-линтера блокирует push.
    # allureid: 5735c1e6-e61a-4f63-8e19-f229cebb324b
    def test_missing_frontend_linter_blocks_push(self) -> None:
        """Тест-кейс: npm сообщает об отсутствующем oxlint.

        Ожидается отказ с выводом npm и без установки пакетов.
        """
        # Given
        self.python_environment()
        self.commit({"frontend/example.ts": "export const example = 1;\n"})
        self.fail_command("npm run lint", "oxlint: not found")
        # When
        result = self.push()
        # Then
        self.assert_blocked(result, "oxlint: not found")
        self.assertEqual(
            [call for call in self.calls() if call[0].startswith("npm")],
            [["npm run lint", "run", "lint"]],
        )

    # Тест-кейс: последующий push сравнивается с фактическим удалённым SHA.
    # allureid: 38439fa5-92bd-4d4f-a2eb-391a47bcbb1c
    def test_uses_advertised_sha_instead_of_tracking_ref(self) -> None:
        """Тест-кейс: локальная tracking-ссылка старее состояния remote.

        Ожидается отбор путей от фактического удалённого SHA.
        """
        # Given
        self.python_environment()
        intervening = self.commit({"app/already_remote.py": "old = 2\n"})
        self.git("fetch", self.checkout.as_posix(), intervening, cwd=self.remote)
        self.git("update-ref", "refs/heads/topic", intervening, cwd=self.remote)
        self.assertEqual(self.git("rev-parse", "origin/topic").stdout.strip(), self.base)
        tip = self.commit({"app/example.py": "value = 3\n"})
        # When
        result = self.push()
        # Then
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.format_paths(), ["app/example.py"])
        self.assertEqual(self.remote_tip(), tip)

    # Тест-кейс: первая отправка сравнивается с общей историей удалённой базы.
    # allureid: aacd2da7-fc6a-4831-adce-70bad3c2a63a
    def test_new_ref_uses_merge_base(self) -> None:
        """Тест-кейс: основная и публикуемая ветки разошлись.

        Ожидается отбор Python-файла только с публикуемой ветки.
        """
        # Given
        self.python_environment()
        self.git("switch", "main")
        self.commit({"app/base_only.py": "base = 2\n"})
        self.git("push", "--no-verify", "origin", "main")
        self.git("switch", "topic")
        tip = self.commit({"app/topic_only.py": "topic = 2\n"})
        # When
        result = self.push("topic:refs/heads/new-topic")
        # Then
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.format_paths(), ["app/topic_only.py"])
        self.assertEqual(self.remote_tip("new-topic"), tip)

    # Тест-кейс: push нескольких ссылок запускает проверки один раз.
    # allureid: db0a1603-9d3d-42c9-9620-aa2ec0a7a9fd
    def test_multiple_refs_check_union_once(self) -> None:
        """Тест-кейс: две ссылки с разным исходным состоянием.

        Ожидается один набор проверок для объединения путей.
        """
        # Given
        self.python_environment()
        self.commit({"app/first.py": "first = 1\n"})
        self.git("push", "--no-verify", "origin", "HEAD:refs/heads/main")
        tip = self.commit({"app/second.py": "second = 2\n"})
        # When
        result = self.push("topic", "HEAD:refs/heads/main")
        # Then
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_full_checks(["app/first.py", "app/second.py"])
        self.assertEqual(self.remote_tip(), tip)
        self.assertEqual(self.remote_tip("main"), tip)

    # Тест-кейс: удаление удалённой ветки пропускает проверки.
    # allureid: 3c631394-b7dc-4b49-9ff3-0a507cbbed37
    def test_deletion_skips_checks(self) -> None:
        """Тест-кейс: удаляется ссылка в локальном тестовом remote.

        Ожидается исчезновение ссылки и пустой журнал без .venv.
        """
        # Given
        self.assertEqual(self.remote_tip(), self.base)
        # When
        result = self.push(":refs/heads/topic")
        # Then
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIsNone(self.remote_tip())
        self.assertEqual(self.calls(), [])

    # Тест-кейс: push без обновлений пропускает проверки.
    # allureid: a739e093-9b1a-4beb-a9ec-e9ca014ef524
    def test_no_updates_skip_checks(self) -> None:
        """Тест-кейс: ссылки уже совпадают и .venv отсутствует.

        Ожидается успех без вызовов проверок.
        """
        # Given
        self.assertEqual(self.remote_tip(), self.base)
        # When
        result = self.push()
        # Then
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.remote_tip(), self.base)
        self.assertEqual(self.calls(), [])

    # Тест-кейс: удалённый Python-файл исключается из format-check.
    # allureid: 1e5d7539-72e1-413c-b753-358a30bfd4b5
    def test_deleted_python_file_is_ignored(self) -> None:
        """Тест-кейс: один Python-файл меняется, другой удаляется.

        Ожидается format-check только для изменённого пути.
        """
        # Given
        self.python_environment()
        tip = self.commit({"app/example.py": "value = 2\n", "scripts/old.py": None})
        # When
        result = self.push()
        # Then
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.format_paths(), ["app/example.py"])
        self.assertEqual(self.remote_tip(), tip)

    # Тест-кейс: путь с пробелами передаётся Ruff одним аргументом.
    # allureid: 9e2ffe1e-4059-4410-b4bb-120ac61ffbf5
    def test_path_with_spaces_is_one_argument(self) -> None:
        """Тест-кейс: имя каталога и файла содержат пробелы.

        Ожидается целый путь в одном аргументе Ruff.
        """
        # Given
        self.python_environment()
        path = "scripts/data jobs/import rows.py"
        tip = self.commit({path: "value = 2\n"})
        # When
        result = self.push()
        # Then
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.format_paths(), [path])
        self.assertEqual(self.remote_tip(), tip)

    # Тест-кейс: первая отправка блокируется без общей базы.
    # allureid: cac43fc2-df80-4ac3-9136-4220d1a76c82
    def test_unrelated_remote_base_blocks_new_ref(self) -> None:
        """Тест-кейс: основная и публикуемая ветки не имеют общего предка.

        Ожидается отказ с диагностикой общей базы.
        """
        # Given
        self.python_environment()
        self.git("switch", "--orphan", "unrelated")
        self.commit({"other.txt": "separate history\n"})
        self.git("push", "--no-verify", "origin", "unrelated")
        self.git("symbolic-ref", "HEAD", "refs/heads/unrelated", cwd=self.remote)
        self.git("switch", "topic")
        # When
        result = self.push("topic:refs/heads/new-topic")
        # Then
        self.assert_blocked(result, "no common ancestor", branch="new-topic")

    # Тест-кейс: отсутствующий локально удалённый SHA блокирует push.
    # allureid: d68f9cbd-f58b-44de-87ba-316a8933999f
    def test_missing_remote_object_blocks_hook(self) -> None:
        """Тест-кейс: удалённая ссылка указывает на недоступный объект.

        Ожидается отказ хука с указанием фактического SHA.
        """
        # Given
        self.python_environment()
        self.git("config", "user.name", "Remote fixture", cwd=self.remote)
        self.git("config", "user.email", "remote-tests@example.invalid", cwd=self.remote)
        tree = self.git("rev-parse", f"{self.base}^{{tree}}", cwd=self.remote).stdout.strip()
        remote_tip = self.git(
            "commit-tree", tree, "-p", self.base, "-m", "Remote-only commit", cwd=self.remote
        ).stdout.strip()
        self.git("update-ref", "refs/heads/topic", remote_tip, cwd=self.remote)
        tip = self.commit({"app/example.py": "value = 2\n"})
        hook_input = self.directory / "hook-input"
        hook_input.write_text(f"refs/heads/topic {tip} refs/heads/topic {remote_tip}\n", encoding="ascii")
        # When
        result = self.git(
            "hook",
            "run",
            f"--to-stdin={hook_input}",
            "pre-push",
            "--",
            "origin",
            self.remote.as_posix(),
            check=False,
        )
        # Then
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(f"remote commit {remote_tip} is unavailable", result.stderr)
        self.assertEqual(self.remote_tip(), remote_tip)
