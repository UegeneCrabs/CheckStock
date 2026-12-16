---
allureid: 1e5d7539-72e1-413c-b753-358a30bfd4b5
task: codex/commit-pr-workflow
type: automated
---

# Удалённый Python-файл исключается из format-check

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 2. Автотест `test_deleted_python_file_is_ignored` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). На remote `topic` на `B`. Рабочая копия чиста и соответствует `C`.

## Входные данные

Коммит `C` поверх `B` удаляет `app/removed.py` и меняет отформатированный `app/kept.py`.

## Шаги

1. Выполнить `git push origin topic`.
2. Сверить аргументы Ruff format-check, код и удалённый SHA.

## Ожидаемый результат

Ruff format-check получает только `app/kept.py`. Push возвращает `0`, `topic` на remote указывает на `C`, в дереве удалённого `C` отсутствует `app/removed.py`.
