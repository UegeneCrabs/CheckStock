---
allureid: cac43fc2-df80-4ac3-9136-4220d1a76c82
task: codex/commit-pr-workflow
type: automated
---

# Первая отправка блокируется без доступной базы сравнения

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 2. Автотест `test_unrelated_remote_base_blocks_new_ref` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). Базовая `origin/main` на `M` известна локально. Удалённой `topic` нет. Истории `M` и локальной `topic` не имеют общих коммитов.

## Входные данные

Отправляемый коммит `T` из независимой истории содержит отформатированный `app/example.py`.

## Шаги

1. Выполнить `git push origin topic`.
2. Проверить код, диагностику вычисления общей базы и список удалённых ссылок.

## Ожидаемый результат

Push завершается ненулевым кодом, диагностика объясняет отсутствие общей базы между `topic` и базовой веткой удалённого репозитория. `refs/heads/topic` на remote не создаётся.
