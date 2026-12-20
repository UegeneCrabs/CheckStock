---
allureid: 2dcb840a-8971-4cbb-ab50-a769219f06a5
task: codex/http-type-policy
type: automated
---

# Новый HTTP-обработчик в существующем файле

[Критерий 5 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#область-применения) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#снимки-git-и-cli)

[Автотест `test_http_new_route`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13, Git и отдельный временный репозиторий с локальной тестовой идентификацией. Исходные версии сохранить в HEAD, затем обновить индекс согласно входным данным. Использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и [заготовку Git](../../../tasks/codex/http-type-policy/test-cases.md#заготовка-для-проверок-git). Все изменения относятся только к фикстуре.

## Входные данные

В HEAD сохранить общую заготовку и только `neighbor` из заготовки Git. В индекс добавить маршрут `load` из заготовки Git перед `neighbor`. Строки `neighbor` оставить побайтно.

## Шаги

Из корня фикстуры запускать `python -B <путь к скрипту>` с аргументами этого сценария.

Запустить `--changed-functions app/routes.py`. Сопоставить диагностики с функциями по индексированной версии файла.

## Ожидаемый результат

Код 1. Ровно три диагностики на новом `load`, включая TP005 за прямое объединение. Сводка сообщает `3 type policy violations in 1 Python files.`. Stderr пуст во всех вызовах.
