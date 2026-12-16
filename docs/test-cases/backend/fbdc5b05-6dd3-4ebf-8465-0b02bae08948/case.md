---
allureid: fbdc5b05-6dd3-4ebf-8465-0b02bae08948
task: codex/commit-pr-workflow
type: automated
---

# Отсутствие Ruff блокирует push

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 1. Автотест `test_missing_ruff_blocks_push` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). На remote `topic` на `B`. Python из `.venv` доступен, в этом окружении модуль Ruff отсутствует. Node.js, npm и frontend-зависимости доступны.

## Входные данные

Коммит `C` поверх `B` меняет `app/example.py`.

## Шаги

1. Выполнить `git push origin topic`.
2. Сверить код, диагностику и SHA удалённой ветки.

## Ожидаемый результат

Push завершается ненулевым кодом с диагностикой недоступного Ruff. На remote по-прежнему `B`.
