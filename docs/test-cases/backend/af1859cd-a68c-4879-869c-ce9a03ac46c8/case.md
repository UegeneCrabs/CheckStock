---
allureid: af1859cd-a68c-4879-869c-ce9a03ac46c8
task: codex/commit-pr-workflow
type: automated
---

# Ошибка Ruff в изменённом Python-тесте блокирует push

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерии приёмки 1, 2. Автотест `test_changed_python_tests_are_linted` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). На remote `topic` на `B`. Ruff lint возвращает ошибку для переданного изменённого теста. Diff, format-check, frontend lint и unittest настроены на успех.

## Входные данные

Коммит `C` поверх `B` меняет `tests/test_example.py`; нарушение Ruff есть только в этом файле.

## Шаги

1. Выполнить `git push origin topic`.
2. Проверить код, диагностику Ruff и SHA удалённой ветки.

## Ожидаемый результат

Push завершается ненулевым кодом; диагностика Ruff указывает на `tests/test_example.py` и нарушение. На remote по-прежнему `B`.
