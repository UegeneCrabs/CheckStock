---
allureid: 188ff396-26d9-4ad3-8059-85a016d98507
task: codex/commit-pr-workflow
type: automated
---

# Отсутствующее виртуальное окружение блокирует push

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 1. Автотест `test_missing_venv_blocks_push` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). На remote `topic` на `B`. В рабочей копии отсутствует `.venv`; Node.js, npm и зависимости frontend доступны.

## Входные данные

Коммит `C` поверх `B` изменяет `app/example.py`.

## Шаги

1. Выполнить `git push origin topic`.
2. Сверить код, диагностику, журнал runner, рабочую копию и SHA удалённой ветки.

## Ожидаемый результат

Push завершается ненулевым кодом с указанием на отсутствующее `.venv`. Unittest не запущен, окружение не создано. На remote по-прежнему `B`.
