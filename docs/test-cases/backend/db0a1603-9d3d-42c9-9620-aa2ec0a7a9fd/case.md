---
allureid: db0a1603-9d3d-42c9-9620-aa2ec0a7a9fd
task: codex/commit-pr-workflow
type: automated
---

# Push нескольких ссылок запускает проверки один раз

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 2. Автотест `test_multiple_refs_check_union_once` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). Рабочая копия на `C`; удалённые `topic-a` и `topic-b` на `A` и `B` соответственно. Все проверки настроены на успех.

## Входные данные

История `A → B → C`: в `B` меняется `app/only_first.py`, в `C` — `app/shared.py`. Оба файла существуют на `C`.

## Шаги

1. Выполнить `git push origin HEAD:refs/heads/topic-a HEAD:refs/heads/topic-b`.
2. Сверить число запусков, набор путей и SHA обеих ссылок.

## Ожидаемый результат

Каждая обязательная проверка запускается один раз. В проверку diff входят оба диапазона; Ruff format-check получает `app/only_first.py` и `app/shared.py` по одному разу. Push возвращает `0`, обе удалённые ссылки указывают на `C`.
