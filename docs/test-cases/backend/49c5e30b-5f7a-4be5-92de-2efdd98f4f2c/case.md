---
allureid: 49c5e30b-5f7a-4be5-92de-2efdd98f4f2c
task: codex/http-type-policy
type: automated
---

# Полное удаление HTTP-обработчика

[Критерий 5 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#область-применения) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#снимки-git-и-cli)

[Автотест `test_http_deleted_route`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13, Git и отдельный временный репозиторий с локальной тестовой идентификацией. Исходные версии сохранить в HEAD, затем обновить индекс согласно входным данным. Использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и [заготовку Git](../../../tasks/codex/http-type-policy/test-cases.md#заготовка-для-проверок-git). Все изменения относятся только к фикстуре.

## Входные данные

В HEAD сохранить оба маршрута из заготовки Git и пустую строку между ними. Из `app/routes.py` удалить декоратор, объявление и тело `load`, сохранив текст `neighbor`. Добавить файл в индекс.

## Шаги

Из корня фикстуры запускать `python -B <путь к скрипту>` с аргументами этого сценария.

Запустить `--changed-functions app/routes.py`. Затем запустить `--index app/routes.py` для контроля нарушений сохранившегося маршрута.

## Ожидаемый результат

Код 0. В режиме изменённых функций сводка сообщает `0 type policy violations in 1 Python files.`. В полном индексе код 1 и по одной TP003, TP004 и TP005 у `neighbor`. Stderr пуст во всех вызовах.
