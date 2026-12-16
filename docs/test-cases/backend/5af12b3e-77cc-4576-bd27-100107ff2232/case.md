---
allureid: 5af12b3e-77cc-4576-bd27-100107ff2232
task: codex/commit-pr-workflow
type: automated
---

# Отсутствие Node.js блокирует push

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 1. Автотест `test_missing_node_blocks_push` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). На remote `topic` на `B`. Из `PATH` изолирован только `node`; остальные требования к окружению выполнены, npm можно заменить доступным контролируемым runner.

## Входные данные

Коммит `C` поверх `B` меняет `app/example.py`.

## Шаги

1. Выполнить `git push origin topic`.
2. Сверить код, диагностику и SHA удалённой ветки.

## Ожидаемый результат

Push завершается ненулевым кодом с указанием на отсутствие Node.js. На remote по-прежнему `B`.
