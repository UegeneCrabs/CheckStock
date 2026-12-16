---
allureid: 38439fa5-92bd-4d4f-a2eb-391a47bcbb1c
task: codex/commit-pr-workflow
type: automated
---

# Последующий push сравнивается с текущим SHA удалённой ветки

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 2. Автотест `test_uses_advertised_sha_instead_of_tracking_ref` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). История `A → B → C` есть локально. Удалённая `topic` указывает на `B`; локальная remote-tracking ссылка `origin/topic` ещё указывает на `A`. Текущая рабочая копия чиста и соответствует `C`.

## Входные данные

В `A` есть посторонние Python-файлы с известными нарушениями формата. Только в `B` меняется `app/already_pushed.py`, также с нарушением формата. Коммит `C` добавляет `scripts/added.py` и меняет `app/edited.py`; оба файла отформатированы.

## Шаги

1. Выполнить `git push origin topic`.
2. Сверить набор путей Ruff format-check, код, SHA удалённой ветки и состояние посторонних файлов.

## Ожидаемый результат

Формат проверяется только у `scripts/added.py` и `app/edited.py`. Файлы с прежними нарушениями не блокируют отправку и не изменяются. Push возвращает `0`, `topic` на remote указывает на `C`.
