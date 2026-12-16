---
allureid: aacd2da7-fc6a-4831-adce-70bad3c2a63a
task: codex/commit-pr-workflow
type: automated
---

# Первая отправка сравнивает ветку с общей историей удалённой базы

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 2. Автотест `test_new_ref_uses_merge_base` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). У `origin` базовая ветка `main`, её актуальный коммит получен локально. Удалённой `topic` ещё нет. Рабочая копия соответствует локальной `topic`.

## Входные данные

От общего коммита `B` ветка `main` уходит в `M` с `app/base_only.py`, а `topic` уходит в `T` с отформатированным `app/topic_only.py`. Оба файла новые в своих ветках.

## Шаги

1. Выполнить `git push -u origin topic`.
2. Сверить набор путей Ruff format-check, код и SHA новой удалённой ссылки.

## Ожидаемый результат

Ruff format-check получает `app/topic_only.py`. Push возвращает `0`, `refs/heads/topic` на remote указывает на `T`.
