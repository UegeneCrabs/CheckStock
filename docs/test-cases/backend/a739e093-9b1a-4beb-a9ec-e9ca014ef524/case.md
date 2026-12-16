---
allureid: a739e093-9b1a-4beb-a9ec-e9ca014ef524
task: codex/commit-pr-workflow
type: automated
---

# Push без обновлений пропускает проверки

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 2. Автотест `test_no_updates_skip_checks` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). На локальной и удалённой `topic` один SHA `B`. В рабочей копии отсутствует `.venv`.

## Входные данные

Команда push с единственной актуальной ссылкой `topic`.

## Шаги

1. Выполнить `git push origin topic`.
2. Проверить код, состояние удалённой ссылки и журнал проверок.

## Ожидаемый результат

Push возвращает `0`, удалённая `topic` по-прежнему на `B`. Проверки diff, Ruff, frontend lint и unittest не запускались.
