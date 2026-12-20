---
allureid: 938151e6-25e3-4de4-bbee-7e50b639cff1
task: codex/http-type-policy
type: automated
---

# Удаление строки из сохранившегося маршрута

[Критерий 5 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#область-применения) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#снимки-git-и-cli)

[Автотест `test_http_deleted_route_body_line`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13, Git и отдельный временный репозиторий с локальной тестовой идентификацией. Исходные версии сохранить в HEAD, затем обновить индекс согласно входным данным. Использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и [заготовку Git](../../../tasks/codex/http-type-policy/test-cases.md#заготовка-для-проверок-git). Все изменения относятся только к фикстуре.

## Входные данные

В HEAD сохранить два маршрута из заготовки Git, добавив `unused = 1` отдельной строкой перед `return` в `load`. В индексе удалить только эту строку. `neighbor` сохранить побайтно.

## Шаги

Из корня фикстуры запускать `python -B <путь к скрипту>` с аргументами этого сценария.

Запустить `--changed-functions app/routes.py`. Сопоставить диагностики с индексированной версией файла.

## Ожидаемый результат

Код 1. Ровно три диагностики на `load`. Сводка сообщает `3 type policy violations in 1 Python files.`. Stderr пуст во всех вызовах.
