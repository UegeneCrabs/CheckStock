---
allureid: 9c6e8d7f-7c32-4e51-8a13-c679e63eb284
task: codex/commit-pr-workflow
type: automated
---

# Успешные проверки разрешают push в POSIX

[План задачи](../../../tasks/codex/commit-pr-workflow/plan.md#критерии-приёмки) и [краткий сценарий](../../../tasks/codex/commit-pr-workflow/test-cases.md#контрактные-сценарии). Критерий приёмки 1. Автотест `test_successful_posix_push` находится в [test_pre_push_hook.py](../../../../tests/test_pre_push_hook.py).

## Предусловия

Используйте [общее окружение](../../../tasks/codex/commit-pr-workflow/test-cases.md#общее-окружение). POSIX и рабочая `.venv/bin/python`. Удалённая ветка `topic` указывает на `B`; контролируемые команды ведут журнал аргументов и завершаются с кодом `0`.

## Входные данные

Чистый коммит `C` поверх `B` изменяет `app/example.py` без ошибок. Подготовьте существующие `app`, `scripts`, `run.py` и frontend с командой `lint`.

## Шаги

1. Выполнить `git push origin topic`.
2. Сверить код, журнал команд и SHA `refs/heads/topic` на remote.

## Ожидаемый результат

В журнале по одному успешному запуску проверки diff на пробелы, Ruff lint с контуром `app scripts run.py`, `ruff format --check` для `app/example.py`, `npm run lint` из `frontend` и `unittest discover -s tests -v`. Push возвращает `0`, удалённая ветка указывает на `C`. Полный `unittest` включает запуск существующего Node-сценария через `tests/web/test_ozon_product_list.py`; в испытании хука сам runner контролируется.
