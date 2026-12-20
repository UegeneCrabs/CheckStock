---
allureid: 9d6397b7-1eb8-4355-a26f-1bbf405d378a
task: codex/http-type-policy
type: automated
---

# Правка только сигнатуры HTTP-обработчика

[Критерий 5 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#область-применения) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#снимки-git-и-cli)

[Автотест `test_http_changed_route_signature`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13, Git и отдельный временный репозиторий с локальной тестовой идентификацией. Исходные версии сохранить в HEAD, затем обновить индекс согласно входным данным. Использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и [заготовку Git](../../../tasks/codex/http-type-policy/test-cases.md#заготовка-для-проверок-git). Все изменения относятся только к фикстуре.

## Входные данные

В HEAD два маршрута из заготовки Git, но у `load` исходная сигнатура `def load(request: Request) -> Product:`. В индекс добавить замену `-> Product` на `-> Product | Response` только у `load`. У `neighbor` оставить три исходных нарушения.

## Шаги

Из корня фикстуры запускать `python -B <путь к скрипту>` с аргументами этого сценария.

Запустить `--changed-functions app/routes.py`. Сверить диагностики с индексированной сигнатурой и проверить отсутствие диагностик у `neighbor`.

## Ожидаемый результат

Код 1. Ровно три диагностики на `load`. Сводка сообщает `3 type policy violations in 1 Python files.`. Stderr пуст во всех вызовах.
