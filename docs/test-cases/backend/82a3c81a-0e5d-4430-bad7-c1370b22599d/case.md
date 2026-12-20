---
allureid: 82a3c81a-0e5d-4430-bad7-c1370b22599d
task: codex/http-type-policy
type: automated
---

# Правка только HTTP-декоратора

[Критерий 5 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#область-применения) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#снимки-git-и-cli)

[Автотест `test_http_changed_route_decorator`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13, Git и отдельный временный репозиторий с локальной тестовой идентификацией. Исходные версии сохранить в HEAD, затем обновить индекс согласно входным данным. Использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и [заготовку Git](../../../tasks/codex/http-type-policy/test-cases.md#заготовка-для-проверок-git). Все изменения относятся только к фикстуре.

## Входные данные

В HEAD два маршрута из заготовки Git. У `load` в индексе заменить `@router.get("/item", response_model=None)` на `@router.post("/item", response_model=None)`. `neighbor` сохранить побайтно.

## Шаги

Из корня фикстуры запускать `python -B <путь к скрипту>` с аргументами этого сценария.

Запустить `--changed-functions app/routes.py`. Сверить строки диагностик с функциями из индекса.

## Ожидаемый результат

Код 1. Ровно три диагностики на `load`. Сводка сообщает `3 type policy violations in 1 Python files.`. Stderr пуст во всех вызовах.
