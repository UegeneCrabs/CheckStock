---
allureid: 90140e6f-d3a8-48c5-b7d6-d9e60ae592f7
task: codex/commit-pr-workflow
type: automated
---

# Отсутствие npm блокирует push

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 1. Автотест `test_missing_npm_blocks_push` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). На remote `topic` на `B`. `.venv`, Ruff, Node.js и frontend-зависимости подготовлены; `npm` недоступен в тестовом `PATH`.

## Входные данные

Коммит `C` поверх `B` меняет `frontend/src/example.ts`.

## Шаги

1. Выполнить `git push origin topic`.
2. Сверить код, диагностику и SHA удалённой ветки.

## Ожидаемый результат

Push завершается ненулевым кодом с указанием на недоступный `npm`. На remote по-прежнему `B`.
