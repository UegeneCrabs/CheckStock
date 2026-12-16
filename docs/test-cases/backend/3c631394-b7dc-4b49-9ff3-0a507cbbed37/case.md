---
allureid: 3c631394-b7dc-4b49-9ff3-0a507cbbed37
task: codex/commit-pr-workflow
type: automated
---

# Удаление удалённой ветки пропускает проверки

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 2. Автотест `test_deletion_skips_checks` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). Во временном remote есть тестовая ветка `scratch`. В рабочей копии отсутствует `.venv`; команда push направлена исключительно во временный локальный Git remote.

## Входные данные

Удаляемая ссылка `refs/heads/scratch`; обновлений других ссылок нет.

## Шаги

1. Выполнить `git push origin --delete scratch` во временном репозитории.
2. Проверить код, наличие удалённой ссылки и журнал.

## Ожидаемый результат

Push возвращает `0`, `refs/heads/scratch` отсутствует на remote. Проверки diff, Ruff, frontend lint и unittest не запускались.
