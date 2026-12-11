---
allureid: 9c6e8d7f-7c32-4e51-8a13-c679e63eb284
task: codex/agent-sdd-tdd
type: automated
---

# Git hook: успешные тесты разрешают коммит

[План](../../../tasks/codex/agent-sdd-tdd/plan.md). Автотест: [test_pre_commit_hook.py](../../../../tests/test_pre_commit_hook.py), `test_successful_runner_allows_commit`.

## Предусловия

Git и Node.js доступны, Python находится в `.venv`. Тест запускает настоящий hook через `git hook run` без создания коммита. Подменён только модуль unittest в дочернем процессе.

## Данные

Контролируемый runner печатает аргументы и завершает процесс кодом 0.

## Шаги

1. Подготовить runner и вызвать Git pre-commit.
2. Проверить его аргументы, вывод и код завершения.

## Ожидаемый результат

Runner получает `discover -s tests -v`, вывод доступен пользователю, hook завершается кодом 0.
