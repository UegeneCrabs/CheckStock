import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class PreCommitHookTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.directory = Path(tempfile.mkdtemp(prefix="checkstock-hook-"))
        self.package = self.directory / "unittest"
        self.package.mkdir()
        (self.package / "__init__.py").write_text("", encoding="utf-8")
        self.addCleanup(self.cleanup)

    def cleanup(self) -> None:
        for name in ("__main__.py", "__init__.py"):
            path = self.package / name
            if path.exists():
                path.unlink()
        self.package.rmdir()
        self.directory.rmdir()

    def run_hook(
        self, exit_code: int, *, missing_environment: bool = False
    ) -> subprocess.CompletedProcess[str]:
        (self.package / "__main__.py").write_text(
            "import sys\nprint('controlled-runner:', ' '.join(sys.argv[1:]), flush=True)\n"
            f"raise SystemExit({exit_code})\n",
            encoding="utf-8",
        )
        command = [
            shutil.which("git") or "git",
            "-c",
            f"safe.directory={self.root.as_posix()}",
            "-c",
            f"core.hooksPath={(self.root / '.githooks').as_posix()}",
        ]
        environment = os.environ | {"PYTHONPATH": str(self.directory), "PYTHONDONTWRITEBYTECODE": "1"}
        if missing_environment:
            command.extend(("-c", f"core.worktree={self.directory.as_posix()}"))
            environment["GIT_WORK_TREE"] = str(self.directory)
        return subprocess.run(
            [*command, "hook", "run", "pre-commit"],
            cwd=self.root,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )

    # Тест-кейс: успешный runner разрешает коммит и получает полный набор тестов.
    # allureid: 9c6e8d7f-7c32-4e51-8a13-c679e63eb284
    def test_successful_runner_allows_commit(self) -> None:
        """Тест-кейс: Git вызывает hook с успешным runner.

        Ожидается код 0 и запуск discover -s tests -v.
        """
        # Given
        exit_code = 0
        # When
        result = self.run_hook(exit_code)
        # Then
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("controlled-runner: discover -s tests -v", result.stdout + result.stderr)

    # Тест-кейс: ненулевой результат тестов запрещает коммит.
    # allureid: e4023cd9-f10d-4c65-a5a2-f3b1bc2c0f95
    def test_failed_runner_blocks_commit(self) -> None:
        """Тест-кейс: runner завершается с ошибкой.

        Ожидается ненулевой код hook с сохранением вывода runner.
        """
        # Given
        exit_code = 7
        # When
        result = self.run_hook(exit_code)
        # Then
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("controlled-runner: discover -s tests -v", result.stdout + result.stderr)

    # Тест-кейс: отсутствие виртуального окружения запрещает коммит.
    # allureid: 188ff396-26d9-4ad3-8059-85a016d98507
    def test_missing_environment_blocks_commit(self) -> None:
        """Тест-кейс: рабочий каталог не содержит .venv.

        Ожидается ненулевой код и сообщение об отсутствующем окружении.
        """
        # Given
        missing_environment = True
        # When
        result = self.run_hook(0, missing_environment=missing_environment)
        # Then
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(".venv", result.stderr)
        self.assertNotIn("controlled-runner:", result.stdout + result.stderr)
