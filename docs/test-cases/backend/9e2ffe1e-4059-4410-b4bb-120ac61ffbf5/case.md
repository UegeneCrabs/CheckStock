---
allureid: 9e2ffe1e-4059-4410-b4bb-120ac61ffbf5
task: codex/commit-pr-workflow
type: automated
---

# Путь с пробелами передаётся как один аргумент

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 2. Автотест `test_path_with_spaces_is_one_argument` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). На remote `topic` на `B`; контролируемый Ruff записывает аргументы с сохранением их границ.

## Входные данные

Коммит `C` поверх `B` добавляет отформатированный `scripts/data jobs/import rows.py`.

## Шаги

1. Выполнить `git push origin topic`.
2. Проверить аргументы Ruff format-check, код и удалённый SHA.

## Ожидаемый результат

В аргументах Ruff format-check `scripts/data jobs/import rows.py` присутствует одним элементом. Push возвращает `0`, удалённая `topic` указывает на `C`.
