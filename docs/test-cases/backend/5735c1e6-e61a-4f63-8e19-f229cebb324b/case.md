---
allureid: 5735c1e6-e61a-4f63-8e19-f229cebb324b
task: codex/commit-pr-workflow
type: automated
---

# Отсутствие зависимости frontend-линтера блокирует push

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 1. Автотест `test_missing_frontend_linter_blocks_push` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). На remote `topic` на `B`. Node.js и npm доступны; заданная в `frontend/package.json` команда `lint` требует `oxlint`, который недоступен ни локально, ни в `PATH`.

## Входные данные

Коммит `C` поверх `B` меняет `frontend/src/example.ts`.

## Шаги

1. Выполнить `git push origin topic`.
2. Сверить код, сообщение npm или хука, состояние frontend-зависимостей и SHA удалённой ветки.

## Ожидаемый результат

Push завершается ненулевым кодом с указанием на отсутствие frontend-линтера. Зависимости не установлены; на remote по-прежнему `B`.
