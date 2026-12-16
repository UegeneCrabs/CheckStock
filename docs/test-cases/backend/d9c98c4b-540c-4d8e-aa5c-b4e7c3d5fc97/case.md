---
allureid: d9c98c4b-540c-4d8e-aa5c-b4e7c3d5fc97
task: codex/commit-pr-workflow
type: automated
---

# Локальный коммит создаётся без перенесённых проверок

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 1. Автотест `test_commit_does_not_run_checks` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). В локальной ветке `topic` есть коммит `B`. Контролируемые команды проверок записывают факт вызова и возвращают ненулевой код.

## Входные данные

Подготовлено к коммиту изменение `app/example.py`.

## Шаги

1. Запомнить `HEAD` и выполнить `git commit -m "Update example"`.
2. Проверить код выхода, новый `HEAD` и журнал.

## Ожидаемый результат

Коммит создан с родителем `B`, код выхода `0`. Ни одна перенесённая проверка не запущена.
