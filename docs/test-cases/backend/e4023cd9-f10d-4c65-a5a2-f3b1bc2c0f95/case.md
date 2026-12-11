---
allureid: e4023cd9-f10d-4c65-a5a2-f3b1bc2c0f95
task: codex/agent-sdd-tdd
type: automated
---

# Git hook: падение тестов блокирует коммит

[План](../../../tasks/codex/agent-sdd-tdd/plan.md). Автотест: [test_pre_commit_hook.py](../../../../tests/test_pre_commit_hook.py), `test_failed_runner_blocks_commit`.

## Предусловия

Git, Node.js и `.venv` доступны. Настоящий hook вызывается без коммита; unittest в дочернем процессе заменён контролируемым runner.

## Данные

Runner печатает диагностическое сообщение и завершается кодом 7.

## Шаги

1. Вызвать hook с падающим runner.
2. Проверить диагностический вывод и код завершения.

## Ожидаемый результат

Hook возвращает ненулевой код и сохраняет сообщение runner; Git не разрешает обычный коммит.
