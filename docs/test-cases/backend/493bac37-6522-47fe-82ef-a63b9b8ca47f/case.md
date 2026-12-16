---
allureid: 493bac37-6522-47fe-82ef-a63b9b8ca47f
task: codex/commit-pr-workflow
type: automated
---

# Ошибка пробелов блокирует push

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 1. Автотест `test_whitespace_error_blocks_push` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). На remote `topic` указывает на `B`. Линтеры и тестовый runner настроены на успех.

## Входные данные

Коммит `C` поверх `B` добавляет строку с завершающим пробелом в `notes.txt`.

## Шаги

1. Выполнить `git push origin topic`.
2. Проверить код, диагностику и SHA удалённой ветки.

## Ожидаемый результат

Push завершается ненулевым кодом. В диагностике видны `notes.txt` и ошибка пробелов. На remote по-прежнему `B`.
