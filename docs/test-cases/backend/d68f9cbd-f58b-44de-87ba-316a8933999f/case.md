---
allureid: d68f9cbd-f58b-44de-87ba-316a8933999f
task: codex/commit-pr-workflow
type: automated
---

# Последующий push блокируется без локального объекта удалённого SHA

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 2. Автотест `test_missing_remote_object_blocks_hook` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). Временный remote содержит `topic` на `B`, а локальный Git не имеет объекта `B`. Используйте вызов Git hook с записью stdin, чтобы достичь хука независимо от отказа самого Git при обычном push без объекта.

## Входные данные

Локальная ветка `topic` на `C`; запись stdin содержит `refs/heads/topic C refs/heads/topic B` с фактическими SHA вместо букв.

## Шаги

1. Передать запись stdin в `git hook run --to-stdin=<файл> pre-push -- origin <путь-к-remote>`.
2. Проверить код, диагностику и SHA удалённой ссылки.

## Ожидаемый результат

Хук возвращает ненулевой код и указывает, что текущий удалённый коммит `B` недоступен для сравнения. Проверка не подменяет `B` другим коммитом; `topic` на remote остаётся на `B`.
