---
allureid: 1dc50ec3-4df8-40d5-91f2-43c351e06df4
task: codex/http-type-policy
type: automated
---

# Правка только тела HTTP-обработчика

[Критерий 5 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#область-применения) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#снимки-git-и-cli)

[Автотест `test_http_changed_route_body`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13, Git и отдельный временный репозиторий с локальной тестовой идентификацией. Исходные версии сохранить в HEAD, затем обновить индекс согласно входным данным. Использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и [заготовку Git](../../../tasks/codex/http-type-policy/test-cases.md#заготовка-для-проверок-git). Все изменения относятся только к фикстуре.

## Входные данные

В HEAD два маршрута из заготовки Git (`load` и `neighbor`). В индекс добавить замену `"A"` на `"B"` только в теле `load`. Строки сигнатуры и декоратора оставить исходными.

## Шаги

Из корня фикстуры запускать `python -B <путь к скрипту>` с аргументами этого сценария.

Запустить `--changed-functions app/routes.py`. Сопоставить строки диагностик с функциями в индексе.

## Ожидаемый результат

Код 1. Ровно три диагностики на `load`. `neighbor` не упоминается. Сводка сообщает `3 type policy violations in 1 Python files.`. Stderr пуст во всех вызовах.
