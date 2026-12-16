---
allureid: e4023cd9-f10d-4c65-a5a2-f3b1bc2c0f95
task: codex/commit-pr-workflow
type: automated
---

# Ошибка полного unittest блокирует push

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 1. Автотест `test_unittest_failure_blocks_push` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). На remote `topic` на `B`. Diff, Ruff и frontend lint настроены на успех. Контролируемый unittest пишет отличимое сообщение и возвращает код `7`.

## Входные данные

Чистая рабочая копия на коммите `C` поверх `B` с изменением `app/example.py`.

## Шаги

1. Выполнить `git push origin topic`.
2. Сверить код, вывод тестового runner и SHA удалённой ветки.

## Ожидаемый результат

Push завершается ненулевым кодом. Сохранено сообщение runner, запущенного с `discover -s tests -v`. На remote по-прежнему `B`.
