---
allureid: b7120dcf-9692-4b8e-af8f-dad8eb049054
task: codex/commit-pr-workflow
type: automated
---

# Ошибка форматирования отправляемого Python-файла блокирует push

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерии приёмки 1, 2. Автотест `test_format_error_blocks_push` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). На remote `topic` на `B`. Ruff format-check выявляет необходимость форматирования. Остальные проверки настроены на успех.

## Входные данные

Чистая рабочая копия на `C` поверх `B`; добавленный или изменённый `app/example.py` требует форматирования.

## Шаги

1. Выполнить `git push origin topic`.
2. Проверить код, диагностику, SHA удалённой ветки и содержимое `app/example.py`.

## Ожидаемый результат

Push завершается ненулевым кодом; диагностика форматирования называет `app/example.py`. На remote по-прежнему `B`. Содержимое `app/example.py` и чистое состояние рабочей копии сохраняются.
