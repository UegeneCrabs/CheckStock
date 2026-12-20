---
allureid: e0ef4b14-4bc3-4785-9ff2-969aa87749d2
task: codex/http-type-policy
type: automated
---

# Правка только вложенной функции

[Критерий 5 плана](../../../tasks/codex/http-type-policy/plan.md#критерии-приёмки) · [Правило и границы](../../../tasks/codex/http-type-policy/plan.md#область-применения) · [Краткие сценарии](../../../tasks/codex/http-type-policy/test-cases.md#снимки-git-и-cli)

[Автотест `test_http_changed_route_nested_function`](../../../../.githooks/test_check_type_policy.py).

## Предусловия

Python 3.13, Git и отдельный временный репозиторий с локальной тестовой идентификацией. Исходные версии сохранить в HEAD, затем обновить индекс согласно входным данным. Использовать [общую заготовку](../../../tasks/codex/http-type-policy/test-cases.md#общая-заготовка) и [заготовку Git](../../../tasks/codex/http-type-policy/test-cases.md#заготовка-для-проверок-git). Все изменения относятся только к фикстуре.

## Входные данные

В HEAD оставить маршрут `load` из заготовки Git. Перед чтением `query_params` в его теле объявить `def label(): return "A"`. В индекс добавить замену `"A"` на `"B"` только внутри `label`. Тело `load` за пределами вложенного объявления оставить прежним.

## Шаги

Из корня фикстуры запускать `python -B <путь к скрипту>` с аргументами этого сценария.

Запустить `--changed-functions app/routes.py`. Сверить диагностику с объявлением `label` в индексе.

## Ожидаемый результат

Код 1. Одна TP001 `missing return type for function 'label'`. Отсутствие TP003, TP004 и TP005 у `load` показывает, что вложенная правка его не добавила в проверку. Сводка сообщает `1 type policy violations in 1 Python files.`. Stderr пуст во всех вызовах.
